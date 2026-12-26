"""Price alerts away from the game (wowgold.alerts): what's said, how often, and where a Discord message may go."""
import json

import pytest

from wowgold import alerts as AL
from wowgold import pricefeed as F

NOW = 1_797_800_000
COPPER, LINEN = 2770, 2589
HOOK = "https://discord.com/api/webhooks/123456789012345678/" + "x" * 68


def name(i):
    return {COPPER: "Copper Ore", LINEN: "Linen Cloth"}[i]


def _rows(low, market=100):
    return {COPPER: {"min": low, "market": market}}


def test_a_watched_item_is_cheap_at_80_percent_or_at_your_own_price():
    assert AL.cheap({COPPER: True}, _rows(81), NOW, NOW) == []
    a = AL.cheap({COPPER: True}, _rows(80), NOW, NOW)
    assert AL.message(a, name) == ("Cheap at the auction house", "Copper Ore is listed at 80c, usually 1s")
    assert AL.cheap({COPPER: 70}, _rows(75), NOW, NOW) == []            # your own price decides, not the 80%
    assert "and your price is 70c" in AL.message(AL.cheap({COPPER: 70}, _rows(70), NOW, NOW), name)[1]


def test_old_prices_and_missing_ones_say_nothing():
    assert AL.cheap({COPPER: True}, _rows(10), NOW - 4 * 3600, NOW) == []
    assert AL.cheap({COPPER: True, LINEN: True}, _rows(None), NOW, NOW) == []
    assert AL.undercut([{"character": "Tarn", "item": COPPER, "buyout": 90}], _rows(10), NOW - 4 * 3600, NOW) == []


def _auction(**kw):
    return dict({"character": "Tarn", "item": COPPER, "buyout": 90, "posted": NOW - 7200, "expires": NOW + 7200}, **kw)


def test_an_undercut_needs_a_price_read_after_you_posted_and_an_auction_still_up():
    a = AL.undercut([_auction(), _auction(buyout=95)], _rows(60), NOW, NOW)
    assert AL.message(a, name) == ("Your auctions were undercut", "Copper Ore: your 2 auctions are undercut, 60c against your 90c")
    assert AL.undercut([_auction()], _rows(90), NOW, NOW) == []                     # the cheapest is yours
    assert AL.undercut([_auction(posted=NOW)], _rows(60), NOW - 600, NOW) == []     # read before you posted
    assert AL.undercut([_auction(expires=NOW - 60)], _rows(60), NOW, NOW) == []


def test_said_once_then_again_only_when_it_comes_back_later_or_drops_much_further():
    a = AL.cheap({COPPER: True}, _rows(80), NOW, NOW)
    say, st = AL.decide(a, {}, NOW)
    assert say == a
    say, st = AL.decide(a, st, NOW + 3600)
    assert say == []
    say, st = AL.decide([], st, NOW + 7200)                                  # not cheap any more
    say, st = AL.decide(a, st, NOW + 3 * 3600)                               # back an hour later: too soon
    assert say == []
    assert AL.decide(a, st, NOW + 13 * 3600)[0] == a                         # (still cheap once it may be said again)
    assert AL.decide(a, {a[0]["key"]: {"on": False, "said": NOW + 30 * 86400, "price": 80}}, NOW)[0] == a   # (the clock set back)
    much = AL.cheap({COPPER: True}, _rows(60), NOW, NOW)
    assert AL.decide(much, st, NOW + 4 * 3600)[0] == much
    assert AL.decide([], {"old": {"on": False, "said": NOW - 20 * 86400}, "bad": 3}, NOW) == ([], {})


def test_a_long_list_is_cut_with_a_count():
    a = [dict(AL.cheap({COPPER: True}, _rows(80), NOW, NOW)[0], key=str(i)) for i in range(8)]
    text = AL.message(a, name)[1]
    assert text.count("\n") == AL.MAX_LINES and text.endswith("and 3 more")


def test_only_a_discord_webhook_is_ever_posted_to():
    sent = []

    def post(url, body):
        sent.append((url, json.loads(body)))
        return 204
    for bad in ("http" + HOOK[5:], "https://discord.com.example.net/api/webhooks/123456789012345678/" + "x" * 68,
                HOOK + "@example.net", HOOK + "?wait=1", "https://example.net/", "", None, HOOK[:60]):
        assert not AL.webhook_ok(bad) and AL.send_discord(bad, "t", "x", post) == "gone"
    assert sent == []
    assert AL.send_discord(" " + HOOK + "\n", "Cheap", "@everyone Copper Ore", post) == "sent"
    assert sent[0][0] == HOOK and sent[0][1]["allowed_mentions"] == {"parse": []}


