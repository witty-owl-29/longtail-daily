"""HTML rendering with inline SVG charts (no JS chart libraries)."""

from __future__ import annotations

import html
import math
from typing import Optional

from .aggregate import fmt_age, fmt_pct, fmt_usd
from .fetch import Pool

GREEN = "#1a7f4b"
RED = "#c0392b"
NAVY = "#0f2440"
GOLD = "#b8860b"
GREY = "#8a94a6"


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def pool_url(p: Pool) -> str:
    return f"https://www.geckoterminal.com/solana/pools/{p.address}"


# -- SVG charts -------------------------------------------------------------

def breadth_bar(adv: int, flat: int, dec: int, width: int = 720, height: int = 34) -> str:
    total = max(1, adv + flat + dec)
    segs = [(adv, GREEN, f"{adv} up"), (flat, GREY, f"{flat} flat"), (dec, RED, f"{dec} down")]
    x = 0.0
    parts = []
    for val, color, label in segs:
        w = width * val / total
        if w > 0:
            parts.append(f'<rect x="{x:.1f}" y="0" width="{w:.1f}" height="{height}" fill="{color}"/>')
            if w > 70:
                parts.append(
                    f'<text x="{x + w / 2:.1f}" y="{height / 2 + 5}" fill="#fff" font-size="13" '
                    f'text-anchor="middle" font-weight="bold">{esc(label)}</text>'
                )
        x += w
    return f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="Market breadth bar">{"".join(parts)}</svg>'


def rotation_chart(top: list[dict], bottom: list[dict], width: int = 720) -> str:
    rows = top + bottom
    if not rows:
        return ""
    max_abs = max(abs(c["market_cap_change_24h"] or 0) for c in rows) or 1.0
    row_h, label_w = 26, 230
    mid = label_w + (width - label_w) / 2
    scale = (width - label_w) / 2 / max_abs * 0.82  # headroom for value labels
    parts = [f'<line x1="{mid}" y1="0" x2="{mid}" y2="{row_h * len(rows)}" stroke="{GREY}" stroke-dasharray="3 3"/>']
    for i, c in enumerate(rows):
        v = c["market_cap_change_24h"] or 0
        y = i * row_h
        w = abs(v) * scale
        x = mid if v >= 0 else mid - w
        color = GREEN if v >= 0 else RED
        parts.append(
            f'<text x="{label_w - 8}" y="{y + 17}" font-size="12.5" text-anchor="end">{esc(c["name"])}</text>'
            f'<rect x="{x:.1f}" y="{y + 5}" width="{w:.1f}" height="15" fill="{color}"/>'
            f'<text x="{(mid + w + 6) if v >= 0 else (mid - w - 6):.1f}" y="{y + 17}" font-size="12" '
            f'text-anchor="{"start" if v >= 0 else "end"}" fill="{color}">{fmt_pct(v)}</text>'
        )
    return (f'<svg viewBox="0 0 {width} {row_h * len(rows)}" width="100%" role="img" '
            f'aria-label="Category rotation chart">{"".join(parts)}</svg>')


def dex_share_chart(rows: list[dict], width: int = 720) -> str:
    if not rows:
        return ""
    rows = rows[:8]
    row_h, label_w = 26, 190
    max_v = max(r["volume_24h"] for r in rows) or 1.0
    parts = []
    for i, r in enumerate(rows):
        y = i * row_h
        w = (width - label_w - 90) * r["volume_24h"] / max_v
        parts.append(
            f'<text x="{label_w - 8}" y="{y + 17}" font-size="12.5" text-anchor="end">{esc(r["dex"])}</text>'
            f'<rect x="{label_w}" y="{y + 5}" width="{w:.1f}" height="15" fill="{NAVY}"/>'
            f'<text x="{label_w + w + 6:.1f}" y="{y + 17}" font-size="12">{r["share_pct"]:.0f}% · {fmt_usd(r["volume_24h"])}</text>'
        )
    return (f'<svg viewBox="0 0 {width} {row_h * len(rows)}" width="100%" role="img" '
            f'aria-label="DEX volume share chart">{"".join(parts)}</svg>')


