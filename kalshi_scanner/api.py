"""Client for Kalshi's public (unauthenticated) trade API v2.

Only public endpoints are used: markets, events, series, and the anonymized
public trade tape. No API key is required for these.
"""

from __future__ import annotations

import logging
import time
from typing import Dict, Iterator, Optional

import requests

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"

# Public API allows roughly 10 requests/second for basic access; stay under it.
DEFAULT_MIN_REQUEST_INTERVAL = 0.15
MAX_PAGE_LIMIT = 1000
RETRY_STATUSES = {429, 500, 502, 503, 504}


class KalshiApiError(RuntimeError):
    """Raised when the Kalshi API keeps failing after retries."""


class KalshiPublicClient:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        min_request_interval: float = DEFAULT_MIN_REQUEST_INTERVAL,
        max_retries: int = 5,
        timeout: float = 30.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.min_request_interval = min_request_interval
        self.max_retries = max_retries
        self.timeout = timeout
        self.session = session or requests.Session()
        self._last_request_at = 0.0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.min_request_interval:
            time.sleep(self.min_request_interval - elapsed)

    def _get(self, path: str, params: Optional[Dict] = None) -> Dict:
        url = f"{self.base_url}/{path.lstrip('/')}"
        backoff = 1.0
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self._last_request_at = time.monotonic()
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                if attempt == self.max_retries:
                    raise KalshiApiError(f"GET {url} failed: {exc}") from exc
                log.warning("GET %s failed (%s), retrying in %.1fs", url, exc, backoff)
                time.sleep(backoff)
                backoff *= 2
                continue
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in RETRY_STATUSES and attempt < self.max_retries:
                log.warning(
                    "GET %s returned %d, retrying in %.1fs", url, resp.status_code, backoff
                )
                time.sleep(backoff)
                backoff *= 2
                continue
            raise KalshiApiError(
                f"GET {url} returned {resp.status_code}: {resp.text[:500]}"
            )
        raise KalshiApiError(f"GET {url}: retries exhausted")

    def _paginate(self, path: str, list_key: str, params: Dict) -> Iterator[Dict]:
        params = dict(params)
        params.setdefault("limit", MAX_PAGE_LIMIT)
        cursor = None
        while True:
            if cursor:
                params["cursor"] = cursor
            payload = self._get(path, params)
            for item in payload.get(list_key, []) or []:
                yield item
            cursor = payload.get("cursor")
            if not cursor:
                return

    def iter_events(self, status: Optional[str] = None) -> Iterator[Dict]:
        params: Dict = {"limit": 200}
        if status:
            params["status"] = status
        return self._paginate("events", "events", params)

    def iter_markets(
        self,
        status: Optional[str] = None,
        event_ticker: Optional[str] = None,
        min_close_ts: Optional[int] = None,
        max_close_ts: Optional[int] = None,
    ) -> Iterator[Dict]:
        params: Dict = {}
        if status:
            params["status"] = status
        if event_ticker:
            params["event_ticker"] = event_ticker
        if min_close_ts is not None:
            params["min_close_ts"] = min_close_ts
        if max_close_ts is not None:
            params["max_close_ts"] = max_close_ts
        return self._paginate("markets", "markets", params)

    def iter_trades(
        self,
        ticker: Optional[str] = None,
        min_ts: Optional[int] = None,
        max_ts: Optional[int] = None,
    ) -> Iterator[Dict]:
        """Iterate the public trade tape (anonymized: no account identifiers)."""
        params: Dict = {}
        if ticker:
            params["ticker"] = ticker
        if min_ts is not None:
            params["min_ts"] = min_ts
        if max_ts is not None:
            params["max_ts"] = max_ts
        return self._paginate("markets/trades", "trades", params)

    def get_series(self, series_ticker: str) -> Dict:
        return self._get(f"series/{series_ticker}").get("series", {})