def test_a_deleted_webhook_is_gone_and_trouble_waits():
    assert AL.send_discord(HOOK, "t", "x", lambda u, b: 404) == "gone"
    assert AL.send_discord(HOOK, "t", "x", lambda u, b: 429) == "later"

    def down(u, b):
        raise OSError("no network " + u)
    assert AL.send_discord(HOOK, "t", "x", down) == "later"


def test_the_feed_and_the_saved_watch_list_are_read():
    feed = {"fields": list(F.FIELDS), "houses": {"114": {"at": NOW, "items": {str(COPPER): [100, 80, 5, 1, 9.0, 100, 0.5]}}}}
    assert AL.from_feed(feed, 114) == ({COPPER: {"min": 80, "market": 100}}, NOW)
    assert AL.from_feed(feed, 1) == ({}, 0)
    assert AL.watched({"GoldfangDB": {"settings": {"watch": {COPPER: True, LINEN: False}}}}) == {COPPER: True}
    assert AL.watched({}) == {}


# ------------------------------------------------------------------------------------ in the companion (0.29.125)
def test_your_own_other_character_never_undercuts_you():
    both = [_auction(), _auction(character="Lira", buyout=60)]
    assert AL.undercut(both, _rows(60), NOW, NOW) == []
    assert AL.undercut(both, _rows(55), NOW, NOW)[0]["n"] == 2


def test_a_notification_fits_what_windows_takes():
    a = [dict(AL.cheap({COPPER: True}, _rows(80), NOW, NOW)[0], key=str(i)) for i in range(8)]
    long = lambda i: "Pattern: Robe of the Very Long Name Indeed"   # noqa: E731
    title, text = AL.message(a, long, AL.NOTE_MAX)
    n = text.count("\n")
    assert len(text) <= 255 and len(title) <= 63 and text.endswith(f"and {8 - n} more") and n >= 2
    assert len(AL.message(a[:1], lambda i: "x" * 400, AL.NOTE_MAX)[1]) == AL.NOTE_MAX


def test_the_webhook_is_kept_encrypted_and_only_its_end_is_shown(tmp_path):
    if AL.os.name != "nt":
        pytest.skip("Windows' own encryption")
    assert AL.set_webhook(tmp_path, HOOK) and AL.webhook(tmp_path) == HOOK
    text = (tmp_path / "data" / "alerts.json").read_text(encoding="utf-8")
    assert "discord.com" not in text and "x" * 20 not in text and AL.load(tmp_path)["hook_end"] == "5678"
    assert not AL.set_webhook(tmp_path, "https://example.net/") and AL.webhook(tmp_path) == HOOK
    AL.set_webhook(tmp_path, None)
    assert AL.webhook(tmp_path) is None and "hook_dp" not in AL.load(tmp_path)


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """a PC with one saved file, a database and a price feed: Tarn on Normal (house 114), Lira on PvP (house 113)"""
    monkeypatch.setenv("WOWGOLD_HOME", str(tmp_path))
    from wowgold import companion as C, db
    from wowgold.paths import FOREVER_FLAVOR
    game = tmp_path / "World of Warcraft" / "_forever_"
    sv = game / "WTF" / "Account" / "1#1" / "SavedVariables"
    sv.mkdir(parents=True)
    (game / "Interface" / "AddOns").mkdir(parents=True)
    (game / ".flavor.info").write_text("x " + FOREVER_FLAVOR + " ")
    (sv / "Goldfang.lua").write_text('GoldfangDB = { settings = { watch = { [2770] = true, [15120] = true } }, '
                                     'itemNames = { [2770] = "Copper Ore", [2589] = "Linen Cloth" } }')
    C.write_settings(tmp_path, {"install_dir": str(game.parent), "alerts": {"on": True}})
    con = db.connect(tmp_path / "data" / "wowgold.sqlite")
    for who, rs in (("Tarn Ember", "Normal"), ("Lira Ember", "PvP")):
        con.execute("INSERT INTO addon_characters (character, faction, realm, region, ruleset, t) VALUES (?,?,?,?,?,?)",
                    (who, "H", "", "us", rs, NOW))
        con.execute("INSERT INTO addon_auctions (character, auction_id, item_id, quantity, buyout, status, posted_at, expires_at) "
                    "VALUES (?,?,?,?,?,?,?,?)", (who, 1, LINEN, 5, 300 if rs == "PvP" else 290, "active", NOW - 7200, NOW + 86400))
    con.commit()
    con.close()
    (tmp_path / "data" / "house.json").write_text(json.dumps({"house_id": 114, "rulesets": {"PvP": {"house_id": 113}}}))
    feed = {"v": 1, "at": NOW, "region": "us", "fields": list(F.FIELDS), "varFields": list(F.VAR_FIELDS), "houses": {
        "114": {"at": NOW, "items": {str(COPPER): [100, 70, 5, 1, 9.0, 100, 0.5], str(LINEN): [300, 300, 5, 1, 9.0, 100, 0.5],
                                     "15120": [5000, 900, 5, 1, 1.0, 5000, 0.5]},
                "vars": {"15120": {"12735": [11000, 1, 9], "12747": [900, 1, 9]}}},
        "113": {"at": NOW, "items": {str(COPPER): [100, 100, 5, 1, 9.0, 100, 0.5], str(LINEN): [300, 250, 5, 1, 9.0, 100, 0.5]}}}}
    monkeypatch.setattr(F, "fetch", lambda *a, **kw: None)
    monkeypatch.setattr(F, "load", lambda region, root, now=None: feed)
    return tmp_path, feed


