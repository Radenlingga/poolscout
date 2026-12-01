"""Tests for the CoinGecko client: endpoint selection, retries, caching.

Network access is replaced with a fake ``urlopen`` so the tests are fast
and deterministic. The fake replays the real captured fixture payload.
"""

import io
import json
import os
import unittest
import urllib.error
from unittest import mock

from poolscout import coingecko_client
from poolscout.coingecko_client import CoinGeckoClient
from test_parsing import load_fixture


class FakeResponse:
    headers = {}

    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def make_client(**kwargs):
    kwargs.setdefault("min_interval", 0)
    kwargs.setdefault("sleeper", lambda seconds: None)
    return CoinGeckoClient(**kwargs)


class TestEndpointSelection(unittest.TestCase):
    def test_no_key_uses_public_geckoterminal(self):
        client = make_client()
        self.assertEqual(client.base_url, coingecko_client.PUBLIC_BASE_URL)

    def test_demo_key_uses_coingecko_api(self):
        client = make_client(api_key="CG-TEST", plan="demo")
        self.assertEqual(client.base_url, coingecko_client.DEMO_BASE_URL)

    def test_analyst_key_uses_pro_api(self):
        client = make_client(api_key="CG-TEST", plan="analyst")
        self.assertEqual(client.base_url, coingecko_client.PRO_BASE_URL)

    def test_pro_key_uses_pro_api(self):
        client = make_client(api_key="CG-TEST", plan="pro")
        self.assertEqual(client.base_url, coingecko_client.PRO_BASE_URL)


class TestRetryAndCache(unittest.TestCase):
    def test_retries_on_429_then_succeeds(self):
        payload = load_fixture("new_pools_solana.json")
        calls = []

        def fake_urlopen(request, timeout=None):
            calls.append(request.full_url)
            if len(calls) == 1:
                raise urllib.error.HTTPError(
                    request.full_url, 429, "Too Many Requests", None, None
                )
            return FakeResponse(payload)

        client = make_client(max_retries=3)
        with mock.patch.object(
            coingecko_client.urllib.request, "urlopen", fake_urlopen
        ):
            pools = client.get_new_pools()
        self.assertEqual(len(pools), 20)
        self.assertEqual(len(calls), 2)
        self.assertIn("/networks/solana/new_pools", calls[0])

    def test_second_identical_call_uses_cache(self):
        payload = load_fixture("token_xyz.json")
        calls = []

        def fake_urlopen(request, timeout=None):
            calls.append(request.full_url)
            return FakeResponse(payload)

        client = make_client()
        with mock.patch.object(
            coingecko_client.urllib.request, "urlopen", fake_urlopen
        ):
            client.get_token("SomeToken111111111111111111111111111111111")
            client.get_token("SomeToken111111111111111111111111111111111")
        self.assertEqual(len(calls), 1)

    def test_non_retryable_error_raises(self):
        def fake_urlopen(request, timeout=None):
            raise urllib.error.HTTPError(
                request.full_url, 404, "Not Found", None, None
            )

        client = make_client(max_retries=3)
        with mock.patch.object(
            coingecko_client.urllib.request, "urlopen", fake_urlopen
        ):
            with self.assertRaises(coingecko_client.ApiError) as ctx:
                client.get_token("MissingToken111111111111111111111111111")
        self.assertEqual(ctx.exception.status, 404)

    def test_request_carries_demo_key_header(self):
        seen = {}

        def fake_urlopen(request, timeout=None):
            seen.update(dict(request.header_items()))
            return FakeResponse(load_fixture("token_xyz.json"))

        client = make_client(api_key="CG-SECRET-TEST", plan="demo")
        with mock.patch.object(
            coingecko_client.urllib.request, "urlopen", fake_urlopen
        ):
            client.get_token("SomeToken111111111111111111111111111111111")
        lowered = {k.lower(): v for k, v in seen.items()}
        self.assertEqual(lowered.get("x-cg-demo-api-key"), "CG-SECRET-TEST")

    def test_request_carries_pro_key_header_for_analyst_plan(self):
        seen = {}

        def fake_urlopen(request, timeout=None):
            seen.update(dict(request.header_items()))
            return FakeResponse(load_fixture("token_xyz.json"))

        client = make_client(api_key="CG-SECRET-TEST", plan="analyst")
        with mock.patch.object(
            coingecko_client.urllib.request, "urlopen", fake_urlopen
        ):
            client.get_token("SomeToken111111111111111111111111111111111")
        lowered = {k.lower(): v for k, v in seen.items()}
        self.assertEqual(lowered.get("x-cg-pro-api-key"), "CG-SECRET-TEST")
        self.assertNotIn("x-cg-demo-api-key", lowered)


if __name__ == "__main__":
    unittest.main()
