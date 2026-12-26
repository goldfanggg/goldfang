"""The public price page (2026-12-21): region figures only, off until the owner says so (Blizzard's API terms)."""
import gzip
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from server import app as A
from tools import build_site as S
from wowgold import pricefeed as F


def _feed(at=None):
    """five faction houses and a neutral one: item 1 in all, item 2 in two, item 3 on the neutral house only"""
    houses = {}
    for k, price in enumerate((100, 110, 120, 130, 9000)):
        items = {"1": [price, price - 5, 50, 5, 10.0, price, 0.5]}
        if k < 2:
            items["2"] = [70, 60, 5, 1, 1.0, 70, 0.5]
        houses[str(110 + k)] = {"name": "Horde Auction House", "at": at, "items": items, "hist": {"1": [0.1 * k, 160] + [None] * 7}}
    houses["200"] = {"name": "Blackwater Auction House", "at": at, "items": {"1": [1, 1, 1, 1, 999.0, 1, 1], "3": [5] * 7}, "hist": {}}
    return {"v": 1, "at": int(at or time.time()), "region": "us", "source": F.SOURCE, "fields": list(F.FIELDS),
            "histFields": list(F.HIST_FIELDS), "houses": houses}


def test_a_region_price_is_the_middle_houses_and_one_silly_price_moves_nothing():
    r = A.region_prices(_feed())
    assert r["houses"] == 5 and set(r["items"]) == {"1"}          # (2: only two houses; 3: neutral only)
    assert r["items"]["1"][:3] == [120, 110, 130]                 # not the 9000 one house asks
    assert r["items"]["1"][4] == 20 and "houses" not in r["items"] and r["source"] == F.SOURCE


def test_sold_a_day_agrees_with_the_addons_region_figure():
    f = _feed()
    assert A.PUBLIC_REGION_SCALE == F.REGION_SCALE
    assert A.region_prices(f)["items"]["1"][3] == round(F.region_rows(f)[1][0], 1)


def test_an_old_or_broken_feed_gives_nothing(tmp_path):
    p = tmp_path / "prices-us.json.gz"
    assert A.region_prices_json(tmp_path, "us") is None
    p.write_bytes(b"not gzip")
    assert A.region_prices_json(tmp_path, "us") is None
    p.write_bytes(gzip.compress(json.dumps(_feed(at=int(time.time()) - 30 * 86400)).encode()))
    assert A.region_prices_json(tmp_path, "us") is None
    p.write_bytes(gzip.compress(json.dumps(_feed()).encode()) + b"")
    assert json.loads(A.region_prices_json(tmp_path, "us"))["items"]["1"][0] == 120


@pytest.fixture
def server(tmp_path):
    (tmp_path / "prices-us.json.gz").write_bytes(gzip.compress(json.dumps(_feed()).encode()))
    A._PUBLIC_CACHE.clear()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(A.Store(tmp_path / "s.sqlite"), tmp_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1/region-prices?region="
    srv.shutdown()


def _status(url):
    try:
        return urllib.request.urlopen(url, timeout=10).status
    except urllib.error.HTTPError as e:
        return e.code


def test_the_server_serves_it_only_when_switched_on(server, monkeypatch):
    monkeypatch.delenv(A.PUBLIC_PRICES_ENV, raising=False)
    assert _status(server + "us") == 404
    monkeypatch.setenv(A.PUBLIC_PRICES_ENV, "1")
    assert (_status(server + "xx"), _status(server + "eu")) == (400, 404)
    with urllib.request.urlopen(urllib.request.Request(server + "us", headers={"Accept-Encoding": "gzip"}), timeout=10) as r:
        assert r.headers["Content-Encoding"] == "gzip" and "max-age=600" in r.headers["Cache-Control"]
        assert json.loads(gzip.decompress(r.read()))["items"]["1"][0] == 120


def test_the_page_is_built_unless_switched_off(tmp_path, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(S, "PRICE_PAGE", False)
        m.setattr(S, "NAV", [n for n in S.NAV if n[0] != "prices.html"])
        out = S.build(tmp_path / "off")
        assert not (out / "prices.html").exists() and "prices.html" not in (out / "sitemap.xml").read_text()
        assert "prices.html" not in (out / "index.html").read_text(encoding="utf-8")
    assert S.PRICE_PAGE
    out = S.build(tmp_path / "on")
    assert 'href="prices.html"' in (out / "index.html").read_text(encoding="utf-8")
    text, js = (out / "prices.html").read_text(encoding="utf-8"), (out / "prices.js").read_text(encoding="utf-8")
    assert "Blizzard Entertainment's World of Warcraft API" in text and "prices.html" in (out / "sitemap.xml").read_text()
    assert "__GOLDFANG_API__" not in js and ".innerHTML" not in js and "download.html#" not in text


def test_the_sales_file_has_every_item_not_the_lists_first_few(tmp_path):
    from tests.test_dashboard import SECRET, _bundle, _install
    from server import dash
    st = A.Store(tmp_path / "s.sqlite", ip_secret=SECRET)
    inst, token = _install(st)
    day = int(time.time()) // 86400 * 86400
    assert st.accept(inst, token, _bundle(sales=[[day, 2589 + i, 100, "s"] for i in range(30)]), ip="10.0.0.9")[0] == 200
    _, ans = st.login_start(inst, token)
    _, s = st.login(json.dumps({"code": ans["code"]}).encode(), ip="10.0.0.9")
    _, me = st.me("Bearer " + s["session"], tmp_path)
    assert len(me["sales"]["items"]) == dash.TOP and len(me["sales"]["all"]) == 30
