from datetime import datetime, timedelta, timezone

from kalshi_scanner.cluster import build_clusters, _identifying_counts
from kalshi_scanner.models import Bet


def make_bet(count, day=0, ticker="M1", event=None, trade_id=None, won=True):
    t0 = datetime(2026, 2, 1, tzinfo=timezone.utc)
    side = "yes" if won else "no"
    return Bet(
        trade_id=trade_id or f"{ticker}-{count}-{day}",
        ticker=ticker,
        event_ticker=event or f"EV-{ticker}",
        market_title=f"Market {ticker}",
        category="Politics",
        taker_side=side,
        count=count,
        price_cents=15,
        created_time=t0 + timedelta(days=day),
        close_time=t0 + timedelta(days=day, hours=6),
        result="yes",
    )


def background(n=200):
    """Round-lot noise across many markets."""
    bets = []
    for i in range(n):
        bets.append(
            make_bet(count=[1, 10, 100][i % 3], day=i % 20,
                     ticker=f"BG{i % 10}", trade_id=f"bg{i}")
        )
    return bets


class TestIdentifyingCounts:
    def test_round_lots_excluded(self):
        bets = background() + [make_bet(137, ticker=f"M{i}", trade_id=f"x{i}")
                               for i in range(3)]
        counts = _identifying_counts(bets, max_count_share=0.05)
        assert 137 in counts
        assert 100 not in counts
        assert 1 not in counts

    def test_overused_size_excluded(self):
        bets = [make_bet(137, ticker=f"M{i}", trade_id=f"x{i}") for i in range(50)]
        counts = _identifying_counts(bets, max_count_share=0.02)
        assert 137 not in counts  # 100% of the tape can't identify anyone


class TestBuildClusters:
    def test_recurring_odd_lot_clusters_across_markets(self):
        planted = [
            make_bet(137, day=d, ticker=f"M{d}", trade_id=f"p{d}")
            for d in range(1, 5)
        ]
        clusters = build_clusters(background() + planted, min_markets=3, min_events=2)
        assert len(clusters) == 1
        assert {b.trade_id for b in clusters[0].bets} == {f"p{d}" for d in range(1, 5)}

    def test_single_market_burst_not_a_pattern(self):
        planted = [make_bet(137, day=1, ticker="M1", trade_id=f"p{i}")
                   for i in range(5)]
        clusters = build_clusters(background() + planted, min_markets=3, min_events=2)
        assert clusters == []

    def test_time_window_splits_runs(self):
        early = [make_bet(137, day=d, ticker=f"A{d}", trade_id=f"e{d}")
                 for d in range(3)]
        late = [make_bet(137, day=d, ticker=f"B{d}", trade_id=f"l{d}")
                for d in range(200, 203)]
        clusters = build_clusters(
            background() + early + late,
            max_count_share=0.05,  # 6 planted trades are ~3% of this small tape
            window_days=30, min_markets=3, min_events=2,
        )
        assert len(clusters) == 2
        ids = [{b.trade_id for b in c.bets} for c in clusters]
        assert {f"e{d}" for d in range(3)} in ids
        assert {f"l{d}" for d in range(200, 203)} in ids
