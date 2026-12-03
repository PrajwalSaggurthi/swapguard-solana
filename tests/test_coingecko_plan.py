import json

import httpx
import pytest

from swapguard.http import CG_BASE, CG_PRO_BASE, CoinGecko, Http

KEY = "CG-testkey-0123456789-abcdef"


def run(plan, key=KEY, cache=None, monkeypatch=None):
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"ok": True})
    http = Http(httpx.Client(transport=httpx.MockTransport(handler)), cache_dir=cache)
    cg = CoinGecko(http, api_key=key, plan=plan)
    r = cg.get("/ping", {"a": "b"})
    return r, seen[0]


def test_pro_plan():
    r, req = run("pro")
    assert str(req.url).startswith(CG_PRO_BASE + "/ping")
    assert req.headers["x-cg-pro-api-key"] == KEY
    assert "x-cg-demo-api-key" not in req.headers


@pytest.mark.parametrize("plan", ["demo", "", None])
def test_demo_plan(plan, monkeypatch):
    monkeypatch.delenv("COINGECKO_API_PLAN", raising=False)
    r, req = run(plan)
    assert str(req.url).startswith(CG_BASE + "/ping")
    assert req.headers["x-cg-demo-api-key"] == KEY
    assert "x-cg-pro-api-key" not in req.headers


def test_plan_from_env(monkeypatch):
    monkeypatch.setenv("COINGECKO_API_PLAN", "pro")
    monkeypatch.setenv("COINGECKO_API_KEY", KEY)
    cg = CoinGecko(Http(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))))
    assert cg.base == CG_PRO_BASE


def test_no_key_no_header():
    r, req = run("pro", key=None)
    assert "x-cg-pro-api-key" not in req.headers


@pytest.mark.parametrize("plan", ["pro", "demo"])
def test_key_not_in_output_or_cache(plan, tmp_path):
    r, req = run(plan, cache=tmp_path)
    assert KEY not in repr(r) and KEY not in str(req.url)
    files = list(tmp_path.rglob("*"))
    assert any(f.is_file() for f in files)
    for f in files:
        if f.is_file():
            assert KEY not in f.read_text() and "api-key" not in f.read_text()
