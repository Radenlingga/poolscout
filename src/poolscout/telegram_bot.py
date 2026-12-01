"""Telegram bot interface for PoolScout.

Implemented directly on the Telegram Bot API with the Python standard
library (long polling via getUpdates), so the bot needs no third-party
packages. Commands:

    /start   subscribe this chat and show the introduction
    /help    list the commands
    /token <address>   due-diligence report for one Solana token
    /latest  repeat the briefs from the most recent poll cycle
    /stop    unsubscribe this chat from new-pool alerts

A background thread runs scout poll cycles and sends every new alert
brief to all subscribed chats.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request

from .scout import is_valid_token_address

API_ROOT = "https://api.telegram.org"
MAX_MESSAGE_LEN = 3900  # Telegram's hard limit is 4096; keep a margin.

INTRO = (
    "PoolScout watches newly created Solana liquidity pools using the "
    "CoinGecko API. Every pool is scored from 0 to 100 for liquidity, "
    "activity, buy/sell balance, age, momentum, and token safety, and "
    "risk flags are attached. This chat is now subscribed to alerts for "
    "the strongest new pools.\n"
    "\n"
    "Commands:\n"
    "/token <address> - due-diligence report for a Solana token\n"
    "/latest - briefs from the most recent check\n"
    "/stop - unsubscribe from alerts\n"
    "/help - this help\n"
    "\n"
    "Scores are research information, not financial advice.\n"
    "Data by CoinGecko API"
)

HELP = (
    "PoolScout commands:\n"
    "/token <address> - due-diligence report for a Solana token\n"
    "/latest - briefs from the most recent check\n"
    "/stop - unsubscribe from alerts\n"
    "/help - this help\n"
    "\n"
    "Data by CoinGecko API"
)


class TelegramBot:
    """Long-polling Telegram bot wired to a Scout instance."""

    def __init__(self, token, scout, poll_interval_seconds=300):
        self._api = f"{API_ROOT}/bot{token}"
        self.scout = scout
        self.poll_interval = poll_interval_seconds
        self._offset = 0
        self._stop = threading.Event()

    # -- Telegram API primitives ------------------------------------------

    def _call(self, method, params=None):
        url = f"{self._api}/{method}"
        data = None
        if params:
            data = urllib.parse.urlencode(params).encode("utf-8")
        request = urllib.request.Request(url, data=data)
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    def send_message(self, chat_id, text):
        """Send a plain-text message, split if it exceeds the limit."""
        chunks = [
            text[i : i + MAX_MESSAGE_LEN]
            for i in range(0, len(text), MAX_MESSAGE_LEN)
        ] or [""]
        for chunk in chunks:
            self._call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": chunk,
                    "disable_web_page_preview": "true",
                },
            )

    # -- Scout watcher thread ----------------------------------------------

    def _watch_loop(self):
        while not self._stop.is_set():
            try:
                briefs = self.scout.run_cycle()
                for chat_id in list(self.scout.state.subscribers):
                    for text in briefs:
                        self.send_message(chat_id, text)
            except Exception as exc:  # keep the bot alive on API errors
                print(f"[poolscout] poll cycle failed: {exc}")
            self._stop.wait(self.poll_interval)

    # -- Command handling ----------------------------------------------------

    def _handle_message(self, message):
        chat_id = (message.get("chat") or {}).get("id")
        text = (message.get("text") or "").strip()
        if chat_id is None or not text.startswith("/"):
            return
        parts = text.split()
        command = parts[0].split("@")[0].lower()

        if command == "/start":
            self.scout.state.subscribe(chat_id)
            self.send_message(chat_id, INTRO)
        elif command == "/help":
            self.send_message(chat_id, HELP)
        elif command == "/stop":
            self.scout.state.unsubscribe(chat_id)
            self.send_message(
                chat_id,
                "Unsubscribed. You will no longer receive new-pool alerts. "
                "Send /start to subscribe again.",
            )
        elif command == "/latest":
            if self.scout.last_briefs:
                for text_out in self.scout.last_briefs:
                    self.send_message(chat_id, text_out)
            else:
                self.send_message(
                    chat_id,
                    "No alert briefs yet. Briefs appear after a poll cycle "
                    "finds a new pool that passes the score threshold.",
                )
        elif command == "/token":
            if len(parts) < 2 or not is_valid_token_address(parts[1]):
                self.send_message(
                    chat_id,
                    "Usage: /token <Solana token address>\n"
                    "Example: /token So11111111111111111111111111111111111111112",
                )
                return
            try:
                report = self.scout.token_report(parts[1].strip())
            except Exception as exc:
                report = (
                    "Could not build the report. The token may not exist "
                    f"on Solana or the API is busy. Details: {exc}"
                )
            self.send_message(chat_id, report)
        else:
            self.send_message(
                chat_id, "Unknown command. Send /help for the command list."
            )

    # -- Main loop -------------------------------------------------------------

    def run(self):
        """Run the bot: watcher thread plus the update polling loop."""
        watcher = threading.Thread(target=self._watch_loop, daemon=True)
        watcher.start()
        print("[poolscout] Telegram bot is running. Press Ctrl+C to stop.")
        try:
            while not self._stop.is_set():
                try:
                    result = self._call(
                        "getUpdates",
                        {"offset": self._offset, "timeout": 30},
                    )
                    for update in result.get("result", []):
                        self._offset = update["update_id"] + 1
                        message = update.get("message") or {}
                        if message:
                            self._handle_message(message)
                except Exception as exc:
                    print(f"[poolscout] update polling failed: {exc}")
                    time.sleep(5)
        except KeyboardInterrupt:
            self._stop.set()
            print("[poolscout] Stopped.")
