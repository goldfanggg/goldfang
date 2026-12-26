"""A brand-new character on a fresh install with no companion (2026-12-13, the addon-only review: ~127 downloads and 10
companion installs, so most players see only this): Goldfang and its guide as a release ships them (release-data/'s
quest data, the guide's part and the region price snapshot; the companion's files as the source stubs), an Orc and a
Human at level 1 in their starting zones. Every Details page, the tour and the hour plan read as a player would."""
import re
import pytest

pytest.importorskip("lupa.lua51")
from wowgold import dataformat as DF   # noqa: E402
from wowgold import dryrun as D   # noqa: E402

REL = D.ROOT / "release-data"
if not (REL / "Quests.lua").is_file() or not (REL / "PricesShipped.lua").is_file():
    pytest.skip("no release-data/ (run from the source)", allow_module_level=True)

GUIDE = D.SRC.parent / "Goldfang_Guide"
ZONES = {"Orc": "Durotar", "Human": "Elwynn Forest"}
PAGES = ["today", "plan", "gold", "market", "flips", "professions", "route", "guide", "quests", "dungeons", "classquests",
         "events", "reputation", "review", "characters", "trophies", "hoard", "farming"] + \
    ["settings_" + k for k in ("goal", "guide", "quests", "money", "fun", "characters", "display", "help")]


def boot(race, level=1, money=0, zone=None):
    """the shipped install, a level 1 of this race with nothing (no money, quests, professions), logged in. A higher
    level (2026-12-21, the addon-only review at 52 and 60) logs in there with `money` copper, in `zone`, every quest
    more than 2 levels under it done"""
    shipped = {DF.SHIPPED["quests"]: DF.shipped_text((REL / "Quests.lua").read_text(encoding="utf-8"), "quests"),
               DF.SHIPPED["guide"]: DF.shipped_text((REL / "GuideData.lua").read_text(encoding="utf-8"), "guide"),
               "PricesShipped.lua": (REL / "PricesShipped.lua").read_text(encoding="utf-8")}
    L = D.runtime()
    r_name, r_file, r_id, faction = D.RACES[race]
    zone = zone or ZONES[race]
    L.execute(f"MOCK.race = {{ '{r_name}', '{r_file}', {r_id}, '{faction}' }}; MOCK.mapID = {D.ZONE_MAPS.get(zone, 1429)};"
              " MOCK.newChar = true; MOCK.noProfessions = true")
    L.execute(D.GAME)
    L.execute(D.REAL_MAP)
    L.execute("GetCurrentRegion = function() return 1 end")   # (the Americas: the snapshot's "us" prices)
    D.identity(L, ("Newbie", ""), zone)
    L.execute(f"MOCK.money = {money}; MOCK.level = {level}; MOCK.xp = 0; MOCK.xpmax = 400")
    if level > 1:
        L.execute(f"""C_QuestLog.IsQuestFlaggedCompleted = function(id) local Q = GOLDFANG_NS and GOLDFANG_NS.Quest
          local q = Q and Q(id); return q ~= nil and (q.lvl or 99) < {level} - 2 end""")
    # (every font string kept, to read a window's text as shown)
    L.execute("""MOCK.fonts = {}
      local mt = getmetatable(UIParent)
      local make = rawget(mt, 'CreateFontString')
      rawset(mt, 'CreateFontString', function(self, ...) local fs = make(self, ...); MOCK.fonts[#MOCK.fonts + 1] = fs; return fs end)""")
    load = L.eval("function(src, name, ns, a) local f, e = loadstring(src, '@' .. name); if not f then error(e) end; f(a, ns) end")
    ns = L.table()
    for name in D.toc_files(D.SRC):
        load(shipped.get(name) or (D.SRC / name).read_text(encoding="utf-8"), name, ns, "Goldfang")
    gns = L.table()
    for name in D.toc_files(GUIDE, "Goldfang_Guide.toc"):
        load(shipped.get(name) or (GUIDE / name).read_text(encoding="utf-8"), name, gns, "Goldfang_Guide")
    L.execute("local ns = ...; MOCK.now = math.max(MOCK.now, (ns.pricesShipped and ns.pricesShipped.at or 0) + 3600,"
              " (ns.qdbAt or 0) + 60)", ns)
    L.globals().GOLDFANG_NS = ns
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.fire('PLAYER_ENTERING_WORLD', true, false)"
              "; MOCK.runTimers(); for i = 1, 300 do MOCK.gametime = MOCK.gametime + 0.02; for _, f in ipairs(MOCK.frames) do"
              " local u = f._scripts.OnUpdate; if u then u(f, 0.02) end end"
              " if not (GOLDFANG_NS.GuideWarming and GOLDFANG_NS.GuideWarming()) and i >= 10 then break end end; MOCK.runTimers()")
    L.execute("GoldfangDB.settings.details = GoldfangDB.settings.details or {}; GoldfangDB.settings.details.reviewTab = 'all';"
              " GoldfangDB.settings.details.tabs = { market = 'all', professions = 'all', review = 'all' }")
    return L, ns


