"""HTTP layer: CoinGecko, Jupiter quote GET + Solana JSON-RPC POST, 429 backoff, optional disk cache.

Secrets are read from the environment only and never logged or cached.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

CG_BASE = "https://api.coingecko.com/api/v3"
CG_PRO_BASE = "https://pro-api.coingecko.com/api/v3"
DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
JUP_QUOTE = "https://lite-api.jup.ag/swap/v1/quote"


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Resp:
    ok: bool
    body: Any
    error: str
    fetched_at: str


class Http:
    def __init__(
        self,
        client: httpx.Client | None = None,
        cache_dir: str | Path | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], str] = utcnow_iso,
        retries: int = 3,
    ) -> None:
        self.client = client or httpx.Client(timeout=20)
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.sleep, self.clock, self.retries = sleep, clock, retries

    def _cache_path(self, method: str, url: str, params: Any, body: Any) -> Path | None:
        if not self.cache_dir:
            return None
        raw = json.dumps([method, url, params, body], sort_keys=True, default=str)
        return self.cache_dir / (hashlib.sha256(raw.encode()).hexdigest()[:32] + ".json")

    def request(self, method: str, url: str, *, params: dict | None = None,
                json_body: Any = None, headers: dict | None = None) -> Resp:
        path = self._cache_path(method, url, params, json_body)
        if path and path.exists():
            c = json.loads(path.read_text())
            return Resp(True, c["body"], "", c["fetched_at"])
        delay = 1.0
        for attempt in range(self.retries + 1):
            try:
                r = self.client.request(method, url, params=params, json=json_body, headers=headers)
            except httpx.HTTPError as e:
                return Resp(False, None, f"network error: {type(e).__name__}", self.clock())
            if r.status_code == 429 and attempt < self.retries:
                try:
                    wait = float(r.headers.get("retry-after", delay))
                except ValueError:
                    wait = delay
                self.sleep(min(wait, 30))
                delay *= 2
                continue
            break
        at = self.clock()
        if r.status_code != 200:
            return Resp(False, None, f"HTTP {r.status_code}", at)
        try:
            body = r.json()
        except ValueError:
            return Resp(False, None, "response was not JSON", at)
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"fetched_at": at, "body": body}))
        return Resp(True, body, "", at)


class CoinGecko:
    """CoinGecko client. Plan comes from COINGECKO_API_PLAN (pro|demo, default demo).

    The key is held in memory only; it is sent as a header and never put in URLs,
    params, evidence or the disk cache.
    """

    def __init__(self, http: Http, api_key: str | None = None, plan: str | None = None) -> None:
        self.http = http
        self.api_key = api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY")
        plan = plan if plan is not None else os.environ.get("COINGECKO_API_PLAN", "")
        self.pro = plan.strip().lower() == "pro"
        self.base = CG_PRO_BASE if self.pro else CG_BASE

    def get(self, path: str, params: dict | None = None) -> Resp:
        name = "x-cg-pro-api-key" if self.pro else "x-cg-demo-api-key"
        headers = {name: self.api_key} if self.api_key else None
        return self.http.request("GET", self.base + path, params=params, headers=headers)


class SolanaRpc:
    def __init__(self, http: Http, url: str | None = None) -> None:
        self.http = http
        self.url = url or os.environ.get("SOLANA_RPC_URL") or DEFAULT_RPC

    def call(self, method: str, params: list) -> Resp:
        r = self.http.request("POST", self.url, json_body={
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if r.ok and isinstance(r.body, dict):
            if "error" in r.body:
                msg = r.body["error"].get("message", "rpc error") if isinstance(r.body["error"], dict) else "rpc error"
                return Resp(False, None, f"RPC error: {msg}"[:160], r.fetched_at)
            return Resp(True, r.body.get("result"), "", r.fetched_at)
        return r
