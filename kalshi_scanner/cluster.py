"""Group anonymized trades into likely same-actor clusters.

Kalshi's public trade tape carries no account identifiers, so true
account-level attribution is impossible from public data. Instead, trades are
fingerprinted behaviorally: an actor who repeatedly buys the same unusual
number of contracts (e.g. exactly 137) across different markets within a
bounded time window leaves a recognizable trail. Common round lots (1, 5, 10,
100, ...) are shared by thousands of traders and are ignored.

This is a heuristic. Clusters are leads for human review, not proof that the
trades share an owner.
"""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Dict, List, Optional

from .categories import is_real_world_event
from .models import Bet, Cluster, parse_time

# Round lots too common to identify anyone.
COMMON_COUNTS = {1, 2, 3, 4, 5, 10, 15, 20, 25, 30, 40, 50, 75, 100,
                 150, 200, 250, 300, 400, 500, 750, 1000, 2000, 2500, 5000, 10000}

DEFAULT_MAX_COUNT_SHARE = 0.02   # a size used in >2% of all trades is not identifying
DEFAULT_WINDOW_DAYS = 30         # trades further apart than this are split into separate clusters
DEFAULT_MIN_MARKETS = 3          # a pattern needs at least this many distinct markets
DEFAULT_MIN_EVENTS = 2           # ... spanning at least this many distinct events


def load_bets(
    conn: sqlite3.Connection,
    real_world_only: bool = True,
) -> List[Bet]:
    """Build Bet objects for every taker trade on a settled market."""
    rows = conn.execute(
        """SELECT t.trade_id, t.ticker, t.created_time, t.taker_side, t.count,
                  t.yes_price, t.no_price,
                  m.event_ticker, m.title, m.category, m.result, m.close_time
           FROM trades t
           JOIN markets m ON m.ticker = t.ticker
           WHERE m.result IN ('yes', 'no')"""
    ).fetchall()

    bets: List[Bet] = []
    for r in rows:
        if real_world_only and not is_real_world_event(r["title"], r["category"]):
            continue
        price = r["yes_price"] if r["taker_side"] == "yes" else r["no_price"]
        if not (1 <= price <= 99) or r["count"] <= 0:
            continue
        bets.append(
            Bet(
                trade_id=r["trade_id"],
                ticker=r["ticker"],
                event_ticker=r["event_ticker"] or r["ticker"],
                market_title=r["title"] or r["ticker"],
                category=r["category"] or "",
                taker_side=r["taker_side"],
                count=r["count"],
                price_cents=price,
                created_time=parse_time(r["created_time"]),
                close_time=parse_time(r["close_time"]) if r["close_time"] else None,
                result=r["result"],
            )
        )
    return bets


def _identifying_counts(
    bets: List[Bet], max_count_share: float
) -> Dict[int, float]:
    """Contract sizes rare enough to plausibly identify a single actor.

    Returns {count: share_of_all_trades} for sizes that are not common round
    lots and are used in at most ``max_count_share`` of trades.
    """
    freq = Counter(b.count for b in bets)
    total = sum(freq.values()) or 1
    out: Dict[int, float] = {}
    for count, n in freq.items():
        if count in COMMON_COUNTS:
            continue
        share = n / total
        if share <= max_count_share:
            out[count] = share
    return out


def build_clusters(
    bets: List[Bet],
    max_count_share: float = DEFAULT_MAX_COUNT_SHARE,
    window_days: int = DEFAULT_WINDOW_DAYS,
    min_markets: int = DEFAULT_MIN_MARKETS,
    min_events: int = DEFAULT_MIN_EVENTS,
) -> List[Cluster]:
    """Fingerprint bets into likely same-actor clusters.

    Bets sharing an identifying contract size are sorted by time and split
    whenever the gap between consecutive bets exceeds ``window_days``. Each
    resulting run must span enough distinct markets and events to count as a
    cross-market pattern (a burst of trades inside one market is one bet on
    one outcome, not a pattern).
    """
    identifying = _identifying_counts(bets, max_count_share)

    by_count: Dict[int, List[Bet]] = defaultdict(list)
    for b in bets:
        if b.count in identifying:
            by_count[b.count].append(b)

    clusters: List[Cluster] = []
    window = timedelta(days=window_days)
    for count, group in sorted(by_count.items()):
        group.sort(key=lambda b: b.created_time)
        run: List[Bet] = []
        runs: List[List[Bet]] = []
        for b in group:
            if run and b.created_time - run[-1].created_time > window:
                runs.append(run)
                run = []
            run.append(b)
        if run:
            runs.append(run)

        for i, r in enumerate(runs):
            markets = {b.ticker for b in r}
            events = {b.event_ticker for b in r}
            if len(markets) < min_markets or len(events) < min_events:
                continue
            start = r[0].created_time.date().isoformat()
            end = r[-1].created_time.date().isoformat()
            clusters.append(
                Cluster(
                    cluster_id=f"lot{count}-{i}",
                    signature=(
                        f"{count}-contract lots "
                        f"({start} to {end}, share {identifying[count]:.3%} of tape)"
                    ),
                    bets=r,
                )
            )
    return clusters
