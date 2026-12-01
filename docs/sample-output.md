# Sample output (real, captured live)

Everything below is unedited terminal output captured on 2026-12-01 at
about 21:30 UTC from live CoinGecko API data (Analyst plan key, Pro API
host). No values were typed by hand, mocked, or edited. Token and pool
names, prices, and scores are whatever the API returned at capture time;
the same commands run later will show different pools and numbers.

## 1. Due-diligence report for one token

Command:

```
python run.py token 2fD9umio2APZ1Upq6jLwssERaUZSNJgHVcDSpxa4pump
```

Output:

```
TOKEN DUE DILIGENCE
Name: xyz (XYZ)
Address: 2fD9umio2APZ1Upq6jLwssERaUZSNJgHVcDSpxa4pump
Price: $0.0000020538 | FDV: $2,054 | Market cap: n/a
Volume 24h: $4.61
Total supply: 1,000,000,000
Liquidity across 1 pool(s): $1,631

Main pool: XYZ / SOL on pump-fun
Pool address: EnRS9t8kHGdVNF2vDa1GxqxF8ZYQGpHKtKYwgDyT56Fz
Age: 9 min | Liquidity: $1,631 | Volume 1h: $4.61
Buys/Sells 1h: 4/2 | Price change 1h: +0.3% | 24h: +0.3%

Safety (CoinGecko token info):
GT Score: 19.7 | Verified: no
Mint authority: none (renounced) | Freeze authority: none (renounced)
Honeypot: unknown | Holders: n/a | Developer holding: 0.0%

Score (main pool): 46.9/100 (Speculative) | Risk level: Medium
Breakdown: Liquidity 2.7/25 | Activity 1.2/20 | Buy-sell 13.0/15 | Age 8.0/15 | Momentum 10.0/10 | Safety 12.0/15
Flags:
- [MEDIUM] LOW_LIQUIDITY: Liquidity is thin at $1,631
- [INFO] NO_PUBLIC_INFO: Token has no website, socials, or description on file

Token: https://solscan.io/token/2fD9umio2APZ1Upq6jLwssERaUZSNJgHVcDSpxa4pump
Main pool: https://www.geckoterminal.com/solana/pools/EnRS9t8kHGdVNF2vDa1GxqxF8ZYQGpHKtKYwgDyT56Fz
Data by CoinGecko API
```

## 2. One scout cycle with the default alert threshold

Command (the `--limit 3` cap is the only change from the defaults;
`MIN_SCORE_TO_ALERT` stayed at 55):

```
python run.py brief --limit 3
```

One pool passed the threshold in this cycle. Output:

```
NEW POOL BRIEF
Token: STONKER (STONKER / SOL) on pumpswap
Token address: 5fcorHDN4HMnr3tY61F4gZxEkYMGMGALSre1Dfdqmckd
Pool address: D1zDJBL6H4k5UjQP9S3rNmZG4EDZz63tZDqNoPhx357U
Age: 0 min | Liquidity: $15,213 | FDV: $43,458
Volume 1h: $9,020 | Buys/Sells 1h: 51/29 | Traders 1h: 49
Price change 1h: +4.7%
Score: 73.1/100 (Promising) | Risk level: Low
Breakdown: Liquidity 14.8/25 | Activity 20.0/20 | Buy-sell 12.3/15 | Age 4.0/15 | Momentum 10.0/10 | Safety 12.0/15
Flags:
- [INFO] VERY_NEW: Pool is under 5 minutes old; data is still incomplete
- [INFO] NO_PUBLIC_INFO: Token has no website, socials, or description on file
Pool: https://www.geckoterminal.com/solana/pools/D1zDJBL6H4k5UjQP9S3rNmZG4EDZz63tZDqNoPhx357U
Token: https://solscan.io/token/5fcorHDN4HMnr3tY61F4gZxEkYMGMGALSre1Dfdqmckd
Data by CoinGecko API
```

## 3. What a Telegram subscriber sees

In bot mode the exact same brief text is delivered as a Telegram message
(one message per brief), and the due-diligence report above is the reply
to the `/token <address>` command. The text is plain ASCII with no
markup, so it renders identically in the terminal and in Telegram.

Data by CoinGecko API
