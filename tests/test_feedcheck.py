"""A price feed far off the last one is held back (2026-12-19, the security review's M3), on the share server
(server/app.py put_prices) and in the companion (wowgold/pricefeed.py fetch); the next feed agreeing with the one held
back is taken, so a real shift isn't stuck. Both copies of feed_shift run on the same cases. Made-up houses and prices"""
import gzip
import json
import time

import pytest

from server import app as A
from wowgold import pricefeed as P


def feed(scale=1.0, houses=6, items=60, at=None, drop_items=0):
    return {"v": 1, "region": "us", "at": at or int(time.time()),
            "houses": {str(h): {"items": {str(i): [int((100 + i * 7) * scale), int((90 + i * 7) * scale), 5, 2, 1, 0, 0]
                                          for i in range(items - drop_items)}} for h in range(houses)}}


CASES = [
    (feed(1.0), feed(1.1), ""),                                   # ordinary drift
    (feed(1.0), feed(2.5), ""),                                   # a big but believable rise
    (feed(1.0), feed(10.0), "prices 10.00 times"),                # silver read as copper, say
    (feed(1.0), feed(0.01), "prices 0.01 times"),                 # copper read as silver
    (feed(1.0), feed(1.0, houses=2), "only 2 of the last feed's 6"),
    (feed(1.0), feed(1.0, drop_items=50), "only 60 item prices where the last feed had 360"),
    ({}, feed(10.0), ""),                                          # nothing to compare with
]


@pytest.mark.parametrize("old,new,why", CASES)
def test_both_copies_of_the_rule_agree(old, new, why):
    for f in (A.feed_shift, P.feed_shift):
        got = f(old, new)
        assert (why in got) if why else got == "", (f.__module__, got)


def test_one_house_shifting_alone_is_held_back_only_between_close_feeds():
    """(2026-12-20, the security review's L1: measured, a house's middle hourly change never left 1.0; a day apart
    one house's prices may really move, so feeds further apart than ITEM_HOURS aren't judged house by house)"""
    t = int(time.time())
    new = feed(1.0, at=t + 3600)
    for row in new["houses"]["0"]["items"].values():
        row[0], row[1] = row[0] * 5, row[1] * 5
    for f in (A.feed_shift, P.feed_shift):
        assert f(feed(1.0, at=t), new).startswith("prices at house 0 5.00 times")
        assert f(feed(1.0, at=t - 86400), new) == ""
        both = feed(1.0, at=t + 3600)
        for row in both["houses"]["0"]["items"].values():
            row[0], row[1] = row[0] * 2, row[1] * 2   # (a house doubling: let through)
        assert f(feed(1.0, at=t), both) == ""


def test_a_few_items_far_off_across_houses_are_held_back():
    """the review's case: only the 20 or 30 items worth flipping changed 10 times, so the middle of the middles stays 1.0"""
    t = int(time.time())
    new = feed(1.0, at=t + 3600)
    for h in new["houses"].values():
        for i in ("3", "7", "11"):
            h["items"][i][0], h["items"][i][1] = h["items"][i][0] * 10, h["items"][i][1] * 10
    for f in (A.feed_shift, P.feed_shift):
        got = f(feed(1.0, at=t), new)
        assert got.startswith("3 items priced over 5 times") and "(11, 3, 7)" in got, got
        assert f(feed(1.0, at=t - 86400), new) == ""                 # (a day apart: items really move)
    one = feed(1.0, at=t + 3600)
    for h in list(one["houses"].values())[:2]:                       # (in 2 of 6 houses: its middle change is 1)
        h["items"]["3"][0] *= 10
    one["houses"]["5"]["items"]["9"][0] *= 10                     # (one house alone can swing one item)
    assert A.feed_shift(feed(1.0, at=t), one) == "" and P.feed_shift(feed(1.0, at=t), one) == ""


def test_the_held_feed_sent_again_isnt_agreement(tmp_path):
    """a real shift is taken when a newer feed agrees with the held one; the same feed sent twice isn't that"""
    pub = tmp_path / "published"
    now = int(time.time())
    assert A.put_prices(pub, "us", gz(feed(1.0, at=now)), now=now)[0] == 200
    bad = gz(feed(10.0, at=now + 3600))
    assert A.put_prices(pub, "us", bad, now=now + 3600)[0] == 409
    assert A.put_prices(pub, "us", bad, now=now + 3700)[0] == 409
    assert A.put_prices(pub, "us", gz(feed(10.0, at=now + 7200)), now=now + 7200)[0] == 200


def gz(f):
    return gzip.compress(json.dumps(f).encode())


