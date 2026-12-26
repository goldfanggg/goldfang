"""Ranked seasons (2026-12-09, the owner: "ranks on goldfang.gg for the leaderboard like league of legends or
something"; WoW's metals, three-month seasons, a day's gold an hour out in the world against your level band): the
tiers and points, placement, decay, and the server's days, settling, matches, ladder and a post's own ranks."""
import json

from server import app as A
from server import ranked as R
from server.app import Store

START_DAY = R.SEASONS[0][2] // 86400


# ------------------------------------------------------------------ the rules
def test_tiers_divisions_and_labels():
    assert R.tier(0) == ("Copper", 4, 0) and R.label(0) == "Copper IV"
    assert R.tier(99) == ("Copper", 4, 99) and R.tier(100) == ("Copper", 3, 0)
    assert R.label(399) == "Copper I" and R.label(400) == "Bronze IV"
    assert R.label(R.TIER_FP * 4 + 250) == "Gold II"
    assert R.tier(R.TOP_FROM + 350) == ("Arcanite", 1, 50)
    assert R.tier(R.TOP_FROM + 900) == ("Arcanite", 1, 600)      # (Arcanite I keeps counting)


def test_points_win_the_top_half_by_how_far_up():
    assert R.points(0.5) == 18 and R.points(1.0) == 32 and R.points(0.75) == 25
    assert R.points(0.49) < 0 and R.points(0.0) == -24 and R.points(0.25) == -19
    assert R.standing(50, [10, 20, 30, 40]) == 1.0 and R.standing(5, [10, 20]) == 0.0
    assert R.standing(20, [10, 20, 30, 40]) == 0.375                # (a tie counts half)


def test_placement_puts_the_middle_in_silver_and_the_best_in_arcanite():
    assert R.placement_fp(0.0) == 0 and R.label(R.placement_fp(0.1)) == "Copper II"
    assert R.label(R.placement_fp(0.5)) == "Silver IV"
    assert R.label(R.placement_fp(0.70)) == "Gold IV"
    assert R.tier(R.placement_fp(0.9))[0] == "Mithril"
    assert R.label(R.placement_fp(0.995)) == "Arcanite IV"


def test_decay_only_from_mithril_after_two_weeks_away():
    gold = R.TIER_FP * 4 + 50
    assert R.decayed(gold, 0, 100) == gold                          # (Gold never decays)
    high = R.DECAY_FROM + 300
    assert R.decayed(high, 100, 100 + R.DECAY_AFTER) == high
    assert R.decayed(high, 100, 100 + R.DECAY_AFTER + 4) == high - 4 * R.DECAY_FP
    assert R.decayed(high, 100, 100 + 400) == R.DECAY_FROM


def test_seasons():
    assert R.season_of(R.SEASONS[0][2] - 1) is None and R.season_of(R.SEASONS[0][2])[1] == "Preseason"
    two = ((0, "Preseason", 100, 200), (1, "Season 1", 200, 300))
    assert R.season_of(150, two)[0] == 0 and R.season_of(250, two)[0] == 1 and R.season_of(300, two) is None


# ------------------------------------------------------------------ the server
def _store(tmp_path, n=6):
    st = Store(tmp_path / "s.sqlite")
    toks = {f"inst{i}": st.register(f"inst{i}")[1]["token"] for i in range(n)}
    # (before the season's first day, not the clock's: 5 days before now stopped covering the test's days once the
    # real date reached the season's sixth, 2026-12-15)
    st.con.execute("UPDATE installs SET first = ?", ((START_DAY - 5) * 86400,))
    st.con.execute("INSERT INTO uploads (install, t, bytes, region) SELECT install, first, 0, NULL FROM installs")
    st.con.commit()
    return st, toks


def _cid(i):
    return f"{i:016x}"


def _post(st, inst, tok, i, days, now, name=None, level=40, region="us"):
    row = [_cid(i), name or f"Player {chr(65 + i)}", region, level, 100_000, 3.0, 0]
    body = {"chars": [row], "off": [], "days": [[_cid(i), d, level, earned, hours] for d, earned, hours in days]}
    return st.board_post(inst, tok, json.dumps(body).encode(), now=now)


def _day_end(day):
    return (day + 1) * 86400 + R.SETTLE_AFTER + 60


