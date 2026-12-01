# PoolScout demo video script

Target length: under 3 minutes. All footage is a real terminal session
running against the live CoinGecko API; nothing is mocked. The raw
recording of the session used for this script is `docs/demo.cast`
(asciinema format), and a rendered video is `docs/demo.mp4`.
No emoji anywhere, on screen or in narration.

## Scene 0 - Title card (0:00-0:08)

On screen:

    PoolScout
    A Solana new-pool scout agent, powered by the CoinGecko API.
    Long Tail Hackathon - AI Agents track.

Narration:
"PoolScout is an agent that watches brand-new Solana liquidity pools,
scores each one with a transparent rulebook, and briefs you before you
risk anything. All market and safety data comes from the CoinGecko API."

## Scene 1 - One scout cycle (0:08-0:45)

Command typed:

    python3 run.py brief --limit 3

Narration while output appears:
"One command runs a full scout cycle. PoolScout pulls the newest
Solana pools from CoinGecko, scores the market data first, then spends
extra API calls only on the best candidates to fetch token safety
data. Each pool that clears the threshold becomes a brief: liquidity,
volume, buy and sell balance, a score out of 100, a risk level, and
named risk flags such as VERY_NEW. Every number is printed in plain
text, identical in the terminal and in Telegram."

Point at: the Score line, the Breakdown line, the Flags list, and the
"Data by CoinGecko API" attribution at the end of the brief.

## Scene 2 - Token due diligence (0:45-1:25)

Command typed (address copied from the brief in Scene 1):

    python3 run.py token <token-address>

Narration:
"Hand the agent any token address and it writes a due-diligence
report: price, supply, liquidity across pools, and the safety section
from CoinGecko token info - mint and freeze authority, honeypot
status, developer holding. The main pool is scored with the same
rulebook, so a token cannot look good in the brief and bad here."

Point at: the Safety section, then the Score and Breakdown lines.

## Scene 3 - Watch mode (1:25-1:55)

Command typed:

    python3 run.py watch --cycles 1

Narration:
"In watch mode the agent repeats the cycle on an interval and keeps
going even if one cycle fails. The same briefs can be pushed to
Telegram subscribers; the bot answers /token with the same report you
just saw. One cycle is shown here so the video stays short."

Point at: the cycle header line with the timestamp and brief count.

## Scene 4 - Tests (1:55-2:20)

Command typed:

    PYTHONPATH=src:tests python3 -m unittest discover -s tests

Narration:
"The scoring rules are pinned by 47 automated tests that run on real
captured API responses, so the numbers in the briefs cannot drift
silently. The suite runs offline and finishes in a fraction of a
second."

Point at: "Ran 47 tests" and "OK".

## Scene 5 - Closing card (2:20-2:40)

On screen:

    PoolScout
    Transparent scores: 6 components, 14 named risk flags.
    Full rulebook: docs/SCORING.md
    Data by CoinGecko API.

Narration:
"PoolScout: new Solana pools, scored in the open, briefed in plain
text. The full scoring rulebook ships in the repository. Data by
CoinGecko API."

## Production notes

- Record at 120x40 terminal size so every line fits without wrapping.
- If a live cycle returns no brief (quiet market minute), lower the
  threshold for the recording with `--min-score 50` and say so in the
  narration; never stage or edit output numbers.
- Trim only dead air (API wait time) between scenes; keep at most
  3 minutes total.
- Upload the final video (YouTube, Loom, or X) and link it from the
  Superteam submission and the README.
