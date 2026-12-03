import json
from decimal import Decimal

import pytest

from swapguard.cli import check, main
from swapguard.rules import Thresholds, deviation_pct
from swapguard.sources import to_base_units
from conftest import SOL, USDC, make_http, mint_acct


def rules(v):
    return {r.rule: r.level for r in v.reasons}


def test_deviation_math_with_decimals():
    # 1 SOL (9 dec) -> 147.0 USDC (6 dec) vs fair 150: -2%
    d = deviation_pct(147_000_000, 10**9, 9, 6, Decimal(150), Decimal(1))
    assert d == Decimal(-2)
    assert deviation_pct(153_000_000, 10**9, 9, 6, Decimal(150), Decimal(1)) == Decimal(2)


def test_base_units():
    assert to_base_units("1", 9) == 10**9
    assert to_base_units("0.5", 6) == 500000
    with pytest.raises(ValueError):
        to_base_units("0.0000001", 6)
    with pytest.raises(ValueError):
        to_base_units("0", 6)


def test_allow():
    v = check(SOL, USDC, "1", http=make_http())
    assert v.verdict == "ALLOW"
    assert v.summary["deviation_pct"] == "0.0000"
    assert v.summary["route"] == ["Orca"]


def test_deviation_warn_and_block():
    assert rules(check(SOL, USDC, "1", http=make_http(out_amount="147000000")))["price_deviation"] == "WARN"
    v = check(SOL, USDC, "1", http=make_http(out_amount="140000000"))
    assert v.verdict == "BLOCK" and rules(v)["price_deviation"] == "BLOCK"


def test_deviation_thresholds_configurable():
    v = check(SOL, USDC, "1", Thresholds(warn_dev_pct=Decimal(5), block_dev_pct=Decimal(10)),
              make_http(out_amount="140000000"))
    assert rules(v)["price_deviation"] == "WARN"


def test_price_impact():
    # priceImpactPct is a fraction: 0.02 = 2%
    assert rules(check(SOL, USDC, "1", http=make_http(impact="0.02")))["price_impact"] == "WARN"
    assert rules(check(SOL, USDC, "1", http=make_http(impact="0.06")))["price_impact"] == "BLOCK"


def test_freeze_authority_stablecoin_is_info():
    v = check(SOL, USDC, "1", http=make_http(usdc_acct=mint_acct(6, freeze="Frz1", mint_auth="M1")))
    assert v.verdict == "ALLOW" and rules(v)["freeze_authority"] == "INFO"
    assert "issuer-controlled stablecoin: freeze/mint authority expected" in v.reasons[0].message


def test_freeze_authority_other_token_warns(monkeypatch):
    import swapguard.rules as R
    monkeypatch.setattr(R, "ISSUER_STABLECOINS", {})
    v = check(SOL, USDC, "1", http=make_http(usdc_acct=mint_acct(6, freeze="Frz1")))
    assert v.verdict == "WARN" and rules(v)["freeze_authority"] == "WARN"


def test_transfer_fee():
    assert rules(check(SOL, USDC, "1", http=make_http(usdc_acct=mint_acct(6, fee_bps=100))))["transfer_fee"] == "WARN"
    v = check(SOL, USDC, "1", http=make_http(usdc_acct=mint_acct(6, fee_bps=800)))
    assert v.verdict == "BLOCK"


def test_stale_price_warns():
    v = check(SOL, USDC, "1", http=make_http(price_age=5000))
    assert v.verdict == "WARN" and rules(v)["reference_price_stale"] == "WARN"


def test_missing_reference_price_warns_not_allow():
    v = check(SOL, USDC, "1", http=make_http(usdc_price=None))
    assert v.verdict == "WARN" and "reference_price_missing" in rules(v)
    v = check(SOL, USDC, "1", http=make_http(cg_status=500))
    assert v.verdict == "WARN" and "reference_price_missing" in rules(v)


def test_missing_quote_warns():
    v = check(SOL, USDC, "1", http=make_http(quote_status=401))
    assert v.verdict == "WARN" and rules(v)["quote_missing"] == "WARN"
    q = [r for r in v.reasons if r.rule == "quote_missing"][0]
    assert q.source.excerpt == "HTTP 401"


def test_rpc_down_warns():
    v = check(SOL, USDC, "1", http=make_http(rpc_ok=False))
    assert v.verdict == "WARN" and "onchain_missing" in rules(v)


def test_reasons_carry_source():
    v = check(SOL, USDC, "1", http=make_http(out_amount="147000000"))
    r = [r for r in v.reasons if r.rule == "price_deviation"][0]
    assert "simple/token_price/solana" in r.source.endpoint and r.source.fetched_at and r.source.excerpt


def test_cli_output(capsys):
    code = main([SOL, USDC, "1"], http=make_http(out_amount="140000000"))
    out = capsys.readouterr().out
    assert code == 3 and "VERDICT: BLOCK" in out and "price_deviation" in out and "Nothing was signed" in out


def test_cli_json(capsys):
    code = main([SOL, USDC, "1", "--json"], http=make_http())
    data = json.loads(capsys.readouterr().out)
    assert code == 0 and data["verdict"] == "ALLOW"


def test_cli_bad_amount(capsys):
    assert main([SOL, USDC, "-1"], http=make_http()) == 2
    assert "amount must be positive" in capsys.readouterr().err


def test_web_page(monkeypatch):
    from fastapi.testclient import TestClient
    import swapguard.web as web
    monkeypatch.setattr(web, "check", lambda i, o, a: check(i, o, a, http=make_http(out_amount="140000000")))
    c = TestClient(web.app)
    assert "Read-only" in c.get("/").text
    r = c.get("/check", params={"in_mint": SOL, "out_mint": USDC, "amount": "1"})
    assert "BLOCK" in r.text and "<details>" in r.text
