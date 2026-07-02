"""SQLite storage for ingested Kalshi markets, events, and trades."""

from __future__ import annotations

import json
import sqlite3
from typing import Dict, Iterable, List

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_ticker TEXT PRIMARY KEY,
    series_ticker TEXT,
    title TEXT,
    category TEXT
);

CREATE TABLE IF NOT EXISTS markets (
    ticker TEXT PRIMARY KEY,
    event_ticker TEXT,
    title TEXT,
    category TEXT,
    status TEXT,
    result TEXT,            -- 'yes' | 'no' | '' while unsettled
    open_time TEXT,         -- ISO 8601 UTC
    close_time TEXT,        -- ISO 8601 UTC
    volume INTEGER,
    raw TEXT
);

CREATE TABLE IF NOT EXISTS trades (
    trade_id TEXT PRIMARY KEY,
    ticker TEXT NOT NULL,
    created_time TEXT NOT NULL,  -- ISO 8601 UTC
    taker_side TEXT NOT NULL,    -- 'yes' | 'no'
    count INTEGER NOT NULL,      -- number of contracts
    yes_price INTEGER NOT NULL,  -- cents, 1..99
    no_price INTEGER NOT NULL    -- cents, 1..99
);

CREATE INDEX IF NOT EXISTS idx_trades_ticker ON trades (ticker);
CREATE INDEX IF NOT EXISTS idx_trades_count ON trades (count);
CREATE INDEX IF NOT EXISTS idx_markets_category ON markets (category);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_events(conn: sqlite3.Connection, events: Iterable[Dict]) -> int:
    rows = [
        (
            e.get("event_ticker"),
            e.get("series_ticker"),
            e.get("title"),
            e.get("category"),
        )
        for e in events
    ]
    conn.executemany(
        """INSERT INTO events (event_ticker, series_ticker, title, category)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(event_ticker) DO UPDATE SET
             series_ticker=excluded.series_ticker,
             title=excluded.title,
             category=excluded.category""",
        rows,
    )
    conn.commit()
    return len(rows)


def upsert_markets(conn: sqlite3.Connection, markets: Iterable[Dict]) -> int:
    rows = [
        (
            m.get("ticker"),
            m.get("event_ticker"),
            m.get("title"),
            m.get("category"),
            m.get("status"),
            m.get("result") or "",
            m.get("open_time"),
            m.get("close_time"),
            m.get("volume") or 0,
            json.dumps(m, default=str),
        )
        for m in markets
    ]
    conn.executemany(
        """INSERT INTO markets
             (ticker, event_ticker, title, category, status, result,
              open_time, close_time, volume, raw)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(ticker) DO UPDATE SET
             event_ticker=excluded.event_ticker,
             title=excluded.title,
             category=excluded.category,
             status=excluded.status,
             result=excluded.result,
             open_time=excluded.open_time,
             close_time=excluded.close_time,
             volume=excluded.volume,
             raw=excluded.raw""",
        rows,
    )
    conn.commit()
    return len(rows)


def upsert_trades(conn: sqlite3.Connection, trades: Iterable[Dict]) -> int:
    rows = [
        (
            t.get("trade_id"),
            t.get("ticker"),
            t.get("created_time"),
            t.get("taker_side"),
            t.get("count") or 0,
            t.get("yes_price") or 0,
            t.get("no_price") or 0,
        )
        for t in trades
    ]
    conn.executemany(
        """INSERT INTO trades
             (trade_id, ticker, created_time, taker_side, count, yes_price, no_price)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(trade_id) DO NOTHING""",
        rows,
    )
    conn.commit()
    return len(rows)


def settled_markets(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM markets WHERE result IN ('yes', 'no')"
    ).fetchall()


def trades_for_markets(conn: sqlite3.Connection, tickers: List[str]) -> List[sqlite3.Row]:
    if not tickers:
        return []
    placeholders = ",".join("?" for _ in tickers)
    return conn.execute(
        f"SELECT * FROM trades WHERE ticker IN ({placeholders}) ORDER BY created_time",
        tickers,
    ).fetchall()
