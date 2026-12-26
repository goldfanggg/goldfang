"""An upload whose answer was lost is sent again as it was and counted once (2026-12-22, the review: sent afresh, its kills,
hours, gold and sales were added twice). The companion keeps it until the server answers; the server adds an id once. Both
sides still work with one from before. A local server and fictional characters only."""
import gzip
import json
import threading
import time
import urllib.error
from http.server import ThreadingHTTPServer

import pytest

from server import app as A
from server.app import Store
from wowgold import db as D
from wowgold import share


@pytest.fixture
def world(tmp_path):
    """(store, url, how, companion's root, its database): how["lose"] = the server stores the next upload and its answer
    never arrives; how["status"] = it answers this without looking; how["old"] = a server from before upload ids"""
    st, how, posts = Store(tmp_path / "s.sqlite"), {}, []
    base = A.handler(st, tmp_path / "pub")

    class H(base):
        def _send(self, status, body, *a, **k):
            if self.path == "/v1/upload" and how.pop("lose", None):
                self.close_connection = True
                return None
            return super()._send(status, body, *a, **k)

        def do_POST(self):
            if self.path == "/v1/upload":
                posts.append(self.headers.get("X-Upload-Id"))
                if how.get("old"):
                    del self.headers["X-Upload-Id"]
                if how.get("status"):
                    self.rfile.read(int(self.headers["Content-Length"]))
                    return base._send(self, how["status"], b'{"error":"test"}')
            return super().do_POST()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    con = D.connect(tmp_path / "c.sqlite")
    how["posts"] = posts
    yield st, f"http://127.0.0.1:{srv.server_address[1]}", how, tmp_path / "pc", con
    con.close()
    srv.shutdown()


def _loot(con, n, t=None):
    con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty, npc) VALUES ('Tarn Ash', ?, 'mob', -1, ?, 4100)",
                (t or int(time.time()), n))
    con.commit()


def _kills(st):
    return st.con.execute("SELECT COALESCE(SUM(corpses), 0) FROM kills").fetchone()[0]


def _pending(root):
    return (root / "data" / "share_pending.json").is_file()


def _back(root, secs):
    """the companion's clock moved: what it marked and kept is this much older"""
    s = share.state(root)
    s["last"] = {k: v - secs for k, v in (s.get("last") or {}).items()}
    share.save_state(s, root)
    f = root / "data" / "share_pending.json"
    if f.is_file():
        p = json.loads(f.read_text(encoding="utf-8"))
        f.write_text(json.dumps(dict(p, at=p["at"] - secs, to=p["to"] - secs)), encoding="utf-8")


def test_a_lost_answer_counts_once_and_what_came_since_goes_too(world):
    st, url, how, root, con = world
    _loot(con, 10, int(time.time()) - 500)
    how["lose"] = True
    with pytest.raises(Exception):   # noqa: B017  (the connection dropped)
        share.upload(con, url, root)
    assert _kills(st) == 10 and _pending(root)                             # (stored, and the companion doesn't know)
    _back(root, 100)
    _loot(con, 3)
    assert share.upload(con, url, root)["ok"]                              # (all of it read from disk: a restart is the same)
    assert _kills(st) == 13 and not _pending(root)
    assert how["posts"][0] == how["posts"][1] != how["posts"][2]


def test_one_that_never_arrived_is_added_when_it_does(world):
    st, url, how, root, con = world
    _loot(con, 10, int(time.time()) - 500)
    how["status"] = 503
    for _ in range(2):
        with pytest.raises(urllib.error.HTTPError):
            share.upload(con, url, root)
    assert _kills(st) == 0 and _pending(root) and len(set(how["posts"])) == 1
    how["status"] = None
    assert share.upload(con, url, root)["ok"]
    assert _kills(st) == 10 and not _pending(root)


def test_a_kept_upload_never_holds_later_ones_up_for_good(world):
    st, url, how, root, con = world
    _loot(con, 10, int(time.time()) - 500)
    how["status"] = 503
    with pytest.raises(urllib.error.HTTPError):
        share.upload(con, url, root)
    f = root / "data" / "share_pending.json"
    first = json.loads(f.read_text(encoding="utf-8"))
    # refused for good: dropped, and what's new is bundled afresh the next time
    how["status"] = 400
    with pytest.raises(urllib.error.HTTPError):
        share.upload(con, url, root)
    assert not _pending(root)
    how["status"] = None
    # unreadable, another install's, another server's, or already marked sent: dropped, the rest goes
    for bad in ("{", json.dumps(dict(first, install="someoneelse")), json.dumps(dict(first, server="https://example.invalid")),
                json.dumps(dict(first, to=5)), json.dumps(dict(first, body="")), "[]"):
        f.write_text(bad, encoding="utf-8")
        n = len(how["posts"])
        assert share.upload(con, url, root)["ok"]
        assert first["id"] not in how["posts"][n:] and not _pending(root), bad[:60]
    assert _kills(st) == 10


def _aged(root, days):
    f = root / "data" / "share_pending.json"
    p = json.loads(f.read_text(encoding="utf-8"))
    f.write_text(json.dumps(dict(p, at=p["at"] - days * 86400)), encoding="utf-8")


def _quest(con):
    con.execute("INSERT INTO addon_quests (character, t, quest_id, xp, money) VALUES ('Tarn Ash', ?, 7, 100, 50)",
                (int(time.time()) - 500,))
    con.commit()


