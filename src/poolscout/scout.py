"""The scout: poll cycle logic and persistent state.

One poll cycle works in two stages, which keeps API usage low:

Stage 1 - fetch the newest Solana pools and score them on market data
          alone (85 points scaled to 100). Pools already seen in earlier
          cycles are skipped.
Stage 2 - take the best stage-1 candidates (at most
          ``max_enrich_per_cycle``) and enrich them with token safety data
          from the CoinGecko token info endpoint, then compute the final
          score. Only final scores at or above ``min_score_to_alert``
          become alert briefs.

State (seen pool addresses and Telegram subscribers) is kept in a small
JSON file so restarts do not re-send old pools.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

from . import brief as brief_mod
from . import scoring

TOKEN_ADDRESS_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def is_valid_token_address(value):
    """True when a string looks like a Solana base58 address."""
    return bool(value) and bool(TOKEN_ADDRESS_RE.match(value.strip()))


class State:
    """JSON-backed store for seen pools and bot subscribers."""

    def __init__(self, path):
        self.path = path
        self.seen_pools = {}  # pool address -> unix timestamp first seen
        self.subscribers = []  # Telegram chat ids
        self.load()

    def load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            self.seen_pools = raw.get("seen_pools") or {}
            self.subscribers = raw.get("subscribers") or []
        except (OSError, json.JSONDecodeError):
            # A corrupt state file must never crash the scout; start fresh.
            self.seen_pools = {}
            self.subscribers = []

    def save(self):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        tmp_path = self.path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "seen_pools": self.seen_pools,
                    "subscribers": self.subscribers,
                },
                handle,
                indent=1,
            )
        os.replace(tmp_path, self.path)

    def mark_seen(self, pool_address):
        self.seen_pools[pool_address] = datetime.now(timezone.utc).timestamp()

    def is_seen(self, pool_address):
        return pool_address in self.seen_pools

    def subscribe(self, chat_id):
        if chat_id not in self.subscribers:
            self.subscribers.append(chat_id)
            self.save()

    def unsubscribe(self, chat_id):
        if chat_id in self.subscribers:
            self.subscribers.remove(chat_id)
            self.save()


class Scout:
    """Runs poll cycles against a CoinGecko client."""

    def __init__(self, client, settings, state=None):
        self.client = client
        self.settings = settings
        self.state = state or State(settings.state_file)
        self.last_briefs = []  # brief texts from the most recent cycle

    def run_cycle(self, now=None):
        """Run one poll cycle. Returns a list of alert brief strings."""
        now = now or datetime.now(timezone.utc)
        pools = self.client.get_new_pools(page=1)
        fresh = [p for p in pools if not self.state.is_seen(p.address)]
        for pool in fresh:
            self.state.mark_seen(pool.address)
        self.state.save()

        stage1 = []
        for pool in fresh:
            result = scoring.score_pool(pool, safety=None, now=now)
            stage1.append((result.total, pool))
        stage1.sort(key=lambda item: item[0], reverse=True)

        briefs = []
        enriched = 0
        for _, pool in stage1:
            if len(briefs) >= self.settings.max_alerts_per_cycle:
                break
            if enriched >= self.settings.max_enrich_per_cycle:
                break
            safety = None
            if pool.base_token_address:
                enriched += 1
                try:
                    safety = self.client.get_token_safety(pool.base_token_address)
                except Exception:
                    # Safety data is an enhancement; a failed lookup must
                    # not kill the cycle. The pool is scored without it.
                    safety = None
            result = scoring.score_pool(pool, safety=safety, now=now)
            if result.total >= self.settings.min_score_to_alert:
                briefs.append(brief_mod.format_pool_brief(pool, result, now=now))

        self.last_briefs = briefs
        return briefs

    def token_report(self, token_address):
        """Build a due-diligence report string for one token address."""
        token = self.client.get_token(token_address)
        pools = self.client.get_token_pools(token_address)
        safety = None
        try:
            safety = self.client.get_token_safety(token_address)
        except Exception:
            safety = None
        result = None
        if pools:
            result = scoring.score_pool(pools[0], safety=safety)
        return brief_mod.format_token_report(token, pools, safety, result)