def test_the_server_holds_a_far_off_feed_back_and_takes_the_next_that_agrees(tmp_path):
    pub = tmp_path / "published"
    now = int(time.time())
    assert A.put_prices(pub, "us", gz(feed(1.0, at=now)), now=now)[0] == 200
    status, ans = A.put_prices(pub, "us", gz(feed(10.0, at=now + 3600)), now=now + 3600)
    assert status == 409 and "held back: prices 10.00 times" in ans["error"]
    served = json.loads(gzip.decompress((pub / "prices-us.json.gz").read_bytes()))
    assert served["at"] == now                                           # (the good one still served)
    why = json.loads((tmp_path / "held" / "prices-us.why.json").read_text(encoding="utf-8"))
    assert why["why"].startswith("prices 10.00 times") and not (pub / "held").exists()
    # the next feed agreeing with the held one: a real shift, taken; the held files go
    assert A.put_prices(pub, "us", gz(feed(10.5, at=now + 7200)), now=now + 7200)[0] == 200
    assert not (tmp_path / "held" / "prices-us.json.gz").exists() and not (tmp_path / "held" / "prices-us.why.json").exists()
    # the author can send one through at once
    assert A.put_prices(pub, "us", gz(feed(0.5, houses=1, at=now + 9000)), now=now + 9000)[0] == 409
    assert A.put_prices(pub, "us", gz(feed(0.5, houses=1, at=now + 9000)), now=now + 9000, force=True)[0] == 200
    # a last feed days old isn't compared with (prices drift)
    assert A.put_prices(pub, "us", gz(feed(30.0, at=now + 5 * 86400)), now=now + 5 * 86400)[0] == 200


def test_the_companion_keeps_its_last_feed_when_a_download_is_far_off(tmp_path, monkeypatch):
    root = tmp_path
    now = int(time.time())
    served = {"body": gz(feed(1.0, at=now))}

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(P.net, "urlopen", lambda req, timeout=0: R())
    monkeypatch.setattr(P.net, "read", lambda r, *a: served["body"])
    from wowgold import share
    monkeypatch.setattr(share, "credentials", lambda root, server: ("inst", "tok"))
    P.fetch("us", "https://share.goldfang.gg", root)
    assert P.load("us", root)["at"] == now
    served["body"] = gz(feed(10.0, at=now + 3600))
    with pytest.raises(P.FeedHeld) as e:   # (an hour on: past pricefeed.FETCH_EVERY)
        P.fetch("us", "https://share.goldfang.gg", root, now=now + 3600)
    assert "prices 10.00 times" in str(e.value)
    assert P.load("us", root)["at"] == now                                # (the last one stays in use)
    served["body"] = gz(feed(10.2, at=now + 7200))                        # (the next agrees with the held one: taken)
    P.fetch("us", "https://share.goldfang.gg", root, now=now + 7200)
    assert P.load("us", root)["at"] == now + 7200
    assert not (root / "data" / "prices-us.held.json.gz").exists()


def test_a_feed_that_unpacks_too_far_is_refused_on_both_sides(tmp_path, monkeypatch):
    """2026-12-20, the security review: the server unpacked the feed (and the last and held ones) with no cap, and the
    companion allowed 300 MB of JSON"""
    pub = tmp_path / "published"
    pub.mkdir()
    monkeypatch.setattr(A, "MAX_FEED_INFLATED", 1_000_000)
    bomb = gzip.compress(b"{" + b" " * 2_000_000 + b"}")
    status, ans = A.put_prices(pub, "us", bomb)
    assert status == 400 and "expands too far" in ans["error"]
    assert A.put_prices(pub, "us", b"\x1f\x8b not really gzip")[0] == 400
    assert A.put_prices(pub, "us", gz(feed(1.0))[:-12])[0] == 400               # (cut short)
    assert A.put_prices(pub, "us", gz(feed(1.0)))[0] == 200                     # (a real one still goes in)
    assert P.FEED_UNPACKED == 60_000_000
    from wowgold import net
    with pytest.raises(ValueError):
        net.gunzip(gzip.compress(b"x" * 2_000), limit=1_000)


def test_a_download_cut_short_never_replaces_the_last_feed(tmp_path, monkeypatch):
    """2026-12-22, the product review: the connection dropping partway through left an unreadable feed over the good one,
    and a player without API keys had no prices until the server's next"""
    import gzip
    import io
    import json
    import pytest
    from wowgold import net, pricefeed as P, share

    whole = gzip.compress(json.dumps({"v": 1, "at": 1_800_000_000, "region": "us", "houses": {"1": {"items": {}}}}).encode() * 1)
    out = tmp_path / "data" / "prices-us.json.gz"
    out.parent.mkdir()
    out.write_bytes(whole)
    monkeypatch.setattr(share, "credentials", lambda root, server: ("installtarn", "t"))

    class Reply(io.BytesIO):
        headers, length = {}, None
    for body, left in ((whole[:-20], 20), (whole[:-20], None), (b"<html>busy</html>", None), (gzip.compress(b"[1]"), None)):
        r = Reply(body)
        r.length = left
        monkeypatch.setattr(net, "urlopen", lambda req, timeout=0, r=r: r)
        with pytest.raises((OSError, ValueError)):
            P.fetch("us", "https://share.goldfang.gg", tmp_path, now=4_000_000_000)
        assert out.read_bytes() == whole
