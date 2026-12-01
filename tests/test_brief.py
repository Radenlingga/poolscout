"""Tests for brief and report formatting.

Output guarantees that matter for both the terminal and Telegram: the
brief identifies the token and pool, shows the score and every flag,
carries the required "Data by CoinGecko API" attribution, and is pure
ASCII with no emoji or markup characters.
"""

import unittest
from datetime import datetime, timedelta, timezone

from poolscout import brief, models, scoring
from test_parsing import load_fixture

NOW = datetime(2026, 12, 1, 22, 0, 0, tzinfo=timezone.utc)


class TestFormattingHelpers(unittest.TestCase):
    def test_fmt_usd(self):
        self.assertEqual(brief.fmt_usd(None), "n/a")
        self.assertEqual(brief.fmt_usd(1625.19), "$1,625")
        self.assertEqual(brief.fmt_usd(12.3), "$12.30")
        self.assertEqual(brief.fmt_usd(0), "$0")

    def test_fmt_price(self):
        self.assertEqual(brief.fmt_price(None), "n/a")
        self.assertEqual(brief.fmt_price(73.2843), "$73.2843")
        # Very small prices must be plain decimals, not scientific notation.
        self.assertEqual(brief.fmt_price(0.00000205), "$0.00000205")
        self.assertNotIn("e-", brief.fmt_price(0.000000123))

    def test_fmt_pct(self):
        self.assertEqual(brief.fmt_pct(12.34), "+12.3%")
        self.assertEqual(brief.fmt_pct(-4.0), "-4.0%")
        self.assertEqual(brief.fmt_pct(None), "n/a")

    def test_fmt_age(self):
        self.assertEqual(brief.fmt_age(42), "42 min")
        self.assertEqual(brief.fmt_age(135), "2 h 15 min")
        self.assertEqual(brief.fmt_age(60 * 26), "1 d 2 h")
        self.assertEqual(brief.fmt_age(None), "unknown")

    def test_short_address(self):
        self.assertEqual(
            brief.short_address("2fD9umio2APZ1Upq6jLwssERaUZSNJgHVcDSpxa4pump"),
            "2fD9...pump",
        )


class TestPoolBrief(unittest.TestCase):
    def setUp(self):
        # The XYZ token's own pool (liquidity $1,625 in the capture).
        pools = models.parse_pools(load_fixture("token_pools_xyz.json"))
        self.pool = pools[0]
        self.safety = models.parse_token_safety(
            load_fixture("token_info_xyz.json")
        )
        # The fixture pool was created 2026-12-01T21:17:31Z; evaluate it
        # 43 minutes later so the age-dependent output is deterministic.
        self.result = scoring.score_pool(self.pool, self.safety, now=NOW)
        self.text = brief.format_pool_brief(self.pool, self.result, now=NOW)

    def test_brief_contents(self):
        self.assertIn("NEW POOL BRIEF", self.text)
        self.assertIn(self.pool.address, self.text)
        self.assertIn("Score:", self.text)
        self.assertIn("Breakdown:", self.text)
        self.assertIn("geckoterminal.com/solana/pools/", self.text)

    def test_brief_has_attribution(self):
        self.assertTrue(self.text.rstrip().endswith("Data by CoinGecko API"))

    def test_brief_is_plain_ascii(self):
        self.text.encode("ascii")  # raises if any non-ASCII char sneaks in

    def test_brief_shows_flags(self):
        # The captured pool has under $5k liquidity and 1 trader, so at
        # least the liquidity flag must be visible in the output.
        self.assertIn("LOW_LIQUIDITY", self.text)


class TestTokenReport(unittest.TestCase):
    def setUp(self):
        token = models.parse_token(load_fixture("token_xyz.json"))
        pools = models.parse_pools(load_fixture("token_pools_xyz.json"))
        safety = models.parse_token_safety(
            load_fixture("token_info_xyz.json")
        )
        result = scoring.score_pool(pools[0], safety)
        self.text = brief.format_token_report(token, pools, safety, result)

    def test_report_contents(self):
        self.assertIn("TOKEN DUE DILIGENCE", self.text)
        self.assertIn("XYZ", self.text)
        self.assertIn("Safety (CoinGecko token info):", self.text)
        self.assertIn("Mint authority: none (renounced)", self.text)
        self.assertIn("Score (main pool):", self.text)

    def test_report_attribution_and_ascii(self):
        self.assertIn("Data by CoinGecko API", self.text)
        self.text.encode("ascii")


if __name__ == "__main__":
    unittest.main()
