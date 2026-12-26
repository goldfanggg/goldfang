"""One bad value in Goldfang's save file leaves out its own row, never the rest (2026-12-22, random input: the read ended
at it, every hour, and nothing written after it ever came in)."""
import sqlite3

import pytest

from tests.test_analytics import con  # noqa: F401  (pytest fixture)
from wowgold import analytics as A
from wowgold import ingest

NAN = float("nan")


def _db(**over):
    db = {"sessions": [{"char": "Lira Ember - ", "start": 100, "stop": 200, "startMoney": 1, "stopMoney": 2, "startLevel": 5, "startXP": 1},
                       {"char": "Lira Ember - ", "start": 300, "stop": 400, "startMoney": 2, "stopMoney": 9, "startLevel": 5, "startXP": 2}],
          "quests": [{"c": "Lira Ember - ", "t": 100, "q": 7, "x": 10, "m": 5}, {"c": "Lira Ember - ", "t": 200, "q": 8, "x": 10, "m": 5}],
          "learn": {"mob": {30: "14:1.5,2.5"}, "npc": {40: "14:3,4"}, "skip": {7: 1, 8: 2}},
          "paths": {"maps": {1411: {"es": "5:2,6:1"}}},
          "scans": [{"t": 500, "d": "2770:40:3;2771:50:1"}],
          "auctions": {"Lira Ember - ": {1: {"item": 2770, "qty": 5, "buyout": 10, "t": 5}, 2: {"item": 2771, "qty": 5, "buyout": 10, "t": 5}}}}
    db.update(over)
    return db


def _read(con, monkeypatch, db):  # noqa: F811
    for t in ("addon_sessions", "addon_quests", "addon_scans", "addon_auctions", "learn_mobs", "learn_places", "learn_paths", "learn_quests"):
        con.execute(f"DELETE FROM {t}")
    monkeypatch.setattr(ingest, "load_savedvariables", lambda p: {"GoldfangDB": db})
    stats = ingest.ingest_addon(con, None)
    return stats, {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in (
        "addon_sessions", "addon_quests", "addon_scans", "addon_auctions", "learn_mobs", "learn_places", "learn_paths", "learn_quests")}


WHOLE = {"addon_sessions": 2, "addon_quests": 2, "addon_scans": 2, "addon_auctions": 2, "learn_mobs": 1, "learn_places": 1, "learn_paths": 2,
         "learn_quests": 2}


@pytest.mark.parametrize("change,less", [
    ({}, {}),
    ({"sessions": [{"char": "Lira Ember - ", "start": 100, "startLevel": NAN, "startXP": 1}, {"char": "Lira Ember - ", "start": 300}]}, {"addon_sessions": 1}),
    ({"sessions": -1}, {"addon_sessions": 0}),
    ({"quests": [{"c": "Lira Ember - ", "t": 100, "q": 7, "x": {"a": 1}}, {"c": "Lira Ember - ", "t": 200, "q": 8}]}, {"addon_quests": 1}),
    ({"quests": [{"c": "Lira Ember - ", "q": 7}, {"c": "Lira Ember - ", "t": 200, "q": 2 ** 70}]}, {"addon_quests": 0}),
    ({"errors": [{"m": "x", "n": {}, "t": NAN}]}, {}),
    ({"learn": {"mob": {30: "14:1.5,2.5"}, "npc": 5, "skip": {7: 2 ** 70, 8: 2}}}, {"learn_places": 0, "learn_quests": 1}),
    ({"speed": {"tags": {"Guide": {"worst": 5.0, "n": 1e308}}}}, {}),
    ({"mapYards": True, "chars": [1], "liveSets": 3}, {}),
])
def test_a_bad_value_costs_its_own_row(con, monkeypatch, change, less):  # noqa: F811
    stats, rows = _read(con, monkeypatch, _db(**change))
    assert rows == dict(WHOLE, **less)
    if less and "learn" not in change and change != {"sessions": -1}:
        assert stats["bad_rows"] >= 1 and stats["bad_row_latest"]   # (said in the run log)


def test_a_bad_session_or_profession_leaves_every_characters_gold_and_xp(con, monkeypatch):  # noqa: F811
    """one session's gold as a word undid the gold, XP and professions of all your characters, and stayed in the database
    to do it again at every read (the fresh review of 9950f00)"""
    for t in ("gold_observations", "character_xp", "addon_professions"):
        con.execute(f"DELETE FROM {t}")
    good = {"stopLevel": 5, "stopXP": 40, "startLevel": 5}
    db = _db(sessions=[dict(char="Lira Ember - ", start=100, stop=200, startMoney=1, stopMoney="x", **good),
                       dict(char="Oro Ember - ", start=100, stop=200, startMoney=1, stopMoney=70, stopLevel=5, stopXP=40, startLevel="x"),
                       dict(char="Tarn Ember - ", start=100, stop=200, startMoney=1, stopMoney=80, **good)],
             profs={"Lira Ember": {"Mining": [5, 75], "t": "x"}, "Tarn Ember": {"Mining": [6, 75], "t": 9}})
    for _ in range(2):   # (and again at the next read)
        stats, rows = _read(con, monkeypatch, db)
        assert rows["addon_sessions"] == 1 and stats["bad_rows"] >= 2 and stats["bad_row_latest"]
        assert con.execute("SELECT character, copper FROM gold_observations").fetchall() == [("Tarn Ember", 80)]
        assert ("Tarn Ember", 5) in con.execute("SELECT character, level FROM character_xp").fetchall()
        assert con.execute("SELECT character, rank, t FROM addon_professions ORDER BY 1").fetchall() == [("Lira Ember", 5, 0), ("Tarn Ember", 6, 9)]


def test_a_locked_or_full_database_still_ends_the_read(con, monkeypatch):  # noqa: F811
    class Full:
        def __getattr__(self, k):
            return getattr(con, k)

        def execute(self, sql, *a):
            if "addon_quests" in sql:
                raise sqlite3.OperationalError("database or disk is full")
            return con.execute(sql, *a)
    monkeypatch.setattr(ingest, "load_savedvariables", lambda p: {"GoldfangDB": _db()})
    with pytest.raises(sqlite3.OperationalError):
        ingest.ingest_addon(Full(), None)


def test_a_bad_count_in_the_mail_leaves_the_rest_of_it():
    db = {"mailbox": {"Lira Ember": {"t": 5, "items": {2770: 3, "x": 1, 2771: NAN}, "sent": [{"t": 10, "items": {2770: 2}}, 7]}, "Oro Ember": 3}}
    assert A.goldfang_mailboxes(db, now=100) == {"Lira Ember": {2770: 5}}


def test_an_empty_character_name_doesnt_stop_sharing():
    from wowgold import share
    assert share.clean_error("Guide.lua:1: Lira fell", ["", "Lira Ember"]) == "Guide.lua:1: <character> fell"
