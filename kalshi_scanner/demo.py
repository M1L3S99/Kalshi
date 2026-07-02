"""Synthetic data generator: builds a demo database with planted patterns.

Useful for trying the pipeline without network access and as an end-to-end
check that the scanner recovers a known planted actor.
"""

from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from . import db

CATEGORIES = ["Politics", "World", "Economics"]

MARKET_TITLES = [
    ("ELEC-{i}", "Will candidate {i} win the {state} election?", "Politics"),
    ("WAR-{i}", "Will a ceasefire be declared in region {i} this month?", "World"),
    ("STRIKE-{i}", "Will the union strike at company {i} end this week?", "Economics"),
    ("COUP-{i}", "Will the government of country {i} survive the vote?", "World"),
    ("FED-{i}", "Will the Fed announce a rate cut at meeting {i}?", "Economics"),
]

STATES = ["Ohio", "Georgia", "Arizona", "Nevada", "Michigan"]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate(
    conn: sqlite3.Connection,
    n_markets: int = 40,
    background_trades_per_market: int = 120,
    insider_lot: int = 137,
    insider_n_bets: int = 6,
    seed: int = 7,
) -> Dict[str, int]:
    """Populate ``conn`` with synthetic markets/trades plus one planted actor.

    The planted actor always trades ``insider_lot`` contracts, buys the side
    that goes on to win at long-shot prices, and does so within hours of the
    market closing — exactly the pattern the scanner looks for.
    """
    rng = random.Random(seed)
    t0 = datetime(2026, 1, 5, tzinfo=timezone.utc)

    events: List[Dict] = []
    markets: List[Dict] = []
    trades: List[Dict] = []
    trade_seq = 0

    def add_trade(ticker: str, when: datetime, side: str, count: int, yes_price: int):
        nonlocal trade_seq
        trade_seq += 1
        trades.append(
            {
                "trade_id": f"T{trade_seq:07d}",
                "ticker": ticker,
                "created_time": _iso(when),
                "taker_side": side,
                "count": count,
                "yes_price": yes_price,
                "no_price": 100 - yes_price,
            }
        )

    for i in range(n_markets):
        tmpl_ticker, tmpl_title, category = MARKET_TITLES[i % len(MARKET_TITLES)]
        ticker = tmpl_ticker.format(i=i)
        event_ticker = f"EV-{ticker}"
        title = tmpl_title.format(i=i, state=STATES[i % len(STATES)])
        open_time = t0 + timedelta(days=rng.randint(0, 60))
        close_time = open_time + timedelta(days=rng.randint(7, 30))
        result = rng.choice(["yes", "no"])

        events.append(
            {
                "event_ticker": event_ticker,
                "series_ticker": ticker.split("-")[0],
                "title": title,
                "category": category,
            }
        )
        markets.append(
            {
                "ticker": ticker,
                "event_ticker": event_ticker,
                "title": title,
                "category": category,
                "status": "settled",
                "result": result,
                "open_time": _iso(open_time),
                "close_time": _iso(close_time),
                "volume": background_trades_per_market,
            }
        )

        # Background flow: mostly round lots, random sides/prices/times.
        lifetime_s = (close_time - open_time).total_seconds()
        for _ in range(background_trades_per_market):
            when = open_time + timedelta(seconds=rng.uniform(0, lifetime_s))
            side = rng.choice(["yes", "no"])
            yes_price = rng.randint(5, 95)
            count = rng.choice([1, 5, 10, 25, 50, 100, 100, 250, 500])
            # a sprinkle of odd sizes so the insider lot is not the only non-round one
            if rng.random() < 0.05:
                count = rng.randint(6, 400)
            add_trade(ticker, when, side, count, yes_price)

    # Planted actor: long-shot winners near the close, fixed unusual lot size.
    insider_markets = rng.sample(markets, insider_n_bets)
    for m in insider_markets:
        close_time = datetime.fromisoformat(m["close_time"].replace("Z", "+00:00"))
        when = close_time - timedelta(hours=rng.uniform(1, 12))
        winning_side = m["result"]
        long_shot = rng.randint(8, 25)  # cents paid for the eventual winner
        yes_price = long_shot if winning_side == "yes" else 100 - long_shot
        add_trade(m["ticker"], when, winning_side, insider_lot, yes_price)

    db.upsert_events(conn, events)
    db.upsert_markets(conn, markets)
    db.upsert_trades(conn, trades)
    return {
        "events": len(events),
        "markets": len(markets),
        "trades": len(trades),
        "planted_bets": insider_n_bets,
        "planted_lot": insider_lot,
    }
