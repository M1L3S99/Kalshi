"""Score clusters: how unlikely is this run of wins, and how close to the event?

Each bet has a market-implied win probability at trade time (the price paid).
For a cluster we compute:

- joint_win_prob: probability of winning every bet the cluster won, if each
  bet were an independent draw at its implied probability.
- tail_prob: Poisson-binomial P(wins >= observed) across ALL the cluster's
  bets, which also accounts for losses -- an actor who wins 9 of 10 long
  shots is still extraordinary.
- proximity_score: how close trades were placed to market close (a proxy for
  the real-world event resolving), on average.
- suspicion_score: 0-100 composite of statistical unlikelihood, proximity,
  event diversity, and profit.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence

from .models import Cluster, ClusterScore

# Proximity half-life: a trade 24h before close scores 0.5, 48h scores 0.25.
PROXIMITY_HALF_LIFE_HOURS = 24.0

# Cap the joint-probability computation to the most improbable wins so one
# enormous cluster of near-certain bets can't drown the signal.
MAX_JOINT_TERMS = 25


def poisson_binomial_tail(probs: Sequence[float], k: int) -> float:
    """Exact P(X >= k) where X = sum of independent Bernoulli(p_i).

    Dynamic program over the distribution of the number of successes;
    O(n^2), fine for cluster-sized n.
    """
    n = len(probs)
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    dist = [1.0] + [0.0] * n  # dist[j] = P(X == j) so far
    for p in probs:
        for j in range(n, 0, -1):
            dist[j] = dist[j] * (1 - p) + dist[j - 1] * p
        dist[0] *= 1 - p
    return min(max(math.fsum(dist[k:]), 0.0), 1.0)


def joint_win_prob(cluster: Cluster) -> float:
    """P(winning all won bets by luck), using the most improbable wins."""
    won_probs = sorted(b.implied_prob for b in cluster.bets if b.won)
    won_probs = won_probs[:MAX_JOINT_TERMS]
    if not won_probs:
        return 1.0
    return math.exp(math.fsum(math.log(p) for p in won_probs))


def proximity_score(cluster: Cluster) -> float:
    """Mean of exp2(-hours_before_close / half_life) over bets, 0..1."""
    scores = []
    for b in cluster.bets:
        h = b.hours_before_close
        if h is None:
            continue
        h = max(h, 0.0)
        scores.append(2.0 ** (-h / PROXIMITY_HALF_LIFE_HOURS))
    if not scores:
        return 0.0
    return sum(scores) / len(scores)


def avg_hours_before_close(cluster: Cluster) -> Optional[float]:
    hours = [b.hours_before_close for b in cluster.bets if b.hours_before_close is not None]
    if not hours:
        return None
    return sum(max(h, 0.0) for h in hours) / len(hours)


def suspicion_score(
    tail_p: float,
    proximity: float,
    n_events: int,
    profit: float,
) -> float:
    """Composite 0-100.

    - statistical unlikelihood (up to 50 pts): -log10(tail_p), saturating at
      p = 1e-10;
    - proximity to resolution (up to 25 pts);
    - breadth across distinct events (up to 15 pts, saturating at 6 events);
    - profit scale (up to 10 pts, log-scaled, saturating at $100k).
    """
    unlikelihood = min(-math.log10(max(tail_p, 1e-300)), 10.0) / 10.0
    breadth = min(n_events, 6) / 6.0
    profit_pts = 0.0
    if profit > 0:
        profit_pts = min(math.log10(1 + profit) / 5.0, 1.0)
    score = 50 * unlikelihood + 25 * proximity + 15 * breadth + 10 * profit_pts
    return round(min(score, 100.0), 1)


def score_cluster(cluster: Cluster) -> ClusterScore:
    probs = [b.implied_prob for b in cluster.bets]
    tail_p = poisson_binomial_tail(probs, cluster.n_wins)
    prox = proximity_score(cluster)
    return ClusterScore(
        cluster=cluster,
        joint_win_prob=joint_win_prob(cluster),
        tail_prob=tail_p,
        avg_hours_before_close=avg_hours_before_close(cluster),
        proximity_score=prox,
        suspicion_score=suspicion_score(
            tail_p, prox, cluster.n_events, cluster.total_profit
        ),
    )


def score_clusters(
    clusters: List[Cluster],
    min_suspicion: float = 0.0,
) -> List[ClusterScore]:
    scored = [score_cluster(c) for c in clusters]
    scored = [s for s in scored if s.suspicion_score >= min_suspicion]
    scored.sort(key=lambda s: s.suspicion_score, reverse=True)
    return scored
