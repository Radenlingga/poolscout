"""Plain-text formatting for pool briefs and token due-diligence reports.

All output is plain ASCII text with no markup, so the same string renders
identically in a terminal, in a Telegram message, and in a log file. Every
brief ends with the required attribution line "Data by CoinGecko API".
"""

from __future__ import annotations

from . import scoring

ATTRIBUTION = "Data by CoinGecko API"


def fmt_usd(value):
    """Format a USD amount: $1,625 / $12.34 / $0.0724 / n/a."""
    if value is None:
        return "n/a"
    if value >= 1000:
        return f"${value:,.0f}"
    if value >= 1:
        return f"${value:,.2f}"
    if value == 0:
        return "$0"
    return f"${value:.4g}"


def fmt_price(value):
    """Format a token price, keeping precision for very small prices.

    Small prices are printed as plain decimals (for example $0.00000205),
    never in scientific notation, so briefs stay readable for anyone.
    """
    if value is None:
        return "n/a"
    if value >= 0.01:
        return f"${value:,.6f}".rstrip("0").rstrip(".")
    return f"${value:.10f}".rstrip("0").rstrip(".")


def fmt_pct(value):
    """Format a percent change with an explicit sign: +12.3% / -4.0%."""
    if value is None:
        return "n/a"
    return f"{value:+,.1f}%"


def fmt_age(minutes):
    """Format an age in minutes as '42 min', '2 h 15 min', or '3 d 4 h'."""
    if minutes is None:
        return "unknown"
    minutes = int(minutes)
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 1440:
        return f"{minutes // 60} h {minutes % 60} min"
    return f"{minutes // 1440} d {(minutes % 1440) // 60} h"


def short_address(address, head=4, tail=4):
    """Shorten a long address to '2fD9...4pump' for compact display."""
    if not address or len(address) <= head + tail + 3:
        return address or "n/a"
    return f"{address[:head]}...{address[-tail:]}"


def _component_line(result):
    c = result.components
    safety = (
        f"{c['safety']:.1f}/15" if result.safety_included else "not checked"
    )
    return (
        f"Breakdown: Liquidity {c['liquidity']:.1f}/25 | "
        f"Activity {c['activity']:.1f}/20 | "
        f"Buy-sell {c['balance']:.1f}/15 | "
        f"Age {c['age']:.1f}/15 | "
        f"Momentum {c['momentum']:.1f}/10 | "
        f"Safety {safety}"
    )


def _flag_lines(result):
    if not result.flags:
        return ["Flags: none"]
    lines = ["Flags:"]
    for flag in result.flags:
        lines.append(f"- [{flag.severity.upper()}] {flag.code}: {flag.message}")
    return lines


def format_pool_brief(pool, result, now=None):
    """Format one scored pool as a scout alert brief."""
    tx = pool.transactions.get("h1")
    buys = tx.buys if tx else 0
    sells = tx.sells if tx else 0
    traders = tx.unique_traders if tx else 0
    token_label = pool.base_token_symbol or pool.name or "Unknown token"
    lines = [
        "NEW POOL BRIEF",
        f"Token: {token_label} ({pool.name or 'n/a'}) on {pool.dex_id or 'unknown DEX'}",
        f"Token address: {pool.base_token_address or 'n/a'}",
        f"Pool address: {pool.address}",
        (
            f"Age: {fmt_age(pool.age_minutes(now))} | "
            f"Liquidity: {fmt_usd(pool.reserve_usd)} | "
            f"FDV: {fmt_usd(pool.fdv_usd)}"
        ),
        (
            f"Volume 1h: {fmt_usd(pool.volume_usd.get('h1'))} | "
            f"Buys/Sells 1h: {buys}/{sells} | "
            f"Traders 1h: {traders}"
        ),
        f"Price change 1h: {fmt_pct(pool.price_change_pct.get('h1'))}",
        (
            f"Score: {result.total:.1f}/100 ({result.verdict}) | "
            f"Risk level: {result.risk_level}"
        ),
        _component_line(result),
    ]
    lines.extend(_flag_lines(result))
    lines.append(f"Pool: {pool.geckoterminal_url}")
    if pool.base_token_address:
        lines.append(
            f"Token: https://solscan.io/token/{pool.base_token_address}"
        )
    lines.append(ATTRIBUTION)
    return "\n".join(lines)


def format_token_report(token, pools, safety, result):
    """Format a full due-diligence report for one token.

    ``pools`` is the token's pool list ordered by liquidity; the first
    entry is treated as the main pool and is the one that was scored.
    """
    lines = [
        "TOKEN DUE DILIGENCE",
        f"Name: {token.name or 'unknown'} ({token.symbol or 'n/a'})",
        f"Address: {token.address}",
        (
            f"Price: {fmt_price(token.price_usd)} | "
            f"FDV: {fmt_usd(token.fdv_usd)} | "
            f"Market cap: {fmt_usd(token.market_cap_usd)}"
        ),
        f"Volume 24h: {fmt_usd(token.volume_h24_usd)}",
    ]
    if token.normalized_total_supply:
        lines.append(f"Total supply: {token.normalized_total_supply:,.0f}")
    total_liquidity = sum(p.reserve_usd or 0 for p in pools)
    lines.append(
        f"Liquidity across {len(pools)} pool(s): {fmt_usd(total_liquidity)}"
    )

    if pools:
        main = pools[0]
        tx = main.transactions.get("h1")
        buys = tx.buys if tx else 0
        sells = tx.sells if tx else 0
        lines.extend(
            [
                "",
                f"Main pool: {main.name or 'n/a'} on {main.dex_id or 'unknown DEX'}",
                f"Pool address: {main.address}",
                (
                    f"Age: {fmt_age(main.age_minutes())} | "
                    f"Liquidity: {fmt_usd(main.reserve_usd)} | "
                    f"Volume 1h: {fmt_usd(main.volume_usd.get('h1'))}"
                ),
                (
                    f"Buys/Sells 1h: {buys}/{sells} | "
                    f"Price change 1h: {fmt_pct(main.price_change_pct.get('h1'))} | "
                    f"24h: {fmt_pct(main.price_change_pct.get('h24'))}"
                ),
            ]
        )

    if safety is not None:
        mint = "active" if safety.mint_authority_active else "none (renounced)"
        freeze = (
            "active" if safety.freeze_authority_active else "none (renounced)"
        )
        holders = (
            f"{safety.holders_count:,}" if safety.holders_count else "n/a"
        )
        dev = (
            f"{safety.dev_holding_pct:.1f}%"
            if safety.dev_holding_pct is not None
            else "n/a"
        )
        gt = f"{safety.gt_score:.1f}" if safety.gt_score is not None else "n/a"
        lines.extend(
            [
                "",
                "Safety (CoinGecko token info):",
                f"GT Score: {gt} | Verified: {'yes' if safety.gt_verified else 'no'}",
                f"Mint authority: {mint} | Freeze authority: {freeze}",
                f"Honeypot: {safety.is_honeypot} | Holders: {holders} | "
                f"Developer holding: {dev}",
            ]
        )

    if result is not None:
        lines.extend(
            [
                "",
                (
                    f"Score (main pool): {result.total:.1f}/100 "
                    f"({result.verdict}) | Risk level: {result.risk_level}"
                ),
                _component_line(result),
            ]
        )
        lines.extend(_flag_lines(result))

    lines.append("")
    lines.append(f"Token: {token.solscan_url}")
    if pools:
        lines.append(f"Main pool: {pools[0].geckoterminal_url}")
    lines.append(ATTRIBUTION)
    return "\n".join(lines)