def page(L, ns, key):
    L.execute(f"local ns = ...; ns.ShowDetails('{key}'); MOCK.runTimers()", ns)
    rows = list(L.execute("return GoldfangCurrentItems() or {}").values())
    return rows, [D.plain(" | ".join(str(d[k]) for k in ("header", "note", "title", "sub", "text", "pill") if d[k]))
                  for d in rows]


@pytest.fixture(scope="module", params=["Orc", "Human"])
def newbie(request):
    L, ns = boot(request.param)
    assert L.execute("local ns = ...; return ns.pricesSource", ns) == "snapshot" and not ns.HasCompanion()
    return request.param, L, ns


def test_every_page_reads_cleanly(newbie):
    """no page is empty, and none has a broken-looking line (nil, a format code, "1 steps", "1 zones": dryrun.ODD)"""
    _, L, ns = newbie
    for key in PAGES:
        rows, texts = page(L, ns, key)
        assert rows, key
        assert not D.odd({key: texts}), D.odd({key: texts})


def test_today_knows_the_region_prices_that_came_with_goldfang(newbie):
    _, L, ns = newbie
    _, texts = page(L, ns, "today")
    assert not any("No auction prices yet" in t or "No AH prices" in t for t in texts)
    row = next(t for t in texts if t.startswith("Your region's auction prices came with Goldfang"))
    assert "Scan prices" in row
    # (Today's panels row: once on the page, with the setup's or after it; it goes somewhere and names nothing
    # Goldfang hasn't got)
    rows, _ = page(L, ns, "today")
    assert sum(1 for d in rows if str(d["title"] or "").startswith("Panels at")) == 1
    L.execute("GoldfangDB.settings.setupDone = true")
    rows, _ = page(L, ns, "today")
    panels = [d for d in rows if str(d["title"] or "").startswith("Panels at")]
    assert len(panels) == 1 and panels[0]["onClick"] and "accounting" not in str(panels[0]["sub"])
    L.execute("GoldfangDB.settings.setupDone = nil")


def test_the_gold_pages_way_to_gathering_is_not_a_dead_end(newbie):
    """the Gold page's "Gathering and farms" opens Where gold pays, which shows the gathering that pays at your level
    (quest data and the shipped prices), not only that it needs the companion"""
    _, L, ns = newbie
    rows, texts = page(L, ns, "gold")
    gather = next(d for d in rows if d["title"] == "Gathering and farms")
    gather["onClick"](gather)
    _, texts = page(L, ns, "route")
    assert texts[0] != "Needs the Goldfang companion"
    assert any(t.startswith("Gathering that pays") for t in texts) and any(t.startswith("Mining") for t in texts)
    assert any(t.startswith("Get the Goldfang companion") for t in texts)        # (and what the companion adds)


def test_a_new_characters_hour_plan_explains_itself(newbie):
    _, L, ns = newbie
    _, texts = page(L, ns, "gold")
    head = next(t for t in texts if t.startswith("1 hour"))
    assert "about 0c" not in head
    assert not any(t.startswith("1. Scan prices") for t in texts)               # (nothing to post: no AH trip at level 1)
    if head.startswith("1 hour |"):                                             # (nothing in the plan: it says why)
        assert any(t.startswith("At level 1, questing pays best") for t in texts)
    else:                                                                       # (a farm at level 1, the Human's kobolds)
        assert any(t.startswith("1. Farm ") for t in texts)


def test_plan_shows_your_goal_without_the_companion(newbie):
    _, L, ns = newbie
    rows, texts = page(L, ns, "plan")
    assert texts[0] == "Your goal | Mount at 40 (suggested)"
    goal = rows[1]
    assert str(goal["title"]).startswith("0c of 100g by level 40") and "quests on your route pay about" in str(goal["sub"])
    goal["onClick"](goal)
    assert L.execute("local ns = ...; return ns.DetailsIs('gold')", ns)


def test_pages_that_need_the_companion_say_what_they_show_in_sentences(newbie):
    _, L, ns = newbie
    # (2026-12-15, the owner: a page that says what it would do, that it's only with the companion, and why, worded as
    # what the player gets)
    for key, title in (("market", "Market"), ("flips", "Flips"), ("review", "Review")):
        rows, texts = page(L, ns, key)
        assert texts[0] == title + ": only with the companion"
        assert texts[1].startswith("This page is only available with the Goldfang companion, a Windows app")
        why = texts.index("Why only with the companion")
        assert why > 2 and all(t.endswith(".") for t in texts[why + 1:why + 3]), texts
        assert "you" in texts[why + 1] or "your" in texts[why + 1]                 # (the player's reason, not ours)
        assert texts[-1].startswith("Get the Goldfang companion") and rows[-1]["onClick"]
    rows, texts = page(L, ns, "characters")
    assert rows[0].lead.startswith("What your characters own together")         # (Owned.lua, 2026-12-26: works on its own)
    assert any(t.startswith("Your characters") for t in texts)                  # (the list Goldfang has: Settings)