def scatter_chart(points: list[dict], width: int = 720, height: int = 360) -> str:
    if not points:
        return ""
    pad_l, pad_r, pad_t, pad_b = 70, 20, 14, 44
    x_min, x_max = -50.0, 200.0
    ys = [math.log10(p["liquidity"]) for p in points]
    y_min, y_max = min(ys), max(ys)
    if y_max - y_min < 0.5:
        y_max = y_min + 0.5

    def sx(v: float) -> float:
        return pad_l + (v - x_min) / (x_max - x_min) * (width - pad_l - pad_r)

    def sy(v: float) -> float:
        return pad_t + (y_max - v) / (y_max - y_min) * (height - pad_t - pad_b)

    parts = [
        f'<line x1="{sx(0):.1f}" y1="{pad_t}" x2="{sx(0):.1f}" y2="{height - pad_b}" stroke="{GREY}" stroke-dasharray="3 3"/>',
        f'<line x1="{pad_l}" y1="{height - pad_b}" x2="{width - pad_r}" y2="{height - pad_b}" stroke="{GREY}"/>',
    ]
    for tick in (-50, 0, 50, 100, 150, 200):
        parts.append(f'<text x="{sx(tick):.1f}" y="{height - pad_b + 18}" font-size="11" text-anchor="middle">{tick}%</text>')
    for exp in range(int(math.floor(y_min)), int(math.ceil(y_max)) + 1):
        if y_min <= exp <= y_max:
            parts.append(
                f'<text x="{pad_l - 6}" y="{sy(exp) + 4:.1f}" font-size="11" text-anchor="end">{fmt_usd(10 ** exp)}</text>'
                f'<line x1="{pad_l}" y1="{sy(exp):.1f}" x2="{width - pad_r}" y2="{sy(exp):.1f}" stroke="#e5e9f0"/>'
            )
    parts.append(f'<text x="{(width + pad_l) / 2}" y="{height - 6}" font-size="12" text-anchor="middle">24h price change (clipped)</text>')
    # label the 5 deepest movers
    labelled = {id(p) for p in sorted(points, key=lambda p: abs(p["change_24h"]), reverse=True)[:5]}
    for p in points:
        cx, cy = sx(p["change_24h"]), sy(math.log10(p["liquidity"]))
        color = GREEN if p["change_24h"] >= 0 else RED
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.2" fill="{color}" fill-opacity="0.75"/>')
        if id(p) in labelled:
            if cx > width - 110:
                parts.append(f'<text x="{cx - 5:.1f}" y="{cy - 4:.1f}" font-size="11" font-weight="bold" text-anchor="end">{esc(p["symbol"])}</text>')
            else:
                parts.append(f'<text x="{cx + 5:.1f}" y="{cy - 4:.1f}" font-size="11" font-weight="bold">{esc(p["symbol"])}</text>')
    return (f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
            f'aria-label="Liquidity versus momentum scatter">{"".join(parts)}</svg>')


# -- tables -----------------------------------------------------------------

def movers_table(pools: list[Pool], kind: str) -> str:
    if not pools:
        return "<p>No pools met the liquidity floor.</p>"
    rows = []
    for p in pools:
        chg = p.price_change.get("h24")
        cls = "up" if (chg or 0) >= 0 else "down"
        rows.append(
            f'<tr><td><a href="{pool_url(p)}" target="_blank" rel="noopener">{esc(p.base_symbol or p.name)}</a></td>'
            f'<td class="{cls}">{fmt_pct(chg)}</td><td>{fmt_usd(p.price_usd)}</td>'
            f'<td>{fmt_usd(p.reserve_usd)}</td><td>{fmt_usd(p.volume_usd.get("h24"))}</td>'
            f'<td>{fmt_age(p.age_hours)}</td><td>{esc(p.dex)}</td></tr>'
        )
    return (
        f'<table><thead><tr><th>Token</th><th>24h</th><th>Price</th><th>Liquidity</th>'
        f'<th>Vol 24h</th><th>Pool age</th><th>DEX</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
    )


