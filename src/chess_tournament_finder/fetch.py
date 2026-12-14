"""Polite, cached HTTP access to chess-results.com (and FIDE's tournament list).

Every response is kept as a dated copy: ``cache_dir/<key hash>/<YYYY-MM-DD>.html``.
A page is served from the newest copy while it is young enough, so it reaches the network
at most once per day. Requests that do reach the network are spaced ``min_delay`` apart.
"""

import hashlib
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx
from selectolax.lexbor import LexborHTMLParser

USER_AGENT = (
    "chess-tournament-finder/0.1 (+https://github.com/joelynli0110/chess-tournament-finder; "
    "personal use, low volume, caches pages)"
)
MIN_DELAY_SECONDS = 5.0
# A dropped connection or a busy server is retried after these waits, then given up.
RETRY_WAITS_SECONDS = (15.0, 60.0)


class PoliteClient:
    def __init__(
        self,
        cache_dir: Path,
        today: date | None = None,
        min_delay: float = MIN_DELAY_SECONDS,
        transport: httpx.BaseTransport | None = None,
        retry_waits: tuple[float, ...] = RETRY_WAITS_SECONDS,
    ) -> None:
        self.retry_waits = retry_waits
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.today = today or date.today()
        self.min_delay = min_delay
        self.network_requests = 0
        self._last_request: float | None = None
        self._http = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=60,
            follow_redirects=True,
            transport=transport,
            # Applies to redirect hops too, so they are spaced out like any request.
            event_hooks={"request": [self._wait_turn]},
        )

    def _wait_turn(self, request: httpx.Request) -> None:
        if self._last_request is not None:
            remaining = self.min_delay - (time.monotonic() - self._last_request)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request = time.monotonic()
        self.network_requests += 1

    def _folder(self, key: str) -> Path:
        return self.cache_dir / hashlib.sha256(key.encode()).hexdigest()[:24]

    def newest_copy(self, key: str) -> tuple[date, str] | None:
        folder = self._folder(key)
        copies = sorted(folder.glob("*.html")) if folder.exists() else []
        if not copies:
            return None
        return date.fromisoformat(copies[-1].stem), copies[-1].read_text(encoding="utf-8")

    def _cached(self, key: str, max_age_days: int, send: Callable[[], httpx.Response]) -> str:
        newest = self.newest_copy(key)
        if newest and (self.today - newest[0]).days < max_age_days:
            return newest[1]
        response = self._with_retries(send)
        folder = self._folder(key)
        folder.mkdir(exist_ok=True)
        (folder / f"{self.today.isoformat()}.html").write_text(response.text, encoding="utf-8")
        return response.text

    def _with_retries(self, send: Callable[[], httpx.Response]) -> httpx.Response:
        """Send; on a network error or a 5xx answer, wait and try again a few times."""
        for wait in (*self.retry_waits, None):
            try:
                response = send()
                if response.status_code < 500 or wait is None:
                    response.raise_for_status()
                    return response
            except httpx.TransportError:
                if wait is None:
                    raise
            time.sleep(wait)
        raise AssertionError("unreachable")

    def get(self, url: str, max_age_days: int = 1, headers: dict[str, str] | None = None) -> str:
        """Return the page; fetch it only if the newest copy is ``max_age_days`` old or more."""
        return self._cached(f"GET {url}", max_age_days, lambda: self._http.get(url, headers=headers))

    def post_form(
        self, url: str, fields: dict[str, str], cache_key: str, max_age_days: int = 1
    ) -> str:
        """Submit an ASP.NET form: load the page, then post it back with ``fields``.

        The hidden state fields change on every visit, so the caller names the cache entry.
        """

        def send() -> httpx.Response:
            page = self._http.get(url)
            page.raise_for_status()
            hidden = {
                node.attributes["name"]: node.attributes.get("value") or ""
                for node in LexborHTMLParser(page.text).css("input[type=hidden]")
                if node.attributes.get("name")
            }
            return self._http.post(str(page.url), data={**hidden, **fields})

        return self._cached(f"POST {cache_key}", max_age_days, send)

    def close(self) -> None:
        self._http.close()