def test_days_are_checked_kept_and_left_out_when_off_range(tmp_path):
    st, toks = _store(tmp_path, 1)
    now = (START_DAY + 3) * 86400 + 3600
    s, ans = _post(st, "inst0", toks["inst0"], 0, [(START_DAY + 3, 50_000, 2.0), (START_DAY - 20, 1, 1.0)], now)
    assert s == 200 and "ranked" in ans
    assert st.con.execute("SELECT day FROM ranked_days").fetchall() == [(START_DAY + 3,)]
    bad = {"chars": [[_cid(0), "Player A", "us", 40, 0, 1.0, 0]], "days": [[_cid(9), START_DAY + 3, 40, 1, 1.0]]}
    assert st.board_post("inst0", toks["inst0"], json.dumps(bad).encode(), now=now)[0] == 400
    bad["days"] = [[_cid(0), START_DAY + 3, 40, 1, 30.0]]                           # (more hours than a day)
    assert st.board_post("inst0", toks["inst0"], json.dumps(bad).encode(), now=now)[0] == 400
    off = {"chars": [], "off": [_cid(0)]}
    assert st.board_post("inst0", toks["inst0"], json.dumps(off).encode(), now=now)[0] == 200
    assert st.con.execute("SELECT COUNT(*) FROM ranked_days").fetchone()[0] == 0


def test_a_day_settles_into_matches_placement_then_points(tmp_path):
    st, toks = _store(tmp_path, 6)
    # six players in the 30-49 band; player 5 earns the most an hour each day, player 0 the least
    for k in range(6):
        day = START_DAY + k
        for i in range(6):
            _post(st, f"inst{i}", toks[f"inst{i}"], i, [(day, (i + 1) * 20_000, 2.0)], now=day * 86400 + 80_000)
        st.ranked_settle(_day_end(day))
    mine = st.ranked_mine("inst5", _day_end(START_DAY + 5))[_cid(5)]
    assert mine["placement"] == 5 and mine["matches"] == 6 and mine["wins"] == 6
    # five placement matches near the top (standing 11/12), then a win's points
    assert mine["tier"] in ("Mithril", "Thorium") and mine["last"]["delta"] == R.points(11 / 12)
    low = st.ranked_mine("inst0", _day_end(START_DAY + 5))[_cid(0)]
    assert low["tier"] == "Copper" and low["last"]["delta"] < 0 and low["wins"] == 0
    # each match once
    assert st.ranked_settle(_day_end(START_DAY + 6)) == 0
    page = st.ranked("us", _day_end(START_DAY + 5))
    assert page["season"]["name"] == "Preseason" and sum(page["spread"].values()) == 6
    assert [x["name"] for x in page["ladder"]][:1] == [A.ANON]       # (names show once approved)
    assert page["ladder"][0]["fp"] >= page["ladder"][-1]["fp"] and page["top"] == []
    assert json.loads(st.ranked_json("us", _day_end(START_DAY + 5)))["season"]["id"] == 0


def test_too_few_players_short_days_and_caps_are_no_match(tmp_path):
    st, toks = _store(tmp_path, 6)
    day = START_DAY + 1
    for i in range(4):                                                   # (four players: below MIN_BAND)
        _post(st, f"inst{i}", toks[f"inst{i}"], i, [(day, 50_000, 2.0)], now=day * 86400 + 80_000)
    st.ranked_settle(_day_end(day))
    assert st.con.execute("SELECT COUNT(*) FROM ranked_matches WHERE delta IS NULL").fetchone()[0] == 4
    assert st.con.execute("SELECT COUNT(*) FROM ranked").fetchone()[0] == 0
    day += 1
    for i in range(6):
        hours = 0.2 if i == 0 else 2.0                                  # (under half an hour: no match)
        earned = 2.0 * A.BAND_CAP["30-49"] * 2 if i == 1 else 50_000    # (over the band's cap: no match)
        _post(st, f"inst{i}", toks[f"inst{i}"], i, [(day, int(earned), hours)], now=day * 86400 + 80_000)
    st.ranked_settle(_day_end(day))
    # (six posted, two left out: four count, too few for the band, so no one has a match that day)
    assert st.con.execute("SELECT n FROM ranked_bands WHERE day=? AND band='30-49'", (day,)).fetchone()[0] == 4
    assert st.con.execute("SELECT COUNT(*) FROM ranked_matches WHERE day=? AND delta IS NULL", (day,)).fetchone()[0] == 6


