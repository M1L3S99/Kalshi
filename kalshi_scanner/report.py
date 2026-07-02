"""Console and HTML reports for scored clusters."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import List

from .models import ClusterScore


def _fmt_p(p: float) -> str:
    if p >= 0.001:
        return f"{p:.3f}"
    return f"{p:.1e}"


def _fmt_hours(h) -> str:
    if h is None:
        return "n/a"
    if h < 1:
        return f"{h * 60:.0f} min"
    if h < 48:
        return f"{h:.1f} h"
    return f"{h / 24:.1f} d"


def console_report(scores: List[ClusterScore], top: int = 20) -> str:
    lines = []
    lines.append(f"Flagged clusters: {len(scores)} (showing top {min(top, len(scores))})")
    lines.append("")
    header = (
        f"{'rank':>4}  {'score':>5}  {'bets':>4}  {'wins':>4}  {'events':>6}  "
        f"{'P(luck)':>9}  {'joint P(win)':>12}  {'avg t-close':>11}  "
        f"{'profit $':>10}  signature"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for i, s in enumerate(scores[:top], 1):
        c = s.cluster
        lines.append(
            f"{i:>4}  {s.suspicion_score:>5.1f}  {c.n_bets:>4}  {c.n_wins:>4}  "
            f"{c.n_events:>6}  {_fmt_p(s.tail_prob):>9}  "
            f"{_fmt_p(s.joint_win_prob):>12}  "
            f"{_fmt_hours(s.avg_hours_before_close):>11}  "
            f"{c.total_profit:>10,.0f}  {c.signature}"
        )
    if not scores:
        lines.append("(none — no cross-market pattern met the thresholds)")
    return "\n".join(lines)


_CSS = """
body { font-family: -apple-system, 'Segoe UI', Roboto, sans-serif; margin: 2rem;
       color: #1a1a2e; background: #fafafa; }
h1 { font-size: 1.4rem; } h2 { font-size: 1.05rem; margin-top: 2rem; }
table { border-collapse: collapse; width: 100%; background: #fff; font-size: 0.85rem; }
th, td { border: 1px solid #ddd; padding: 6px 10px; text-align: left; }
th { background: #f0f0f5; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
tr.won td { background: #f2fbf2; }
tr.lost td { background: #fdf3f3; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 10px;
         font-weight: 600; background: #1a1a2e; color: #fff; }
.note { color: #555; font-size: 0.85rem; max-width: 60rem; }
"""


def html_report(scores: List[ClusterScore], top: int = 50) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        "<title>Kalshi pattern scan</title>",
        f"<style>{_CSS}</style></head><body>",
        "<h1>Kalshi cross-market win-pattern scan</h1>",
        f"<p class='note'>Generated {now}. {len(scores)} cluster(s) flagged. "
        "Clusters are heuristic fingerprints of the anonymized public trade "
        "tape (recurring unusual lot sizes), not confirmed accounts. "
        "P(luck) is the Poisson-binomial probability of at least the observed "
        "number of wins if every bet were fairly priced. Low values are leads "
        "for review, not proof of foreknowledge.</p>",
    ]
    for i, s in enumerate(scores[:top], 1):
        c = s.cluster
        parts.append(
            f"<h2>#{i} <span class='badge'>score {s.suspicion_score}</span> "
            f"{html.escape(c.signature)}</h2>"
        )
        parts.append(
            "<p class='note'>"
            f"{c.n_bets} bets, {c.n_wins} wins across {c.n_events} events "
            f"| P(luck) = {_fmt_p(s.tail_prob)} "
            f"| joint P(win) = {_fmt_p(s.joint_win_prob)} "
            f"| avg time before close = {_fmt_hours(s.avg_hours_before_close)} "
            f"| stake ${c.total_stake:,.0f} → profit ${c.total_profit:,.0f}</p>"
        )
        parts.append(
            "<table><tr><th>time (UTC)</th><th>market</th><th>category</th>"
            "<th>side</th><th class='num'>contracts</th>"
            "<th class='num'>price ¢</th><th class='num'>implied P</th>"
            "<th class='num'>before close</th><th>outcome</th>"
            "<th class='num'>profit $</th></tr>"
        )
        for b in sorted(c.bets, key=lambda b: b.created_time):
            cls = "won" if b.won else "lost"
            parts.append(
                f"<tr class='{cls}'>"
                f"<td>{b.created_time.strftime('%Y-%m-%d %H:%M')}</td>"
                f"<td>{html.escape(b.market_title)}<br>"
                f"<small>{html.escape(b.ticker)}</small></td>"
                f"<td>{html.escape(b.category)}</td>"
                f"<td>{b.taker_side}</td>"
                f"<td class='num'>{b.count:,}</td>"
                f"<td class='num'>{b.price_cents}</td>"
                f"<td class='num'>{b.implied_prob:.2f}</td>"
                f"<td class='num'>{_fmt_hours(b.hours_before_close)}</td>"
                f"<td>{'WON' if b.won else 'lost'}</td>"
                f"<td class='num'>{b.profit_dollars:,.0f}</td></tr>"
            )
        parts.append("</table>")
    if not scores:
        parts.append("<p>No cross-market pattern met the thresholds.</p>")
    parts.append("</body></html>")
    return "".join(parts)
