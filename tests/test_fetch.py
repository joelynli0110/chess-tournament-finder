import time
from datetime import date

import httpx

from chess_tournament_finder.fetch import USER_AGENT, PoliteClient

DAY = date(2027, 1, 10)


def client_for(tmp_path, seen, today=DAY, status=200, min_delay=0.0, retry_waits=()):
    def handler(request):
        seen.append(request)
        return httpx.Response(status, text=f"<html>{len(seen)}</html>")

    transport = httpx.MockTransport(handler)
    return PoliteClient(tmp_path, today=today, min_delay=min_delay, transport=transport,
                        retry_waits=retry_waits)


def test_page_is_fetched_once_per_day(tmp_path):
    seen = []
    client_for(tmp_path, seen).get("https://example.test/a")
    assert client_for(tmp_path, seen).get("https://example.test/a") == "<html>1</html>"
    assert len(seen) == 1
    assert seen[0].headers["User-Agent"] == USER_AGENT


def test_next_day_fetches_again_and_keeps_both_copies(tmp_path):
    seen = []
    client_for(tmp_path, seen).get("https://example.test/a")
    later = client_for(tmp_path, seen, today=date(2027, 1, 11))
    assert later.get("https://example.test/a") == "<html>2</html>"
    assert len(list(tmp_path.glob("*/*.html"))) == 2


def test_longer_max_age_reuses_an_older_copy(tmp_path):
    seen = []
    client_for(tmp_path, seen).get("https://example.test/a")
    later = client_for(tmp_path, seen, today=date(2027, 1, 16))
    assert later.get("https://example.test/a", max_age_days=7) == "<html>1</html>"
    assert later.get("https://example.test/a", max_age_days=6) == "<html>2</html>"


def test_network_requests_are_spaced(tmp_path):
    client = client_for(tmp_path, [], min_delay=0.2)
    started = time.monotonic()
    client.get("https://example.test/a")
    client.get("https://example.test/b")
    assert time.monotonic() - started >= 0.18  # Windows clock ticks are about 16 ms


def test_errors_are_not_cached(tmp_path):
    seen = []
    client = client_for(tmp_path, seen, status=500)
    for _ in range(2):
        try:
            client.get("https://example.test/a")
        except httpx.HTTPStatusError:
            pass
    assert len(seen) == 2


def test_network_errors_and_busy_servers_are_retried(tmp_path):
    answers = [httpx.ConnectError("dns"), httpx.Response(503), httpx.Response(200, text="ok")]

    def handler(request):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = PoliteClient(tmp_path, today=DAY, min_delay=0.0, retry_waits=(0.0, 0.0),
                          transport=httpx.MockTransport(handler))
    assert client.get("https://example.test/a") == "ok"


def test_retries_give_up_and_404_is_not_retried(tmp_path):
    seen = []
    client = client_for(tmp_path, seen, status=503, retry_waits=(0.0,))
    try:
        client.get("https://example.test/a")
    except httpx.HTTPStatusError:
        pass
    assert len(seen) == 2
    missing = []
    try:
        client_for(tmp_path / "b", missing, status=404, retry_waits=(0.0,)).get("https://example.test/b")
    except httpx.HTTPStatusError:
        pass
    assert len(missing) == 1
