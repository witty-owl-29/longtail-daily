"""Long Tail Daily generator CLI.

Usage:
  python3 -m longtail_daily generate [--date YYYY-MM-DD]
  python3 -m longtail_daily serve [--port 8770]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import aggregate as agg
from .config import Config
from .fetch import Fetcher, utcnow_iso
from .render import render_edition


def load_prior(site: Path, before_date: str) -> dict | None:
    data_dir = site / "data"
    if not data_dir.exists():
        return None
    candidates = sorted(p for p in data_dir.glob("*.json") if p.stem < before_date)
    if not candidates:
        return None
    try:
        return json.loads(candidates[-1].read_text())
    except json.JSONDecodeError:
        return None


def archive_dates(site: Path) -> list[str]:
    data_dir = site / "data"
    if not data_dir.exists():
        return []
    return sorted(p.stem for p in data_dir.glob("*.json"))


def generate(cfg: Config, date_str: str) -> dict:
    site = Path(cfg.site_dir)
    (site / "editions").mkdir(parents=True, exist_ok=True)
    (site / "data").mkdir(parents=True, exist_ok=True)

    fetcher = Fetcher(cfg)
    print(f"Fetching pools ({cfg.mode_label})…")
    new_pools, _ = fetcher.pools("new_pools", pages=3)
    trending, _ = fetcher.pools("trending_pools", pages=2)
    categories, _ = fetcher.categories()
    gm, _ = fetcher.global_market()
    print(f"  {len(new_pools)} new + {len(trending)} trending pools, {len(categories)} categories")

    all_pools = {p.address: p for p in new_pools + trending if p.address}
    universe = agg.token_universe(list(all_pools.values()))
    b = agg.breadth(universe)
    mv = agg.movers(universe)

    prior = load_prior(site, date_str)
    prior_addresses = set(prior["launches"]["addresses"]) if prior else set()
    current_reserves = {a: p.reserve_usd for a, p in all_pools.items()}
    missing = [a for a in prior_addresses if a not in current_reserves]
    if missing:
        print(f"  re-checking {len(missing)} prior launches for survival…")
        current_reserves.update(fetcher.pools_multi(missing))
    ln = agg.launches(new_pools, prior_addresses or None, current_reserves)

    # On-chain spotlight: deepest new pool, verified via Solana RPC.
    spotlight = None
    if ln["deepest"]:
        deep = ln["deepest"][0]
        check = fetcher.mint_authority(deep.base_token)
        spotlight = {
            "symbol": deep.base_symbol or deep.name,
            "pool": deep.address,
            "dex": deep.dex,
            "liquidity": deep.reserve_usd,
            "mint_authority": check.get("mint_authority"),
            "freeze_authority": check.get("freeze_authority"),
            "fetched_at": check.get("fetched_at", utcnow_iso()),
            "rpc_ok": check.get("ok", False),
        }

    rot = agg.category_rotation(categories)
    dex_rows = agg.dex_share(universe)
    insight_lines = agg.insights(b, mv, ln, rot, dex_rows, prior, spotlight)
    thread = agg.x_thread(date_str, b, mv, ln, rot, insight_lines)

    edition = {
        "date": date_str,
        "generated_at": utcnow_iso(),
        "sources": fetcher.sources + ["Solana RPC (spotlight check)"],
        "global": gm,
        "breadth": b,
        "gainers": [p.to_dict() for p in mv["gainers"]],
        "losers": [p.to_dict() for p in mv["losers"]],
        "launches": {
            "count": ln["count"],
            "by_dex": ln["by_dex"],
            "median_liquidity": ln["median_liquidity"],
            "total_liquidity": ln["total_liquidity"],
            "deepest": [p.to_dict() for p in ln["deepest"]],
            "addresses": ln["addresses"],
            "survival": ln.get("survival"),
        },
        "rotation": rot,
        "dex_share": dex_rows,
        "scatter": agg.scatter_points(universe),
        "insights": insight_lines,
        "x_thread": thread,
        "spotlight": spotlight,
        "_gainers": mv["gainers"],
        "_losers": mv["losers"],
        "_launches": ln,
    }

    dates = sorted(set(archive_dates(site)) | {date_str})
    html = render_edition(edition, dates)
    (site / "editions" / f"{date_str}.html").write_text(html)
    (site / "index.html").write_text(render_edition(edition, dates, link_prefix="editions/"))

    serializable = {k: v for k, v in edition.items() if not k.startswith("_")}
    (site / "data" / f"{date_str}.json").write_text(json.dumps(serializable, indent=1))
    (site / "editions" / f"{date_str}-thread.txt").write_text("\n\n".join(thread))

    archive_items = []
    for d in reversed(dates):
        data = json.loads((site / "data" / f"{d}.json").read_text()) if (site / "data" / f"{d}.json").exists() else serializable
        bb = data.get("breadth", {})
        archive_items.append(
            f'<li><a href="editions/{d}.html">{d}</a> — {bb.get("tokens", "?")} tokens, '
            f'{bb.get("advance_share", 0):.0f}% advancers, median {agg.fmt_pct(bb.get("median_change_24h"))}</li>'
            if bb.get("advance_share") is not None else
            f'<li><a href="editions/{d}.html">{d}</a></li>'
        )
    (site / "archive.html").write_text(
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>Long Tail Daily — archive</title></head><body style=\"font-family:Georgia,serif;max-width:760px;margin:40px auto;padding:0 16px\">"
        "<h1>Long Tail Daily — archive</h1><ul>" + "".join(archive_items) +
        "</ul><p>Data by CoinGecko API. <a href=\"index.html\">Latest edition</a></p></body></html>"
    )
    print(f"Edition {date_str} written to {site}/ (index.html, editions/{date_str}.html, data/{date_str}.json)")
    for line in insight_lines:
        print(f"  • {line}")
    return serializable


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="longtail-daily", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    gen = sub.add_parser("generate", help="generate today's edition")
    gen.add_argument("--date", default="", help="edition date YYYY-MM-DD (default: today UTC)")
    srv = sub.add_parser("serve", help="serve the generated site locally")
    srv.add_argument("--port", type=int, default=8770)
    args = parser.parse_args(argv)
    cfg = Config.from_env()
    if args.cmd == "generate":
        date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        generate(cfg, date_str)
        return 0
    if args.cmd == "serve":
        handler = lambda *a, **kw: SimpleHTTPRequestHandler(*a, directory=cfg.site_dir, **kw)
        print(f"Serving {cfg.site_dir}/ at http://127.0.0.1:{args.port}")
        ThreadingHTTPServer(("127.0.0.1", args.port), handler).serve_forever()
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
