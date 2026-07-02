# kalshi-scanner

Scans Kalshi's public trade tape for **patterns of repeated, well-timed,
long-shot wins across multiple markets** tied to real-world events (wars,
strikes, elections, geopolitics, macro announcements) — the kind of trail an
account trading on foreknowledge might leave.

## What it can and cannot see

Kalshi's public API anonymizes the trade tape: every trade has a ticker, time,
side, size, and price — **but no account identifier**. True account-level
attribution is only possible for Kalshi and its regulator (CFTC).

So instead of tracking accounts, the scanner reconstructs *likely* same-actor
clusters with behavioral fingerprinting:

- **Recurring unusual lot sizes.** A trader who repeatedly buys exactly 137
  contracts leaves a recognizable trail; common round lots (1, 10, 100, 500…)
  and any size used in more than ~2% of the tape are ignored.
- **Bounded time windows.** Trades with the same fingerprint more than 30 days
  apart are split into separate clusters.
- **Cross-market requirement.** A cluster must span ≥3 markets and ≥2 distinct
  events — one repeated bet on a single outcome is not a pattern.

Flagged clusters are **leads for human review, not proof** that the trades
share an owner or that anyone had inside information.

## How likelihood is calculated

Each bet's price at trade time is the market-implied probability its side
wins (e.g. buying YES at 12¢ ⇒ 12% implied). For each cluster:

- **P(luck)** — the exact Poisson-binomial probability of getting *at least*
  the observed number of wins across all the cluster's bets if every bet were
  fairly priced. This also accounts for losses (9 wins out of 10 long shots
  is still extraordinary).
- **Joint P(win)** — the product of implied probabilities of the bets the
  cluster actually won.
- **Proximity** — how close bets were placed to market close (proxy for the
  real-world event resolving), with a 24-hour half-life.
- **Suspicion score (0–100)** — composite: statistical unlikelihood (50 pts),
  proximity to resolution (25 pts), breadth across distinct events (15 pts),
  and realized profit (10 pts).

## Install

```bash
pip install -e ".[dev]"
```

## Usage

```bash
# Try it immediately with synthetic data (no network needed) — generates a
# fake tape with one planted "insider" and shows the scanner catching it:
kalshi-scanner demo --out demo_report.html

# Real data: download settled real-world-event markets from the last 90 days
# plus their full trade tapes (uses only the public, unauthenticated API):
kalshi-scanner ingest --db kalshi.db --days 90

# Analyze what was ingested and write an HTML report:
kalshi-scanner analyze --db kalshi.db --out report.html

# Or both in one step:
kalshi-scanner scan --db kalshi.db --days 90 --out report.html
```

Useful knobs (see `--help` on each subcommand):

| flag | meaning | default |
|---|---|---|
| `--days` | look-back window for settled markets | 90 |
| `--min-markets` / `--min-events` | minimum breadth for a cluster | 3 / 2 |
| `--window-days` | max gap between a cluster's trades | 30 |
| `--max-count-share` | lot sizes above this share of the tape are ignored | 0.02 |
| `--min-suspicion` | report threshold (0–100) | 40 |
| `--all-categories` | include sports/entertainment/crypto markets too | off |

The event filter keeps markets whose Kalshi category is Politics, World, or
Economics, or whose title matches news keywords (war, ceasefire, strike,
election, coup, tariff, shutdown, …) — see `kalshi_scanner/categories.py`.

## Reports

The console shows a ranked table; `--out report.html` writes a full report
with every cluster's bets: market, side, size, price paid, implied
probability, time before close, outcome, and profit.

## Tests

```bash
python -m pytest
```

Covers the Poisson-binomial math against brute-force enumeration, the
clustering heuristics, and an end-to-end run where the demo generator plants
an actor and the pipeline must recover it.

## Caveats

- Prices are taken as fair probabilities; thin markets have noisy prices, so
  favor clusters with many bets over ones with few.
- The taker side of a trade is what the tape shows; makers are invisible.
- An actor varying their lot size defeats the fingerprint. Absence of a flag
  is not evidence of absence.
- Market close time is used as the event-resolution proxy; for markets that
  settle long after the news lands, proximity is understated.
