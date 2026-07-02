"""Filters for real-world-event markets (wars, strikes, elections, geopolitics).

Kalshi assigns a category to each event/series. Categories alone are broad, so
titles are also matched against keywords tied to real-world news events.
"""

from __future__ import annotations

import re
from typing import Optional

# Kalshi categories that cover real-world (news-driven) events.
REAL_WORLD_CATEGORIES = {
    "politics",
    "world",
    "economics",
}

# Title keywords for news-driven outcomes, including ones that show up under
# other categories (e.g. a labor strike filed under Companies).
REAL_WORLD_KEYWORDS = [
    "war",
    "ceasefire",
    "cease-fire",
    "invasion",
    "invade",
    "troops",
    "missile",
    "airstrike",
    "nuclear",
    "coup",
    "hostage",
    "sanction",
    "treaty",
    "nato",
    "strike",  # labor strikes
    "union",
    "walkout",
    "lockout",
    "shutdown",
    "election",
    "primary",
    "runoff",
    "referendum",
    "ballot",
    "impeach",
    "president",
    "prime minister",
    "parliament",
    "congress",
    "senate",
    "governor",
    "tariff",
    "embargo",
    "opec",
    "fed ",
    "rate hike",
    "rate cut",
    "protest",
    "martial law",
    "resign",
    "indict",
    "pardon",
    "veto",
]

_KEYWORD_RE = re.compile(
    r"\b(" + "|".join(re.escape(k.strip()) for k in REAL_WORLD_KEYWORDS) + r")",
    re.IGNORECASE,
)


def is_real_world_event(title: Optional[str], category: Optional[str]) -> bool:
    """True if a market looks tied to a real-world news event."""
    if category and category.strip().lower() in REAL_WORLD_CATEGORIES:
        return True
    if title and _KEYWORD_RE.search(title):
        return True
    return False
