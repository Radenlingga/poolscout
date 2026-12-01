"""Tests for the scoring engine.

Pools are built with exact, hand-computed inputs so every component point
value asserted here can be checked against docs/SCORING.md by hand.
"""

import unittest
from datetime import datetime, timedelta, timezone

from poolscout import scoring
from poolscout.models import Pool, TokenSafety, TxWindow

NOW = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)


def make_pool(**overrides):
    """A solid, healthy pool; override fields to build other cases."""
    pool = Pool(
        address="PoolAddress1111111111111111111111111111111",
        name="ABC / SOL",
        dex_id="raydium",
        base_token_address="TokenAddress111111111111111111111111111111",
        created_at=NOW - timedelta(hours=3),
        reserve_usd=150_000.0,
        fdv_usd=900_000.0,
        price_change_pct={"h1": 25.0},
        volume_usd={"h1": 90_000.0},
        transactions={
            "h1": TxWindow(buys=90, sells=30, buyers=55, sellers=25,
                           unique_traders=60)
        },
    )
    for key, value in overrides.items():
        setattr(pool, key, value)
    return pool


def good_safety(**overrides):
    safety = TokenSafety(
        gt_score=60.0,
        gt_verified=True,
        mint_authority="no",
        freeze_authority="no",
        is_honeypot="no",
        holders_count=1200,
        dev_holding_pct=1.0,
        has_website_or_socials=True,
    )
    for key, value in overrides.items():
        setattr(safety, key, value)
    return safety


class TestComponents(unittest.TestCase):
    def test_liquidity_log_scale(self):
        self.assertEqual(scoring.liquidity_points(None), 0.0)
        self.assertEqual(scoring.liquidity_points(0), 0.0)
        self.assertEqual(scoring.liquidity_points(1_000), 0.0)
        self.assertAlmostEqual(scoring.liquidity_points(10_000), 12.5)
        self.assertAlmostEqual(scoring.liquidity_points(100_000), 25.0)
        self.assertAlmostEqual(scoring.liquidity_points(10_000_000), 25.0)

    def test_activity_full_marks(self):
        self.assertAlmostEqual(scoring.activity_points(make_pool()), 20.0)

    def test_activity_no_data(self):
        pool = make_pool(transactions={}, volume_usd={})
        self.assertEqual(scoring.activity_points(pool), 0.0)

    def test_balance_bands(self):
        def pool_with(buys, sells):
            return make_pool(transactions={
                "h1": TxWindow(buys=buys, sells=sells, unique_traders=10)
            })

        self.assertAlmostEqual(scoring.balance_points(pool_with(75, 25)), 15.0)
        self.assertAlmostEqual(scoring.balance_points(pool_with(50, 50)), 9.0)
        self.assertAlmostEqual(scoring.balance_points(pool_with(25, 75)), 4.5)
        self.assertEqual(scoring.balance_points(pool_with(0, 0)), 0.0)

    def test_age_bands(self):
        def pool_aged(**delta):
            return make_pool(created_at=NOW - timedelta(**delta))

        self.assertEqual(scoring.age_points(pool_aged(minutes=1), NOW), 4.0)
        self.assertEqual(scoring.age_points(pool_aged(minutes=5), NOW), 8.0)
        self.assertEqual(scoring.age_points(pool_aged(minutes=30), NOW), 12.0)
        self.assertEqual(scoring.age_points(pool_aged(hours=3), NOW), 15.0)
        self.assertEqual(scoring.age_points(pool_aged(hours=12), NOW), 11.0)
        self.assertEqual(scoring.age_points(pool_aged(days=2), NOW), 7.0)
        self.assertEqual(
            scoring.age_points(make_pool(created_at=None), NOW), 5.0
        )

    def test_momentum_bands(self):
        def pool_with_change(change):
            return make_pool(price_change_pct={"h1": change})

        self.assertEqual(scoring.momentum_points(pool_with_change(-90)), 0.0)
        self.assertEqual(scoring.momentum_points(pool_with_change(-50)), 3.0)
        self.assertEqual(scoring.momentum_points(pool_with_change(-20)), 6.0)
        self.assertEqual(scoring.momentum_points(pool_with_change(40)), 10.0)
        self.assertEqual(scoring.momentum_points(pool_with_change(200)), 7.0)
        self.assertEqual(scoring.momentum_points(pool_with_change(700)), 4.0)
        self.assertEqual(scoring.momentum_points(pool_with_change(5000)), 1.0)
        self.assertEqual(scoring.momentum_points(make_pool(
            price_change_pct={})), 3.0)

    def test_safety_points_good_and_bad(self):
        self.assertAlmostEqual(scoring.safety_points(good_safety()), 15.0)
        bad = good_safety(
            mint_authority="SomeAuthority11111111111111111111111111",
            freeze_authority="SomeAuthority11111111111111111111111111",
            is_honeypot="yes",
            dev_holding_pct=30.0,
            gt_score=5.0,
        )
        self.assertEqual(scoring.safety_points(bad), 0.0)


