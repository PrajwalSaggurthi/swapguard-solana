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


JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
BAD_MINTS = ["../simple/price?ids=bitcoin", "abc/def", "", "A" * 45, SOL[:-1] + "0", SOL[:-1] + "/", "1" * 33]


def test_valid_mints_pass():
    from swapguard.validate import validate_mint
    for m in (JUP, USDC, SOL):
        assert validate_mint(m) == m


@pytest.mark.parametrize("bad", BAD_MINTS)
def test_bad_mint_rejected_without_http(bad, capsys):
    calls = []
    http = make_http()
    inner = http.client
    http.client = type("C", (), {"request": lambda self, *a, **k: calls.append(a) or inner.request(*a, **k)})()
    with pytest.raises(ValueError):
        check(bad, USDC, "1", http=http)
    with pytest.raises(ValueError):
        check(SOL, bad, "1", http=http)
    assert main([bad, USDC, "1"], http=http) == 2
    assert "error:" in capsys.readouterr().err
    assert calls == []


def test_web_rejects_bad_mint_400(monkeypatch):
    from fastapi.testclient import TestClient
    import swapguard.web as web
    r = TestClient(web.app).get("/check", params={"in_mint": "../x", "out_mint": USDC, "amount": "1"})
    assert r.status_code == 400


def test_rpc_url_secret_never_leaks(monkeypatch, tmp_path, capsys):
    from fastapi.testclient import TestClient
    import swapguard.web as web
    monkeypatch.setenv("SOLANA_RPC_URL", "https://user:pw@example.com/SECRETPATH/?api-key=SECRETQ")
    monkeypatch.setenv("COINGECKO_API_KEY", "cgkey")

    def run(i, o, a):
        http = make_http()
        http.cache_dir = tmp_path
        return check(i, o, a, http=http)

    monkeypatch.setattr(web, "check", run)
    assert main([SOL, USDC, "1", "--json"], http=_cached(tmp_path)) == 0
    cli_out = capsys.readouterr().out
    from swapguard.http import SolanaRpc
    from swapguard.sources import fetch_mint
    ep = fetch_mint(SolanaRpc(_cached(tmp_path)), SOL).source.endpoint
    assert ep == f"solana-rpc getAccountInfo {SOL}"
    html = TestClient(web.app).get("/check", params={"in_mint": SOL, "out_mint": USDC, "amount": "1"}).text
    out = cli_out + ep + json.dumps(run(SOL, USDC, "1").to_dict()) + html
    files = list(tmp_path.rglob("*"))
    assert any(f.is_file() for f in files)
    out += "".join(f.read_text() for f in files if f.is_file())
    for s in ("SECRETPATH", "SECRETQ", "pw@", "example.com"):
        assert s not in out


def _cached(tmp_path):
    http = make_http()
    http.cache_dir = tmp_path
    return http