def launches_tables(ln: dict) -> str:
    dex_rows = "".join(
        f'<tr><td>{esc(r["dex"])}</td><td>{r["count"]}</td><td>{fmt_usd(r["liquidity"])}</td><td>{fmt_usd(r["volume_24h"])}</td></tr>'
        for r in ln["by_dex"]
    )
    deep_rows = "".join(
        f'<tr><td><a href="{pool_url(p)}" target="_blank" rel="noopener">{esc(p.base_symbol or p.name)}</a></td>'
        f'<td>{fmt_usd(p.reserve_usd)}</td><td>{fmt_usd(p.volume_usd.get("h24"))}</td>'
        f'<td>{fmt_pct(p.price_change.get("h24"))}</td><td>{fmt_age(p.age_hours)}</td><td>{esc(p.dex)}</td></tr>'
        for p in ln["deepest"]
    )
    surv = ln.get("survival")
    surv_html = (
        f'<p class="survival"><strong>24h launch survival:</strong> {surv["still_liquid"]} of '
        f'{surv["prior_launches"]} launches from the previous edition still hold ≥ $5,000 liquidity '
        f'(<strong>{surv["rate"]:.0f}%</strong>). Tracked by pool address across editions.</p>'
        if surv and surv["rate"] is not None else
        '<p class="survival">24h launch survival tracking starts with the next edition (needs a prior day to compare).</p>'
    )
    return (
        f'{surv_html}<div class="cols"><div><h3>Launches by DEX (24h)</h3>'
        f'<table><thead><tr><th>DEX</th><th>Pools</th><th>Liquidity</th><th>Vol 24h</th></tr></thead>'
        f'<tbody>{dex_rows}</tbody></table></div>'
        f'<div><h3>Deepest new pools</h3>'
        f'<table><thead><tr><th>Token</th><th>Liquidity</th><th>Vol 24h</th><th>24h</th><th>Age</th><th>DEX</th></tr></thead>'
        f'<tbody>{deep_rows}</tbody></table></div></div>'
    )


def watch_table(watch: list[dict]) -> str:
    if not watch:
        return ""
    rows = "".join(
        f'<tr><td>{esc(c["name"])}</td><td>#{c["rank"]}</td>'
        f'<td class="{"up" if (c["market_cap_change_24h"] or 0) >= 0 else "down"}">{fmt_pct(c["market_cap_change_24h"])}</td>'
        f'<td>{fmt_usd(c["market_cap"])}</td></tr>'
        for c in watch
    )
    return (
        '<h3>Solana & narrative watch</h3><table><thead><tr><th>Category</th><th>Rank</th>'
        f'<th>24h mcap</th><th>Market cap</th></tr></thead><tbody>{rows}</tbody></table>'
    )


# -- page -------------------------------------------------------------------