def test_one_look_says_each_find_once_from_each_characters_own_auction_house(pc):
    from wowgold import companion as C
    root, feed = pc
    told, s = [], C.read_settings(root)
    AL.check(root, s, lambda t, x: told.append((t, x)), now=NOW)
    (title, text), = told
    assert title == "Auction house news"
    assert "Copper Ore (Normal) is listed at 70c, usually 1s" in text                    # (the name the game saved)
    assert "Linen Cloth (PvP): your auction is undercut, 2s 50c against your 3s" in text  # (Tarn's, at 114, isn't)
    assert "15120" not in text                                                            # (sold in versions: left out)
    st = AL.load(root)
    assert st["watching"] == 2 and st["auctions"] == 2 and st["recent"][0]["text"] == text and "note" not in st
    AL.check(root, s, lambda t, x: told.append((t, x)), now=NOW + 1800)
    assert len(told) == 1


def test_an_auction_is_held_against_its_own_factions_house_only(pc):
    from wowgold import db
    root, feed = pc
    con = db.connect(root / "data" / "wowgold.sqlite")
    con.execute("INSERT INTO addon_characters (character, faction, realm, region, ruleset, t) VALUES ('Oro Ember','A','','us','Normal',?)", (NOW,))
    con.execute("INSERT INTO addon_auctions (character, auction_id, item_id, quantity, buyout, status, posted_at, expires_at) "
                "VALUES ('Oro Ember',9,?,5,900,'active',?,?)", (LINEN, NOW - 7200, NOW + 86400))
    con.commit()

    def who():
        return {h["house"]: h["characters"] for h in AL.houses(con, root, {}, feed)}
    assert who() == {114: set(), 113: {"Lira Ember"}}                    # (both factions and no name: nobody's)
    feed["houses"]["114"]["name"] = "Horde AH"
    assert who()[114] == {"Tarn Ember"}
    assert "9s" not in str(AL.look(root, AL.options({}), now=NOW)["found"])
    feed["houses"]["114"]["name"] = "Blackwater AH"
    assert who()[114] == {"Tarn Ember", "Oro Ember"}
    con.close()


def test_finds_only_counted_are_named_at_the_next_look(tmp_path, monkeypatch):
    found = [{"key": f"cheap:{i}", "kind": "cheap", "item": i, "price": 80, "usual": 100, "own": None} for i in range(1, 9)]
    monkeypatch.setattr(AL, "look", lambda *a, **kw: {"found": [dict(f) for f in found], "name": lambda i: f"Ore {i}",
                                                      "watching": 8, "auctions": 0, "note": ""})
    told, s = [], {"alerts": {"on": True}}
    for k in range(3):
        AL.check(tmp_path, s, lambda t, x: told.append(x), now=NOW + k * 1800)
    assert len(told) == 2 and "and 3 more" in told[0]
    assert all(f"Ore {i} " in told[0] + told[1] for i in range(1, 9)) and "more" not in told[1]


