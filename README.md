# Long Tail Daily

**What Solana's long tail did today — and what it means.**

Long Tail Daily is a daily briefing generator for Solana's long-tail token
market. One command fetches live CoinGecko onchain data and publishes a
dated, shareable edition: market breadth, top movers, new-launch survival
by DEX, category rotation, a liquidity-vs-momentum scatter, and a set of
auto-written insight sentences — every number computed from the data, none
hand-written. Each edition also generates a ready-to-post X thread.

Built for the **CoinGecko × Superteam "Long Tail" hackathon** (Analytics,
Data & Media track). The track asks for tools that show what the numbers
mean, not just the numbers — that is exactly what the insights and the
survival/rotation analysis do.

**Live demo:** https://witty-owl-29.github.io/longtail-daily/
**Demo video:** `docs/longtail-daily-demo.mp4` in this repo

![Edition top](docs/screenshots/edition-top.png)

## Quick start

Requires Python 3.10+. No pip dependencies (standard library only).

```bash
git clone https://github.com/witty-owl-29/longtail-daily.git
cd longtail-daily
python3 -m longtail_daily generate     # fetch live data, write today's edition
python3 -m longtail_daily serve        # preview at http://127.0.0.1:8770
```

That works with **no API key** (throttled demo access + GeckoTerminal
fallback). With a CoinGecko key, copy `.env.example` to `.env`, set
`COINGECKO_API_KEY`, and the generator uses the Pro API at full rate.

Run it daily (cron example) and the archive — including launch-survival
tracking — builds itself:

```cron
5 1 * * *  cd /path/to/longtail-daily && COINGECKO_API_KEY=… python3 -m longtail_daily generate
```

Tests:

```bash
python3 -m unittest discover -s tests
```

## What each edition contains

| Section | What it tells you |
|---|---|
| **Today's insights** | 5–8 auto-written sentences: breadth tone, strongest/weakest mover, launchpad activity, rotation leader, DEX share, RPC-verified spotlight, change vs yesterday |
| **Market breadth** | Advancers/flat/decliners bar, median 24h move, tracked liquidity & volume |
| **Liquidity vs momentum** | Scatter of every tracked token: 24h change vs liquidity (log scale) — thin-pool pumps are visibly separated from deep moves |
| **Top movers** | Gainers/losers with a $10k liquidity floor (no $300-pool mirages) |
| **New launches & survival** | Pools created in 24h by DEX, median launch liquidity, deepest launches, and **24h survival rate**: how many of yesterday's launches still hold ≥ $5k liquidity (tracked by pool address across editions, re-checked via the pools/multi endpoint) |
| **Category rotation** | Diverging chart of 24h market-cap change by CoinGecko category (>$100M), plus a Solana/narrative watch table |
| **DEX volume share** | Where Solana long-tail volume actually trades |
| **Share this edition** | One-click copy of a ≤280-char-per-post X thread generated from the same stats |

![Breadth and scatter](docs/screenshots/breadth.png)

![Category rotation](docs/screenshots/rotation.png)

## How CoinGecko API is used

CoinGecko data is the product's core — every figure in every edition comes
from these endpoints:

| Endpoint | Used for |
|---|---|
| `GET /onchain/networks/solana/new_pools` (3 pages) | New launches, launchpad/DEX breakdown, survival tracking |
| `GET /onchain/networks/solana/trending_pools` (2 pages) | Tracked universe with new pools (best pool per token, ≥ $5k liquidity) |
| `GET /onchain/networks/solana/pools/multi/{addresses}` | Re-checking yesterday's launch pools for the survival rate |
| `GET /coins/categories` | Category rotation chart + narrative watch |
| `GET /global` | Global market-cap context strip |

Keyless mode uses the demo host with throttling (12 req/min) and falls back
to GeckoTerminal for onchain endpoints; with `COINGECKO_API_KEY` set it uses
`pro-api.coingecko.com` with the `x-cg-pro-api-key` header at 300 req/min.
All requests go through a token-bucket throttle and a TTL disk cache, and
each edition records its sources and fetch time. "Data by CoinGecko API"
attribution appears in the masthead, methodology section, and footer of
every edition.

## How Solana is used

- **Solana onchain data throughout:** every pool, launch, and volume figure
  is Solana DEX activity from CoinGecko's onchain network data — the DEX
  breakdown (pump.fun/pumpswap, Raydium, Meteora, Orca…) is Solana
  ecosystem structure, not generic market data.
- **Solana RPC verification:** each edition spotlights the deepest new pool
  and verifies its mint/freeze authority directly via Solana JSON-RPC
  (`getAccountInfo`), so the briefing's riskiest claim is checked on-chain,
  not just inferred from market data.
- Read-only only: no wallet connection, no signing, no transactions.

## Methodology notes

- **Universe:** best pool per base token across new + trending pools,
  liquidity ≥ $5,000; SOL/USDC/USDT base pools excluded.
- **Breadth:** advancer = 24h change > +0.5%, decliner < −0.5%.
- **Movers floor:** $10,000 liquidity, so a $200 pool up 5,000% never
  headlines the briefing.
- **Survival:** yesterday's launch pool addresses are re-queried today;
  "alive" = still ≥ $5,000 reserve. Pools that vanish from the API count
  as dead — the conservative reading.
- **Insights:** template sentences filled with computed statistics
  (`longtail_daily/aggregate.py`). If a stat can't be computed, the
  sentence is omitted rather than guessed.
- Editions are static HTML + JSON (`site/editions/`, `site/data/`), so the
  archive is permanent and diffable; charts are inline SVG generated in
  Python (no JS chart libraries).

## Repository layout

```
longtail_daily/
  config.py      env-driven config (key, plan, RPC URL)
  fetch.py       CoinGecko + Solana RPC fetching (throttle + TTL cache)
  aggregate.py   breadth, movers, launches/survival, rotation, insights, X thread
  render.py      HTML + inline SVG charts
  __main__.py    generate / serve CLI
site/            generated editions (index = latest, archive.html, data/*.json)
tests/           unit tests for the aggregation math
scripts/         screenshots/video (Playwright) + Pages publishing
docs/            screenshots + demo video
```

## Configuration

See `.env.example`: `COINGECKO_API_KEY`, `COINGECKO_PLAN`, `COINGECKO_RPM`,
`SOLANA_RPC_URL`.

## Disclaimer

Long Tail Daily reports public market data. It is not financial advice, and
nothing here is a recommendation to buy or sell any token.

## License

MIT — see `LICENSE`.