CSS = """
:root { --navy:#0f2440; --ink:#1c2733; --muted:#5b6b7f; --line:#dbe2ec; --bg:#f7f9fc; --card:#fff; --gold:#b8860b; --up:#1a7f4b; --down:#c0392b; }
* { box-sizing: border-box; }
body { margin:0; font-family: Georgia, 'Times New Roman', serif; background:var(--bg); color:var(--ink); }
.masthead { background:var(--navy); color:#fff; padding:28px 20px 18px; text-align:center; }
.masthead h1 { margin:0; font-size:40px; letter-spacing:3px; font-variant:small-caps; }
.masthead .tagline { color:#c9d6ea; font-style:italic; margin-top:4px; }
.masthead .edition { margin-top:10px; font-size:14px; color:#e8eef7; }
.masthead .edition a { color:#ffd97a; }
main { max-width:900px; margin:0 auto; padding:22px 16px 60px; }
section { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:20px 22px; margin-bottom:18px; }
section h2 { margin:0 0 12px; font-size:21px; border-bottom:2px solid var(--gold); padding-bottom:6px; }
section h3 { margin:16px 0 8px; font-size:16px; }
.context-strip { display:flex; gap:18px; flex-wrap:wrap; font-size:14px; color:var(--muted); }
.context-strip b { color:var(--ink); }
.cards { display:flex; gap:12px; flex-wrap:wrap; margin:12px 0; }
.card { flex:1 1 150px; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:12px; text-align:center; }
.card .num { font-size:24px; font-weight:bold; }
.card .lbl { font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.6px; }
.insights li { margin-bottom:10px; line-height:1.5; }
table { width:100%; border-collapse:collapse; font-size:13.5px; font-family:-apple-system,'Segoe UI',Roboto,sans-serif; }
th, td { text-align:right; padding:6px 8px; border-bottom:1px solid var(--line); }
th:first-child, td:first-child { text-align:left; }
th { color:var(--muted); font-size:11.5px; text-transform:uppercase; letter-spacing:.5px; }
a { color:var(--navy); }
.up { color:var(--up); font-weight:bold; } .down { color:var(--down); font-weight:bold; }
.cols { display:grid; grid-template-columns:1fr 1.3fr; gap:22px; }
@media (max-width:760px){ .cols{grid-template-columns:1fr} .masthead h1{font-size:28px} }
.survival { background:#fff8e6; border:1px solid #ecd9a0; border-radius:8px; padding:10px 12px; }
.note { color:var(--muted); font-size:13px; line-height:1.55; }
.thread { background:#0b1526; color:#e8eef7; border-radius:8px; padding:14px 16px; font-family:-apple-system,'Segoe UI',Roboto,sans-serif; font-size:13.5px; white-space:pre-wrap; }
button.copy { margin-top:10px; background:var(--gold); color:#fff; border:0; border-radius:6px; padding:8px 14px; cursor:pointer; font-size:13px; }
footer { text-align:center; color:var(--muted); font-size:12.5px; padding:10px 16px 30px; }
"""


def render_edition(edition: dict, archive_dates: list[str], link_prefix: str = "") -> str:
    d = edition["date"]
    b = edition["breadth"]
    gm = edition["global"]
    insights_html = "".join(f"<li>{esc(s)}</li>" for s in edition["insights"])
    thread_text = "\n\n".join(edition["x_thread"])
    idx = archive_dates.index(d) if d in archive_dates else -1
    prev_link = (f' · <a href="{link_prefix}{archive_dates[idx - 1]}.html">← previous</a>' if idx > 0 else "")
    next_link = (f' · <a href="{link_prefix}{archive_dates[idx + 1]}.html">next →</a>' if 0 <= idx < len(archive_dates) - 1 else "")
    archive_links = " · ".join(f'<a href="{link_prefix}{x}.html">{x}</a>' for x in archive_dates)
    spot = edition.get("spotlight")
    spot_html = ""
    if spot:
        auth = ("renounced" if spot["mint_authority"] is None else "still live")
        freeze = ("renounced" if spot["freeze_authority"] is None else "still live")
        spot_html = (
            f'<p class="survival"><strong>On-chain spotlight:</strong> deepest new pool '
            f'<a href="https://www.geckoterminal.com/solana/pools/{esc(spot["pool"])}" target="_blank" rel="noopener">'
            f'{esc(spot["symbol"])}</a> ({fmt_usd(spot["liquidity"])} on {esc(spot["dex"])}) — mint authority '
            f'<strong>{auth}</strong>, freeze authority <strong>{freeze}</strong>, verified via Solana RPC '
            f'at {esc(spot["fetched_at"])}.</p>'
        )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Long Tail Daily — {d}</title>
<meta name="description" content="Daily Solana long-tail briefing for {d}: breadth, movers, launch survival, category rotation. Data by CoinGecko API.">
<meta property="og:title" content="Long Tail Daily — {d}">
<meta property="og:description" content="{esc(edition['insights'][0] if edition['insights'] else 'Daily Solana long-tail briefing.')}">
<style>{CSS}</style></head>
<body>
<header class="masthead">
  <h1>Long Tail Daily</h1>
  <div class="tagline">What Solana's long tail did today — and what it means</div>
  <div class="edition">Edition of <strong>{d}</strong> · generated {esc(edition['generated_at'])} UTC · data by CoinGecko API{prev_link}{next_link}</div>
