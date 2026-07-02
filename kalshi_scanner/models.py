"""Shared dataclasses for the analysis pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional


def parse_time(value: str) -> datetime:
    """Parse an ISO 8601 timestamp (Kalshi uses e.g. 2024-11-05T23:59:00Z)."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass
class Bet:
    """One taker trade on a settled market, evaluated against the outcome."""

    trade_id: str
    ticker: str
    event_ticker: str
    market_title: str
    category: str
    taker_side: str          # 'yes' | 'no'
    count: int               # contracts
    price_cents: int         # what the taker paid per contract, in cents
    created_time: datetime
    close_time: Optional[datetime]
    result: str              # 'yes' | 'no'

    @property
    def won(self) -> bool:
        return self.taker_side == self.result

    @property
    def implied_prob(self) -> float:
        """Market-implied probability the taker's side wins, at trade time."""
        return min(max(self.price_cents / 100.0, 0.01), 0.99)

    @property
    def stake_dollars(self) -> float:
        return self.count * self.price_cents / 100.0

    @property
    def profit_dollars(self) -> float:
        """Realized profit: contracts pay $1 when correct, $0 otherwise."""
        if self.won:
            return self.count * (100 - self.price_cents) / 100.0
        return -self.stake_dollars

    @property
    def hours_before_close(self) -> Optional[float]:
        if self.close_time is None:
            return None
        delta = self.close_time - self.created_time
        return delta.total_seconds() / 3600.0


@dataclass
class Cluster:
    """Trades fingerprinted as likely coming from the same actor."""

    cluster_id: str
    signature: str           # human-readable description of the fingerprint
    bets: List[Bet] = field(default_factory=list)

    @property
    def n_bets(self) -> int:
        return len(self.bets)

    @property
    def n_wins(self) -> int:
        return sum(1 for b in self.bets if b.won)

    @property
    def n_events(self) -> int:
        return len({b.event_ticker for b in self.bets})

    @property
    def total_profit(self) -> float:
        return sum(b.profit_dollars for b in self.bets)

    @property
    def total_stake(self) -> float:
        return sum(b.stake_dollars for b in self.bets)


@dataclass
class ClusterScore:
    cluster: Cluster
    joint_win_prob: float        # chance of winning ALL the won bets by luck
    tail_prob: float             # chance of >= observed wins across all bets
    avg_hours_before_close: Optional[float]
    proximity_score: float       # 0..1, higher = trades closer to resolution
    suspicion_score: float       # 0..100 composite