def test_a_late_day_plays_against_its_stored_band(tmp_path):
    st, toks = _store(tmp_path, 7)
    day = START_DAY + 1
    for i in range(6):
        _post(st, f"inst{i}", toks[f"inst{i}"], i, [(day, (i + 1) * 20_000, 2.0)], now=day * 86400 + 80_000)
    st.ranked_settle(_day_end(day))
    _post(st, "inst6", toks["inst6"], 6, [(day, 200_000, 2.0)], now=_day_end(day) + 3600)   # (sent the next evening)
    st.ranked_settle(_day_end(day) + 7200)
    pct = st.con.execute("SELECT pct FROM ranked_matches WHERE install='inst6'").fetchone()[0]
    assert pct == 1.0


def test_a_session_past_midnight_keeps_its_loot_on_the_day_it_started(tmp_path):
    # 2026-12-10: the companion test, run at 22:51 UTC, had a session's loot after midnight counted on neither day
    from wowgold import db as D
    from wowgold import share
    con = D.connect(tmp_path / "t.sqlite")
    day = 20000 * 86400
    now = day + 86400 + 5 * 3600                               # 05:00 UTC the next day
    con.execute("INSERT INTO addon_characters (character, level, region) VALUES ('Tarn Ember', 34, 'us')")
    con.execute("INSERT INTO addon_sessions (character, start, stop, field_seconds, field_money) VALUES ('Tarn Ember', ?, ?, 7200, 1000)",
                (day + 23 * 3600, day + 86400 + 3600))           # 23:00 to 01:00
    con.execute("INSERT INTO addon_sessions (character, start, stop, field_seconds, field_money) VALUES ('Tarn Ember', ?, ?, 3600, 500)",
                (day + 86400 + 3 * 3600, day + 86400 + 4 * 3600))   # 03:00 to 04:00, the next day
    for t, qty in ((day + 23 * 3600 + 60, 1), (day + 86400 + 1800, 2), (day + 86400 + 3 * 3600 + 60, 4)):
        con.execute("INSERT INTO addon_loot (character, t, kind, item_id, qty) VALUES ('Tarn Ember', ?, 'mob', 2589, ?)", (t, qty))
    days = {d: e for d, _, e, _ in share.day_stats(con, now, price={2589: 100.0})["Tarn Ember"]}
    assert days == {20000: 1000 + 300, 20001: 500 + 400}       # (the 00:30 loot with the session it fell in)
    assert sum(days.values()) == share.week_stats(con, now, price={2589: 100.0})["Tarn Ember"]["earned"]