def test_class_quests_are_your_races_only(newbie):
    race, L, ns = newbie
    for x in ns.GuideClassQuests().values():
        Q = ns.Quest(x.q)
        assert not (Q.races and Q.races > 0) or ns.RaceIn(Q.races), (race, str(x.name))
    _, texts = page(L, ns, "classquests")
    other = {"Orc": ("Simple Note", "Simple Scroll"), "Human": ("Simple Rune", "Simple Sigil")}[race]
    assert not any(t.startswith(other) for t in texts)


def test_the_tour_names_only_what_a_player_without_the_companion_has(newbie):
    _, L, ns = newbie
    L.execute("local ns = ...; ns.Tour()", ns)
    cards = []
    for _ in range(8):
        if not L.execute("return GoldfangTour and GoldfangTour:IsShown()"):
            break
        cards.append(str(L.execute("return GoldfangTour.text:GetText()")))
        L.execute("GoldfangTour.next._scripts.OnClick(GoldfangTour.next)")
    assert len(cards) == 2 and "companion" in cards[-1]   # (two cards since 2026-12-15; the companion's in the last)
    assert not any("weekly review" in c or "flip" in c for c in cards)


def test_the_welcome_says_where_report_is_and_when_sharing_starts(newbie):
    _, L, ns = newbie
    L.execute("local ns = ...; if not GoldfangWelcomeFrame then ns.WelcomeOpen() end", ns)
    texts = [str(t) for t in L.execute("""local o = {}
        for _, fs in ipairs(MOCK.fonts) do if fs._parent == GoldfangWelcomeFrame then o[#o + 1] = fs._text end end
        return o""").values()]
    assert any("Click Report at the top of Details." in t for t in texts)
    # (2026-12-14, the owner: "this requires the companion, is that clear?": one sentence, no choices, Start without one)
    assert any(t.startswith("Sharing needs the Goldfang companion, a small Windows app from goldfang.gg.") for t in texts)
    assert not L.execute("return GoldfangWelcomeFrame.shareButtons[1]:IsShown()")
    L.execute("local ns = ...; ns.db.shareChoice = nil; GoldfangWelcomeFrame.pick.share = nil", ns)
    L.execute("GoldfangWelcomeFrame.startButton._scripts.OnClick(GoldfangWelcomeFrame.startButton)")
    assert not L.execute("return GoldfangWelcomeFrame:IsShown()") and L.execute("return GoldfangDB.shareChoice") is None


def test_what_works_only_with_the_companion_says_so_where_it_is_offered(newbie):
    """the leaderboard's matches, the Buy tab's price limit and hold flips: each says it needs the companion"""
    _, L, ns = newbie
    _, texts = page(L, ns, "trophies")
    # (no crowd yet: no ranked row, 2026-12-18, the owner: "hide social features"; asked for, it says what it needs)
    assert not any(t.startswith("Ranked") for t in texts)
    L.execute("GoldfangDB.settings.socialAlways = true")
    _, texts = page(L, ns, "trophies")
    ranked = next(t for t in texts if t.startswith("Ranked seasons"))
    assert "Goldfang companion sends it" in ranked
    L.execute("GoldfangDB.settings.socialAlways = nil")
    _, texts = page(L, ns, "settings_money")
    for name in ("Max AH price", "Hold flips and gear snipes"):
        assert "It needs the Goldfang companion." in next(t for t in texts if t.startswith(name))
    _, texts = page(L, ns, "settings_goal")
    assert texts[0] == "Goal | saved" and texts[1].startswith("Plan and the Gold page show how far along you are")


def test_big_numbers_have_commas_and_a_dungeon_without_gold_says_none(newbie):
    _, L, ns = newbie
    money = L.eval("function(ns, c) return ns.Money(c) .. '|' .. ns.MoneyShort(c) .. '|' .. ns.ParseMoney(ns.Money(c)) end")
    assert money(ns, 12345678) == "1,234g 56s 78c|1,234g 57s|12345678"
    assert money(ns, 12345678901).startswith("1,234,567g 89s 01c|")
    _, texts = page(L, ns, "dungeons")
    rows = [t for t in texts if "run at" in t]
    assert rows and not any(" 0c " in t for t in rows), rows
    assert any(re.search(r"\d,\d{3} XP", t) for t in rows) and not any(re.search(r"\d{4} XP", t) for t in rows), rows


def test_an_estimate_says_no_more_than_it_knows(newbie):
    _, L, ns = newbie
    about = L.eval("function(ns, c) return ns.MoneyAbout(c) end")
    assert [about(ns, c) for c in (128600, 12340, 8975, 943, 75, 0, 12345678)] == ["13g", "1g 20s", "90s", "9s 43c", "75c", "0c", "1,235g"]
    learn = L.eval("function(ns) return ns.GatherPickText(1) or '' end")(ns)
    _, texts = page(L, ns, "gold")
    assert not any(re.search(r"\d+g \d+s an hour|\d+s \d+c an hour", t) for t in texts + [learn]), texts
