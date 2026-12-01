"""Aggregation: turn raw pools/categories into briefing statistics.

Every statistic is computed from fetched figures only. The insight
sentences are templates filled with those computed numbers — accurate
by construction, never invented.
"""

from __future__ import annotations

import statistics
from typing import Optional

from .fetch import Pool

KNOWN_QUOTES = {
    "So11111111111111111111111111111111111111112",   # SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}
MIN_RESERVE = 5_000.0        # tracked-universe floor
MOVER_MIN_RESERVE = 10_000.0  # movers table floor
CATEGORY_MIN_MCAP = 100_000_000.0


def fmt_usd(v: Optional[float]) -> str:
    if v is None:
        return "n/a"
    if abs(v) >= 1e12:
        return f"${v / 1e12:.2f}T"
    if abs(v) >= 1e9:
        return f"${v / 1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:.2f}M"
    if abs(v) >= 1e3:
        return f"${v:,.0f}"
    if abs(v) >= 0.01:
        return f"${v:.4f}".rstrip("0").rstrip(".")
    if v == 0:
        return "$0"
    text = f"{v:.12f}"
    digits = text.split(".")[1]
    sig, cut = 0, len(digits)
    for i, ch in enumerate(digits):
        if ch != "0":
            sig += 1
            if sig == 4:
                cut = i + 1
                break
    return "$" + text[: 2 + cut].rstrip("0").rstrip(".")


def fmt_pct(v: Optional[float], nd: int = 1) -> str:
    if v is None:
        return "n/a"
    return f"{'+' if v > 0 else ''}{v:.{nd}f}%"


def fmt_age(hours: Optional[float]) -> str:
    if hours is None:
        return "n/a"
    if hours < 1:
        return f"{int(hours * 60)}m"
    if hours < 48:
        return f"{hours:.1f}h"
    return f"{hours / 24:.1f}d"


def token_universe(pools: list[Pool]) -> list[Pool]:
    """Best pool per base token, tracked-universe filters applied."""
    best: dict[str, Pool] = {}
    for p in pools:
        if not p.base_token or p.base_token in KNOWN_QUOTES:
            continue
        if (p.reserve_usd or 0) < MIN_RESERVE:
            continue
        cur = best.get(p.base_token)
        if cur is None or (p.reserve_usd or 0) > (cur.reserve_usd or 0):
            best[p.base_token] = p
    return sorted(best.values(), key=lambda p: (p.reserve_usd or 0), reverse=True)


def breadth(universe: list[Pool]) -> dict:
    changes = [p.price_change.get("h24") for p in universe if p.price_change.get("h24") is not None]
    adv = sum(1 for c in changes if c > 0.5)
    dec = sum(1 for c in changes if c < -0.5)
    flat = len(changes) - adv - dec
    return {
        "tokens": len(universe),
        "advancers": adv,
        "decliners": dec,
        "flat": flat,
        "advance_share": (adv / len(changes) * 100) if changes else None,
        "median_change_24h": statistics.median(changes) if changes else None,
        "total_liquidity_usd": sum(p.reserve_usd or 0 for p in universe),
        "total_volume_24h_usd": sum(p.volume_usd.get("h24") or 0 for p in universe),
    }


def movers(universe: list[Pool], n: int = 8) -> dict:
    eligible = [
        p for p in universe
        if (p.reserve_usd or 0) >= MOVER_MIN_RESERVE and p.price_change.get("h24") is not None
    ]
    gainers = sorted(eligible, key=lambda p: p.price_change["h24"], reverse=True)[:n]
    losers = sorted(eligible, key=lambda p: p.price_change["h24"])[:n]
    return {"gainers": gainers, "losers": losers}


def launches(new_pools: list[Pool], prior_launch_addresses: Optional[set] = None,
             current_reserves: Optional[dict] = None) -> dict:
    fresh = [p for p in new_pools if p.age_hours is not None and p.age_hours < 24]
    by_dex: dict[str, dict] = {}
    for p in fresh:
        row = by_dex.setdefault(p.dex or "unknown", {"dex": p.dex or "unknown", "count": 0,
                                                      "liquidity": 0.0, "volume_24h": 0.0})
        row["count"] += 1
        row["liquidity"] += p.reserve_usd or 0
        row["volume_24h"] += p.volume_usd.get("h24") or 0
    dex_rows = sorted(by_dex.values(), key=lambda r: r["count"], reverse=True)
    reserves = [p.reserve_usd for p in fresh if p.reserve_usd]
    deepest = sorted(fresh, key=lambda p: (p.reserve_usd or 0), reverse=True)[:5]
    out = {
        "count": len(fresh),
        "by_dex": dex_rows,
        "median_liquidity": statistics.median(reserves) if reserves else None,
        "total_liquidity": sum(reserves),
        "deepest": deepest,
        "addresses": [p.address for p in fresh],
    }
    # 24h survival: of yesterday's launches, how many still hold >= $5k?
    if prior_launch_addresses and current_reserves is not None:
        alive = sum(
            1 for addr in prior_launch_addresses
            if (current_reserves.get(addr) or 0) >= MIN_RESERVE
        )
        out["survival"] = {
            "prior_launches": len(prior_launch_addresses),
            "still_liquid": alive,
            "rate": (alive / len(prior_launch_addresses) * 100) if prior_launch_addresses else None,
        }
    return out


def category_rotation(categories: list[dict], top_n: int = 8, bottom_n: int = 5) -> dict:
    eligible = [
        c for c in categories
        if c["market_cap"] and c["market_cap"] >= CATEGORY_MIN_MCAP
        and c["market_cap_change_24h"] is not None
    ]
    ranked = sorted(eligible, key=lambda c: c["market_cap_change_24h"], reverse=True)
    import re

    watch_re = re.compile(r"solana|\bai\b|artificial|depin|\brwa\b|real world|payment|meme|gaming|gamefi")
    watch = []
    for i, c in enumerate(ranked):
        if watch_re.search(c["name"].lower()):
            watch.append({**c, "rank": i + 1})
    return {
        "top": ranked[:top_n],
        "bottom": ranked[-bottom_n:][::-1],
        "watch": watch[:8],
        "ranked_count": len(ranked),
    }


def dex_share(universe: list[Pool]) -> list[dict]:
    by_dex: dict[str, dict] = {}
    for p in universe:
        row = by_dex.setdefault(p.dex or "unknown", {"dex": p.dex or "unknown", "volume_24h": 0.0, "pools": 0})
        row["volume_24h"] += p.volume_usd.get("h24") or 0
        row["pools"] += 1
    total = sum(r["volume_24h"] for r in by_dex.values()) or 1.0
    rows = sorted(by_dex.values(), key=lambda r: r["volume_24h"], reverse=True)
    for r in rows:
        r["share_pct"] = r["volume_24h"] / total * 100
    return rows


def scatter_points(universe: list[Pool]) -> list[dict]:
    pts = []
    for p in universe:
        chg = p.price_change.get("h24")
        if chg is None or not p.reserve_usd:
            continue
        pts.append({
            "symbol": p.base_symbol or p.name.split("/")[0].strip(),
            "change_24h": max(-50.0, min(200.0, chg)),
            "liquidity": p.reserve_usd,
            "dex": p.dex,
        })
    return pts


def insights(b: dict, mv: dict, ln: dict, rot: dict, dex_rows: list[dict],
             prior: Optional[dict], spotlight: Optional[dict]) -> list[str]:
    """Auto-written insight sentences, each grounded in computed stats."""
    out: list[str] = []
    if b["advance_share"] is not None:
        tone = "risk-on" if b["advance_share"] >= 55 else ("risk-off" if b["advance_share"] <= 45 else "mixed")
        out.append(
            f"Breadth is {tone}: {b['advancers']} of {b['tokens']} tracked Solana long-tail tokens "
            f"rose over 24h ({b['advance_share']:.0f}% advancers, median {fmt_pct(b['median_change_24h'])}), "
            f"with {fmt_usd(b['total_liquidity_usd'])} of tracked liquidity turning over "
            f"{fmt_usd(b['total_volume_24h_usd'])} in 24h volume."
        )
    if mv["gainers"]:
        g = mv["gainers"][0]
        out.append(
            f"The day's strongest liquid mover is {g.base_symbol or g.name} "
            f"({fmt_pct(g.price_change['h24'])} on {fmt_usd(g.reserve_usd)} of liquidity, {g.dex}); "
            f"the weakest is {(mv['losers'][0].base_symbol or mv['losers'][0].name) if mv['losers'] else 'n/a'} "
            f"({fmt_pct(mv['losers'][0].price_change['h24']) if mv['losers'] else 'n/a'})."
        )
    if ln["by_dex"]:
        top_dex = ln["by_dex"][0]
        out.append(
            f"{ln['count']} pools launched in the last 24h; {top_dex['dex']} hosted the most "
            f"({top_dex['count']}). Median launch liquidity is {fmt_usd(ln['median_liquidity'])} — "
            f"most new pools start thin, which is why the movers table applies a liquidity floor."
        )
    surv = ln.get("survival")
    if surv and surv["rate"] is not None:
        out.append(
            f"Launch survival: {surv['still_liquid']} of yesterday's {surv['prior_launches']} tracked launches "
            f"still hold at least $5,000 of liquidity ({surv['rate']:.0f}%)."
        )
    if rot["top"]:
        t = rot["top"][0]
        out.append(
            f"Category rotation: {t['name']} leads 24h market-cap growth at {fmt_pct(t['market_cap_change_24h'])} "
            f"among categories above $100M; {rot['bottom'][0]['name']} trails at "
            f"{fmt_pct(rot['bottom'][0]['market_cap_change_24h'])}."
        )
    if dex_rows:
        d0 = dex_rows[0]
        out.append(
            f"{d0['dex']} captured {d0['share_pct']:.0f}% of tracked 24h DEX volume "
            f"({fmt_usd(d0['volume_24h'])} across {d0['pools']} tracked pools)."
        )
    if spotlight:
        auth = ("mint authority renounced" if spotlight["mint_authority"] is None
                else "mint authority STILL LIVE")
        out.append(
            f"Spotlight: the deepest new pool, {spotlight['symbol']} ({fmt_usd(spotlight['liquidity'])} on "
            f"{spotlight['dex']}), has its {auth} — verified directly on Solana RPC, not just from market data."
        )
    if prior and prior.get("breadth"):
        pb = prior["breadth"]
        if pb.get("median_change_24h") is not None and b["median_change_24h"] is not None:
            delta = b["median_change_24h"] - pb["median_change_24h"]
            direction = "improved" if delta > 0 else "worsened"
            out.append(
                f"Versus the previous edition, median 24h momentum {direction} by {abs(delta):.1f} points "
                f"({fmt_pct(pb['median_change_24h'])} → {fmt_pct(b['median_change_24h'])})."
            )
    return out


def x_thread(edition_date: str, b: dict, mv: dict, ln: dict, rot: dict,
             insight_lines: list[str]) -> list[str]:
    """Shareable X thread (each post <= 280 chars), built from the stats."""
    posts: list[str] = []
    posts.append(
        f"Solana long-tail daily — {edition_date} 🧵\n"
        f"{b['advancers']}/{b['tokens']} tracked tokens green in 24h · median {fmt_pct(b['median_change_24h'])} · "
        f"{fmt_usd(b['total_volume_24h_usd'])} volume. Data by CoinGecko API."
    )
    if mv["gainers"]:
        lines = [f"Top movers (liquidity ≥$10k):"]
        for p in mv["gainers"][:4]:
            lines.append(f"• {p.base_symbol or p.name} {fmt_pct(p.price_change['h24'])} · liq {fmt_usd(p.reserve_usd)}")
        posts.append("\n".join(lines))
    if ln["by_dex"]:
        top_dex = ln["by_dex"][0]
        posts.append(
            f"New launches: {ln['count']} pools in 24h, most on {top_dex['dex']} ({top_dex['count']}). "
            f"Median launch liquidity {fmt_usd(ln['median_liquidity'])}."
        )
    surv = ln.get("survival")
    if surv and surv["rate"] is not None:
        posts.append(
            f"Launch survival: {surv['still_liquid']}/{surv['prior_launches']} of yesterday's launches "
            f"still hold ≥$5k liquidity ({surv['rate']:.0f}%). Most launches fade fast — liquidity is the tell."
        )
    if rot["top"]:
        t = rot["top"][0]
        posts.append(f"Rotation: {t['name']} leads categories at {fmt_pct(t['market_cap_change_24h'])} (24h mcap).")
    posts.append("Full briefing with charts + methodology: witty-owl-29.github.io/longtail-daily\nData by CoinGecko API · not financial advice.")
    return [p[:280] for p in posts]
