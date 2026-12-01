# PoolScout

**A Solana new-pool scout agent powered by the CoinGecko API.**

Hundreds of new liquidity pools are created on Solana every hour, and
almost all of them are worthless or dangerous. PoolScout watches the new
pools as they appear, scores each one from 0 to 100 with a fully
transparent rule set, attaches named risk flags (thin liquidity, sell
pressure, active mint authority, honeypot, and more), and sends a short
brief for the strongest candidates to Telegram or to your terminal. It
also answers due-diligence requests for any Solana token address with a
full report: market data, pool data, token safety signals, score, and
flags.

Every number in every brief comes from the CoinGecko API and is shown
with its reasoning. There is no hidden model: the complete scoring rule
book is published in [docs/SCORING.md](docs/SCORING.md), and real
captured output is in [docs/sample-output.md](docs/sample-output.md).

PoolScout is a research tool. Scores are not financial advice.

## Features

- **New-pool watch**: polls the newest Solana pools and scores every one
  it has not seen before.
- **Transparent scoring**: six documented components (liquidity,
  activity, buy/sell balance, age, momentum, token safety) sum to a
  0-100 score with a verdict and a risk level.
- **Risk flags**: 14 named flags with severities, from INFO notes to a
  CRITICAL honeypot flag that overrides the verdict to "Avoid".
- **Two-stage enrichment**: pools are first scored on market data alone;
  only the best candidates spend an extra API call on token safety data.
  This keeps the agent inside free-tier rate limits.
- **Due-diligence reports**: one command or one Telegram message returns
  a full report for any Solana token address.
- **Telegram bot**: subscribe a chat, receive alert briefs automatically,
  and use `/token <address>`, `/latest`, `/stop`, `/help`.
- **Terminal mode**: the same briefs print to stdout, so anyone can run
  the agent with no Telegram account and no API key.
- **Zero dependencies**: pure Python 3 standard library. Clone and run.

## Architecture

```
CoinGecko API (on-chain endpoints)
        |
        v
coingecko_client.py   HTTP client: rate limiting, retries with backoff,
        |             gzip, short in-memory cache
        v
models.py             Parses JSON:API payloads into Pool / Token /
        |             TokenSafety dataclasses
        v
scoring.py            Pure scoring engine: components, flags, verdicts
        |
        v
scout.py              Poll cycles (two-stage), seen-pool state,
        |             due-diligence assembly
        v
brief.py              Plain-text brief and report formatting
        |
        +--> cli.py           brief / token / watch commands
        +--> telegram_bot.py  Bot API long polling + alert watcher
```

The scoring engine performs no I/O and takes the current time as a
parameter, which makes the whole rule set unit-testable with fixed
inputs. The tests use real API responses captured from the live API as
fixtures.

## Quick start

Requirements: Python 3.10 or newer. Nothing to install.

```bash
git clone <this-repo-url> poolscout
cd poolscout
python run.py brief
```

That single command runs one poll cycle against live data and prints
briefs for the best new pools. On the very first run it can take about a
minute because the public API is rate-limited (see below).

## Setup, step by step

1. Clone the repository and enter it:

   ```bash
   git clone <this-repo-url> poolscout
   cd poolscout
   ```

2. (Recommended) Create your configuration file from the example:

   ```bash
   cp .env.example .env
   ```

   The defaults work with no key at all. To use your own CoinGecko API
   key, put it in `.env` as `COINGECKO_API_KEY` and set
   `COINGECKO_API_PLAN` to match your plan (`analyst` for the free
   hackathon key, `pro`, or `demo`). Never commit a filled-in `.env`;
   it is already listed in `.gitignore`.

3. Run a one-off scout cycle:

   ```bash
   python run.py brief                 # default alert threshold (55)
   python run.py brief --min-score 0   # see every scored pool
   ```

4. Get a due-diligence report for any Solana token:

   ```bash
   python run.py token DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263
   ```

5. Watch continuously in the terminal:

   ```bash
   python run.py watch                 # cycles every 5 minutes
   python run.py watch --cycles 1      # a single cycle, then exit
   ```

6. Or run the Telegram bot (next section).

If you prefer an installed command, `pip install -e .` provides the
`poolscout` command with the same subcommands, and
`python -m poolscout ...` works with `PYTHONPATH=src`.

