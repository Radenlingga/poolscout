"""Tests for parsing real CoinGecko / GeckoTerminal API responses.

The fixtures in tests/fixtures are unmodified responses captured from the
public GeckoTerminal API on 2026-12-01 (see docs/sample-output.md). They
pin the exact payload shapes the parser must handle: numeric values as
strings, nulls, JSON:API relationships, and the ``included`` side-load.
"""

import json
import os
import unittest
from datetime import timezone

from poolscout import models

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
TOKEN_ADDRESS = "2fD9umio2APZ1Upq6jLwssERaUZSNJgHVcDSpxa4pump"
POOL_ADDRESS = "EnRS9t8kHGdVNF2vDa1GxqxF8ZYQGpHKtKYwgDyT56Fz"


def load_fixture(name):
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as handle:
        return json.load(handle)


class TestNewPoolsParsing(unittest.TestCase):
    def setUp(self):
        self.pools = models.parse_pools(load_fixture("new_pools_solana.json"))

    def test_parses_all_pools(self):
        self.assertEqual(len(self.pools), 20)

    def test_first_pool_fields(self):
        # First pool of the captured page: "NUMBER / SOL" on pump-fun.
        # Its reserve is null in the capture (the API had not computed it
        # yet), which the parser must preserve as None.
        pool = self.pools[0]
        self.assertEqual(
            pool.address, "6ErNRtyo78f48irbzN4RaD16KE4PdtSTjRj9tD39sgQi"
        )
        self.assertEqual(pool.name, "NUMBER / SOL")
        self.assertEqual(pool.dex_id, "pump-fun")
        self.assertIsNone(pool.reserve_usd)

    def test_reserves_parse_as_floats_when_present(self):
        with_reserve = [p for p in self.pools if p.reserve_usd is not None]
        self.assertTrue(with_reserve)
        for pool in with_reserve:
            self.assertIsInstance(pool.reserve_usd, float)
            self.assertGreaterEqual(pool.reserve_usd, 0)

    def test_token_symbols_come_from_included(self):
        pool = self.pools[0]
        self.assertEqual(pool.base_token_symbol, "NUMBER")
        self.assertEqual(pool.quote_token_symbol, "SOL")

    def test_creation_time_is_timezone_aware(self):
        pool = self.pools[0]
        self.assertIsNotNone(pool.created_at)
        self.assertEqual(pool.created_at.tzinfo, timezone.utc)
        self.assertEqual(pool.created_at.year, 2026)

    def test_transaction_windows_parsed(self):
        pool = self.pools[0]
        h1 = pool.transactions["h1"]
        self.assertIsInstance(h1.buys, int)
        self.assertIsInstance(h1.unique_traders, int)
        self.assertEqual(h1.total_transactions, h1.buys + h1.sells)

    def test_numeric_strings_become_floats(self):
        pool = self.pools[0]
        self.assertIsInstance(pool.base_token_price_usd, float)
        self.assertIsInstance(pool.volume_usd["h24"], float)


class TestTokenParsing(unittest.TestCase):
    def test_token_fields(self):
        token = models.parse_token(load_fixture("token_xyz.json"))
        self.assertEqual(token.address, TOKEN_ADDRESS)
        self.assertEqual(token.symbol, "XYZ")
        self.assertEqual(token.decimals, 6)
        self.assertIsInstance(token.price_usd, float)
        self.assertEqual(token.top_pool_addresses, [POOL_ADDRESS])

    def test_token_pools(self):
        pools = models.parse_pools(load_fixture("token_pools_xyz.json"))
        self.assertEqual(len(pools), 1)
        self.assertEqual(pools[0].address, POOL_ADDRESS)


class TestTokenSafetyParsing(unittest.TestCase):
    def setUp(self):
        self.safety = models.parse_token_safety(
            load_fixture("token_info_xyz.json")
        )

    def test_authorities_renounced(self):
        self.assertEqual(self.safety.mint_authority, "no")
        self.assertFalse(self.safety.mint_authority_active)
        self.assertFalse(self.safety.freeze_authority_active)

    def test_scores_and_holdings(self):
        self.assertIsInstance(self.safety.gt_score, float)
        self.assertEqual(self.safety.dev_holding_pct, 0.0)
        self.assertEqual(self.safety.is_honeypot, "unknown")

    def test_missing_values_stay_none(self):
        # The captured response has holders.count = null; the parser must
        # keep that as None ("unknown"), not turn it into 0.
        self.assertIsNone(self.safety.holders_count)


if __name__ == "__main__":
    unittest.main()