def test_finds_windows_had_no_room_for_are_named_at_the_next_look(tmp_path, monkeypatch):
    """five long names don't fit one notification: those it dropped were counted, marked said and never named"""
    long = lambda i: f"Pattern: Gloves of the Greatfather's Winter {i}"
    found = [{"key": f"cheap:{i}", "kind": "cheap", "item": i, "price": 80, "usual": 100, "own": None} for i in range(1, 6)]
    monkeypatch.setattr(AL, "look", lambda *a, **kw: {"found": [dict(f) for f in found], "name": long, "watching": 5, "auctions": 0, "note": ""})
    told, s = [], {"alerts": {"on": True}}
    for k in range(4):
        AL.check(tmp_path, s, lambda t, x: told.append(x), now=NOW + k * 1800)
    assert len(told) >= 2 and " more" in told[0] and all(len(x) <= AL.NOTE_MAX for x in told)
    assert all(sum(f"Winter {i} " in x for x in told) == 1 for i in range(1, 6))


def test_only_the_kinds_turned_on_are_said(pc):
    root, _ = pc
    told = []
    AL.check(root, {"alerts": {"on": True, "cheap": False}}, lambda t, x: told.append(x), now=NOW)
    assert len(told) == 1 and "Copper" not in told[0] and "undercut" in told[0]


def test_old_prices_keep_what_was_said_and_say_why(pc):
    root, feed = pc
    told, s = [], {"alerts": {"on": True}}
    AL.check(root, s, lambda t, x: told.append(x), now=NOW)
    AL.check(root, s, lambda t, x: told.append(x), now=NOW + 5 * 3600)
    assert len(told) == 1 and "fresh prices" in AL.load(root)["note"]
    for h in feed["houses"].values():
        h["at"] = NOW + 14 * 3600
    AL.check(root, s, lambda t, x: told.append(x), now=NOW + 14 * 3600)
    assert len(told) == 1                                                                 # (still true: not news)


def test_discord_gets_it_later_when_it_was_down_and_a_gone_webhook_is_forgotten(pc, monkeypatch):
    root, _ = pc
    told, sent = [], []
    monkeypatch.setattr(AL, "webhook", lambda r: HOOK if AL.load(r).get("hook_end") else None)
    AL.keep(root, hook_end="5678")
    AL.check(root, {"alerts": {"on": True}}, lambda t, x: told.append(x), post=lambda u, b: 503, now=NOW)
    assert "later" in AL.load(root)
    AL.check(root, {"alerts": {"on": True}}, lambda t, x: told.append(x), post=lambda u, b: sent.append(b) or 204, now=NOW + 1800)
    assert len(sent) == 1 and b"Copper Ore" in sent[0] and "later" not in AL.load(root) and len(told) == 1
    AL.to_discord(root, ("Cheap", "x"), lambda t, x: told.append(x), post=lambda u, b: 404, now=NOW + 3600)
    st = AL.load(root)
    assert "hook_end" not in st and st["gone"] and "webhook is gone" in told[-1]
    assert AL.send_discord(HOOK, "t", "x", lambda u, b: 403) == "later"                   # (Discord's front door, not the webhook)


def test_it_looks_only_when_on_every_half_hour_and_never_with_the_game_open(pc, monkeypatch):
    from wowgold import companion as C
    root, _ = pc
    assert AL.options({}) == {"on": False, "cheap": True, "undercut": True}
    assert not AL.due({}, root, NOW) and AL.due({"alerts": {"on": True}}, root, NOW)
    AL.keep(root, checked=NOW)
    assert not AL.due({"alerts": {"on": True}}, root, NOW + 1700) and AL.due({"alerts": {"on": True}}, root, NOW + 1800)
    tray, looks = C.Tray(root), []
    monkeypatch.setattr(C, "setup_done", lambda r: True)
    monkeypatch.setattr(AL, "check", lambda *a, **kw: looks.append(tray.checking and tray.busy.locked()))
    monkeypatch.setattr(AL, "game_running", lambda: True)
    assert tray.check_prices() is False and looks == []
    monkeypatch.setattr(AL, "game_running", lambda: False)
    assert tray.check_prices() is True and looks == [True] and not tray.busy.locked() and not tray.checking
    tray.busy.acquire()                                                                   # (an update is running)
    assert tray.check_prices() is False
    tray.busy.release()

    def broken(*a, **kw):
        raise ValueError("x")
    monkeypatch.setattr(AL, "check", broken)
    assert tray.check_prices() is False and not tray.busy.locked() and "didn't finish" in AL.load(root)["note"]


