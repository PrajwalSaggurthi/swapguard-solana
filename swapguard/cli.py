from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .http import CoinGecko, Http, SolanaRpc
from .rules import Thresholds, Verdict, evaluate
from .sources import gather
from .validate import validate_mint
from decimal import Decimal


def check(in_mint: str, out_mint: str, amount: str, th: Thresholds | None = None,
          http: Http | None = None) -> Verdict:
    validate_mint(in_mint)
    validate_mint(out_mint)
    http = http or Http(cache_dir=os.environ.get("SWAPGUARD_CACHE_DIR"))
    return evaluate(gather(http, CoinGecko(http), SolanaRpc(http), in_mint, out_mint, amount), th)


def render(v: Verdict) -> str:
    lines = [f"VERDICT: {v.verdict}"]
    for k, val in v.summary.items():
        lines.append(f"  {k}: {val}")
    for r in v.reasons:
        lines.append(f"[{r.level}] {r.rule}: {r.message}")
        if r.source:
            lines.append(f"    source: {r.source.endpoint}")
            lines.append(f"    fetched_at: {r.source.fetched_at}  excerpt: {r.source.excerpt[:160]}")
    lines.append("Read-only check. Nothing was signed or sent.")
    return "\n".join(lines)


def main(argv: list[str] | None = None, http: Http | None = None) -> int:
    p = argparse.ArgumentParser(prog="swapguard", description="Pre-trade check for Solana swaps (read-only).")
    p.add_argument("in_mint")
    p.add_argument("out_mint")
    p.add_argument("amount", help="human units of the input token, e.g. 1 or 0.5")
    p.add_argument("--json", action="store_true")
    p.add_argument("--warn-dev", type=Decimal, default=Decimal("1"), help="deviation %% to WARN")
    p.add_argument("--block-dev", type=Decimal, default=Decimal("3"), help="deviation %% to BLOCK")
    a = p.parse_args(argv)
    th = Thresholds(warn_dev_pct=a.warn_dev, block_dev_pct=a.block_dev)
    try:
        v = check(a.in_mint, a.out_mint, a.amount, th, http)
    except (ValueError, ArithmeticError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(v.to_dict(), indent=2) if a.json else render(v))
    return {"ALLOW": 0, "WARN": 1, "BLOCK": 3}[v.verdict]
