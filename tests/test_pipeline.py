"""End-to-end: the scanner recovers the actor planted by the demo generator."""

import sqlite3

from kalshi_scanner import db, demo
from kalshi_scanner.cluster import build_clusters, load_bets
from kalshi_scanner.score import score_clusters


def test_demo_pipeline_flags_planted_actor():
    conn = db.connect(":memory:")
    counts = demo.generate(conn, insider_lot=137, insider_n_bets=6, seed=7)
    assert counts["trades"] > 1000

    bets = load_bets(conn, real_world_only=True)
    assert bets, "settled real-world bets should load"

    clusters = build_clusters(bets)
    scores = score_clusters(clusters, min_suspicion=40.0)
    assert scores, "the planted actor should be flagged"

    top = scores[0]
    lots = {b.count for b in top.cluster.bets}
    assert lots == {137}, f"top cluster should be the planted 137-lot actor, got {lots}"
    # All planted bets won long shots, so the streak must look very unlucky-proof.
    assert top.tail_prob < 1e-3
    assert top.cluster.n_wins >= 6
    assert top.suspicion_score >= 60


def test_demo_is_deterministic_per_seed():
    c1, c2 = db.connect(":memory:"), db.connect(":memory:")
    demo.generate(c1, seed=42)
    demo.generate(c2, seed=42)
    t1 = c1.execute("SELECT * FROM trades ORDER BY trade_id").fetchall()
    t2 = c2.execute("SELECT * FROM trades ORDER BY trade_id").fetchall()
    assert [tuple(r) for r in t1] == [tuple(r) for r in t2]
