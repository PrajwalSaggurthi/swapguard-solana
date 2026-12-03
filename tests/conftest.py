import json
import time
from decimal import Decimal

import httpx
import pytest

from swapguard.http import Http

SOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def mint_acct(dec, freeze=None, mint_auth=None, fee_bps=None):
    info = {"decimals": dec, "mintAuthority": mint_auth, "freezeAuthority": freeze, "extensions": []}
    if fee_bps is not None:
        info["extensions"].append({"extension": "transferFeeConfig", "state": {
            "olderTransferFee": {"transferFeeBasisPoints": 0},
            "newerTransferFee": {"transferFeeBasisPoints": fee_bps}}})
    return {"result": {"value": {"data": {"parsed": {"type": "mint", "info": info}}}}}


def make_http(*, out_amount="150000000", impact="0.0001", sol_price=150, usdc_price=1,
              price_age=10, usdc_acct=None, quote_status=200, cg_status=200, rpc_ok=True):
    """Fake network: SOL 9 decimals at $150, USDC 6 decimals at $1 -> fair out for 1 SOL = 150000000."""
    usdc_acct = usdc_acct or mint_acct(6)

    def handler(req: httpx.Request) -> httpx.Response:
        u = str(req.url)
        if "jup.ag" in u:
            if quote_status != 200:
                return httpx.Response(quote_status)
            return httpx.Response(200, json={
                "inAmount": "1000000000", "outAmount": out_amount, "priceImpactPct": impact,
                "routePlan": [{"swapInfo": {"label": "Orca"}}]})
        if "coingecko" in u:
            if cg_status != 200:
                return httpx.Response(cg_status)
            now = int(time.time()) - price_age
            body = {}
            if sol_price is not None:
                body[SOL] = {"usd": sol_price, "last_updated_at": now}
            if usdc_price is not None:
                body[USDC] = {"usd": usdc_price, "last_updated_at": now}
            return httpx.Response(200, json=body)
        if not rpc_ok:
            return httpx.Response(500)
        mint = json.loads(req.content)["params"][0]
        return httpx.Response(200, json=mint_acct(9) if mint == SOL else usdc_acct)

    return Http(httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None)