</header>
<main>
<section>
  <div class="context-strip">
    <span>Global market cap <b>{fmt_usd(gm['total_market_cap_usd'])}</b> ({fmt_pct(gm['market_cap_change_24h'])} 24h)</span>
    <span>BTC dominance <b>{gm['btc_dominance']:.1f}%</b></span>
    <span>Tracked Solana tokens <b>{b['tokens']}</b></span>
  </div>
</section>
<section>
  <h2>Today's insights</h2>
  <ol class="insights">{insights_html}</ol>
</section>
<section>
  <h2>Market breadth</h2>
  {breadth_bar(b['advancers'], b['flat'], b['decliners'])}
  <div class="cards">
    <div class="card"><div class="num">{b['advance_share']:.0f}%</div><div class="lbl">advancers</div></div>
    <div class="card"><div class="num">{fmt_pct(b['median_change_24h'])}</div><div class="lbl">median 24h</div></div>
    <div class="card"><div class="num">{fmt_usd(b['total_liquidity_usd'])}</div><div class="lbl">tracked liquidity</div></div>
    <div class="card"><div class="num">{fmt_usd(b['total_volume_24h_usd'])}</div><div class="lbl">24h volume</div></div>
  </div>
  <p class="note">Universe: best pool per Solana token across CoinGecko new + trending pools, liquidity ≥ $5,000. "Flat" = within ±0.5%.</p>
  <h3>Liquidity vs momentum</h3>
  {scatter_chart(edition['scatter'])}
  <p class="note">Each dot is a tracked token. Top-right = deep liquidity and rising; bottom = thin pools where moves are cheap to fake.</p>
</section>
<section>
  <h2>Top movers (liquidity ≥ $10,000)</h2>
  <h3>Gainers</h3>
  {movers_table(edition['_gainers'], 'gainers')}
  <h3>Losers</h3>
  {movers_table(edition['_losers'], 'losers')}
</section>
<section>
  <h2>New launches & survival</h2>
  {spot_html}
  {launches_tables(edition['_launches'])}
  <p class="note">Launches = pools created in the last 24h in CoinGecko's new-pools feed. Survival compares pool addresses with the previous edition's launches.</p>
</section>
<section>
  <h2>Category rotation</h2>
  {rotation_chart(edition['rotation']['top'], edition['rotation']['bottom'])}
  {watch_table(edition['rotation']['watch'])}
  <p class="note">24h market-cap change by CoinGecko category (categories above $100M only, {edition['rotation']['ranked_count']} ranked).</p>
</section>
<section>
  <h2>DEX volume share</h2>
  {dex_share_chart(edition['dex_share'])}
  <p class="note">Share of 24h volume across tracked pools, by DEX.</p>
</section>
<section>
  <h2>Share this edition</h2>
  <div class="thread" id="thread">{esc(thread_text)}</div>
  <button class="copy" onclick="navigator.clipboard.writeText(document.getElementById('thread').innerText);this.textContent='Copied!'">Copy X thread</button>
</section>
<section>
  <h2>Methodology & sources</h2>
  <p class="note">Generated by <a href="https://github.com/witty-owl-29/longtail-daily">Long Tail Daily</a> from
  {esc(', '.join(edition['sources']))} (pool, category and global endpoints, fetched {esc(edition['generated_at'])} UTC)
  plus a Solana RPC spot-check for the spotlight token. Insight sentences are computed from the same figures shown —
  no number is hand-written. Past editions: {archive_links}. This is market data reporting, not financial advice.</p>
</section>
</main>
<footer>Long Tail Daily · data by CoinGecko API · built for the CoinGecko × Superteam Long Tail hackathon · not financial advice</footer>
</body></html>"""