class TestScorePool(unittest.TestCase):
    def test_perfect_pool_scores_100(self):
        result = scoring.score_pool(make_pool(), good_safety(), now=NOW)
        self.assertAlmostEqual(result.total, 100.0)
        self.assertEqual(result.verdict, "Strong candidate")
        self.assertEqual(result.risk_level, "Low")
        self.assertTrue(result.safety_included)
        self.assertEqual(result.flags, [])

    def test_score_without_safety_is_rescaled(self):
        result = scoring.score_pool(make_pool(), safety=None, now=NOW)
        self.assertFalse(result.safety_included)
        # Market components sum to 85/85, rescaled to 100.
        self.assertAlmostEqual(result.total, 100.0)

    def test_weak_pool(self):
        pool = make_pool(
            reserve_usd=800.0,
            volume_usd={"h1": 100.0},
            price_change_pct={"h1": -90.0},
            transactions={
                "h1": TxWindow(buys=5, sells=40, buyers=4, sellers=20,
                                unique_traders=22)
            },
        )
        result = scoring.score_pool(pool, safety=None, now=NOW)
        codes = {f.code for f in result.flags}
        self.assertIn("MICRO_LIQUIDITY", codes)
        self.assertIn("SELL_PRESSURE", codes)
        self.assertIn("HARD_DUMP", codes)
        self.assertEqual(result.risk_level, "High")
        self.assertLess(result.total, 35)
        self.assertEqual(result.verdict, "Weak")

    def test_honeypot_overrides_verdict(self):
        result = scoring.score_pool(
            make_pool(), good_safety(is_honeypot="yes"), now=NOW
        )
        self.assertEqual(result.verdict, "Avoid")
        self.assertEqual(result.risk_level, "Critical")

    def test_active_authorities_flagged(self):
        safety = good_safety(
            mint_authority="MintAuth1111111111111111111111111111111111",
            freeze_authority="FreezeAuth111111111111111111111111111111",
        )
        result = scoring.score_pool(make_pool(), safety, now=NOW)
        codes = {f.code for f in result.flags}
        self.assertIn("MINT_AUTHORITY_ACTIVE", codes)
        self.assertIn("FREEZE_AUTHORITY_ACTIVE", codes)

    def test_extreme_pump_flagged(self):
        pool = make_pool(price_change_pct={"h1": 5000.0})
        result = scoring.score_pool(pool, safety=None, now=NOW)
        self.assertIn("EXTREME_PUMP", {f.code for f in result.flags})

    def test_dev_holding_bands(self):
        high = scoring.score_pool(
            make_pool(), good_safety(dev_holding_pct=25.0), now=NOW
        )
        self.assertIn("DEV_HOLDING_HIGH", {f.code for f in high.flags})
        mid = scoring.score_pool(
            make_pool(), good_safety(dev_holding_pct=7.0), now=NOW
        )
        self.assertIn("DEV_HOLDING_ELEVATED", {f.code for f in mid.flags})

    def test_info_flags_do_not_raise_risk_level(self):
        pool = make_pool(created_at=NOW - timedelta(minutes=1))
        result = scoring.score_pool(pool, safety=None, now=NOW)
        self.assertIn("VERY_NEW", {f.code for f in result.flags})
        self.assertEqual(result.risk_level, "Low")


if __name__ == "__main__":
    unittest.main()
