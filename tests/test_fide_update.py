import io
import zipfile

import httpx
import pytest

from chess_tournament_finder.fide_update import list_month, update


def test_list_month():
    assert list_month("ID Number   Name   Fed Sex Tit  WTit OTit   FOA DEC26 Gms K") == "2026-12"
    assert list_month("... FOA JAN27 Gms") == "2027-01"
    with pytest.raises(ValueError):
        list_month("ID Number Name")


def zipped(header):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("standard_rating_list.txt", header + "\n")
    return buffer.getvalue()


def test_downloads_only_when_the_list_changed(tmp_path, monkeypatch):
    monkeypatch.setattr("chess_tournament_finder.fide_update.build", lambda *args: 0)
    stamp = {"value": "Fri, 04 Dec 2026 22:04:41 GMT"}
    downloads = []

    def handler(request):
        if request.method == "HEAD":
            return httpx.Response(200, headers={"last-modified": stamp["value"]})
        downloads.append(request)
        return httpx.Response(200, content=zipped("ID Number Name FOA DEC26 Gms"))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert update(tmp_path, client).startswith("2026-12")
    assert update(tmp_path, client) == "unchanged"
    stamp["value"] = "Sun, 03 Jan 2027 10:00:00 GMT"
    update(tmp_path, client)
    assert len(downloads) == 2
    assert (tmp_path / "fide" / "2026-12" / "standard_rating_list.zip").exists()