def test_a_kind_turned_off_since_isnt_sent_from_the_kept_one(world):
    st, url, how, root, con = world
    _loot(con, 10, int(time.time()) - 500)
    _quest(con)
    how["status"] = 503
    with pytest.raises(urllib.error.HTTPError):
        share.upload(con, url, root)
    # (nor kept: the file has it no more, though this try fails too)
    with pytest.raises(urllib.error.HTTPError):
        share.upload(con, url, root, parts={"levelling"})
    p = json.loads((root / "data" / "share_pending.json").read_text(encoding="utf-8"))
    b = json.loads(gzip.decompress(share.base64.b64decode(p["body"])))
    assert p["parts"] == ["levelling"] and b["kills"] == [] and len(b["quests"]) == 1
    how["status"] = None
    assert share.upload(con, url, root, parts={"levelling"})["ok"]
    assert _kills(st) == 0 and not _pending(root)
    assert st.con.execute("SELECT COUNT(*) FROM quests").fetchone()[0] == 1   # (what's still shared arrived)
    share.upload(con, url, root)
    assert _kills(st) == 0                                                 # (turned on again: from now on)


@pytest.mark.parametrize("parts", [set(share.PARTS) - {"errors"}, {"levelling"}, set()])
def test_a_lost_answer_counts_once_whatever_is_turned_off_after_it(world, parts):
    """2026-12-22, the second review: the kept upload was dropped and its rows bundled again (10 became 20)"""
    st, url, how, root, con = world
    _loot(con, 10, int(time.time()) - 500)
    how["lose"] = True
    with pytest.raises(Exception):   # noqa: B017
        share.upload(con, url, root)
    share.upload(con, url, root, parts=parts)
    assert not _pending(root)
    share.upload(con, url, root)
    assert _kills(st) == 10


def test_all_sharing_off_deletes_the_kept_upload(world):
    st, url, how, root, con = world
    share.sharing_off(root, url)
    assert not (root / "data" / "share.json").is_file()                    # (nothing kept: nothing made either)
    _loot(con, 10, int(time.time()) - 500)
    how["lose"] = True
    with pytest.raises(Exception):   # noqa: B017
        share.upload(con, url, root)
    posts = len(how["posts"])
    share.sharing_off(root, url)
    assert not _pending(root) and len(how["posts"]) == posts
    share.upload(con, url, root)
    assert _kills(st) == 10
    from pathlib import Path
    src = (Path(share.__file__).parent / "pipeline.py").read_text(encoding="utf-8")
    assert "_S.sharing_off(root" in src                                    # (each update, while it's off)


@pytest.mark.parametrize("days", [share.PENDING_DAYS + 1, share.RESEND_DAYS + 1])
def test_a_lost_answer_counts_once_after_days_away_too(world, days):
    st, url, how, root, con = world
    _loot(con, 10, int(time.time()) - 500)
    how["lose"] = True
    with pytest.raises(Exception):   # noqa: B017
        share.upload(con, url, root)
    _aged(root, days)
    assert share.upload(con, url, root)["ok"]
    assert _kills(st) == 10 and not _pending(root)
    # one that never arrived gets its one more try, unless the server may have forgotten its id by then
    _back(root, 100)
    _loot(con, 5)
    how["status"] = 503
    with pytest.raises(urllib.error.HTTPError):
        share.upload(con, url, root)
    _aged(root, days)
    if days < share.RESEND_DAYS:
        with pytest.raises(urllib.error.HTTPError):
            share.upload(con, url, root)
        assert not _pending(root)                                          # (that was it: later ones aren't held up)
    how["status"] = None
    assert share.upload(con, url, root)["ok"] and _kills(st) == 10


def test_an_install_the_server_no_longer_holds_keeps_the_token_it_is_given(world):
    """2026-12-22, the second review: it wasn't saved, so the next price fetch got 403 and the companion took a new id"""
    st, url, how, root, con = world
    _loot(con, 10, int(time.time()) - 500)
    share.upload(con, url, root)
    install = share.state(root)["install"]
    assert st.forget(install, really=True)["installs"] == [install]
    assert share.upload(con, url, root)["ok"]
    s = share.state(root)
    assert s["install"] == install and st.known(install, s["token"])


def test_a_new_companion_with_the_server_from_before(world):
    st, url, how, root, con = world
    how["old"] = True
    _loot(con, 10, int(time.time()) - 500)
    assert share.upload(con, url, root)["ok"] and share.upload(con, url, root)["ok"]
    assert _kills(st) == 10 and not _pending(root)


def test_the_server_adds_an_id_once_and_one_without_an_id_as_before(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    tok, now = st.register("tarnpc1")[1]["token"], int(time.time())
    body = gzip.compress(json.dumps({"v": 1, "region": "us", "kills": [[4100, 10]]}).encode())
    for want in (10, 10):
        assert st.accept("tarnpc1", tok, body, now=now, upload_id="a" * 32)[0] == 200
        assert _kills(st) == want
    assert st.accept("tarnpc1", "wrong", body, now=now, upload_id="a" * 32)[0] == 403
    for want in (20, 30):                                                  # (no id, or one that isn't: added, as before)
        st.accept("tarnpc1", tok, body, now=now, upload_id="" if want == 20 else "not an id")
        assert _kills(st) == want
    # one the server couldn't store isn't counted as stored
    assert st.accept("tarnpc1", tok, b"no", now=now, upload_id="b" * 32)[0] == 400
    st.accept("tarnpc1", tok, body, now=now, upload_id="b" * 32)
    assert _kills(st) == 40
    # sent twice at once: once
    ts = [threading.Thread(target=st.accept, args=("tarnpc1", tok, body), kwargs={"now": now, "upload_id": "c" * 32})
          for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert _kills(st) == 50
    A.prune(st.con, now + (A.KEEP_UPLOAD_IDS_DAYS + 1) * 86400)
    assert st.con.execute("SELECT COUNT(*) FROM upload_ids").fetchone()[0] == 0
    assert A.KEEP_UPLOAD_IDS_DAYS > share.RESEND_DAYS > share.PENDING_DAYS
