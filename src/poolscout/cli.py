"""Command-line interface for PoolScout.

Subcommands:

    brief            Run one poll cycle and print alert briefs to the
                     terminal. This is the fastest way to see the agent
                     work, with no Telegram account needed.
    token <address>  Print a due-diligence report for one Solana token.
    watch            Run poll cycles in a loop and print briefs as they
                     appear. Use --cycles 1 for a single cycle.
    bot              Run the Telegram bot (requires TELEGRAM_BOT_TOKEN).

Settings come from the environment or a local .env file; see .env.example.
"""

from __future__ import annotations

import argparse
import sys
import time

from .coingecko_client import CoinGeckoClient
from .config import Settings
from .scout import Scout, is_valid_token_address


def _build_scout(settings):
    client = CoinGeckoClient(
        api_key=settings.coingecko_api_key,
        plan=settings.coingecko_api_plan,
        min_interval=settings.request_min_interval,
    )
    return Scout(client, settings)


def _print_briefs(briefs):
    if not briefs:
        print(
            "No new pool passed the alert threshold in this cycle. "
            "Lower MIN_SCORE_TO_ALERT to see more pools."
        )
        return
    for text in briefs:
        print(text)
        print("=" * 60)


def cmd_brief(args, settings):
    scout = _build_scout(settings)
    if args.min_score is not None:
        settings.min_score_to_alert = args.min_score
    if args.limit is not None:
        settings.max_alerts_per_cycle = args.limit
    try:
        briefs = scout.run_cycle()
    except Exception as exc:
        print(
            f"Error: the poll cycle failed (the CoinGecko API may be "
            f"rate-limiting or unreachable). Details: {exc}",
            file=sys.stderr,
        )
        return 1
    _print_briefs(briefs)
    return 0


def cmd_token(args, settings):
    if not is_valid_token_address(args.address):
        print(
            f"Error: '{args.address}' does not look like a Solana token "
            "address.",
            file=sys.stderr,
        )
        return 2
    scout = _build_scout(settings)
    try:
        print(scout.token_report(args.address.strip()))
    except Exception as exc:
        print(f"Error: could not build the report: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_watch(args, settings):
    if args.min_score is not None:
        settings.min_score_to_alert = args.min_score
    if args.limit is not None:
        settings.max_alerts_per_cycle = args.limit
    scout = _build_scout(settings)
    interval = args.interval if args.interval is not None else settings.poll_interval_seconds
    cycles_done = 0
    try:
        while args.cycles == 0 or cycles_done < args.cycles:
            stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
            try:
                briefs = scout.run_cycle()
                print(f"[{stamp}] Cycle {cycles_done + 1}: {len(briefs)} brief(s)")
                _print_briefs(briefs)
            except Exception as exc:
                # A failed cycle (rate limit, network) must not kill a
                # long-running watch; report it and move on.
                print(f"[{stamp}] Cycle {cycles_done + 1} failed: {exc}")
            cycles_done += 1
            if args.cycles == 0 or cycles_done < args.cycles:
                time.sleep(interval)
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


def cmd_bot(args, settings):
    if not settings.telegram_bot_token:
        print(
            "Error: TELEGRAM_BOT_TOKEN is not set. Create a bot with "
            "@BotFather on Telegram and put the token in .env (see "
            ".env.example).",
            file=sys.stderr,
        )
        return 2
    from .telegram_bot import TelegramBot

    scout = _build_scout(settings)
    bot = TelegramBot(
        settings.telegram_bot_token,
        scout,
        poll_interval_seconds=settings.poll_interval_seconds,
    )
    bot.run()
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="poolscout",
        description=(
            "PoolScout: a Solana new-pool scout agent powered by the "
            "CoinGecko API."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_brief = sub.add_parser(
        "brief", help="Run one poll cycle and print alert briefs."
    )
    p_brief.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="Alert threshold 0-100 (default: MIN_SCORE_TO_ALERT or 55).",
    )
    p_brief.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum briefs to print (default: MAX_ALERTS_PER_CYCLE or 5).",
    )
    p_brief.set_defaults(func=cmd_brief)

    p_token = sub.add_parser(
        "token", help="Print a due-diligence report for one token."
    )
    p_token.add_argument("address", help="Solana token address (base58).")
    p_token.set_defaults(func=cmd_token)

    p_watch = sub.add_parser(
        "watch", help="Run poll cycles in a loop and print briefs."
    )
    p_watch.add_argument(
        "--cycles",
        type=int,
        default=0,
        help="Number of cycles to run; 0 means run forever.",
    )
    p_watch.add_argument(
        "--interval",
        type=int,
        default=None,
        help="Seconds between cycles (default: POLL_INTERVAL_SECONDS).",
    )
    p_watch.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="Alert threshold 0-100 (default: MIN_SCORE_TO_ALERT or 55).",
    )
    p_watch.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum briefs per cycle (default: MAX_ALERTS_PER_CYCLE or 5).",
    )
    p_watch.set_defaults(func=cmd_watch)

    p_bot = sub.add_parser("bot", help="Run the Telegram bot.")
    p_bot.set_defaults(func=cmd_bot)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = Settings.from_env()
    return args.func(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