# ------------------------------------------------------------------ the companion
def test_the_companion_sends_each_day_and_keeps_its_ranks(tmp_path):
    import threading
    from http.server import ThreadingHTTPServer
    from tests.test_board import NOW, PRICE, _con
    from wowgold import share
    con = _con(tmp_path)
    days = share.day_stats(con, NOW, price=PRICE)
    week = share.week_stats(con, NOW, price=PRICE)
    # (each day as the week counts it: the days add up to the week)
    assert sum(e for _, _, e, _ in days["Tarn Ember"]) == week["Tarn Ember"]["earned"]
    assert all(NOW // 86400 - 7 <= d <= NOW // 86400 for d, *_ in days["Tarn Ember"])
    db = {"board": {"Tarn Ember - Doomhowl": {"on": True, "name": "Big Tusk", "t": 1}}}
    who = {}
    body, on, _ = share.board_payload(db, con, "inst1", [], NOW, price_days := None, cid_key="k", who=who) \
        if False else share.board_payload(db, con, "inst1", [], NOW, cid_key="k", who=who, days=days,
                                          stats=week)
    assert who == {on[0]: "Tarn Ember"} and body["days"] and all(r[0] == on[0] for r in body["days"])
    st = Store(tmp_path / "s.sqlite")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), A.handler(st, tmp_path / "pub"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    root = tmp_path / "root"
    try:
        assert share.send_board(con, db, f"http://127.0.0.1:{srv.server_address[1]}", root)["sent"] == 1
        assert st.con.execute("SELECT COUNT(*) FROM ranked_days").fetchone()[0] >= 1
        # (the server's answer kept by character; nothing played yet, so empty until a match)
        assert share.state(root).get("ranked") == {}
        install = share.state(root)["install"]
        cid = share.board_cid(install, "Tarn Ember", share.state(root)["board_key"])
        st.con.execute("INSERT INTO ranked VALUES (0, ?, ?, 1650, 5, '[]', 6, 5, 1650, ?, 22, 0.8)",
                       (install, cid, NOW // 86400 - 1))
        st.con.commit()
        share.send_board(con, db, f"http://127.0.0.1:{srv.server_address[1]}", root)
        if R.season_of(int(__import__("time").time())) is not None:   # (before the preseason the server has none)
            got = share.state(root)["ranked"]["Tarn Ember"]
            assert got["label"] == "Gold IV" and got["last"]["delta"] == 22
    finally:
        srv.shutdown()


# ------------------------------------------------------------------ the Hoard's first finds (2026-12-10)
def test_first_finds_are_kept_shown_first_and_counted(tmp_path):
    st, toks = _store(tmp_path, 3)
    t0 = A.HOARD_START + 3600
    now = t0 + 86400
    for i, t in ((0, t0 + 50), (1, t0 + 10), (2, t0 + 99)):
        body = {"chars": [[_cid(i), f"Player {chr(65 + i)}", "us", 40, 0, 1.0, 0]],
                "finds": [[_cid(i), 12976, t], [_cid(i), 777, A.HOARD_START - 5]]}   # (the second: before the Hoard)
        assert st.board_post(f"inst{i}", toks[f"inst{i}"], json.dumps(body).encode(), now=now)[0] == 200
    page = st.hoard("us", now)
    assert page["found"] == {"12976": 3} and [f["item"] for f in page["first"]] == [12976]
    assert page["first"][0]["t"] == t0 + 10 and page["first"][0]["name"] == A.ANON      # (inst1 first; names once approved)
    # a find for another character than the post sends, or too many: refused
    bad = {"chars": [[_cid(0), "Player A", "us", 40, 0, 1.0, 0]], "finds": [[_cid(9), 1, t0]]}
    assert st.board_post("inst0", toks["inst0"], json.dumps(bad).encode(), now=now)[0] == 400
    # turning a character off takes its finds with it
    assert st.board_post("inst1", toks["inst1"], json.dumps({"chars": [], "off": [_cid(1)]}).encode(), now=now)[0] == 200
    assert st.hoard("us", now)["found"] == {"12976": 2}


def test_the_companion_sends_new_finds_once(tmp_path):
    from tests.test_board import NOW, PRICE, _con
    from wowgold import share
    con = _con(tmp_path)
    db = {"board": {"Tarn Ember - Doomhowl": {"on": True, "name": "Big Tusk", "t": 1}},
          "hoard": {12976: {"t": NOW - 100, "c": "Tarn Ember - Doomhowl"}, 935: {"t": NOW - 50, "c": "Someone Else - Doomhowl"}}}
    body, on, _ = share.board_payload(db, con, "inst1", [], NOW, stats=share.week_stats(con, NOW, price=PRICE), days={})
    assert body["finds"] == [[on[0], 12976, NOW - 100]]                   # (only the turned-on character's)
    # (found while the PC's clock was a year ahead: it isn't sent, and what's found after the clock is right again is)
    odd = json.loads(json.dumps(db, default=str))
    k = next(iter(odd["hoard"]))
    odd["hoard"][k]["t"] = NOW + 400 * 86400
    items = lambda b: {r[1] for r in b["finds"]}   # noqa: E731
    assert int(k) not in items(share.board_payload(odd, con, "inst1", [], NOW, stats={}, days={})[0])
    late = dict(odd, hoard={k: dict(odd["hoard"][k], t=NOW + 400)})
    assert items(share.board_payload(late, con, "inst1", [], NOW + 500, stats={}, days={}, hoard_since=NOW + 400 * 86400)[0]) == {int(k)}
    body, _, _ = share.board_payload(db, con, "inst1", [], NOW, stats={}, days={}, hoard_since=NOW - 100)
    assert body["finds"] == []


def test_the_server_knows_every_hoard_item_the_addon_ships():
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "addon" / "Goldfang" / "HoardData.lua").read_text(encoding="utf-8")
    ids = {int(row.split("^")[0]) for packed in re.findall(r'packed = "(.*?)"', src) for row in packed.split("~")}
    assert len(ids) >= 799 and ids - A.HOARD_IDS == set()               # (add these to server/hoard_ids.py)


def test_made_up_and_backdated_finds_dont_take_the_page(tmp_path):
    """2026-12-22, the review: one install's post could fill the page with items that aren't the Hoard's, and claim
    any item's first find with an early time"""
    st, toks = _store(tmp_path, 3)
    now = A.HOARD_START + 20 * 86400

    def post(i, finds, at):
        body = {"chars": [[_cid(i), f"Player {chr(65 + i)}", "us", 40, 0, 1.0, 0]], "finds": [[_cid(i), *f] for f in finds]}
        assert st.board_post(f"inst{i}", toks[f"inst{i}"], json.dumps(body).encode(), now=at)[0] == 200
    post(0, [(12976, now - 3600)], now)
    post(1, [(12976, A.HOARD_START)] + [(9_000_000 + k, now) for k in range(150)], now + 60)
    page = st.hoard("us", now + 120)
    assert page["found"] == {"12976": 2} and len(page["first"]) == 1
    assert page["first"][0]["t"] == now - 3600                           # (told first, and in time: still the first)
    assert st.con.execute("SELECT COUNT(*) FROM hoard_finds").fetchone()[0] == 152   # (kept: a newer addon's items)
    # a real find told late (the PC was off for a week) counts, on its own date, when no one was before it
    post(2, [(935, now - 7 * 86400)], now)
    first = {f["item"]: f["t"] for f in st.hoard("us", now + 120)["first"]}
    assert first[935] == now - 7 * 86400


def test_an_installs_finds_are_capped(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "MAX_INSTALL_FINDS", 3)
    st, toks = _store(tmp_path, 1)
    now = A.HOARD_START + 86400
    ids = sorted(A.HOARD_IDS)[:5]
    body = {"chars": [[_cid(0), "Player A", "us", 40, 0, 1.0, 0]], "finds": [[_cid(0), i, now] for i in ids]}
    for _ in range(2):
        assert st.board_post("inst0", toks["inst0"], json.dumps(body).encode(), now=now)[0] == 200
    assert st.con.execute("SELECT COUNT(*) FROM hoard_finds").fetchone()[0] == 3


def test_a_new_pc_not_counted_yet_doesnt_take_you_off_the_ladder(tmp_path):
    """2026-12-22, the second review: as on the boards, the newest of an account's two rows was chosen first"""
    st, toks = _store(tmp_path, 2)
    day = A.R.season_of(A.HOARD_START)[2] // 86400 + 10
    now = day * 86400 + 100
    s = A.R.season_of(now)[0]
    for i in range(2):
        body = {"chars": [[_cid(i), "Player A", "us", 40, 0, 1.0, 0]]}
        st.con.execute("UPDATE names SET owner='inst0'")
        st.con.commit()
        if i:
            code = st.move_start("inst0", toks["inst0"], now=now)[1]["code"]
            assert st.move_join("inst1", toks["inst1"], json.dumps({"code": code}).encode(), now=now)[1]["joined"]
        assert st.board_post(f"inst{i}", toks[f"inst{i}"], json.dumps(body).encode(), now=now + i)[0] == 200
        st.con.execute("INSERT INTO ranked (season, install, cid, fp, placed, matches, wins, best, last_day) "
                       "VALUES (?,?,?,?,?,5,3,?,?)", (s, f"inst{i}", _cid(i), 1000 + i, A.R.PLACEMENT, 1000 + i, day))
    st.review_names(["Player A"], "ok")
    fps = lambda: [(x["name"], x["fp"]) for x in st.ranked("us", now + 60)["ladder"]]   # noqa: E731
    assert fps() == [("Player A", 1001)]                                 # (both counted: the newest)
    st.con.execute("UPDATE installs SET first=? WHERE install='inst1'", (now,))
    st.con.commit()
    assert fps() == [("Player A", 1000)]
