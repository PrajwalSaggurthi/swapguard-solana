# SwapGuard

A pre-trade check for Solana swaps, built for the CoinGecko x Superteam "Long Tail" hackathon (Trading & Financial Markets).

Give it an input mint, an output mint and an amount. It returns **ALLOW / WARN / BLOCK**, and every reason carries a receipt: the endpoint, `fetched_at`, and a raw excerpt of the response.

**Read-only.** SwapGuard never signs or sends a transaction and never asks for a wallet or private key. It only fetches quotes and reads public data.

## Try it in 60 seconds

```bash
git clone https://github.com/PrajwalSaggurthi/swapguard-solana.git && cd swapguard-solana
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
export COINGECKO_API_KEY=your_key COINGECKO_API_PLAN=pro   # plan: pro or demo; SOLANA_RPC_URL optional
.venv/bin/python -m swapguard So11111111111111111111111111111111111111112 EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm 1   # 1 SOL -> WIF
.venv/bin/uvicorn swapguard.web:app                                                                                           # web page: http://127.0.0.1:8000
```

Demo script: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

## Data sources

| Source | Used for |
|---|---|
| **CoinGecko API** `GET /simple/token_price/solana?contract_addresses=...&vs_currencies=usd&include_last_updated_at=true` | Fair USD reference price and its age for both tokens. One call per mint (the keyless tier allows 1 address per call). |
| **CoinGecko API** `GET /onchain/networks/solana/tokens/{mint}` | Pool liquidity of the output token. Only called when `COINGECKO_API_KEY` is set. |
| **Solana JSON-RPC** `getAccountInfo` (jsonParsed) on each mint | Decimals, mint authority, freeze authority, Token-2022 `transferFeeConfig` extension. |
| **Jupiter** `GET https://lite-api.jup.ag/swap/v1/quote` | Expected out amount, price impact, route. Quote only; no `/swap` call is ever made. |

## Rules

| Rule | WARN | BLOCK |
|---|---|---|
| Quote vs CoinGecko fair price (decimal-aware, absolute %) | >= 1% | >= 3% |
| Jupiter price impact | >= 1% | >= 5% |
| Token-2022 transfer fee on output | > 0 bps | >= 500 bps |
| Freeze authority on output token | WARN (INFO for allow-listed USDC and USDT) | - |
| Reference price missing, stale (> 900 s) or without timestamp | WARN | - |
| Jupiter quote or RPC data missing | WARN | - |
| Output pool liquidity < $50k (needs CG key) | WARN | - |

Missing data is never a silent ALLOW. Mint authority is shown as INFO. Deviation thresholds are flags on the CLI (`--warn-dev`, `--block-dev`) and the `Thresholds` dataclass in `swapguard/rules.py`.

## Run

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m swapguard So11111111111111111111111111111111111111112 EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v 1 [--json]
.venv/bin/uvicorn swapguard.web:app      # form page at http://127.0.0.1:8000
.venv/bin/python -m pytest
```

Amount is in human units of the input token (1 = 1 SOL). Exit codes: 0 ALLOW, 1 WARN, 3 BLOCK, 2 bad input.

Environment: See Configuration. Also `SWAPGUARD_CACHE_DIR` (optional disk cache for development). Keys are never printed or cached. 429 responses are retried with backoff.

## Configuration

Read from environment variables only (never printed, logged or cached; the key is sent as a header and is not part of any URL, evidence record or cache file):

| variable | meaning |
|---|---|
| `COINGECKO_API_KEY` | CoinGecko API key (optional; needed for on-chain endpoints) |
| `COINGECKO_API_PLAN` | `pro` or `demo` (default `demo`). `pro` uses `https://pro-api.coingecko.com/api/v3` with header `x-cg-pro-api-key`; `demo` uses `https://api.coingecko.com/api/v3` with `x-cg-demo-api-key` |
| `SOLANA_RPC_URL` | Solana JSON-RPC endpoint (default: public mainnet-beta) |

## Notes

- Built with AI assistance (allowed by the hackathon rules). Tests use a mocked HTTP transport; no network.
- Jupiter's keyless `lite-api` endpoint was working on 2026-12-03; if it requires a key later, the quote shows as unavailable and the verdict is WARN.
- USDC and USDT (mints verified via CoinGecko `/coins/{id}` platforms) are on a small issuer-stablecoin allow-list: freeze/mint authority is INFO for them, WARN for every other token.
