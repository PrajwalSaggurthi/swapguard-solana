"""Small FastAPI page: form -> verdict card with expandable sources. Read-only."""
from __future__ import annotations

from html import escape

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from .cli import check
from .validate import InvalidMint

app = FastAPI(title="SwapGuard")
SOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
COLORS = {"ALLOW": "#1a7f37", "WARN": "#b08800", "BLOCK": "#cf222e", "INFO": "#57606a"}


def page(body: str = "", i=SOL, o=USDC, a="1") -> str:
    return f"""<!doctype html><meta charset=utf-8><title>SwapGuard</title>
<body style="font-family:sans-serif;max-width:780px;margin:2em auto">
<h1>SwapGuard</h1><p>Read-only pre-trade check for Solana swaps. No wallet, no keys, nothing is signed or sent.</p>
<form method=get action=/check>
<p><label>Input mint <input name=in_mint size=48 value="{escape(i)}"></label></p>
<p><label>Output mint <input name=out_mint size=48 value="{escape(o)}"></label></p>
<p><label>Amount (input token units) <input name=amount value="{escape(a)}"></label>
<button>Check</button></p></form>{body}</body>"""


def card(v) -> str:
    c = COLORS[v.verdict]
    out = [f'<div style="border:3px solid {c};padding:1em;border-radius:8px">'
           f'<h2 style="color:{c}">{v.verdict}</h2>']
    out.append("<ul>" + "".join(f"<li>{escape(str(k))}: {escape(str(x))}</li>" for k, x in v.summary.items()) + "</ul>")
    for r in v.reasons:
        out.append(f'<details><summary><b style="color:{COLORS[r.level]}">{r.level}</b> '
                   f'{escape(r.rule)}: {escape(r.message)}</summary>')
        if r.source:
            s = r.source
            out.append(f"<pre style='white-space:pre-wrap'>endpoint: {escape(s.endpoint)}\n"
                       f"fetched_at: {escape(s.fetched_at)}\nexcerpt: {escape(s.excerpt)}</pre>")
        out.append("</details>")
    return "".join(out) + "</div>"


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return page()


@app.get("/check", response_class=HTMLResponse)
def do_check(in_mint: str, out_mint: str, amount: str) -> str:
    try:
        body = card(check(in_mint.strip(), out_mint.strip(), amount.strip()))
    except InvalidMint as e:
        return HTMLResponse(page(f"<p style='color:#cf222e'>Error: {escape(str(e))}</p>", in_mint, out_mint, amount),
                            status_code=400)
    except (ValueError, ArithmeticError) as e:
        body = f"<p style='color:#cf222e'>Error: {escape(str(e))}</p>"
    return page(body, in_mint, out_mint, amount)
