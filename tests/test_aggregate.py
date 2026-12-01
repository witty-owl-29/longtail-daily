"""Unit tests for Long Tail Daily aggregation (stdlib unittest)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from longtail_daily import aggregate as agg
from longtail_daily.fetch import Pool


def make_pool(symbol="AAA", reserve=50_000.0, chg=5.0, dex="raydium", age=100.0, vol=20_000.0):
    return Pool(
        address=f"pool-{symbol}", name=f"{symbol} / SOL", dex=dex,
        base_token=f"mint-{symbol}", base_symbol=symbol,
        price_usd=1.0, reserve_usd=reserve, age_hours=age,
        price_change={"h24": chg}, volume_usd={"h24": vol},
    )


class TestAggregate(unittest.TestCase):
    def test_universe_dedupes_and_filters(self):
        pools = [
            make_pool("AAA", reserve=50_000),
            make_pool("AAA", reserve=80_000),  # deeper wins
            make_pool("BBB", reserve=1_000),   # below floor
        ]
        uni = agg.token_universe(pools)
        self.assertEqual(len(uni), 1)
        self.assertEqual(uni[0].reserve_usd, 80_000)

    def test_breadth_math(self):
        uni = [make_pool("A", chg=10), make_pool("B", chg=-3), make_pool("C", chg=0.2)]
        b = agg.breadth(uni)
        self.assertEqual(b["advancers"], 1)
        self.assertEqual(b["decliners"], 1)
        self.assertEqual(b["flat"], 1)
        self.assertAlmostEqual(b["median_change_24h"], 0.2)

    def test_movers_floor(self):
        uni = [make_pool("A", reserve=5_000, chg=500), make_pool("B", reserve=50_000, chg=20)]
        mv = agg.movers(uni)
        self.assertEqual([p.base_symbol for p in mv["gainers"]], ["B"])

    def test_launch_survival(self):
        fresh = [make_pool("NEW1", age=3, reserve=20_000), make_pool("NEW2", age=30)]
        prior = {"pool-OLD1", "pool-OLD2"}
        reserves = {"pool-OLD1": 9_000.0, "pool-OLD2": 100.0}
        ln = agg.launches(fresh, prior, reserves)
        self.assertEqual(ln["count"], 1)
        self.assertEqual(ln["survival"]["still_liquid"], 1)
        self.assertEqual(ln["survival"]["rate"], 50.0)

    def test_category_rotation_filters_dust(self):
        cats = [
            {"id": "a", "name": "Solana Meme", "market_cap": 5e8, "market_cap_change_24h": 9.0, "volume_24h": 1e7},
            {"id": "b", "name": "Dust Cat", "market_cap": 1e5, "market_cap_change_24h": 99.0, "volume_24h": 1e3},
            {"id": "c", "name": "AI Agents", "market_cap": 2e9, "market_cap_change_24h": -4.0, "volume_24h": 1e8},
        ]
        rot = agg.category_rotation(cats)
        self.assertEqual(rot["top"][0]["name"], "Solana Meme")
        self.assertEqual(rot["ranked_count"], 2)
        self.assertTrue(any(w["name"] == "Solana Meme" for w in rot["watch"]))

    def test_insights_and_thread_are_grounded(self):
        uni = [make_pool("A", chg=25), make_pool("B", chg=-8)]
        b = agg.breadth(uni)
        mv = agg.movers(uni)
        ln = agg.launches([make_pool("N", age=2)])
        rot = agg.category_rotation([])
        lines = agg.insights(b, mv, ln, rot, agg.dex_share(uni), None, None)
        self.assertTrue(lines)
        self.assertIn("50% advancers", lines[0])
        thread = agg.x_thread("2026-12-01", b, mv, ln, rot, lines)
        self.assertTrue(all(len(p) <= 280 for p in thread))
        self.assertIn("CoinGecko", thread[0])


if __name__ == "__main__":
    unittest.main()