## Telegram bot setup

1. Talk to [@BotFather](https://t.me/BotFather) on Telegram, create a
   bot, and copy its token.
2. Put the token in `.env` as `TELEGRAM_BOT_TOKEN`.
3. Start the bot:

   ```bash
   python run.py bot
   ```

4. In Telegram, open your bot and send `/start`. The chat is subscribed
   and receives a brief for every new pool that passes the threshold.
   Send `/token <address>` for a due-diligence report, `/latest` to
   repeat the latest briefs, and `/stop` to unsubscribe.

## How CoinGecko API is used

CoinGecko's on-chain API is PoolScout's only data source and the core of
the product. The agent calls four endpoints, all under
`/networks/solana/...`:

| Endpoint | Used for |
| --- | --- |
| `GET /networks/solana/new_pools` | The watch feed: newest pools with price, liquidity, volume, transactions, and price change per window |
| `GET /networks/solana/tokens/{address}` | Token market data for due diligence: price, FDV, market cap, supply, top pools |
| `GET /networks/solana/tokens/{address}/info` | Token safety signals: GT score, mint and freeze authority, honeypot flag, holder count, developer holding, websites and socials |
| `GET /networks/solana/tokens/{address}/pools` | The token's pools ordered by liquidity; the first is scored as the main pool |

Three ways to reach the same API, chosen automatically from the
configuration:

- **Analyst or Pro key** (`COINGECKO_API_KEY` set, plan `analyst` or
  `pro`): `https://pro-api.coingecko.com/api/v3/onchain` with the
  `x-cg-pro-api-key` header. This is the intended mode; hackathon
  builders receive a free Analyst key.
- **Demo key** (plan `demo`): `https://api.coingecko.com/api/v3/onchain`
  with the `x-cg-demo-api-key` header.
- **No key**: the public GeckoTerminal API at
  `https://api.geckoterminal.com/api/v2`, which serves the same on-chain
  data model without authentication at a lower rate limit.

The client protects the quota in three ways: a minimum interval between
requests (2.1 seconds without a key, which stays under the public limit
of about 30 calls per minute; 0.25 seconds with a key), retries with
exponential backoff on HTTP 429 and 5xx responses (honouring
`Retry-After`), and a 5-minute in-memory cache. Responses are requested
gzip-compressed. All briefs and reports carry the attribution line
"Data by CoinGecko API".

## How Solana is used

PoolScout is built entirely on Solana on-chain data:

- The watch feed is the stream of newly created **Solana** liquidity
  pools across Solana DEXes (pump.fun, Raydium, Meteora, Orca, and
  others), identified by their Solana pool and token mint addresses.
- Due diligence takes a **Solana token mint address** (base58) as input
  and evaluates that token's Solana pools and safety signals.
- Briefs link to the pool on GeckoTerminal and to the token on Solscan,
  a Solana explorer, so every claim in a brief can be verified on-chain
  in one click.

No Solana program deployment is required for this design; the Solana
integration is the live on-chain pool and token data itself, read
through the CoinGecko API.

## Scoring in one paragraph

Liquidity (25) rewards depth on a log scale. Activity (20) rewards
unique traders and turnover in the last hour. Buy/sell balance (15)
rewards buy-leaning order flow. Age (15) peaks at 1-6 hours: confirmed
but still early. Momentum (10) rewards steady moves and penalises both
crashes and extreme pumps. Token safety (15) rewards renounced mint and
freeze authorities, a clean honeypot check, low developer holding, and a
decent GT score. Flags are computed independently and any critical flag
overrides the verdict to "Avoid". The full rule book, with every band
and threshold, is [docs/SCORING.md](docs/SCORING.md).

## Sample output and screenshots

PoolScout's interfaces are the terminal and Telegram, so its output is
text by design. [docs/sample-output.md](docs/sample-output.md) contains
real, unedited terminal output captured from the live API: a
due-diligence report and a scout brief, with the exact commands that
produced them. The screenshots below are renders of the same real
captured output; token names, scores, and figures are whatever the live
API returned at capture time, so yours will differ. The Telegram bot
delivers exactly this text; its message format is identical to the
terminal output.

One scout cycle (`python3 run.py brief --limit 3`):

![Terminal screenshot of one PoolScout brief for a new Solana pool](docs/images/terminal-brief.png)

Token due diligence (`python3 run.py token <address>`):

![Terminal screenshot of a PoolScout token due-diligence report](docs/images/terminal-token.png)

Watch mode, one cycle with two briefs (`python3 run.py watch --cycles 1`):

![Terminal screenshot of PoolScout watch mode producing two briefs](docs/images/terminal-watch.png)

The test suite passing (`PYTHONPATH=src:tests python3 -m unittest discover -s tests`):

![Terminal screenshot of the PoolScout test suite passing](docs/images/terminal-tests.png)

A short recorded demo of the same session is in
[docs/demo.mp4](docs/demo.mp4), with the raw terminal recording in
[docs/demo.cast](docs/demo.cast) (asciinema format) and the narration
script in [docs/DEMO-SCRIPT.md](docs/DEMO-SCRIPT.md).

## Running the tests

The test suite uses only the Python standard library (`unittest`) and
real API responses stored as fixtures under `tests/fixtures/`, so it
runs offline:

```bash
PYTHONPATH=src:tests python -m unittest discover -s tests -v
```

It covers response parsing, every scoring band and flag, brief
formatting (including the guarantee that output is plain ASCII with the
attribution line), and the client's endpoint selection, API-key headers,
retry, and cache behaviour. 47 tests, all passing.

## Configuration reference

All settings come from environment variables or a local `.env` file
(real environment variables win). See `.env.example` for the annotated
list.

| Variable | Default | Meaning |
| --- | --- | --- |
| `COINGECKO_API_KEY` | empty | CoinGecko API key; empty means public mode |
| `COINGECKO_API_PLAN` | `analyst` | `analyst` / `pro` use the Pro API host; `demo` uses the standard host |
| `TELEGRAM_BOT_TOKEN` | empty | Required only for `bot` mode |
| `POLL_INTERVAL_SECONDS` | 300 | Seconds between poll cycles |
| `MIN_SCORE_TO_ALERT` | 55 | Minimum final score for an alert brief |
| `MAX_ALERTS_PER_CYCLE` | 5 | Maximum briefs sent per cycle |
| `MAX_ENRICH_PER_CYCLE` | 8 | Maximum token-safety lookups per cycle |
| `STATE_FILE` | `data/state.json` | Seen pools and subscribers store |
| `REQUEST_MIN_INTERVAL_SECONDS` | 2.1 / 0.25 | Minimum seconds between API requests (default depends on key) |

## Project structure

```
.
|-- README.md
|-- LICENSE
|-- run.py                  Convenience entry point (no install needed)
|-- pyproject.toml          Package metadata for pip install -e .
|-- .env.example            Annotated configuration template
|-- src/poolscout/
|   |-- cli.py              Command-line interface
|   |-- config.py           Environment and .env loading
|   |-- coingecko_client.py CoinGecko API client
|   |-- models.py           Data models and response parsers
|   |-- scoring.py          Scoring engine and risk flags
|   |-- scout.py            Poll cycles and persistent state
|   |-- brief.py            Brief and report formatting
|   `-- telegram_bot.py     Telegram bot (Bot API long polling)
|-- tests/
|   |-- fixtures/           Real API responses captured live
|   |-- test_parsing.py
|   |-- test_scoring.py
|   |-- test_brief.py
|   `-- test_client.py
`-- docs/
    |-- SCORING.md          Complete scoring rule book
    `-- sample-output.md    Real captured output
```

## Limitations and honest notes

- New Solana pools are extremely risky as a class. PoolScout screens and
  explains; it does not predict, and a high score is not a
  recommendation to buy anything.
- Token safety data is not available for every token (the info endpoint
  returns nulls for some fields on brand-new tokens). PoolScout shows
  "n/a" or "not checked" instead of guessing.
- In public (no-key) mode the shared rate limit means a poll cycle takes
  longer and very fresh pools may be scored before their safety data
  exists. The Analyst key removes most of this.
- The Telegram bot uses long polling for simplicity; it is designed for
  a single operator running one instance.

## License

MIT. See [LICENSE](LICENSE).

Data by CoinGecko API