def test_the_alerts_page_turns_them_on_and_never_sees_the_webhook(pc, monkeypatch):
    from wowgold import companion as C
    root, _ = pc
    api = C.Api(root, C.Tray(root))
    monkeypatch.setattr(C.Tray, "check_prices", lambda self: True)
    monkeypatch.setattr(AL, "game_running", lambda: True)
    api.set_alerts("on", False)
    assert api.state()["alerts"]["on"] is False and api.state()["alerts"]["playing"] is False
    api.set_alerts("on", True)
    api.set_alerts("undercut", False)
    api.set_alerts("something else", True)
    assert C.read_settings(root)["alerts"] == {"on": True, "cheap": True, "undercut": False}
    assert api.state()["alerts"]["playing"] is True
    answers = {"how": "gone"}
    monkeypatch.setattr(AL, "send_discord", lambda url, t, x, post=None: answers["how"])
    assert "webhook address" in api.set_webhook("https://example.net/x")["msg"]
    assert api.set_webhook(HOOK)["ok"] is False and AL.webhook(root) is None              # (kept only once a message got there)
    answers["how"] = "sent"
    if AL.os.name == "nt":
        assert api.set_webhook(HOOK)["ok"] and api.state()["alerts"]["discord"] == "5678"
        assert HOOK[-20:] not in json.dumps(api.state()) and "Discord" in api.test_alert()["msg"]
        assert api.set_webhook("")["ok"] and api.state()["alerts"]["discord"] == ""


def test_the_game_saves_the_names_of_what_you_watch_and_have_listed():
    pytest.importorskip("lupa.lua51")
    from tests.test_auctions import DATA, SETUP
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(DATA, setup=SETUP + "\nMOCK.itemName = { [2771] = 'Tin Ore' }\nC_Item = C_Item or {}\n"
                       "C_Item.GetItemNameByID = function(i) return MOCK.itemName[i] end")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    names = lambda: {int(k): v for k, v in (L.globals().GoldfangDB.itemNames or {}).items()}   # noqa: E731
    ns.WatchToggle(2771)
    ns.WatchToggle(3478)                                                                  # (the game hasn't loaded this one)
    assert names() == {2771: "Tin Ore"}
    L.execute("GoldfangDB.auctions = { x = { [1] = { item = 3478, status = 'active' }, [2] = { item = 2589, status = 'sold' } } }")
    L.execute("MOCK.itemName[3478] = 'Coarse Sharpening Stone'; MOCK.itemName[2771] = nil; MOCK.fire('PLAYER_LOGOUT')")
    assert names() == {2771: "Tin Ore", 3478: "Coarse Sharpening Stone"}
    ns.WatchToggle(2771)
    assert names() == {3478: "Coarse Sharpening Stone"}


def test_the_edges_of_what_is_said():
    """the numbers a changed sign or rule slipped past (2026-12-22, one small error at a time put in on purpose)"""
    assert AL.cheap({COPPER: 0}, {COPPER: {"min": 1, "market": 100}}, NOW, NOW) == []          # (not watched any more)
    assert AL.cheap({COPPER: True}, {COPPER: {"min": 1, "market": 100}}, NOW, NOW)[0]["price"] == 1
    a = [{"character": "Tarn Ember", "item": i, "buyout": b, "posted": NOW - 60, "expires": NOW + 60}
         for i, b in ((COPPER, 110), (LINEN, 500), (LINEN, 400))]
    got = AL.undercut(a, {COPPER: {"min": 100}, LINEN: {"min": 300}}, NOW, NOW)
    assert [(x["item"], x["mine"], x["n"]) for x in got] == [(LINEN, 400, 2), (COPPER, 110, 1)]   # (most to lose first)
    assert AL.undercut([dict(a[0], posted=None)], {COPPER: {"min": 100}}, NOW, NOW)[0]["n"] == 1
    # said once, then kept until KEEP_STATE has passed and no longer
    assert "x" in AL.decide([], {"x": {"said": NOW - AL.KEEP_STATE + 1}}, NOW)[1]
    assert "x" not in AL.decide([], {"x": {"said": NOW - AL.KEEP_STATE}}, NOW)[1]


def test_with_one_auction_house_no_ruleset_is_named(pc):
    root, _ = pc
    (root / "data" / "house.json").write_text(json.dumps({"house_id": 114}))
    from wowgold import db
    con = db.connect(root / "data" / "wowgold.sqlite")
    con.execute("DELETE FROM addon_characters WHERE ruleset='PvP'")
    con.execute("DELETE FROM addon_auctions WHERE character='Lira Ember'")
    con.commit()
    con.close()
    found = AL.look(root, AL.options({}), now=NOW)["found"]
    assert found and not any(f.get("where") for f in found)
