"""Pull settled real-world-event markets and their trade tapes into SQLite."""

from __future__ import annotations

import logging
import sqlite3
import time
from typing import Dict, Optional

from .api import KalshiPublicClient
from .categories import is_real_world_event
from . import db
from .models import parse_time

log = logging.getLogger(__name__)


def ingest(
    conn: sqlite3.Connection,
    client: Optional[KalshiPublicClient] = None,
    days: int = 90,
    max_markets: Optional[int] = None,
    real_world_only: bool = True,
) -> Dict[str, int]:
    """Download settled markets closed in the last ``days`` days plus their trades.

    Returns counts: {"events": ..., "markets": ..., "trades": ...}.
    """
    client = client or KalshiPublicClient()
    now = int(time.time())
    min_close_ts = now - days * 86400

    # Event categories, needed because markets don't always carry one.
    log.info("Fetching events for category lookup...")
    event_category: Dict[str, Dict] = {}
    n_events = 0
    for event in client.iter_events():
        event_category[event.get("event_ticker", "")] = event
        n_events += 1
    db.upsert_events(conn, event_category.values())

    log.info("Fetching settled markets closed in the last %d days...", days)
    kept = []
    for market in client.iter_markets(
        status="settled", min_close_ts=min_close_ts, max_close_ts=now
    ):
        event = event_category.get(market.get("event_ticker", ""), {})
        category = market.get("category") or event.get("category") or ""
        market["category"] = category
        title = market.get("title") or ""
        if real_world_only and not is_real_world_event(title, category):
            continue
        if market.get("result") not in ("yes", "no"):
            continue
        kept.append(market)
        if max_markets is not None and len(kept) >= max_markets:
            break
    db.upsert_markets(conn, kept)
    log.info("Kept %d settled real-world-event markets", len(kept))

    n_trades = 0
    for i, market in enumerate(kept, 1):
        ticker = market["ticker"]
        open_ts = None
        if market.get("open_time"):
            open_ts = int(parse_time(market["open_time"]).timestamp())
        batch = []
        for trade in client.iter_trades(ticker=ticker, min_ts=open_ts):
            batch.append(trade)
            if len(batch) >= 5000:
                n_trades += db.upsert_trades(conn, batch)
                batch = []
        if batch:
            n_trades += db.upsert_trades(conn, batch)
        if i % 25 == 0:
            log.info("Trades: %d/%d markets done (%d trades)", i, len(kept), n_trades)

    return {"events": n_events, "markets": len(kept), "trades": n_trades}
