"""A Blizzard answer cut short (2026-11-29, the companion: a 404's body ended in http.client.IncompleteRead and the
whole hourly run failed)."""
import http.client
import io
import urllib.error

from wowgold import bnet


class _Err(urllib.error.HTTPError):
    def read(self, *a):
        raise http.client.IncompleteRead(b"")


def test_a_404_whose_body_is_cut_short_is_just_a_404(monkeypatch):
    def boom(req, timeout=0):
        raise _Err(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
    monkeypatch.setattr(bnet.net, "urlopen", boom)
    c = bnet.Client("tok", "us")
    status, body, _ = c.get("/data/wow/item/1", "static-forever-us")
    assert status == 404 and body == b""


def test_one_items_trouble_doesnt_end_the_run(monkeypatch):
    def cut(req, timeout=0):
        raise http.client.IncompleteRead(b"")
    monkeypatch.setattr(bnet.net, "urlopen", cut)
    monkeypatch.setattr(bnet.time, "sleep", lambda s: None)
    assert bnet._fetch_item(bnet.Client("tok", "us"), 5, "static-forever-us") == (5, -1, None)
