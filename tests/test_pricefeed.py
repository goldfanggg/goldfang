"""The price feed (2026-11-25, the owner: "cant they pull the ah data from a resource I host after I pull it?"; players
won't make Battle.net API keys): the author's pull works out each house's prices, the share server sends them to
Goldfang installs only (Blizzard's API terms), and a companion without keys prices with them."""
import gzip
import json
import os
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from server.app import Store, handler, PRICES_MAX_AGE
from wowgold import analytics as A
from wowgold import pricefeed as PF
from wowgold import share
from wowgold.db import connect

T0 = int(time.time()) - 3 * 86400


def _snapshots(con, house, price, sold_a_snapshot):
    """2 days of 12-hourly snapshots of one item (2589 Linen Cloth) at a house"""
    sid = con.execute("SELECT COALESCE(MAX(snapshot_id), 0) FROM ah_snapshots").fetchone()[0]
    for k in range(5):
        sid += 1
        ts = T0 + k * 43200
        con.execute("INSERT INTO ah_snapshots VALUES (?,?,?,?,?,?,?,?)", (sid, house, "commodities", ts, ts, 3, None, 1))
        con.execute("INSERT INTO ah_item_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (sid, 2589, 12, 400, price - 2, price - 1, price, price, 1, sold_a_snapshot, sold_a_snapshot, sold_a_snapshot * price))
    con.commit()


def test_the_author_works_out_each_houses_prices_as_the_pipeline_does_never_the_listings(tmp_path):
    con = connect(tmp_path / "feed.sqlite")
    _snapshots(con, 114, 60, 100)
    _snapshots(con, 115, 90, 10)
    feed = PF.build(con, [{"id": 114, "name": "Horde Auction House"}, {"id": 115, "name": "Alliance Auction House"},
                          {"id": 116, "name": "nothing pulled"}], "us")
    assert feed["v"] == 1 and feed["source"] == PF.SOURCE and set(feed["houses"]) == {"114", "115"}
    row = feed["houses"]["114"]["items"]["2589"]
    assert dict(zip(PF.FIELDS, row))["market"] == 60 and dict(zip(PF.FIELDS, row))["listed"] == 400
    assert dict(zip(PF.FIELDS, row))["spd"] > dict(zip(PF.FIELDS, feed["houses"]["115"]["items"]["2589"]))["spd"]
    assert "auction_id" not in json.dumps(feed)                                 # (figures, not listings)
    # its time is its newest house's: a run whose pulls all failed goes out with its old time (2026-11-26 review)
    assert feed["at"] == max(h["at"] for h in feed["houses"].values())
    later = PF.build(con, [{"id": 114, "name": "H"}], "us", now=int(time.time()) + 86400)
    assert later["at"] == feed["houses"]["114"]["at"]


@pytest.fixture()
def server(tmp_path, monkeypatch):
    st = Store(tmp_path / "s.sqlite")
    pub = tmp_path / "published"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler(st, pub, admin_key="s3cret"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", pub
    srv.shutdown()


def _get(url, headers=None):
    try:
        with urlopen(Request(url, headers=headers or {}), timeout=10) as r:
            return r.status, r.read()
    except HTTPError as e:
        return e.code, e.read()


def _post(url, body, headers):
    try:
        with urlopen(Request(url, data=body, method="POST", headers=headers), timeout=10) as r:
            return r.status, json.loads(r.read())
    except HTTPError as e:
        return e.code, json.loads(e.read())


def test_the_server_takes_the_feed_from_the_author_and_sends_it_to_goldfang_installs_only(server, tmp_path):
    url, pub = server
    feed = {"v": 1, "at": int(time.time()), "region": "us", "source": PF.SOURCE, "houses": {"114": {"at": 1, "items": {"2589": [60]}}}}
    body = gzip.compress(json.dumps(feed).encode())
    assert _post(f"{url}/v1/prices/us", body, {"X-Admin": "wrong"})[0] == 403
    assert _post(f"{url}/v1/prices/us", body, {"X-Admin": "s3cret"}) == (200, {"ok": True, "houses": 1})
    empty = dict(feed, houses={})                       # (would replace every player's good one: 2026-11-26 review)
    assert _post(f"{url}/v1/prices/us", gzip.compress(json.dumps(empty).encode()), {"X-Admin": "s3cret"})[0] == 400
    old = dict(feed, at=int(time.time()) - PRICES_MAX_AGE - 60)
    assert _post(f"{url}/v1/prices/us", gzip.compress(json.dumps(old).encode()), {"X-Admin": "s3cret"})[0] == 400
    # not to anyone: an install's token first (sharing on or off), nothing but a random id sent for it
    assert _get(f"{url}/v1/prices/us.json.gz")[0] == 403
    status, health = _get(f"{url}/v1/health")               # (the feed's age, for the author's watchdog)
    assert status == 200 and 0 <= json.loads(health)["prices_age"]["us"] < 60
    root = tmp_path / "player"
    install, token = share.credentials(root, url)
    assert token and share.credentials(root, url) == (install, token)        # (once)
    assert _get(f"{url}/v1/prices/us.json.gz", {"X-Install": install, "X-Token": "nope"})[0] == 403
    status, got = _get(f"{url}/v1/prices/us.json.gz", {"X-Install": install, "X-Token": token})
    assert status == 200 and json.loads(gzip.decompress(got))["houses"]["114"]["items"]["2589"] == [60]
    # past 30 days on the server: not sent, and gone
    p = pub / "prices-us.json.gz"
    t = time.time() - PRICES_MAX_AGE - 60
    os.utime(p, (t, t))
    assert _get(f"{url}/v1/prices/us.json.gz", {"X-Install": install, "X-Token": token})[0] == 404 and not p.exists()


def test_a_companion_without_keys_finds_its_house_in_the_feed_and_prices_with_it(server, tmp_path, monkeypatch):
    url, pub = server
    src = connect(tmp_path / "feed.sqlite")
    _snapshots(src, 114, 60, 100)
    _snapshots(src, 115, 90, 10)
    for k in range(6):   # (more items, so the house can be told apart)
        for h, p in ((114, 200 + k), (115, 500 + k)):
            sid = src.execute("SELECT MAX(snapshot_id) FROM ah_snapshots WHERE house_id=?", (h,)).fetchone()[0]
            src.execute("INSERT INTO ah_item_stats VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (sid, 3000 + k, 2, 4, p, p, p, p, 0, 0, 0, 0))
    src.commit()
    feed = PF.build(src, [{"id": 114, "name": "H"}, {"id": 115, "name": "A"}], "us")
    assert _post(f"{url}/v1/prices/us", gzip.compress(json.dumps(feed).encode()), {"X-Admin": "s3cret"})[0] == 200
    root = tmp_path / "player"
    PF.fetch("us", url, root)
    got = PF.load("us", root)
    assert set(got["houses"]) == {"114", "115"}
    # your AH visits match 114's cheapest prices
    con = connect(tmp_path / "player.sqlite")
    now = int(time.time())
    con.executemany("INSERT INTO addon_live (item_id, t, price) VALUES (?,?,?)", [(2589, now, 58)] + [(3000 + k, now, 200 + k) for k in range(6)])
    con.commit()
    assert PF.detect(con, got)["house"] == 114
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    monkeypatch.setattr(A, "USE_TSM", False)
    monkeypatch.setattr(A, "FEED", PF.rows_for(got, 114))
    monkeypatch.setattr(A, "FEED_AT", got["houses"]["114"]["at"])
    df = A.current_prices(con).set_index("item_id")
    assert df.loc[2589, "price_source"] == "feed" and df.loc[2589, "api_market"] == 60
    assert df.loc[2589, "DBRegionSoldPerDay"] > 0 and df.loc[2589, "sale_source"] == "goldfang"
    # older than 30 days on your PC: not used, and gone
    p = root / "data" / "prices-us.json.gz"
    assert PF.load("us", root, now=time.time() + PRICES_MAX_AGE + 86400) == {} and not p.exists()


def test_region_figures_over_every_house_in_the_feed():
    # 2026-11-26, the owner: region-wide figures from the all-house pull. Sold a day: the faction houses' mean, a house
    # without the item counting 0 (a region figure is a realm's average), x REGION_SCALE; sale price: the median
    # weighted by sales; rate: weighted by sales, x RATE_SCALE (calibrated the same day)
    feed = {"houses": {
        "1": {"name": "Horde Auction House", "items": {"10": [50, 40, 9, 2, 6.0, 48, 0.5], "11": [9, 9, 1, 1, None, 30, None]}},
        "2": {"name": "Alliance Auction House", "items": {"10": [70, 60, 9, 2, 2.0, 66, 0.9], "11": [9, 9, 1, 1, None, 40, None]}},
        "3": {"name": "Horde Auction House", "items": {"10": [60, 55, 9, 2, 0.0, 52, 0.1]}},
        "4": {"name": "Horde Auction House", "items": {}},            # (an empty house: not counted)
        "5": {"name": "Blackwater Auction House", "items": {"10": [99, 99, 9, 2, 50.0, 999, 1.0]}}}}   # (neutral: not either)
    got = PF.region_rows(feed)
    assert got[10] == [round(8 / 3 * PF.REGION_SCALE, 2), 48, round((0.5 * 6 + 0.9 * 2) / 8 * PF.RATE_SCALE, 3)]
    # (48: house 1 sold 6 of the 8 a day; nothing sold anywhere: the plain median)
    assert got[11] == [None, 35, None]


def test_without_tsm_the_region_columns_come_from_the_feed_and_your_house_goes_alongside(tmp_path, monkeypatch):
    con = connect(tmp_path / "player.sqlite")
    monkeypatch.setattr(A, "HOUSE_ID", 114)
    monkeypatch.setattr(A, "USE_TSM", False)
    monkeypatch.setattr(A, "FEED", {2589: [60, 58, 400, 12, 300.0, 61, 0.6], 3000: [200, 200, 4, 2, 2.0, 210, 0.3]})
    monkeypatch.setattr(A, "FEED_AT", int(time.time()))
    monkeypatch.setattr(A, "FEED_REGION", {2589: [200.0, 55, 0.5]})
    df = A.current_prices(con).set_index("item_id")
    assert df.loc[2589, "DBRegionSoldPerDay"] == 200.0 and df.loc[2589, "DBRegionSaleAvg"] == 55
    assert df.loc[2589, "sale_source"] == "goldfang_region" and A.FEED_USED
    # busy: your house alongside the region's (no more than REALM_MAX_LIFT over it)
    assert 200.0 < df.loc[2589, "plan_sold_per_day"] <= 200.0 * A.REALM_MAX_LIFT
    # an item the region has nothing for: your house's own figures, as before (the plan too: 2026-11-26 review)
    assert df.loc[3000, "DBRegionSoldPerDay"] == 2.0 and df.loc[3000, "sale_source"] == "goldfang"
    assert abs(df.loc[3000, "plan_sold_per_day"] - 2.0) < 1e-9
    # no region figures: your house's, as before
    monkeypatch.setattr(A, "FEED_REGION", {})
    assert A.current_prices(con).set_index("item_id").loc[2589, "sale_source"] == "goldfang"


def test_a_test_copy_in_the_temp_folder_never_registers_with_the_live_server(tmp_path, monkeypatch):
    # (2026-12-01: seven test copies had registered with share.goldfang.gg, so it counted 8 installs for one player)
    from wowgold import share
    called = []
    monkeypatch.setattr(share.net, "urlopen", lambda *a, **k: called.append(a) or (_ for _ in ()).throw(OSError("no")))
    with pytest.raises(RuntimeError, match="test copy"):
        share.credentials(tmp_path, share.DEFAULT_SERVER)
    assert called == []
    # a local test server is fine (it gets as far as the network)
    with pytest.raises(OSError):
        share.credentials(tmp_path, "http://127.0.0.1:9")
    assert len(called) == 1


def test_the_server_counts_companions_in_use_a_day_at_a_time_and_keeps_no_ids(tmp_path):
    """2026-12-15, the owner: "add the count": how many installs fetched the feed each day, and of them how many shared
    in the two days before. An install counts once a day; only today's keyed hashes are kept, never the install id"""
    st = Store(tmp_path / "s.sqlite", ip_secret="k" * 40)
    day0 = 20800 * 86400 + 3600
    st.con.execute("INSERT INTO uploads VALUES ('sharer', ?, 10, 'us', NULL)", (day0 - 3600,))
    st.con.execute("INSERT INTO uploads VALUES ('quiet', ?, 10, NULL, 'board')", (day0 - 3600,))   # (a leaderboard post isn't sharing)
    for who in ("sharer", "quiet", "sharer", "quiet"):         # (hourly fetches: still one each)
        st.feed_fetched(who, now=day0)
    st.feed_fetched("quiet", now=day0 + 86400)                 # (the next day: yesterday's hashes go)
    assert st.feed_days() == [("2026-12-14", 1, 0), ("2026-12-13", 2, 1)]
    rows = st.con.execute("SELECT day, h FROM feed_seen").fetchall()
    assert [d for d, _ in rows] == [20801] and all("quiet" not in h for _, h in rows)
    text = "\n".join(str(r) for t in ("feed_days", "feed_seen") for r in st.con.execute(f"SELECT * FROM {t}"))
    assert "sharer" not in text and "quiet" not in text


def test_goldfang_gg_downloads_are_counted_a_day_at_a_time_and_sent_on_to_the_file(server, tmp_path):
    """2026-12-19, the owner approved: a daily download count per goldfang.gg file, numbers only. The site keeps no
    access log, so its buttons go through /v1/dl/<file>: a count for the day, then on to the file. Goldfang's own file
    names only; a HEAD (the site deploy's link check) isn't counted"""
    import urllib.request
    url, _ = server

    class NoFollow(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    op = urllib.request.build_opener(NoFollow)

    def hit(name, method="GET"):
        try:
            op.open(Request(f"{url}/v1/dl/{name}", method=method), timeout=10)
        except HTTPError as e:
            return e.code, e.headers.get("Location")
    assert hit("GoldfangCompanionSetup-0.29.104.exe") == (302, "https://goldfang.gg/downloads/GoldfangCompanionSetup-0.29.104.exe")
    assert hit("GoldfangCompanionSetup-0.29.104.exe")[0] == 302
    assert hit("Goldfang-stable.zip")[0] == 302
    assert hit("Goldfang-stable.zip", "HEAD")[0] == 302                    # (not counted)
    assert hit("evil.exe")[0] == 404 and hit("Goldfang-1.0.zip%2F..%2Fx")[0] == 404
    st = Store(tmp_path / "s.sqlite")
    rows = st.dl_days()
    # (the second from the same address the same day isn't counted: 2026-12-20, the security review, one script could
    # make the numbers say anything)
    assert sorted((f, n) for _, f, n in rows) == [("Goldfang-stable.zip", 1), ("GoldfangCompanionSetup-0.29.104.exe", 1)]
    assert [r[1] for r in st.con.execute("PRAGMA table_info(dl_days)")] == ["day", "file", "n"]   # (nothing else kept)
    # another address counts; the next day the same one counts again; only today's keyed hashes are kept
    assert st.downloaded("Goldfang-stable.zip", ip="10.1.2.3") and st.downloaded("Goldfang-stable.zip", ip="10.1.2.3")
    day = int(time.time()) // 86400
    assert st.downloaded("Goldfang-stable.zip", now=(day + 1) * 86400 + 5, ip="10.1.2.3")
    got = {(d, f): n for d, f, n in st.con.execute("SELECT day, file, n FROM dl_days")}
    assert got[(day, "Goldfang-stable.zip")] == 2 and got[(day + 1, "Goldfang-stable.zip")] == 1
    assert {d for (d,) in st.con.execute("SELECT day FROM dl_seen")} == {day + 1}


def test_an_unchanged_feed_isnt_downloaded_again(server, tmp_path, monkeypatch):
    """2026-12-19, the owner ("yes do all three"): 2.7 MB a download at every update came to ~1.6 GB a month a player.
    Now: not asked for again within 30 minutes, and asked with the held feed's ETag, so an unchanged one is a 304"""
    url, pub = server
    src = connect(tmp_path / "feed.sqlite")
    _snapshots(src, 114, 60, 100)
    feed = gzip.compress(json.dumps(PF.build(src, [{"id": 114, "name": "H"}], "us")).encode())
    assert _post(f"{url}/v1/prices/us", feed, {"X-Admin": "s3cret"})[0] == 200
    seen, real = [], PF.net.urlopen

    def counted(req, timeout=60):
        if "/v1/prices/" not in req.full_url:   # (registering for a token)
            return real(req, timeout)
        seen.append(req.get_header("If-none-match"))
        try:
            r = real(req, timeout)
        except HTTPError as e:
            seen[-1] = (seen[-1], e.code)
            raise
        seen[-1] = (seen[-1], r.status)
        return r
    monkeypatch.setattr(PF.net, "urlopen", counted)
    root = tmp_path / "player"
    out = PF.fetch("us", url, root)
    body = out.read_bytes()
    assert seen == [(None, 200)] and (root / "data" / "prices-us.etag").is_file()
    PF.fetch("us", url, root)
    assert len(seen) == 1                                   # (within 30 minutes: not asked)
    old = time.time() - 3600
    os.utime(out, (old, old))
    PF.fetch("us", url, root)
    assert seen[-1][1] == 304 and seen[-1][0] and out.read_bytes() == body and time.time() - out.stat().st_mtime < 60
    # the same feed sent again: still unchanged; a new one: downloaded
    assert _post(f"{url}/v1/prices/us", feed, {"X-Admin": "s3cret"})[0] == 200
    os.utime(out, (old, old))
    PF.fetch("us", url, root)
    assert seen[-1][1] == 304
    newer = json.loads(gzip.decompress(feed))
    newer["at"] += 60
    assert _post(f"{url}/v1/prices/us", gzip.compress(json.dumps(newer).encode()), {"X-Admin": "s3cret"})[0] == 200
    os.utime(out, (old, old))
    PF.fetch("us", url, root)
    assert seen[-1][1] == 200 and PF.load("us", root)["houses"]


def test_your_auction_house_is_named_only_on_a_clear_match(tmp_path):
    """5 prices that match at least, and half as many again as the next house (2026-12-22: no test noticed either go)"""
    con = connect(tmp_path / "p.sqlite")
    now = int(time.time())

    def ask(seen, *matches):
        con.execute("DELETE FROM addon_live")
        con.executemany("INSERT INTO addon_live (item_id, t, price) VALUES (?,?,?)", [(100 + i, now, 1000) for i in range(seen)])
        houses = {str(110 + k): {"name": "Horde Auction House", "items": {str(100 + i): [1, 1000 if i < n else 5000] for i in range(seen)}}
                  for k, n in enumerate(matches)}
        return PF.detect(con, {"houses": houses})["house"]
    assert ask(12, 5) == 110 and ask(12, 4) is None               # (one house: enough prices, or not)
    assert ask(12, 6, 4) == 110 and ask(12, 6, 5) is None and ask(12, 4, 9) == 111
    assert ask(12, 5, 0) == 110 and ask(12) is None and ask(0, 5) is None
