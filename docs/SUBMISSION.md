# Submission answers (Superteam Earn form)

Track: Trading. Paste each answer as written. Word limits are from the form.

## Project name
SwapGuard

## One-line pitch (max 120 characters)
Read-only pre-trade check for Solana swaps: ALLOW, WARN or BLOCK, each reason with a receipt.

## What role does Coingecko API play in your project? (max 150 words)
CoinGecko is the independent fair-price check on a Jupiter quote.
- `GET /simple/token_price/solana` (`contract_addresses`, `vs_currencies=usd`, `include_last_updated_at=true`), one call per mint: fields `usd` and `last_updated_at`. SwapGuard compares the quote's rate with CoinGecko's rate (decimal-aware): WARN at 1% or more, BLOCK at 3% or more. A price older than 900 s, or a token CoinGecko has no price for, is a WARN, never a silent ALLOW.
- `GET /onchain/networks/solana/tokens/{mint}`, only when a key is set: `total_reserve_in_usd` of the output token; under $50,000 is a WARN.

Each reason shows the endpoint, `fetched_at` and a raw excerpt of the response. Pro or demo base URL and header are chosen by `COINGECKO_API_PLAN`.

## How does your project use Solana? (max 120 words)
SwapGuard checks swaps on Solana using:
- JSON-RPC `getAccountInfo` (jsonParsed) on both mints: `decimals` (to convert amounts and compare rates), `mintAuthority`, `freezeAuthority`, and the Token-2022 `transferFeeConfig` extension (`transferFeeBasisPoints`; WARN above 0 bps, BLOCK at 500 bps or more).
- Jupiter `GET lite-api.jup.ag/swap/v1/quote` (`inputMint`, `outputMint`, `amount`, `slippageBps=50`): `outAmount`, `priceImpactPct` (WARN at 1%, BLOCK at 5%) and `routePlan` labels.

It only reads quotes and public accounts. It never calls Jupiter `/swap`, never signs or sends a transaction, and never asks for a wallet or key.

## Any feedback on building with Coingecko API? (max 80 words)
- The keyless tier allows one contract address per `/simple/token_price` call, so we make one request per mint.
- `/onchain/...` needs a key; keyless, SwapGuard skips the liquidity rule.
- Demo and pro use different base URLs and header names (`x-cg-demo-api-key` vs `x-cg-pro-api-key`); we made it a setting.
- A missing token returns an empty object rather than an error, which we turn into a WARN. `last_updated_at` made staleness checks easy.

## Links
- GitHub: https://github.com/PrajwalSaggurthi/swapguard-solana
- Demo video: <video link>
- X handle: <X handle>
