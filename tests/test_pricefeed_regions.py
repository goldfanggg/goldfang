"""The price feed for the EU too (2026-11-28, the owner: "I think we should be grabbing the other region data too"):
the producer pulls each region in one run, each into its own database (the US and the EU use the same house ids,
110-125), file and upload; the server takes and serves each region's; an EU player's companion fetches the EU's."""
import email.utils
import gzip
import json
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from server.app import Store, handler
from wowgold import bnet
from wowgold import pipeline
from wowgold import pricefeed as PF
from wowgold.db import connect

LM = int(time.time()) - 600
HOUSES = [{"id": 114, "name": {"en_US": "Horde Auction House"}}, {"id": 116, "name": {"en_US": "Blackwater Auction House"}}]


class RegionClient:
    """One region's API: houses 114 and 116, one Linen Cloth listing each at this region's price."""

    def __init__(self, region, price):
        self.region, self.price, self.calls, self.namespaces = region, price, 0, set()

    def get(self, path, namespace):
        self.calls += 1
        self.namespaces.add(namespace)
        if path.endswith("/auctions/index"):
            return 200, json.dumps({"auctions": HOUSES}).encode(), {}
        hdr = {"Last-Modified": email.utils.formatdate(LM, usegmt=True)}
        if not path.endswith("/commodities"):
            return 200, b'{"auctions": []}', hdr
        hid = int(path.split("/")[-2])
        aid = (1 if self.region == "us" else 2) * 10000 + hid
        return 200, json.dumps({"auctions": [{"id": aid, "item": {"id": 2589}, "quantity": 20,
                                              "unit_price": self.price + hid - 114, "time_left": "LONG"}]}).encode(), hdr


@pytest.fixture()
def api(monkeypatch):
    made = {}
    prices = {"us": 60, "eu": 90}

    def from_env(region="us"):
        if region not in prices:
            raise bnet.NoCredentials("no keys for " + region)
        made[region] = RegionClient(region, prices[region])
        return made[region]
    monkeypatch.setattr(bnet.Client, "from_env", staticmethod(from_env))
    return made


