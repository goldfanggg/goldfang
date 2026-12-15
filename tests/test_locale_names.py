"""The guide in the player's own language (2026-12-13, Locale.lua): Goldfang's fixed words through a table per language
(English the keys and the default), and quest, item, NPC and zone names as the game says them on the client, learned as
the game hands them out and kept per language in GoldfangDB.names (bounded). Until the game has said a name the quest
data's English one shows; on an English client nothing is asked or kept. Matching stays by id; the names learned are a
second way to read an objective's text."""
import re
from pathlib import Path

from tests.test_addon_lua import load_addon
from tests.test_locale import GERMAN, _QUESTS, _boot, _log, _q, _step

ROOT = Path(__file__).resolve().parent.parent
NAMES = """
MOCK.useNames()
MOCK.names.q[800] = 'Jagd in der Ebene'
MOCK.names.q[803] = 'Schnäbel und Zähne'
MOCK.names.i[91] = 'Wolfsfang'
MOCK.names.area[400] = 'Tausend Nadeln'
"""
# a quest of a kill and a loot: an older client's log without objective types can't place them by kind
QUESTS = {**_QUESTS, 803: _q("Beaks and Fangs", 25, 10, obj={"n": [80], "i": [91]}, counts={80: 6, 91: 3})}


def _first(ns):
    ns.GuideInvalidate()
    return ns.GuideSteps(1)[1]


def test_english_asks_nothing_and_keeps_nothing():
    L, ns = _boot("z400 a800 c800 t800", setup=NAMES)
    s = _first(ns)
    assert s.title == "Accept Plains Hunt"
    assert s.sub.startswith("from Cliffwatcher Longhorn · Thousand Needles ")
    assert not list(L.eval("MOCK.namesAsked.q").keys())
    assert L.globals().GoldfangDB.names is None
    assert ns.T("Accept") == "Accept" and ns.TF("Kill {1} for {2}", "a", "b") == "Kill a for b"


def test_german_shows_english_until_the_game_names_it_then_german():
    L, ns = _boot("z400 a800 c800 t800", setup=GERMAN + NAMES)
    s = _first(ns)
    # the step's words in German, the quest's title the data's till the game has it, the zone the game's
    assert s.title == "Annehmen: Plains Hunt"
    assert s.sub.startswith("von Cliffwatcher Longhorn · Tausend Nadeln ")
    assert L.eval("MOCK.namesAsked.q[800]") is True                 # asked for, once
    L.execute("MOCK.deliverNames()")
    assert L.globals().GoldfangDB.names.q[800] == "Jagd in der Ebene"   # kept for the next session
    assert _first(ns).title == "Annehmen: Jagd in der Ebene"
    # the giver by the name the game showed you
    L.execute("MOCK.units.target = { 'Creature-0-1-2-3-10-0000', 'Klippenwächter Langhorn' }; MOCK.fire('PLAYER_TARGET_CHANGED')")
    assert _first(ns).sub.startswith("von Klippenwächter Langhorn · ")
    # the matching stays the data's: your zone is still the data's English one
    assert ns.CurrentZone() == "Thousand Needles"


def test_a_title_the_client_has_already_is_taken_at_once_and_asked_for_no_more():
    L, ns = _boot("z400 a800 c800 t800", setup=GERMAN + NAMES + "MOCK.namesLoaded.q[800] = true")
    assert _first(ns).title == "Annehmen: Jagd in der Ebene"
    assert L.eval("MOCK.namesAsked.q[800]") is None


def test_names_from_the_quest_window_and_the_gossip_list():
    L, ns = _boot("z400 a800 c800 t800", setup=GERMAN + NAMES)
    L.execute("""GetQuestID = function() return 801 end; GetTitleText = function() return 'Trophäen' end
      C_GossipInfo = { GetAvailableQuests = function() return { { questID = 802, title = 'Ärger mit den Kolkar' } } end,
        GetActiveQuests = function() return {} end }""")
    L.execute("MOCK.fire('QUEST_DETAIL'); MOCK.fire('GOSSIP_SHOW')")
    names = L.globals().GoldfangDB.names
    assert names.q[801] == "Trophäen" and names.q[802] == "Ärger mit den Kolkar"
    assert ns.LocalQuest(802, "Kolkar Trouble") == "Ärger mit den Kolkar"


