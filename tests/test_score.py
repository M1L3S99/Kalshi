import itertools
import math
from datetime import datetime, timedelta, timezone

from kalshi_scanner.models import Bet, Cluster
from kalshi_scanner.score import (
    joint_win_prob,
    poisson_binomial_tail,
    proximity_score,
    score_cluster,
)


def brute_force_tail(probs, k):
    """P(X >= k) by enumerating every outcome."""
    total = 0.0
    for outcome in itertools.product([0, 1], repeat=len(probs)):
        if sum(outcome) >= k:
            p = 1.0
            for won, prob in zip(outcome, probs):
                p *= prob if won else (1 - prob)
            total += p
    return total


def make_bet(won=True, price=10, count=137, hours_before_close=6.0, ticker="M1",
             event="E1", trade_id="t1"):
    close = datetime(2026, 3, 1, tzinfo=timezone.utc)
    side = "yes" if won else "no"
    return Bet(
        trade_id=trade_id,
        ticker=ticker,
        event_ticker=event,
        market_title=f"Market {ticker}",
        category="Politics",
        taker_side=side,
        count=count,
        price_cents=price,
        created_time=close - timedelta(hours=hours_before_close),
        close_time=close,
        result="yes",  # side 'yes' wins, side 'no' loses
    )


class TestPoissonBinomial:
    def test_matches_brute_force(self):
        probs = [0.1, 0.25, 0.5, 0.8, 0.05]
        for k in range(len(probs) + 1):
            assert math.isclose(
                poisson_binomial_tail(probs, k),
                brute_force_tail(probs, k),
                rel_tol=1e-12,
            )

    def test_edges(self):
        assert poisson_binomial_tail([0.3, 0.3], 0) == 1.0
        assert poisson_binomial_tail([0.3, 0.3], 3) == 0.0
        assert math.isclose(poisson_binomial_tail([0.2], 1), 0.2)


class TestClusterScoring:
    def test_joint_prob_multiplies_won_bets(self):
        bets = [
            make_bet(won=True, price=10, trade_id="a", ticker="M1", event="E1"),
            make_bet(won=True, price=20, trade_id="b", ticker="M2", event="E2"),
            make_bet(won=False, price=50, trade_id="c", ticker="M3", event="E3"),
        ]
        c = Cluster(cluster_id="x", signature="s", bets=bets)
        assert math.isclose(joint_win_prob(c), 0.10 * 0.20, rel_tol=1e-9)

    def test_proximity_higher_when_closer(self):
        near = Cluster("n", "s", [make_bet(hours_before_close=1.0)])
        far = Cluster("f", "s", [make_bet(hours_before_close=100.0)])
        assert proximity_score(near) > proximity_score(far)

    def test_long_shot_streak_outscores_favorites(self):
        long_shots = Cluster(
            "ls", "s",
            [make_bet(price=10, trade_id=f"a{i}", ticker=f"M{i}", event=f"E{i}")
             for i in range(5)],
        )
        favorites = Cluster(
            "fav", "s",
            [make_bet(price=90, trade_id=f"b{i}", ticker=f"M{i}", event=f"E{i}")
             for i in range(5)],
        )
        assert (
            score_cluster(long_shots).suspicion_score
            > score_cluster(favorites).suspicion_score
        )

    def test_losses_reduce_score(self):
        all_wins = Cluster(
            "w", "s",
            [make_bet(price=10, trade_id=f"a{i}", ticker=f"M{i}", event=f"E{i}")
             for i in range(4)],
        )
        with_losses = Cluster(
            "l", "s",
            [make_bet(price=10, trade_id=f"a{i}", ticker=f"M{i}", event=f"E{i}")
             for i in range(4)]
            + [make_bet(won=False, price=10, trade_id=f"x{i}", ticker=f"N{i}",
                        event=f"F{i}") for i in range(4)],
        )
        assert (
            score_cluster(all_wins).suspicion_score
            > score_cluster(with_losses).suspicion_score
        )