@pytest.fixture()
def server(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    pub = tmp_path / "published"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler(st, pub, admin_key="s3cret"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", pub
    srv.shutdown()


def _post(url, body, headers):
    try:
        with urlopen(Request(url, data=body, method="POST", headers=headers), timeout=10) as r:
            return r.status, json.loads(r.read())
    except HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url, headers=None):
    try:
        with urlopen(Request(url, headers=headers or {}), timeout=10) as r:
            return r.status, r.read()
    except HTTPError as e:
        return e.code, e.read()


def test_one_run_pulls_each_region_into_its_own_database_file_and_upload(tmp_path, api, server, monkeypatch):
    url, pub = server
    monkeypatch.setenv("GOLDFANG_ADMIN_KEY", "s3cret")
    cfg = pipeline.load_config(tmp_path)               # (the defaults: namespace dynamic-forever-us)
    cfg["share"]["server"] = url
    logs = []
    got = PF.produce_regions(tmp_path, cfg, ["us", "eu", "tw"], upload=True, log=logs.append)
    # tw has no keys here: it fails, the others don't
    assert got["tw"] is None and any("pricefeed tw: FAILED" in ln for ln in logs)
    assert got["us"] == tmp_path / "data" / "prices-us.json.gz" and got["eu"] == tmp_path / "data" / "prices-eu.json.gz"
    # each region's own namespace, and its own database: the same house ids, other listings
    assert api["us"].namespaces == {"dynamic-forever-us"} and api["eu"].namespaces == {"dynamic-forever-eu"}
    assert (tmp_path / "data" / "pricefeed.sqlite").is_file() and (tmp_path / "data" / "pricefeed-eu.sqlite").is_file()
    us, eu = (json.loads(gzip.decompress(got[r].read_bytes())) for r in ("us", "eu"))
    assert us["region"] == "us" and eu["region"] == "eu"
    assert set(us["houses"]) == set(eu["houses"]) == {"114", "116"}
    assert us["houses"]["114"]["items"]["2589"][0] == 60 and eu["houses"]["114"]["items"]["2589"][0] == 90
    con = connect(tmp_path / "data" / "pricefeed.sqlite")
    assert {r[0] for r in con.execute("SELECT auction_id FROM ah_last_listings")} == {10114, 10116}
    con.close()
    # the US feed as it was: the same keys, and what build makes of the US database
    assert list(us) == ["v", "at", "region", "source", "fields", "histFields", "varFields", "flipFields", "houses", "lockout"]   # (flipFields: 2026-12-22; histFields: 2026-11-28; lockout: 2026-12-15; varFields: 2026-12-19)
    con = connect(tmp_path / "data" / "pricefeed.sqlite")
    again = PF.build(con, [{"id": 114, "name": "Horde Auction House"}, {"id": 116, "name": "Blackwater Auction House"}], "us",
                     now=us["at"])
    con.close()
    assert gzip.decompress(got["us"].read_bytes()) == json.dumps(again, separators=(",", ":")).encode()
    # both sent, each as its own region's
    assert (pub / "prices-us.json.gz").is_file() and (pub / "prices-eu.json.gz").is_file()
    assert json.loads(gzip.decompress((pub / "prices-eu.json.gz").read_bytes()))["region"] == "eu"
    assert any(ln.startswith("pricefeed: sent") for ln in logs) and any(ln.startswith("pricefeed eu: sent") for ln in logs)
    # ~31 calls a region on Forever (the index, then items and commodities a house): here 1 + 2 x 2
    assert api["us"].calls == api["eu"].calls == 5


def test_the_command_takes_the_regions_and_says_when_one_failed(tmp_path, api, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    monkeypatch.delenv("GOLDFANG_ADMIN_KEY", raising=False)
    assert PF.main(["produce", "--region", "us,eu"]) == 0
    assert (tmp_path / "data" / "prices-eu.json.gz").is_file()
    assert PF.main(["produce", "--region", "eu,tw"]) == 1          # (systemd shows the run failed)
    with pytest.raises(ValueError):
        PF.regions_of({}, "us,xx")
    assert PF.regions_of({"prices": {"regions": ["us", "eu"]}}) == ["us", "eu"]
    assert PF.regions_of({"api": {"region": "auto"}}) == ["us"] and PF.regions_of({"api": {"region": "eu"}}) == ["eu"]
    assert PF.namespace_for({"namespace": "dynamic-forever-us"}, "eu") == "dynamic-forever-eu"
    assert PF.namespace_for({}, "us") == "dynamic-forever-us"


def test_the_server_takes_and_serves_the_eu_feed_and_its_age(server, tmp_path):
    url, pub = server
    feed = {"v": 1, "at": int(time.time()), "region": "eu", "source": PF.SOURCE, "houses": {"114": {"at": 1, "items": {"2589": [90]}}}}
    body = gzip.compress(json.dumps(feed).encode())
    assert _post(f"{url}/v1/prices/eu", body, {"X-Admin": "s3cret"}) == (200, {"ok": True, "houses": 1})
    # one region's feed sent as another's: refused (every player there would be mispriced)
    assert _post(f"{url}/v1/prices/us", body, {"X-Admin": "s3cret"})[0] == 400
    assert _post(f"{url}/v1/prices/xx", body, {"X-Admin": "s3cret"})[0] == 404
    us = dict(feed, region="us")
    assert _post(f"{url}/v1/prices/us", gzip.compress(json.dumps(us).encode()), {"X-Admin": "s3cret"})[0] == 200
    ages = json.loads(_get(f"{url}/v1/health")[1])["prices_age"]
    assert set(ages) == {"us", "eu"}
    root = tmp_path / "player"
    PF.fetch("eu", url, root)
    assert PF.load("eu", root)["houses"]["114"]["items"]["2589"] == [90]
    assert not (root / "data" / "prices-us.json.gz").exists()


def test_an_eu_player_gets_the_eu_region_and_its_feed(tmp_path):
    con = connect(tmp_path / "player.sqlite")
    cfg = pipeline.load_config(tmp_path)
    assert pipeline.resolve_region(json.loads(json.dumps(cfg)), con) == "us"      # (no characters yet)
    # Goldfang records each character's region from the game (GetCurrentRegion)
    con.executemany("INSERT INTO addon_characters (character, region) VALUES (?, ?)",
                    [("Testchar-Realm", "eu"), ("Otherchar-Realm", "eu")])
    con.commit()
    assert pipeline.resolve_region(cfg, con) == "eu"
    assert cfg["api"]["namespace"] == "dynamic-forever-eu" and cfg["api"]["static_namespace"] == "static-forever-eu"


def test_region_figures_go_by_the_feeds_region_scale_else_the_us_one(monkeypatch):
    feed = {"region": "eu", "houses": {"1": {"name": "Horde Auction House", "items": {"10": [50, 40, 9, 2, 6.0, 48, 0.5]}}}}
    assert PF.region_rows(feed)[10][0] == round(6.0 * PF.REGION_SCALE, 2)    # (not calibrated for the EU: the US's)
    monkeypatch.setitem(PF.REGION_SCALES, "eu", 2.0)
    assert PF.region_rows(feed)[10][0] == 12.0
    assert PF.region_rows(dict(feed, region="us"))[10][0] == round(6.0 * PF.REGION_SCALE, 2)


def test_a_house_found_in_another_region_is_found_again(tmp_path, monkeypatch):
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    (tmp_path / "data").mkdir()
    house = tmp_path / "data" / "house.json"
    cfg = pipeline.load_config(tmp_path)
    con = connect(tmp_path / "player.sqlite")
    now = int(time.time())
    con.executemany("INSERT INTO addon_live (item_id, t, price, ruleset) VALUES (?,?,?,'Normal')",
                    [(3000 + k, now, 500 + k) for k in range(6)])
    con.commit()
    feed = {"region": "eu", "houses": {
        "114": {"name": "Horde Auction House", "items": {str(3000 + k): [200, 200 + k] for k in range(6)}},
        "113": {"name": "Horde Auction House", "items": {str(3000 + k): [500, 500 + k] for k in range(6)}}}}
    logs = []
    # from before there was an EU feed (no region said): kept
    house.write_text(json.dumps({"house_id": 114}), encoding="utf-8")
    assert pipeline.resolve_house(tmp_path, cfg, con, None, logs.append, feed, "eu") == 114
    # found in the US, you now play in the EU: found again, and the region kept with it
    house.write_text(json.dumps({"house_id": 114, "region": "us"}), encoding="utf-8")
    assert pipeline.resolve_house(tmp_path, cfg, con, None, logs.append, feed, "eu") == 113
    saved = json.loads(house.read_text(encoding="utf-8"))
    assert saved["house_id"] == 113 and saved["region"] == "eu"
    assert pipeline.resolve_house(tmp_path, cfg, con, None, logs.append, feed, "eu") == 113     # (and kept)
