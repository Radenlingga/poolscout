"""Transparent scoring engine for new Solana pools.

Every pool receives a score from 0 to 100 plus a list of named risk flags.
The score is the sum of six documented components (see docs/SCORING.md for
the full rule book):

    Liquidity        0-25   depth of the pool (log scale)
    Activity         0-20   unique traders and turnover in the last hour
    Buy/sell balance 0-15   share of buys among last-hour transactions
    Age              0-15   how long the pool has existed
    Momentum         0-10   last-hour price change, extremes are penalised
    Token safety     0-15   mint/freeze authority, honeypot, dev holding

When token safety data has not been fetched yet (stage 1 of the scout),
the safety component is excluded and the other five are scaled up
proportionally, so a stage-1 score and a final score are comparable.

Risk flags are independent of the score: a pool can score well on market
data and still carry a critical flag (for example an active mint
authority). Any critical flag overrides the verdict to "Avoid".

This module is pure: it performs no I/O, and the current time can be
injected, which keeps it fully testable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Severity levels for risk flags, from most to least serious.
CRITICAL = "critical"
HIGH = "high"
MEDIUM = "medium"
INFO = "info"
SEVERITY_ORDER = {CRITICAL: 0, HIGH: 1, MEDIUM: 2, INFO: 3}

MAX_LIQUIDITY = 25.0
MAX_ACTIVITY = 20.0
MAX_BALANCE = 15.0
MAX_AGE = 15.0
MAX_MOMENTUM = 10.0
MAX_SAFETY = 15.0
MAX_WITHOUT_SAFETY = (
    MAX_LIQUIDITY + MAX_ACTIVITY + MAX_BALANCE + MAX_AGE + MAX_MOMENTUM
)  # 85


@dataclass
class RiskFlag:
    code: str
    severity: str
    message: str


@dataclass
class ScoreResult:
    total: float
    components: dict  # component name -> points (float)
    flags: list = field(default_factory=list)
    safety_included: bool = False

    @property
    def risk_level(self):
        """Highest flag severity: Critical, High, or Medium. INFO flags are
        notes only and never raise the level above Low."""
        severities = {f.severity for f in self.flags}
        for level in (CRITICAL, HIGH, MEDIUM):
            if level in severities:
                return level.capitalize()
        return "Low"

    @property
    def verdict(self):
        if any(f.severity == CRITICAL for f in self.flags):
            return "Avoid"
        if self.total >= 75:
            return "Strong candidate"
        if self.total >= 55:
            return "Promising"
        if self.total >= 35:
            return "Speculative"
        return "Weak"


def _clamp(value, low, high):
    return max(low, min(high, value))


def liquidity_points(reserve_usd):
    """0-25 points on a log scale: $1k -> 0, $10k -> 12.5, $100k -> 25."""
    if not reserve_usd or reserve_usd <= 0:
        return 0.0
    fraction = (math.log10(reserve_usd) - 3.0) / 2.0
    return _clamp(fraction, 0.0, 1.0) * MAX_LIQUIDITY


def activity_points(pool):
    """0-20 points from last-hour unique traders (12) and turnover (8)."""
    tx = pool.transactions.get("h1")
    if tx is None:
        return 0.0
    trader_points = min(tx.unique_traders / 40.0, 1.0) * 12.0
    turnover_points = 0.0
    volume_h1 = pool.volume_usd.get("h1")
    if volume_h1 and pool.reserve_usd:
        turnover = volume_h1 / pool.reserve_usd
        turnover_points = min(turnover / 0.5, 1.0) * 8.0
    return trader_points + turnover_points


def balance_points(pool):
    """0-15 points from the buy share of last-hour transactions.

    A buy share of 75% or more earns full points. At exactly 50% the pool
    earns 9 points; below that the points scale linearly down to 0.
    """
    tx = pool.transactions.get("h1")
    if tx is None or tx.total_transactions == 0:
        return 0.0
    ratio = tx.buys / tx.total_transactions
    if ratio >= 0.75:
        return MAX_BALANCE
    if ratio >= 0.5:
        return 9.0 + (ratio - 0.5) / 0.25 * 6.0
    return 9.0 * (ratio / 0.5)


def age_points(pool, now=None):
    """0-15 points from pool age. The sweet spot is 1 to 6 hours: old
    enough to have real activity, young enough to still be early."""
    age = pool.age_minutes(now)
    if age is None:
        return 5.0
    if age < 2:
        return 4.0
    if age < 10:
        return 8.0
    if age < 60:
        return 12.0
    if age < 360:
        return MAX_AGE
    if age < 1440:
        return 11.0
    return 7.0


def momentum_points(pool):
    """0-10 points from the last-hour price change in percent.

    A steady move between -10% and +100% earns full points. Crashes and
    extreme pumps lose points because both usually mean manipulation or
    a move that has already finished.
    """
    change = pool.price_change_pct.get("h1")
    if change is None:
        return 3.0
    if change <= -70:
        return 0.0
    if change <= -30:
        return 3.0
    if change <= -10:
        return 6.0
    if change <= 100:
        return MAX_MOMENTUM
    if change <= 300:
        return 7.0
    if change <= 1000:
        return 4.0
    return 1.0


def safety_points(safety):
    """0-15 points from token safety signals (info endpoint data)."""
    points = 0.0
    if safety.mint_authority is not None and not safety.mint_authority_active:
        points += 5.0
    if safety.freeze_authority is not None and not safety.freeze_authority_active:
        points += 4.0
    if safety.is_honeypot == "no":
        points += 3.0
    elif safety.is_honeypot == "unknown":
        points += 1.0
    if safety.dev_holding_pct is None:
        points += 1.0
    elif safety.dev_holding_pct <= 2.0:
        points += 2.0
    elif safety.dev_holding_pct <= 5.0:
        points += 1.0
    if safety.gt_score is not None and safety.gt_score >= 50:
        points += 1.0
    return points


def collect_flags(pool, safety, now=None):
    """All risk flags that apply to this pool (and token, when known)."""
    flags = []
    age = pool.age_minutes(now)
    tx = pool.transactions.get("h1")
    change = pool.price_change_pct.get("h1")

    if pool.reserve_usd is not None:
        if pool.reserve_usd < 1000:
            flags.append(
                RiskFlag(
                    "MICRO_LIQUIDITY",
                    HIGH,
                    f"Liquidity is only ${pool.reserve_usd:,.0f}; "
                    "slippage will be severe",
                )
            )
        elif pool.reserve_usd < 5000:
            flags.append(
                RiskFlag(
                    "LOW_LIQUIDITY",
                    MEDIUM,
                    f"Liquidity is thin at ${pool.reserve_usd:,.0f}",
                )
            )

    if tx is not None:
        if tx.sells >= 10 and tx.buys > 0 and tx.sells > 2 * tx.buys:
            flags.append(
                RiskFlag(
                    "SELL_PRESSURE",
                    HIGH,
                    f"Sells outnumber buys {tx.sells} to {tx.buys} in the "
                    "last hour",
                )
            )
        if age is not None and age > 15:
            if tx.unique_traders < 5:
                flags.append(
                    RiskFlag(
                        "FEW_TRADERS",
                        MEDIUM,
                        f"Only {tx.unique_traders} unique traders in the "
                        "last hour",
                    )
                )
            if tx.buys == 0:
                flags.append(
                    RiskFlag(
                        "NO_BUYS",
                        MEDIUM,
                        "No buys at all in the last hour",
                    )
                )

    if change is not None:
        if change > 1000:
            flags.append(
                RiskFlag(
                    "EXTREME_PUMP",
                    HIGH,
                    f"Price is up {change:,.0f}% in one hour; "
                    "moves this fast are usually manipulated",
                )
            )
        if change < -80:
            flags.append(
                RiskFlag(
                    "HARD_DUMP",
                    HIGH,
                    f"Price is down {change:,.0f}% in one hour",
                )
            )

    if age is not None and age < 5:
        flags.append(
            RiskFlag(
                "VERY_NEW",
                INFO,
                "Pool is under 5 minutes old; data is still incomplete",
            )
        )

    if safety is not None:
        if safety.is_honeypot == "yes":
            flags.append(
                RiskFlag(
                    "HONEYPOT",
                    CRITICAL,
                    "Token is flagged as a honeypot; selling may be blocked",
                )
            )
        if safety.mint_authority_active:
            flags.append(
                RiskFlag(
                    "MINT_AUTHORITY_ACTIVE",
                    HIGH,
                    "Mint authority is still active; supply can be inflated",
                )
            )
        if safety.freeze_authority_active:
            flags.append(
                RiskFlag(
                    "FREEZE_AUTHORITY_ACTIVE",
                    HIGH,
                    "Freeze authority is still active; wallets can be frozen",
                )
            )
        if safety.dev_holding_pct is not None:
            if safety.dev_holding_pct > 10:
                flags.append(
                    RiskFlag(
                        "DEV_HOLDING_HIGH",
                        HIGH,
                        f"Developer holds {safety.dev_holding_pct:.1f}% of "
                        "the supply",
                    )
                )
            elif safety.dev_holding_pct > 5:
                flags.append(
                    RiskFlag(
                        "DEV_HOLDING_ELEVATED",
                        MEDIUM,
                        f"Developer holds {safety.dev_holding_pct:.1f}% of "
                        "the supply",
                    )
                )
        if not safety.has_website_or_socials:
            flags.append(
                RiskFlag(
                    "NO_PUBLIC_INFO",
                    INFO,
                    "Token has no website, socials, or description on file",
                )
            )

    flags.sort(key=lambda f: SEVERITY_ORDER[f.severity])
    return flags


def score_pool(pool, safety=None, now=None):
    """Score one pool. Pass the token's TokenSafety to include the safety
    component; without it the total is scaled from the remaining 85
    points so both stages stay on the same 0-100 scale."""
    now = now or datetime.now(timezone.utc)
    components = {
        "liquidity": liquidity_points(pool.reserve_usd),
        "activity": activity_points(pool),
        "balance": balance_points(pool),
        "age": age_points(pool, now),
        "momentum": momentum_points(pool),
    }
    raw = sum(components.values())
    if safety is not None:
        components["safety"] = safety_points(safety)
        total = raw + components["safety"]
        included = True
    else:
        total = raw * (100.0 / MAX_WITHOUT_SAFETY)
        included = False
    return ScoreResult(
        total=round(_clamp(total, 0.0, 100.0), 1),
        components=components,
        flags=collect_flags(pool, safety, now),
        safety_included=included,
    )
