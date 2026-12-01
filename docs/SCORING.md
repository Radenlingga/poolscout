# PoolScout scoring rule book

Every pool PoolScout looks at receives a score from 0 to 100, a verdict, a
risk level, and a list of named risk flags. This document is the complete
rule book. The implementation is `src/poolscout/scoring.py`, and the unit
tests in `tests/test_scoring.py` pin the exact numbers used here, so this
document and the code cannot silently drift apart.

Design principles:

- **Transparent.** Every point comes from a published rule below. There is
  no machine-learning model and no hidden weight.
- **Data-grounded.** Every input is a field returned by the CoinGecko API
  (see the README section "How CoinGecko API is used"). Missing data is
  treated as "unknown" and earns no points; it is never silently treated
  as a good value.
- **Flags are independent of the score.** A pool can score well on market
  data and still be dangerous (for example an active mint authority). The
  score measures market quality; the flags measure specific dangers. Any
  critical flag overrides the verdict to "Avoid".

## Score components

| Component | Max points | Input (CoinGecko API field) |
| --- | --- | --- |
| Liquidity | 25 | Pool `reserve_in_usd` |
| Activity | 20 | Last-hour `transactions` and `volume_usd` |
| Buy/sell balance | 15 | Last-hour buy and sell counts |
| Age | 15 | Pool `pool_created_at` |
| Momentum | 10 | Last-hour `price_change_percentage` |
| Token safety | 15 | Token info endpoint (see below) |

### Liquidity (0-25)

Logarithmic scale, because the difference between $1k and $10k of
liquidity matters far more than the difference between $1M and $10M:

```
points = clamp((log10(reserve_usd) - 3) / 2, 0, 1) * 25
```

| Reserve | Points |
| --- | --- |
| $1,000 or less (or unknown) | 0 |
| $3,162 | 6.25 |
| $10,000 | 12.5 |
| $31,623 | 18.75 |
| $100,000 or more | 25 |

### Activity (0-20)

Two parts, both from the last hour:

- Unique traders: `min(unique_traders / 40, 1) * 12`. Forty or more
  distinct traders in an hour earns the full 12 points.
- Turnover: `min((volume_h1 / reserve) / 0.5, 1) * 8`. An hourly volume
  equal to half the pool's liquidity earns the full 8 points.

### Buy/sell balance (0-15)

Let `ratio = buys / (buys + sells)` over the last hour:

| Buy ratio | Points |
| --- | --- |
| 75% or more | 15 |
| 50% to 75% | 9 rising linearly to 15 |
| Below 50% | 9 scaled down linearly to 0 |
| No transactions | 0 |

A balanced or buy-leaning pool is healthy. A sell-dominated pool is not
penalised to zero by this component alone, because the SELL_PRESSURE flag
(below) carries the explicit warning.

### Age (0-15)

| Pool age | Points | Reasoning |
| --- | --- | --- |
| Under 2 minutes | 4 | Too raw; the first data is unreliable |
| 2-10 minutes | 8 | Very early, little confirmation |
| 10-60 minutes | 12 | Early with some activity history |
| 1-6 hours | 15 | Sweet spot: confirmed activity, still early |
| 6-24 hours | 11 | Established, less "new pool" upside |
| Over 24 hours | 7 | No longer new |
| Unknown | 5 | Neutral |

### Momentum (0-10)

Last-hour price change in percent:

| Change | Points |
| --- | --- |
| -70% or worse | 0 |
| -70% to -30% | 3 |
| -30% to -10% | 6 |
| -10% to +100% | 10 |
| +100% to +300% | 7 |
| +300% to +1000% | 4 |
| Over +1000% | 1 |
| No data | 3 |

Steady movement earns full points. Crashes lose points, and extreme pumps
lose points too: a token up 50x in an hour is usually manipulated, and the
move is already over for anyone reading the brief.

### Token safety (0-15)

From the CoinGecko token info endpoint. This component is only included
when the data was actually fetched (stage 2 of the scout, and always in
due-diligence reports):

| Signal | Points |
| --- | --- |
| Mint authority does not exist (renounced) | +5 |
| Freeze authority does not exist (renounced) | +4 |
| Honeypot check: "no" | +3 |
| Honeypot check: "unknown" | +1 |
| Developer holding 2% or less | +2 |
| Developer holding 2-5% | +1 |
| Developer holding unknown | +1 |
| GeckoTerminal score (gt_score) 50 or higher | +1 |

An active authority or a "yes" honeypot earns 0 for that line. A safety
field the API did not return earns 0 for that line (except the two
"unknown" cases listed above, which earn a small neutral credit).

### When safety data is missing

Stage 1 of the scout scores pools on market data alone to keep API usage
low. In that case the five market components (85 points maximum) are
scaled by 100/85, so a stage-1 score and a final score share the same
0-100 scale and the same verdict bands. The brief's breakdown line shows
"Safety: not checked" for such pools.

## Verdicts and risk levels

Verdict, from the total score:

| Total | Verdict |
| --- | --- |
| 75-100 | Strong candidate |
| 55-74 | Promising |
| 35-54 | Speculative |
| 0-34 | Weak |
| Any, with a critical flag | Avoid (override) |

Risk level is the highest severity among the pool's flags: Critical,
High, or Medium. If a pool has no flags, or only INFO flags, its risk
level is Low.

## Risk flags

| Code | Severity | Trigger |
| --- | --- | --- |
| HONEYPOT | Critical | Token info says the token is a honeypot |
| MICRO_LIQUIDITY | High | Liquidity under $1,000 |
| SELL_PRESSURE | High | At least 10 sells in the last hour and sells exceed 2x buys |
| HARD_DUMP | High | Price down more than 80% in the last hour |
| EXTREME_PUMP | High | Price up more than 1000% in the last hour |
| MINT_AUTHORITY_ACTIVE | High | Token mint authority still exists |
| FREEZE_AUTHORITY_ACTIVE | High | Token freeze authority still exists |
| DEV_HOLDING_HIGH | High | Developer holds more than 10% of supply |
| LOW_LIQUIDITY | Medium | Liquidity between $1,000 and $5,000 |
| FEW_TRADERS | Medium | Fewer than 5 unique traders in the last hour (pool older than 15 minutes) |
| NO_BUYS | Medium | Zero buys in the last hour (pool older than 15 minutes) |
| DEV_HOLDING_ELEVATED | Medium | Developer holds 5-10% of supply |
| VERY_NEW | Info | Pool is under 5 minutes old; data still incomplete |
| NO_PUBLIC_INFO | Info | Token has no website, socials, or description on file |

## Worked example

A pool with $150,000 liquidity, $90,000 volume in the last hour, 60
unique traders, 90 buys against 30 sells, age 3 hours, +25% in the last
hour, and a token with renounced authorities, no honeypot flag, 1%
developer holding, and a GT score of 60 earns:

- Liquidity 25.0, Activity 20.0, Buy/sell 15.0, Age 15.0, Momentum 10.0,
  Safety 15.0
- Total 100.0, verdict "Strong candidate", risk level Low, no flags.

This exact case is asserted in `tests/test_scoring.py`. Real captured
briefs, with messier numbers, are in `docs/sample-output.md`.

## What the score is not

The score is a screening tool for research, not financial advice and not
a prediction. New Solana pools are extremely risky as a class; most lose
most of their value. PoolScout's job is to make the first five minutes of
due diligence fast and consistent, and to make its reasoning inspectable.

Data by CoinGecko API
