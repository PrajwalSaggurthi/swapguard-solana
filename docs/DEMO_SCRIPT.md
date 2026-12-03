# SwapGuard: 2:45 demo script

Track: Trading & Financial Markets. Total runtime 2:45 (limit 3:00). All outputs below were produced by real runs on 2026-12-03.
**Numbers will differ at recording time** (prices, liquidity, route, impact move). Read what is on screen, not this page. If a verdict differs when you record, say what the screen says.

Tokens (the risky one was found with CoinGecko `/onchain/networks/solana/trending_pools`, called through the sibling Receipts project's client so the key never prints):
- SOL: `So11111111111111111111111111111111111111112`
- Live run output: dogwifhat (WIF) `EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm`
- Risky long-tail: TERMINUS `6aPXErchjfESVWejxNu4JWM4xdzCMSwooXtgZDrR4rtR` (brand-new pool, Token-2022 with a transfer fee, about $30k liquidity). Backups: Jellykit `As3rxG4S3zAfWiKfxdJmZNP2YERkif94yio9MZ7Jpump`, WEIRDCORE `5Bca3oUBDCawrf5WCShW25d2jLJ6hVLXXTn9kpLspump`.

## Setup before you hit record (not on camera)

```bash
cd ~/bounties/longtail-swapguard
export $(grep -E '^(COINGECKO_API_KEY|COINGECKO_API_PLAN|SOLANA_RPC_URL)=' ~/.env | xargs)   # OFF camera, then clear
clear
.venv/bin/uvicorn swapguard.web:app &     # form page at http://127.0.0.1:8000, then clear again
```
Pre-run each command once. Never run `env`, `cat ~/.env` or `history` on camera.

## Shot list

| Time | On screen | Say |
|---|---|---|
| 0:00-0:15 | README top: "A pre-trade check for Solana swaps" | "On Solana you can swap into any token in seconds, and long-tail tokens are where it goes wrong: thin pools, big price impact, hidden transfer fees. Wallets show you a quote. SwapGuard checks the quote against independent data and says ALLOW, WARN or BLOCK, with a receipt for every reason. It is read-only: it never signs anything and never asks for a key." |
| 0:15-0:55 | Terminal, big font: `.venv/bin/python -m swapguard So11111111111111111111111111111111111111112 EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm 1` | "I give it an input mint, an output mint and an amount: one SOL into dogwifhat. It gets a quote from Jupiter, a fair price from the CoinGecko API, and the token's mint settings from Solana RPC. Verdict: ALLOW. Price impact is zero percent, and the quote is 0.09 percent off CoinGecko's fair price, well inside the one percent warning line. Exit code zero, so scripts and bots can use it." |
| 0:55-1:35 | Run the risky one in the terminal: `... 6aPXErchjfESVWejxNu4JWM4xdzCMSwooXtgZDrR4rtR 1`. Scroll through the WARN lines; point at `source:` and `fetched_at:` and `excerpt:` under two of them. | "Now a long-tail token from CoinGecko's trending pools: TERMINUS. Verdict: WARN, four reasons. One: the token is Token-2022 with a one percent transfer fee, so you receive less than quoted. The receipt is the Solana RPC getAccountInfo call with its time and raw response. Two: price impact is 4.16 percent. The receipt is the Jupiter quote URL. Three: CoinGecko has no reference price for this token, so SwapGuard says so instead of staying silent. Four: pool liquidity is about 30 thousand dollars, from CoinGecko's onchain tokens endpoint. Every reason shows where it came from." |
| 1:35-2:05 | Same pair with 10 SOL: `... 6aPXErchjfESVWejxNu4JWM4xdzCMSwooXtgZDrR4rtR 10`, then `echo $?`. Then switch to the web page at `http://127.0.0.1:8000`, fill the form, show the card and expand a receipt. | "Make the trade ten times bigger and the same token flips to BLOCK: price impact is now 6.06 percent, over the five percent limit, and the exit code is three. The same check is available as a web page: paste the mints, hit check, and expand any reason to see the source, the fetch time and the raw excerpt." |
| 2:05-2:30 | README "Data sources" and "Rules" tables | "How the sponsors' tools are used. CoinGecko's simple token price endpoint gives the fair USD price and how old it is; the onchain tokens endpoint gives pool liquidity for the output token. On Solana, getAccountInfo reads decimals, freeze authority, mint authority and the Token-2022 transfer fee extension. Missing data is never a silent ALLOW; it becomes a WARN." |
| 2:30-2:45 | Repo URL or README "Try it in 60 seconds" | "SwapGuard is open source with a one-command install and tests with no network. Before you swap into a long-tail token, ask it first. Thanks." |

## Real output to expect (2026-12-03 runs)

Live run, 1 SOL to WIF:
```
VERDICT: ALLOW
  in_amount: 1000000000
  out_amount: 500556780
  route: ['Whirlpool']
  price_impact_pct: 0.0000
  deviation_pct: -0.0899
Read-only check. Nothing was signed or sent.
```
(exit code 0)

Risky token, 1 SOL to TERMINUS (exit code 1):
```
VERDICT: WARN
  out_amount: 272894679249
  route: ['Meteora DLMM Pro']
  price_impact_pct: 4.1612
[WARN] transfer_fee: Output token (Token-2022) takes a 1.00% transfer fee; you receive less than the quoted amount.
    source: solana-rpc getAccountInfo 6aPXErchjfESVWejxNu4JWM4xdzCMSwooXtgZDrR4rtR
    fetched_at: 2026-12-03T07:58:24Z  excerpt: {"context":{"slot":476895537,"apiVersion":"4.3.0-alpha.2"},"value":{"lamports":3119120,"data":{"program":"spl-token-2022","parsed":{"info":{"decimals":6,"extens...
[WARN] price_impact: Price impact 4.16%.
    source: GET https://lite-api.jup.ag/swap/v1/quote?inputMint=So111...&outputMint=6aPX...&amount=1000000000
[WARN] reference_price_missing: No CoinGecko reference price for 6aPXErchjfESVWejxNu4JWM4xdzCMSwooXtgZDrR4rtR; price deviation not checked.
    excerpt: {"So11111111111111111111111111111111111111112":{"usd":66.89,"last_updated_at":1796284676}} | {}
[WARN] low_liquidity: Output token pool liquidity $30,657 is below $50,000.
    source: GET https://pro-api.coingecko.com/api/v3/onchain/networks/solana/tokens/6aPXErchjfESVWejxNu4JWM4xdzCMSwooXtgZDrR4rtR
```

Same token, 10 SOL (exit code 3):
```
VERDICT: BLOCK
  route: ['Meteora DLMM']
  price_impact_pct: 6.0553
[WARN] transfer_fee: Output token (Token-2022) takes a 1.00% transfer fee; ...
[BLOCK] price_impact: Price impact 6.06%.
[WARN] reference_price_missing: ...
[WARN] low_liquidity: Output token pool liquidity $30,657 is below $50,000.
```

Other long-tail checks the same day (all WARN, exit 1): Jellykit "Quote gives 2.57% less output than CoinGecko fair price" plus liquidity $35,858 below $50,000; WEIRDCORE price impact 2.33%, quote 2.23% more than CoinGecko fair price, liquidity $14,948.

Web page: `curl` of `http://127.0.0.1:8000/check?in_mint=<SOL>&out_mint=<TERMINUS>&amount=1` returned the card with 4 WARN reasons.

## Recording checklist

- Cmd+Shift+5, choose "Record Selected Portion" or entire screen, Options: microphone on, save to Desktop. Stop from the menu bar icon.
- Terminal font 18-20 pt, dark high-contrast theme, window about 100 columns (receipt lines are long; scroll slowly or pipe through `| cut -c1-160` only if you say so). Browser zoom 125%.
- Close all other apps and browser tabs; turn on Do Not Disturb.
- Hide `~/.env`: do not open it, no editor tabs for it. Export the env before recording, then `clear`.
- Do not run `env`, `printenv`, `echo $COINGECKO_API_KEY`, or `history`. Run `unset HISTFILE` first. Never show the key or the RPC URL (it can carry a provider token).
- Rehearse once and time it; target 2:45, hard stop at 3:00.
- Re-run the commands right before recording so numbers on screen are today's. Do not edit numbers in post. Fabricated results disqualify.
- After recording, kill the server (`kill %1` or `pkill -f "uvicorn swapguard.web"`).
