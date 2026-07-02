"""Command-line interface.

    kalshi-scanner ingest  --db kalshi.db --days 90
    kalshi-scanner analyze --db kalshi.db --out report.html
    kalshi-scanner scan    --db kalshi.db --days 90 --out report.html
    kalshi-scanner demo    --out demo_report.html
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import cluster as cluster_mod
from . import db, demo, ingest, report, score


def _add_analysis_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", default=None, help="write an HTML report to this path")
    p.add_argument("--top", type=int, default=20, help="clusters to show (default 20)")
    p.add_argument(
        "--min-markets", type=int, default=cluster_mod.DEFAULT_MIN_MARKETS,
        help="minimum distinct markets per cluster (default %(default)s)",
    )
    p.add_argument(
        "--min-events", type=int, default=cluster_mod.DEFAULT_MIN_EVENTS,
        help="minimum distinct events per cluster (default %(default)s)",
    )
    p.add_argument(
        "--window-days", type=int, default=cluster_mod.DEFAULT_WINDOW_DAYS,
        help="max gap in days between a cluster's trades (default %(default)s)",
    )
    p.add_argument(
        "--max-count-share", type=float, default=cluster_mod.DEFAULT_MAX_COUNT_SHARE,
        help="lot sizes used in more than this share of trades are ignored "
             "(default %(default)s)",
    )
    p.add_argument(
        "--min-suspicion", type=float, default=40.0,
        help="only report clusters scoring at least this (default %(default)s)",
    )
    p.add_argument(
        "--all-categories", action="store_true",
        help="analyze every market, not just real-world-event ones",
    )


def _run_analysis(conn, args) -> int:
    bets = cluster_mod.load_bets(conn, real_world_only=not args.all_categories)
    print(f"Loaded {len(bets)} taker trades on settled markets.")
    clusters = cluster_mod.build_clusters(
        bets,
        max_count_share=args.max_count_share,
        window_days=args.window_days,
        min_markets=args.min_markets,
        min_events=args.min_events,
    )
    scores = score.score_clusters(clusters, min_suspicion=args.min_suspicion)
    print()
    print(report.console_report(scores, top=args.top))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(report.html_report(scores))
        print(f"\nHTML report written to {args.out}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="kalshi-scanner",
        description="Scan Kalshi's public trade tape for cross-market win patterns.",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="download settled markets and trades")
    p_ingest.add_argument("--db", default="kalshi.db")
    p_ingest.add_argument("--days", type=int, default=90,
                          help="look-back window for settled markets (default 90)")
    p_ingest.add_argument("--max-markets", type=int, default=None,
                          help="cap on markets to ingest (for quick runs)")
    p_ingest.add_argument("--all-categories", action="store_true",
                          help="ingest every settled market, not just real-world ones")

    p_analyze = sub.add_parser("analyze", help="cluster and score ingested data")
    p_analyze.add_argument("--db", default="kalshi.db")
    _add_analysis_args(p_analyze)

    p_scan = sub.add_parser("scan", help="ingest then analyze in one step")
    p_scan.add_argument("--db", default="kalshi.db")
    p_scan.add_argument("--days", type=int, default=90)
    p_scan.add_argument("--max-markets", type=int, default=None)
    _add_analysis_args(p_scan)

    p_demo = sub.add_parser("demo", help="run against synthetic data (no network)")
    p_demo.add_argument("--db", default=":memory:")
    _add_analysis_args(p_demo)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    if args.command == "ingest":
        conn = db.connect(args.db)
        counts = ingest.ingest(
            conn, days=args.days, max_markets=args.max_markets,
            real_world_only=not args.all_categories,
        )
        print(f"Ingested {counts['markets']} markets, {counts['trades']} trades "
              f"into {args.db}")
        return 0

    if args.command == "analyze":
        conn = db.connect(args.db)
        return _run_analysis(conn, args)

    if args.command == "scan":
        conn = db.connect(args.db)
        counts = ingest.ingest(
            conn, days=args.days, max_markets=args.max_markets,
            real_world_only=not args.all_categories,
        )
        print(f"Ingested {counts['markets']} markets, {counts['trades']} trades.")
        return _run_analysis(conn, args)

    if args.command == "demo":
        conn = db.connect(args.db)
        counts = demo.generate(conn)
        print(
            f"Generated {counts['markets']} synthetic markets / "
            f"{counts['trades']} trades with one planted actor "
            f"({counts['planted_bets']} bets of {counts['planted_lot']} contracts)."
        )
        return _run_analysis(conn, args)

    parser.error(f"unknown command {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
