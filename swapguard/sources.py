"""Data fetchers. Each returns plain dicts; failures are data (ok=False), never exceptions."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from urllib.parse import quote

from .http import JUP_QUOTE, CG_BASE, CoinGecko, Http, Resp, SolanaRpc
from .validate import validate_mint


@dataclass
class Source:
    """Receipt for one upstream call."""
    endpoint: str
    fetched_at: str
    ok: bool
    excerpt: str  # short raw excerpt or error text

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class MintInfo:
    mint: str
    decimals: int | None = None
    mint_authority: str | None = None
    freeze_authority: str | None = None
    transfer_fee_bps: int | None = None  # None = no Token-2022 transfer fee extension
    source: Source | None = None


@dataclass
class Facts:
    """Everything fetched for one check. Missing pieces stay None."""
    in_mint: str
    out_mint: str
    amount_base: int | None = None
    quote: dict | None = None
    quote_src: Source | None = None
    prices: dict[str, Decimal] = field(default_factory=dict)       # mint -> USD
    price_ages: dict[str, int | None] = field(default_factory=dict)  # mint -> seconds old
    price_src: Source | None = None
    liquidity_usd: Decimal | None = None
    liquidity_src: Source | None = None
    mints: dict[str, MintInfo] = field(default_factory=dict)


def _excerpt(body: Any, err: str, n: int = 300) -> str:
    import json
    return err if err else json.dumps(body, separators=(",", ":"))[:n]


def _src(endpoint: str, r: Resp) -> Source:
    return Source(endpoint, r.fetched_at, r.ok, _excerpt(r.body, r.error))


def fetch_mint(rpc: SolanaRpc, mint: str) -> MintInfo:
    r = rpc.call("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    info = MintInfo(mint, source=_src(f"solana-rpc getAccountInfo {mint}", r))
    if not r.ok:
        return info
    try:
        parsed = r.body["value"]["data"]["parsed"]
        if parsed["type"] != "mint":
            info.source.ok = False
            info.source.excerpt = f"account is not a mint (type={parsed['type']})"
            return info
        p = parsed["info"]
        info.decimals = int(p["decimals"])
        info.mint_authority = p.get("mintAuthority")
        info.freeze_authority = p.get("freezeAuthority")
        for ext in p.get("extensions", []):
            if ext.get("extension") == "transferFeeConfig":
                s = ext["state"]
                info.transfer_fee_bps = max(
                    int(s.get("olderTransferFee", {}).get("transferFeeBasisPoints", 0)),
                    int(s.get("newerTransferFee", {}).get("transferFeeBasisPoints", 0)))
    except (TypeError, KeyError, ValueError):
        info.source.ok = False
        info.source.excerpt = "unexpected getAccountInfo shape: " + info.source.excerpt[:200]
    return info


def fetch_quote(http: Http, in_mint: str, out_mint: str, amount_base: int, slippage_bps: int = 50):
    params = {"inputMint": in_mint, "outputMint": out_mint,
              "amount": str(amount_base), "slippageBps": str(slippage_bps)}
    r = http.request("GET", JUP_QUOTE, params=params)
    src = _src(f"GET {JUP_QUOTE}?inputMint={in_mint}&outputMint={out_mint}&amount={amount_base}", r)
    if r.ok and not (isinstance(r.body, dict) and "outAmount" in r.body):
        src.ok = False
        return None, src
    return (r.body if r.ok else None), src


def fetch_prices(cg: CoinGecko, mints: list[str]):
    """One request per mint: the keyless CoinGecko tier allows only 1 contract address per call."""
    from datetime import datetime
    ep = "/simple/token_price/solana"
    prices: dict[str, Decimal] = {}
    ages: dict[str, int | None] = {}
    srcs: list[Source] = []
    for m in mints:
        r = cg.get(ep, {"contract_addresses": m, "vs_currencies": "usd", "include_last_updated_at": "true"})
        srcs.append(_src(f"GET {CG_BASE}{ep}?contract_addresses={m}&vs_currencies=usd", r))
        if r.ok and isinstance(r.body, dict):
            row = r.body.get(m) or r.body.get(m.lower())
            if isinstance(row, dict) and row.get("usd") is not None:
                prices[m] = Decimal(str(row["usd"]))
                ts = row.get("last_updated_at")
                now = datetime.fromisoformat(r.fetched_at.replace("Z", "+00:00")).timestamp()
                ages[m] = int(now - ts) if isinstance(ts, (int, float)) else None
    src = Source(" | ".join(x.endpoint for x in srcs), max(x.fetched_at for x in srcs),
                 all(x.ok for x in srcs), " | ".join(x.excerpt[:150] for x in srcs))
    return prices, ages, src


def fetch_liquidity(cg: CoinGecko, mint: str):
    """Onchain endpoint; only attempted when a CoinGecko key is configured."""
    if not cg.api_key:
        return None, None
    ep = f"/onchain/networks/solana/tokens/{quote(validate_mint(mint), safe='')}"
    r = cg.get(ep)
    src = _src(f"GET {CG_BASE}{ep}", r)
    try:
        attrs = r.body["data"]["attributes"]
        v = attrs.get("total_reserve_in_usd")
        return (Decimal(str(v)) if v is not None else None), src
    except (TypeError, KeyError):
        return None, src


def to_base_units(amount: str, decimals: int) -> int:
    d = Decimal(amount)
    if d <= 0:
        raise ValueError("amount must be positive")
    scaled = d * (Decimal(10) ** decimals)
    if scaled != scaled.to_integral_value():
        raise ValueError(f"amount has more than {decimals} decimal places")
    return int(scaled)


def gather(http: Http, cg: CoinGecko, rpc: SolanaRpc, in_mint: str, out_mint: str, amount: str) -> Facts:
    validate_mint(in_mint)
    validate_mint(out_mint)
    f = Facts(in_mint, out_mint)
    for m in (in_mint, out_mint):
        f.mints[m] = fetch_mint(rpc, m)
    din = f.mints[in_mint].decimals
    if din is not None:
        f.amount_base = to_base_units(amount, din)
        f.quote, f.quote_src = fetch_quote(http, in_mint, out_mint, f.amount_base)
    f.prices, f.price_ages, f.price_src = fetch_prices(cg, [in_mint, out_mint])
    f.liquidity_usd, f.liquidity_src = fetch_liquidity(cg, out_mint)
    return f