def test_an_objective_names_its_mob_and_item_by_their_german_names_once_known():
    # an older log without the objectives' types, and a quest of two kinds: nothing to place them by
    L, ns = _boot("z400 a803 c803 t803", setup=GERMAN + NAMES, quests=QUESTS)
    _log(L, 803, "Schnäbel und Zähne", [("Ebenenschreiter getötet: 6/6", True, None, 6, 6), ("Wolfsfang: 0/3", False, None, 0, 3)])
    entry = ns.QuestLogEntries()[1]
    assert len(ns.ObjectiveTargets(ns.Quest(803), entry.objectives)) == 0
    # the game names them: the mob as you mouse over one, the item once its data has come
    L.execute("MOCK.units.mouseover = { 'Creature-0-1-2-3-80-0000', 'Ebenenschreiter' }; MOCK.fire('UPDATE_MOUSEOVER_UNIT')")
    assert ns.LocalItem(91, "Wolf Fang") == "Wolf Fang"             # (asked for)
    L.execute("MOCK.deliverNames()")
    tg = ns.ObjectiveTargets(ns.Quest(803), entry.objectives)
    assert tg[1].key == "n80" and tg[2].key == "i91"
    s = _step(ns)
    assert s.where.who == "Prairie Wolf" and s.title.startswith("Erbeute Wolfsfang")


def test_the_stop_at_one_npc_and_the_objective_words_in_german():
    L, ns = _boot("z400 a800 c800 t800", setup=GERMAN + NAMES)
    # the verbs, the count after them, as on English
    _log(L, 800, "Jagd in der Ebene", [("Präriewolf getötet: 1/4", False, "monster", 1, 4)])
    assert ns.GuideObjectiveWords(ns.Quest(800), "Präriewolf getötet: 1/4", None, ns.QuestLogEntries()[1]) == "Töte Präriewolf · 1/4"
    # a log objective with no count is the game's own instruction: no verb put before it
    assert ns.GuideObjectiveWords(ns.Quest(800), "Sprecht mit Langhorn", None) == "Sprecht mit Langhorn"
    assert ns.GuideStepLines(L.table_from(["a", "b", "c", "d", "e"]))[4] == "+2 weitere"


def test_the_saved_names_are_bounded_and_start_again_for_another_language():
    L, ns = _boot("z400 a800 c800 t800", setup=GERMAN + NAMES)
    put = ns.LocalNamePut
    for i in range(1, 3102):
        put("q", 100000 + i, "Quest " + str(i))
    names = L.globals().GoldfangDB.names
    assert names.nq <= 3000 and sum(1 for _ in names.q.keys()) <= 3000
    L.execute("MOCK.units.target = { 'Creature-0-1-2-3-81-0000', 'Präriewolf' }; MOCK.fire('PLAYER_TARGET_CHANGED')")
    assert L.globals().GoldfangDB.npcNames[81] == "Präriewolf"
    # the same account on a French client: the German names are dropped, never shown as French
    L.execute("MOCK.locale = 'frFR'")
    ns.KeptChanged()
    assert ns.LocalQuest(800, "Plains Hunt") == "Plains Hunt"
    g = L.globals().GoldfangDB
    assert g.names.loc == "frFR" and g.npcNames is None


def test_the_welcome_window_and_the_tour_in_german():
    L, ns = _boot("z400 a800 c800 t800", setup=GERMAN + NAMES)
    ns.WelcomeOpen()
    f = L.globals().GoldfangWelcomeFrame
    assert f.bar.title.GetText(f.bar.title) == "Willkommen bei Goldfang"
    v = next(iter(ns.WHATS_NEW.keys()))                             # (a version with lines)
    L.execute(f"GetAddOnMetadata = function() return '{v}' end")
    ns.WhatsNewOpen(True)
    news = L.globals().GoldfangWhatsNewFrame
    assert news.bar.title.GetText(news.bar.title) == "Neu in " + v
    ns.Tour()
    tour = L.globals().GoldfangTour
    assert tour.title.GetText(tour.title).endswith("Das Guide-Fenster|r")
    assert tour.count.GetText(tour.count).startswith("1 von ")


