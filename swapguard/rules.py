"""Verdict logic: pure function of Facts + Thresholds, no I/O."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .sources import Facts, Source

# Verified against CoinGecko /coins/{usd-coin,tether} platforms.solana on 2026-12-03.
ISSUER_STABLECOINS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
}
STABLE_NOTE = "issuer-controlled stablecoin: freeze/mint authority expected"

LEVELS = {"INFO": 0, "WARN": 1, "BLOCK": 2}


@dataclass
class Thresholds:
    warn_dev_pct: Decimal = Decimal("1")
    block_dev_pct: Decimal = Decimal("3")
    warn_impact_pct: Decimal = Decimal("1")
    block_impact_pct: Decimal = Decimal("5")
    warn_fee_bps: int = 1
    block_fee_bps: int = 500
    max_price_age_s: int = 900
    min_liquidity_usd: Decimal = Decimal("50000")


@dataclass
class Reason:
    rule: str
    level: str  # INFO | WARN | BLOCK
    message: str
    source: Source | None

    def to_dict(self) -> dict:
        return {"rule": self.rule, "level": self.level, "message": self.message,
                "source": self.source.to_dict() if self.source else None}


@dataclass
class Verdict:
    verdict: str
    reasons: list[Reason]
    summary: dict

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "summary": self.summary,
                "reasons": [r.to_dict() for r in self.reasons]}


def deviation_pct(out_base: int, in_base: int, in_dec: int, out_dec: int,
                  in_usd: Decimal, out_usd: Decimal) -> Decimal:
    """Signed % by which the quote's out-per-in rate differs from the CoinGecko fair rate.
    Negative = quote gives less output than fair value."""
    quote_rate = (Decimal(out_base) / Decimal(10) ** out_dec) / (Decimal(in_base) / Decimal(10) ** in_dec)
    fair_rate = in_usd / out_usd
    return (quote_rate - fair_rate) / fair_rate * 100


def _tier(v: Decimal | int, warn, block) -> str | None:
    return "BLOCK" if v >= block else "WARN" if v >= warn else None


def evaluate(f: Facts, t: Thresholds | None = None) -> Verdict:
    t = t or Thresholds()
    rs: list[Reason] = []
    out_info, in_info = f.mints[f.out_mint], f.mints[f.in_mint]
    summary: dict = {"in_mint": f.in_mint, "out_mint": f.out_mint}

    # on-chain facts
    for label, mi in (("input", in_info), ("output", out_info)):
        if mi.decimals is None:
            rs.append(Reason("onchain_missing", "WARN",
                             f"Could not read {label} mint on-chain; decimals unknown.", mi.source))
    if out_info.decimals is not None:
        stable = f.out_mint in ISSUER_STABLECOINS
        if out_info.freeze_authority:
            rs.append(Reason("freeze_authority", "INFO" if stable else "WARN",
                             f"{STABLE_NOTE} (freeze authority {out_info.freeze_authority})." if stable else
                             f"Output token has a freeze authority ({out_info.freeze_authority}); "
                             "it can freeze your balance.", out_info.source))
        if out_info.mint_authority:
            rs.append(Reason("mint_authority", "INFO",
                             f"{STABLE_NOTE} (mint authority {out_info.mint_authority})." if stable else
                             f"Output token supply can still be minted by {out_info.mint_authority}.",
                             out_info.source))
        if out_info.transfer_fee_bps:
            lvl = _tier(out_info.transfer_fee_bps, t.warn_fee_bps, t.block_fee_bps)
            if lvl:
                rs.append(Reason("transfer_fee", lvl,
                                 f"Output token (Token-2022) takes a {out_info.transfer_fee_bps / 100:.2f}% "
                                 "transfer fee; you receive less than the quoted amount.", out_info.source))

    # quote
    q = f.quote
    if q is None:
        rs.append(Reason("quote_missing", "WARN",
                         "No Jupiter quote available; cannot verify this swap.", f.quote_src))
    else:
        summary.update(in_amount=q["inAmount"], out_amount=q["outAmount"],
                       route=[s["swapInfo"].get("label", "?") for s in q.get("routePlan", [])])
        try:
            impact = abs(Decimal(str(q["priceImpactPct"]))) * 100
        except (KeyError, ArithmeticError):
            impact = None
        if impact is None:
            rs.append(Reason("price_impact_missing", "WARN", "Quote has no price impact.", f.quote_src))
        else:
            summary["price_impact_pct"] = str(impact.quantize(Decimal("0.0001")))
            lvl = _tier(impact, t.warn_impact_pct, t.block_impact_pct)
            if lvl:
                rs.append(Reason("price_impact", lvl, f"Price impact {impact:.2f}%.", f.quote_src))

    # reference price
    pin, pout = f.prices.get(f.in_mint), f.prices.get(f.out_mint)
    if pin is None or pout is None or pout == 0:
        missing = [m for m, p in ((f.in_mint, pin), (f.out_mint, pout)) if p is None]
        rs.append(Reason("reference_price_missing", "WARN",
                         "No CoinGecko reference price for " + ", ".join(missing or [f.out_mint])
                         + "; price deviation not checked.", f.price_src))
    else:
        stale = [m for m in (f.in_mint, f.out_mint)
                 if f.price_ages.get(m) is not None and f.price_ages[m] > t.max_price_age_s]
        unknown_age = [m for m in (f.in_mint, f.out_mint) if f.price_ages.get(m) is None]
        if stale:
            rs.append(Reason("reference_price_stale", "WARN",
                             f"CoinGecko price older than {t.max_price_age_s}s for {', '.join(stale)}.",
                             f.price_src))
        elif unknown_age:
            rs.append(Reason("reference_price_stale", "WARN",
                             "CoinGecko gave no last_updated_at; freshness unknown.", f.price_src))
        if q is not None and in_info.decimals is not None and out_info.decimals is not None:
            dev = deviation_pct(int(q["outAmount"]), int(q["inAmount"]), in_info.decimals,
                                out_info.decimals, pin, pout)
            summary["deviation_pct"] = str(dev.quantize(Decimal("0.0001")))
            lvl = _tier(abs(dev), t.warn_dev_pct, t.block_dev_pct)
            if lvl:
                way = "less" if dev < 0 else "more"
                rs.append(Reason("price_deviation", lvl,
                                 f"Quote gives {abs(dev):.2f}% {way} output than CoinGecko fair price.",
                                 f.price_src))

    # liquidity (only when fetched)
    if f.liquidity_usd is not None and f.liquidity_usd < t.min_liquidity_usd:
        rs.append(Reason("low_liquidity", "WARN",
                         f"Output token pool liquidity ${f.liquidity_usd:,.0f} is below "
                         f"${t.min_liquidity_usd:,.0f}.", f.liquidity_src))
    elif f.liquidity_src is None:
        rs.append(Reason("liquidity_unchecked", "INFO",
                         "CoinGecko onchain liquidity not checked (needs COINGECKO_API_KEY).", None))

    top = max((LEVELS[r.level] for r in rs), default=0)
    verdict = {2: "BLOCK", 1: "WARN"}.get(top, "ALLOW")
    return Verdict(verdict, rs, summary)