# every word the code asks for by a literal, and the ones it builds (a verb, a phase), are in every language's table, and
# each translation keeps the key's {1}, {2}
_BUILT = ["Kill {1}", "Find {1}", "Use {1}", "Loot {1}", "Collect {1}", "accept quest", "hand in quest", "accept {1} quests",
          "hand in {1} quests", "Accept", "Loop", "Hand in", "Town", "Grind", "Fly", "Boat", "Hearth", "Travel",
          "downstairs", "upstairs", "inside", "Inside the dungeon: the arrow goes to its entrance", "Next", "Done",
          "The guide box", "Details", "At the auction house", "Help", "The Goldfang companion",
          "Your route", "Mount money", "Dungeon quests", "Group and elite quests", "Help make Goldfang better?",
          "Your next step is always in the guide box. Everything else is in Details. Spot a problem? Click Report at the top of Details."]


def _used_keys():
    keys = set(_BUILT)
    # (the tour's cards: their titles and words, for a player with the companion and without, go through ns.T)
    fun = (ROOT / "addon" / "Goldfang" / "Fun.lua").read_text(encoding="utf-8")
    tour = fun[fun.index("local TOUR = {"):]
    tour = tour[:tour.index("\n}\n")]
    keys |= set(re.findall(r'\b(?:title|text|alone) = "((?:[^"\\]|\\.)*)"', tour))
    pat = re.compile(r'\b(?:ns\.)?TF?\(\s*"((?:[^"\\]|\\.)*)"\s*[,)]')
    for folder in ("Goldfang", "Goldfang_Guide"):
        for f in (ROOT / "addon" / folder).glob("*.lua"):
            if f.name == "Locale.lua":
                continue
            for m in pat.finditer(f.read_text(encoding="utf-8")):
                keys.add(m.group(1).replace('\\"', '"'))
    return keys


# the labels the screen shows in English (Details, its buttons and pages): (in the English word, what the translation keeps)
UI_LABELS = [(r"\bDetails\b", None), (r"\bReport\b", None), (r"\bSettings\b", None), (r"Details > Settings > Help", None),
             (r"Details > Today", None), (r"\bScan prices\b", None), (r"\bGold page\b", "Gold"), (r"\bToday\b", None),
             (r"\bPlan\b", None), (r"\bGuide\b", None)]


def test_every_language_has_every_word_and_keeps_the_values():
    used = _used_keys()
    tables = {}
    for loc in ("deDE", "frFR", "esES", "esMX", "ruRU", "ptBR", "itIT", "enUS"):
        # (only the client's language is built, at load: a game per language)
        L, ns = load_addon(None, setup=f"MOCK.locale = '{loc}'", guide=False)
        w = ns.LocaleWords()
        tables[loc] = {k: v for k, v in w.items()} if w is not None else None
    assert tables["itIT"] is None and tables["enUS"] is None      # (no table: English)
    de = tables["deDE"]
    assert used <= set(de), sorted(used - set(de))
    for loc in ("deDE", "frFR", "esES", "esMX", "ruRU", "ptBR"):
        w = tables[loc]
        assert set(w) == set(de), (loc, sorted(set(de) ^ set(w)))
        for k, v in w.items():
            assert sorted(re.findall(r"{\d}", k)) == sorted(re.findall(r"{\d}", v)), (loc, k, v)
            # (a button or page the screen shows in English is named in English, or players look for one that isn't there)
            for label, plain in UI_LABELS:
                if re.search(label, k):
                    assert re.search(label, v) or (plain and plain in v), (loc, k, v)
