"""Goldfang 0.11.1: the game says when the pipeline's data is stale or a step failed (Status.lua), and money spent
out in the world (a trainer, a flight) isn't counted as a lower earning rate."""
from pathlib import Path

import pandas as pd

from wowgold import activity as ACT
from wowgold import addon as W
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import DATA, SETUP, strip


def boot(status_lua="", generated_ago=3600):
    data = DATA.replace("generated = 1794500000 - 3600", f"generated = 1794500000 - {generated_ago}", 1)
    L, ns = load_addon(data, setup=SETUP)
    if status_lua:
        chunk = L.eval("loadstring")(status_lua, "@Status.lua")
        chunk("Goldfang", ns)
    L.execute("MOCK.chat = {}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def today(L):
    L.execute("SlashCmdList.GOLDFANG('today')")
    return [strip(d["text"] or "") for d in L.execute("return GoldfangCurrentItems()").values()]


def chat(L):
    return [strip(m) for m in L.execute("return MOCK.chat").values()]


def problems(L):
    L.execute("SlashCmdList.GOLDFANG('today')")
    return [strip(d["title"]) for d in L.execute("return GoldfangCurrentItems()").values()
            if (d["title"] or "").endswith("· click for details")]


def test_a_failed_pipeline_step_shows_in_game():
    status = W.render_status_lua(["addon: FAILED (ValueError: cannot convert float NaN to integer)"], at=1794500000 - 600)
    assert "\\u" not in status
    L, ns = boot(status)
    rows = today(L)
    assert any(r.startswith("Companion problem") and "ValueError" in r for r in rows)
    assert any("Companion problem" in m for m in chat(L))           # and once in chat at login


def test_data_already_old_when_it_loaded_says_so_and_fresh_data_doesnt():
    L, ns = boot(W.render_status_lua([], at=1794500000), generated_ago=5 * 3600)
    assert any("5 h old when it loaded" in r for r in today(L))
    L, ns = boot(W.render_status_lua([], at=1794500000), generated_ago=1800)
    assert len(list(ns.DataHealth().values())) == 0
    # playing for hours after loading fresh data isn't a warning (that's /reload, in the grey footer)
    L.execute("MOCK.now = MOCK.now + 6 * 3600")
    assert len(list(ns.DataHealth().values())) == 0


def test_gf_check_never_prints_a_negative_age():
    # 2026-11-22: a PC clock behind the data's timestamp printed "-10 min old"
    L, ns = boot(generated_ago=-600)
    data = next(c for c in ns.SelfCheck().values() if c.what == "Companion data")
    assert data.detail == "just now"
    L.execute("SlashCmdList.GOLDFANG('check')")
    import re
    assert not any(re.search(r"-\d+ (min|h) old", m) for m in chat(L))


def test_status_file_lists_problems_and_install_keeps_it(tmp_path, monkeypatch):
    dst = tmp_path / "Goldfang"
    dst.mkdir()
    monkeypatch.setattr(W, "addon_dir", lambda cfg: dst)
    W.write_status({}, ['report: FAILED (KeyError: "x")'])
    s = (dst / "Status.lua").read_text(encoding="utf-8")
    assert 'problems = { "report: FAILED (KeyError: \\"x\\")" }' in s


def test_money_spent_out_in_the_world_is_not_field_money():
    L, ns = boot()
    L.execute("MOCK.money = MOCK.money + 500; MOCK.fire('PLAYER_MONEY')")     # looted coin
    L.execute("MOCK.money = MOCK.money - 2000; MOCK.fire('PLAYER_MONEY')")    # a trainer
    assert ns.session.fieldMoney == 500 and ns.session.spentMoney == -2000


def test_measured_rates_ignore_spending_logged_before_the_fix(con):  # noqa: F811
    # 40 grinding minutes: 10s of coin, and a 20s trainer fee logged as field money by an older version
    rows = [(T0 + 60 * i, 1000 if i == 0 else -2000 if i == 1 else 0) for i in range(40)]
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money) VALUES ('Tarn Ember', ?, 60, 50, ?)", rows)
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty, zone) VALUES ('Tarn Ember', ?, 'mob', 0, 1, NULL)", [(T0 + 60 * i - 5,) for i in range(40)])
    m = ACT.measured(con, "Tarn Ember", None)
    assert m["grinding"]["money"] == 1000


TRAIN = """
  advice = { ["Tarn Ember"] = { options = {
    { key = "train:Tarn Ember:Mining", verdict = "do", title = "Train Mining", steps = { "Tarn Ember: visit the Mining trainer (45s 00c)" } } } } },
  altPlans = { ["Tarn Ember"] = { level = 28, gold = 1000, profs = { Mining = "134/150" }, todo = {
    { kind = "train", title = "Train Expert Mining", sub = "Cap 150 to 225", prof = "Mining", fee = 4500, urgent = false } } } },
"""
PROFS = """
GetProfessions = function() return 1, nil end
GetProfessionInfo = function(i) return "Mining", 0, 134, MOCK.miningCap or 150 end
"""


def test_a_rank_you_just_trained_drops_off_without_a_reload():
    # 2026-11-14: Oro trained Skinning and the step stayed until the pipeline saw it
    data = DATA.replace("plan = {", "plan = {" + TRAIN, 1)
    L, ns = load_addon(data, setup=SETUP + PROFS)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    text = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "visit the Mining trainer" in text
    L.execute("SlashCmdList.GOLDFANG('today')")
    row = next(d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "Train Mining")
    assert strip(row["sub"]).startswith("Visit the Mining trainer")
    L.execute("MOCK.miningCap = 225; MOCK.fire('SKILL_LINES_CHANGED')")      # trained Expert
    assert "Mining trainer" not in strip(ns.SummaryText("Tarn Ember", 100000))
    L.execute("SlashCmdList.GOLDFANG('alts')")
    assert not [d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "Train Expert Mining"]


def test_the_crafting_tab_is_named_for_any_profession_and_uses_its_icon():
    L, ns = load_addon(DATA.replace("plan = {", """plan = { profPlans = { ["Tarn Ember"] = { Leatherworking = { from = 55, capNow = 75, to = 150,
      milestones = { { skill = 125, capital = 1000, net = -300, crafts = { { name = "Fine Leather Belt", n = 105 } } } } } } },""", 1),
                       setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('crafting')")
    # (Professions' Crafting tab since 2026-12-11)
    assert strip(L.execute("return GoldfangDetailsFrame.buttons.professions.label:GetText()")) == "Professions"
    assert L.execute("return GoldfangDB.settings.details.tabs.professions") == "crafting"
    rows = [r for r in L.execute("return GoldfangCurrentItems()").values() if not (r.lead or r.tabs)]
    assert rows[0]["header"] == "Leatherworking 55/75"   # (its rank in the header since the coach, 2026-12-07)
    assert next(r for r in rows if r["title"] == "To 125")["icon"].endswith("Trade_LeatherWorking")


def test_refined_deeprock_salt_is_not_a_vendor_mat(addons):  # noqa: F811
    from wowgold import analytics as A
    p = Path(addons) / "SkillUpForever" / "Data" / "Vendor.lua"
    p.write_text("local _, ns = ...\nns.VendorPrices = { [2320] = 10, [15409] = 4000 }\n", encoding="utf-8")
    A._skillup.cache_clear()
    from wowgold import skillup
    skillup.load.cache_clear()
    buy, _ = A.vendor_prices(addons)
    assert buy == {2320: 10}


NEXT = """plan = { profPlans = { ["Tarn Ember"] = { Blacksmithing = { from = 112, capNow = 150, to = 150,
  milestones = { { skill = 125, capital = 3400, net = -5000, crafts = {},
    steps = {
      { item = 3241, n = 28, from = 112, to = 115, ah = 28, sale = 420, vendor = 40, made = 1, learn = 0, reagents = { { item = 2838, qty = 1 } } },
      { item = 3848, spell = 7408, n = 15, from = 115, to = 125, ah = 10, sale = 1994, vendor = 915, made = 1, learn = 600,
        reagents = { { item = 2841, qty = 6 }, { item = 2880, qty = 4 } } } },
    mats = { { item = 2841, qty = 90, price = 167, make = { prof = "Mining", cost = 132, crafts = { { item = 2840 }, { item = 3576 }, { item = 2841 } },
        recipes = { { item = 2840, out = 1, inputs = { { item = 2770, qty = 1 } } }, { item = 3576, out = 1, inputs = { { item = 2771, qty = 1 } } },
                   { item = 2841, out = 2, inputs = { { item = 2840, qty = 1 }, { item = 3576, qty = 1 } } } },
        buy = { { item = 2770, per = 0.5, price = 106 }, { item = 2771, per = 0.5, price = 159 } } } },
      { item = 2880, qty = 60, price = 100, vendor = true }, { item = 2838, qty = 28, price = 335 } } } } } } },"""


def test_crafting_tab_says_what_to_make_and_what_to_buy_next():
    # 2026-11-14: "blacksmithing guide isn't clear, do i buy mats, what mats, what do I create?"
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    for i, n in {3241: "Heavy Weightstone", 3848: "Big Bronze Knife", 2838: "Heavy Stone", 2841: "Bronze Bar", 2880: "Weak Flux",
                 2840: "Copper Bar", 3576: "Tin Bar", 2770: "Copper Ore", 2771: "Tin Ore"}.items():
        ns.data.names[i] = n
    # 10 Heavy Stone (8 in the bags, 2 in the bank), 60 Weak Flux to buy, Bronze Bar from ore
    L.execute("""MOCK.counts[2838] = 8; MOCK.bankcounts[2838] = 2; MOCK.money = 10000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('crafting')""")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()
            if not (r.lead or r.tabs)]
    titles = [r.get("title") or r.get("header") for r in rows]
    assert titles[1] == "Next: 112 to 125"
    steps = [r for r in rows if (r.get("title") or "")[:1].isdigit()]
    # 2026-11-14: "put the buy and gather from bank steps first": buy, bank, smelt, then craft, then post
    assert [r["title"] for r in steps] == ["1. Check prices, then buy on the AH", "2. Buy from a trade supplies vendor", "3. Take from the bank", "4. Smelt",
                                           "5. Make Heavy Weightstone until 115 (about 28)", "6. Make Big Bronze Knife until 125 (about 15)", "7. Post them on the AH"]
    assert steps[0]["sub"] == "Heavy Stone x18, Copper Ore x45, Tin Ore x45"
    assert steps[1]["sub"] == "Weak Flux x60"
    assert steps[2]["sub"] == "Heavy Stone x2"
    assert steps[3]["sub"] == "Copper Bar x45, then Tin Bar x45, then Bronze Bar: 45 smelts, makes 90"   # (the casts: 2026-12-20, "Smelt 58 bronze bar? I cant")
    assert steps[5]["sub"].startswith("Learn it (6s 00c) · 115 to 125")
    assert steps[6]["sub"] == "AH: Heavy Weightstone x28, Big Bronze Knife x10 · vendor: Big Bronze Knife x5"
    assert "The whole climb" in titles
    # skilled up past the first craft (the game says 116): it drops off and the knives scale down
    L.execute("GetProfessions = function() return 1, nil end; GetProfessionInfo = function() return 'Blacksmithing', 0, 116, 150 end")
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [dict(r) for r in L.execute("return GoldfangCurrentItems()").values()]
    steps = [strip(r["title"]) for r in rows if (r.get("title") or "")[:1].isdigit()]
    # (its recipe, still to be learned, a step of its own now it's the next craft: 2026-12-26, Trainers.lua)
    assert "3. Learn Big Bronze Knife" in steps and "5. Make Big Bronze Knife until 125 (about 14)" in steps and not [t for t in steps if "Weightstone" in t or "bank" in t]


def test_vendor_panel_buys_the_vendor_mats_your_crafting_needs():
    # 2026-11-14: "can we have the vendor item click to buy what's needed if opened on the right vendor?"
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP + "\nGetMerchantItemMaxStack = function(i) return 20 end\n")
    ns.data.names[2880] = "Weak Flux"
    L.execute("""MOCK.counts[2838] = 28; MOCK.money = 100000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.merchant = { { id = 2880, price = 90, stack = 1, available = -1 } }
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    label = lambda: strip(L.execute("return GoldfangVendorFrame.actionText"))
    assert label() == "Buy Weak Flux x20 for 18s 00c (for Blacksmithing)"     # 60 needed: a stack per click
    ns.VendorClick()
    assert list(L.globals().MOCK.calls.values())[-1] == "buymerchant 1 20"
    L.execute("MOCK.counts[2880] = 50; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert label() == "Buy Weak Flux x10 for 9s 00c (for Blacksmithing)"
    L.execute("MOCK.counts[2880] = 60; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert "Weak Flux" not in label()


def test_the_checklist_fits_your_gold_and_shows_the_rest_as_blocked():
    # 2026-11-14: "suggests to spend 7 gold, I have 1g 67s" -> "fit it to my gold, but leave a piece there ... so I know
    # the next steps are blocked as I need more gold"
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    for i, n in {3241: "Heavy Weightstone", 3848: "Big Bronze Knife", 2838: "Heavy Stone"}.items():
        ns.data.names[i] = n
    # 28 Heavy Stone in the bags: the weightstones are free; 50s spare (60s less the 10s reserve)
    L.execute("""MOCK.counts[2838] = 28; MOCK.money = 6000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1   -- (not saving for a mount here; 2026-12-14's share has its own test)
      SlashCmdList.GOLDFANG('crafting')""")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    steps = [r["title"] for r in rows if (r.get("title") or "")[:1].isdigit()]
    assert any(t.endswith("Make Heavy Weightstone until 115 (about 28)") for t in steps)
    knives = [t for t in steps if "Knife" in t]
    assert len(knives) == 1 and not knives[0].endswith("(about 15)")           # only as many as 50s buys
    head = next(r for r in rows if r.get("header") == "Then, with more gold")
    assert head["note"].endswith("more than your 50s 00c spare")
    blocked = [r for r in rows if r.get("pill") == "needs gold"]
    n_now = int(knives[0].rsplit("(about ", 1)[1].rstrip(")"))
    assert len(blocked) == 1 and blocked[0]["title"] == f"Make Big Bronze Knife until 125 (about {15 - n_now})" and blocked[0]["dim"]
    nx = ns.ProfNext("Tarn Ember", "Blacksmithing", ns.data.plan.profPlans["Tarn Ember"]["Blacksmithing"])
    assert nx.cost <= 5000


def test_a_reserve_that_keeps_all_your_gold_back_is_said():
    # 2026-12-23, the advice review: 84s in hand and "more than your 0c spare", for a reserve of 5g set for another character
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    L.execute("""MOCK.money = 8400; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1; GoldfangDB.settings.reserve = 50000; SlashCmdList.GOLDFANG('crafting')""")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    said = [r.get("text") or "" for r in rows] + [r.get("note") or "" for r in rows]
    assert any("you have 84s 00c, and your reserve keeps back the first 5g" in t for t in said), said
    assert any(t.endswith("more than you have to spend") for t in said) and not any("0c spare" in t for t in said)


def test_the_addons_own_errors_show_on_today_and_others_are_left_alone():
    # 2026-11-14: see a Goldfang error in the game (and the pipeline log) without a screenshot
    L, ns = boot()
    msg = "Interface/AddOns/Goldfang/Plan.lua:1814: attempt to index a nil value"
    ns.NoteError(msg)
    ns.NoteError(msg)
    ns.NoteError("Interface/AddOns/SomeoneElse/x.lua:3: oops")          # not ours
    errs = list(ns.RecentErrors().values())
    assert len(errs) == 1 and errs[0]["m"] == "Plan.lua:1814: attempt to index a nil value" and errs[0]["n"] == 2
    # (2026-11-25, the trimmed Today: one line, never the raw error text, until you click it)
    rows = [dict(d) for d in L.execute("SlashCmdList.GOLDFANG('today'); return GoldfangCurrentItems()").values()]
    assert not any("Plan.lua" in strip(d.get("text") or "") + strip(d.get("title") or "") for d in rows)
    line = next(d for d in rows if (d.get("title") or "").endswith("· click for details"))
    assert line["title"] == "1 Goldfang problem · click for details" and "Plan.lua:1814" in line["tip"]
    line["onClick"](line)
    assert any(r.startswith("Goldfang error (x2): Plan.lua:1814") for r in today(L))   # unfolded
    assert L.eval("GoldfangDB.settings.todayProblemsOpen") is True


def test_the_addons_own_errors_show_with_a_companion_problem_and_without_the_companion():
    # 2026-11-22: a companion problem returned before Goldfang's own errors, and Today without the companion had none
    status = W.render_status_lua(["addon: FAILED (ValueError: x)"], at=1794500000 - 600)
    L, ns = boot(status)
    ns.NoteError("Interface/AddOns/Goldfang/Plan.lua:1814: attempt to index a nil value")
    rows = today(L)
    assert any(r.startswith("Companion problem") for r in rows)          # (it says why the gold plan's numbers are old)
    assert not any("Plan.lua" in r for r in rows) and problems(L) == ["1 Goldfang problem · click for details"]
    L.execute("GoldfangDB.settings.todayProblemsOpen = true")
    assert any(r.startswith("Goldfang error: Plan.lua:1814") for r in today(L))
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.NoteError("Interface/AddOns/Goldfang/Guide.lua:12: boom")
    assert problems(L) == ["1 Goldfang problem · click for details"] and not any("Guide.lua" in r for r in today(L))
    L.execute("GoldfangDB.settings.todayProblemsOpen = true")
    assert any(r.startswith("Goldfang error: Guide.lua:12") for r in today(L))


def test_pipeline_logs_the_addons_recent_errors(con, tmp_path):  # noqa: F811
    import time
    from wowgold import ingest
    f = tmp_path / "Goldfang.lua"
    f.write_text('GoldfangDB = { ["errors"] = { { ["t"] = %d, ["m"] = "Plan.lua:1: boom", ["n"] = 3 } } }' % int(time.time()),
                 encoding="utf-8")
    st = ingest.ingest_ledgerwright(con, f)
    assert st["addon_errors_24h"] == 1 and st["addon_error_latest"] == "Plan.lua:1: boom"


def test_a_recipe_learned_since_the_pipeline_ran_drops_its_learn_fee():
    # 2026-11-14: "Learn it (6s 00c)" stayed until a reload after learning Big Bronze Knife
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    ns.data.names[3848] = "Big Bronze Knife"
    L.execute("""MOCK.money = 10000000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      SlashCmdList.GOLDFANG('crafting')""")
    knife = lambda: next(strip(r["sub"]) for r in L.execute("return GoldfangCurrentItems()").values()
                         if (r["title"] or "").endswith("Make Big Bronze Knife until 125 (about 15)"))
    assert knife().startswith("Learn it (6s 00c)")
    L.execute("""C_TradeSkillUI = { GetAllRecipeIDs = function() return { 7408, 3116 } end,
      GetRecipeInfo = function(id) return { learned = true } end }
      MOCK.fire('TRADE_SKILL_SHOW')""")
    assert not knife().startswith("Learn it")


def test_the_profession_window_reads_its_recipes_once_not_on_every_list_update():
    # 2026-12-19, an outside player's speed report: TRADE_SKILL_LIST_UPDATE at up to 37.5 ms, 81 times in Undercity
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.asked = 0; MOCK.ids = { 7408, 3116, 2738 }
      C_TradeSkillUI = { GetAllRecipeIDs = function() return MOCK.ids end,
        GetRecipeInfo = function(id) MOCK.asked = MOCK.asked + 1; return { learned = id ~= 2738 } end }
      MOCK.fire('TRADE_SKILL_SHOW')""")
    assert L.eval("MOCK.asked") == 3 and ns.RecipeKnown(7408) and not ns.RecipeKnown(2738)
    L.execute("for i = 1, 20 do MOCK.fire('TRADE_SKILL_LIST_UPDATE') end")
    assert L.eval("MOCK.asked") == 3                       # (the same list: not read again)
    L.execute("MOCK.ids = { 7408, 3116, 2738, 2739 }; MOCK.fire('TRADE_SKILL_LIST_UPDATE')")
    assert L.eval("MOCK.asked") == 5                       # (a longer list: only the two not known yet asked about)
    L.execute("MOCK.fire('TRADE_SKILL_CLOSE'); MOCK.fire('TRADE_SKILL_SHOW')")
    assert L.eval("MOCK.asked") == 6                       # (opened again: read again, only 2738 not known)

def test_gf_check_tells_an_earlier_error_from_one_this_session_and_keeps_a_whole_message():
    # (2026-12-01, the play session: "1 today: Bindings.xml" stayed red after a full restart. It was from before the
    # restart, and the message had been cut down to the file's name)
    L, ns = boot()
    line = lambda: next((c.st, c.detail) for c in ns.SelfCheck().values() if c.what == "Goldfang errors")
    assert "none today" in line()[1]
    ns.NoteError("Couldn't open Interface/AddOns/Goldfang/Bindings.xml")
    assert L.eval("GoldfangDB.errors[1].m") == "Couldn't open Goldfang/Bindings.xml"
    st, d = line()
    assert "since you logged in" in d and "x|r" in st
    L.execute("GoldfangDB.errors[1].t = time() - 3600")                        # (from before this session)
    st, d = line()
    assert d.startswith("1 earlier today (last at ") and "none since you logged in" in d and "full restart" in d
    assert "!|r" in st
    ns.NoteError("Interface/AddOns/Goldfang/Plan.lua:1814: attempt to index a nil value")
    assert L.eval("GoldfangDB.errors[2].m") == "Plan.lua:1814: attempt to index a nil value"
    st, d = line()
    assert d.startswith("1 since you logged in, 1 earlier today: Plan.lua:1814") and "full restart" not in d


def test_the_checklist_counts_the_mats_its_own_steps_make():
    """2026-12-14, the owner at Blacksmithing 38: the climb makes the Rough Grinding Stones its daggers use, so they
    aren't on the buy list"""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000; MOCK.counts[2835] = 10
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    pl = L.eval("""function(ns) return { from = 38, milestones = { { skill = 75, steps = {
        { item = 3470, name = "Rough Grinding Stone", n = 3, from = 38, to = 41, made = 1, learn = 0,
          reagents = { { item = 2835, qty = 2 } } },
        { item = 2847, name = "Copper Dagger", n = 3, from = 41, to = 44, made = 1, learn = 0,
          reagents = { { item = 2840, qty = 6 }, { item = 3470, qty = 1 } } } },
      mats = { { item = 2840, qty = 18, price = 199 }, { item = 3470, qty = 3, price = 6 }, { item = 2835, qty = 6, price = 6 } } } } } end""")(ns)
    nx = ns.ProfNext(ns.PlayerName(), "Blacksmithing", pl)
    buys = {int(b.item): int(b.qty) for b in nx.buys.values()}
    assert 3470 not in buys and buys.get(2840) == 18 and 2835 not in buys    # stones made from the Rough Stone you hold


def test_a_step_making_mats_for_later_says_keep_them_and_isnt_on_the_sell_list():
    """2026-12-14, the owner: "Make Coarse Grinding Stone x54, 84 to 90: you think this is a wise move for 6 skills?":
    when the climb does make a later step's mats first, the step says they're kept for it"""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000; MOCK.counts[2836] = 200
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    L.eval("""function(ns)
      ns.data.names[3478] = "Coarse Grinding Stone"; ns.data.names[2847] = "Copper Dagger"
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 55, milestones = { { skill = 75, net = 0, steps = {
        { item = 3478, n = 10, from = 55, to = 65, made = 1, learn = 0, later = 10, sale = 6, reagents = { { item = 2836, qty = 2 } } },
        { item = 2847, n = 10, from = 65, to = 75, made = 1, learn = 0, ah = 0, reagents = { { item = 3478, qty = 1 } } } },
        mats = { { item = 2836, qty = 20, price = 96 } } } } } } }
    end""")(ns)
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    stone = next(r for r in rows if (r.get("title") or "").endswith("Make Coarse Grinding Stone until 65 (about 10)"))
    assert stone["sub"].endswith("keep them: your later steps use 10")
    sell = [r for r in rows if (r.get("title") or "").endswith(("Post them on the AH", "Sell them to a vendor"))]
    assert not any("Coarse Grinding Stone" in (r.get("sub") or "") for r in sell)


def test_while_saving_for_a_mount_the_climb_spends_a_third_of_your_gold_at_a_time():
    """2026-12-14, the owner with 10g of the 133g riding needs: "I have ten gold, which its saying to spend all of it on
    mats?\""""
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    for i, n in {3241: "Heavy Weightstone", 3848: "Big Bronze Knife", 2838: "Heavy Stone"}.items():
        ns.data.names[i] = n
    L.execute("""MOCK.money = 4500
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    pl = ns.data.plan.profPlans["Tarn Ember"]["Blacksmithing"]
    L.execute("GoldfangDB.settings.craftShare = 1")                 # ("all": no limit)
    full = ns.ProfNext("Tarn Ember", "Blacksmithing", pl).cost
    L.execute("GoldfangDB.settings.craftShare = nil")
    L.execute("""local ns = ...; ns.MountMoney = function() return true end
      ns.MountProgress = function() return { level = 40, short = 500000, target = 1000000 } end""", ns)
    assert abs(ns.CraftShareNow()[0] - 1 / 3) < 1e-9
    nx = ns.ProfNext("Tarn Ember", "Blacksmithing", pl)
    assert nx.cost <= 1500 < full                                   # a third of 45s, not the 35s spare
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [strip(r.text or "") for r in L.execute("return GoldfangCurrentItems()").values()]
    assert any(t.startswith("Saving for your mount: this batch is about 1") for t in rows)   # (2026-12-14: set batches)
    L.execute("GoldfangDB.settings.craftShare = 1")                 # "all": as before
    assert ns.CraftShareNow() is None


def test_a_mat_over_your_max_makes_its_steps_wait_and_says_what_else_to_do():
    """2026-12-14, the owner: Coarse Stone at 1s 78c, max 1s 33c, "it's on the buy but says not to buy it, so now what?",
    then "maybe I can do other things in my plan in the meantime? otherwise I feel stuck\""""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    L.eval("""function(ns)
      ns.data.names[2836] = "Coarse Stone"; ns.data.names[3478] = "Coarse Grinding Stone"; ns.data.names[5540] = "Pearl-handled Dagger"
      ns.data.names[2853] = "Copper Bracers"; ns.data.names[2840] = "Copper Bar"
      ns.qdb = ns.qdb or {}; ns.qdb.nodes = { ["Tin Vein"] = "M:65|400:30:50,50" }; ns.qdb.zoneLevel = { [400] = 30 }
      ns.MyProfessions = function() return { { name = 'Mining', rank = 131, max = 150 }, { name = 'Blacksmithing', rank = 88, max = 150 } } end
      ns.ZoneName = function(a) return a == 400 and "Thousand Needles" or nil end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 88, milestones = { { skill = 125, net = 0, steps = {
        { item = 3478, n = 24, from = 88, to = 90, made = 1, learn = 0, req = 50, reagents = { { item = 2836, qty = 2 } } },
        { item = 5540, n = 10, from = 90, to = 100, made = 1, learn = 0, req = 85, reagents = { { item = 3478, qty = 2 } } },
        { item = 2853, n = 5, from = 100, to = 105, made = 1, learn = 0, req = 80, reagents = { { item = 2840, qty = 2 } } },
        { item = 2853, n = 5, from = 105, to = 110, made = 1, learn = 0, req = 100, reagents = { { item = 2840, qty = 2 } } } },
        mats = { { item = 2836, qty = 48, price = 111 }, { item = 2840, qty = 20, price = 199 } } } } } } }
    end""")(ns)
    assert ns.GatherHint(2836) == "mine Tin Veins instead (Thousand Needles)"
    ns.NotePricey(2836, 178, 133)
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    note = next(r["text"] for r in rows if "over your max on the AH" in (r.get("text") or ""))
    assert note.startswith("Coarse Stone is over your max on the AH (1s 78c; max 1s 33c): mine Tin Veins instead")
    steps = {r["title"].split(". ", 1)[1]: r for r in rows if (r.get("title") or "")[:1].isdigit() and ". Make " in r["title"]}
    assert steps["Make Coarse Grinding Stone until 90 (about 24)"]["pill"] == "waiting"
    assert steps["Make Pearl-handled Dagger until 100 (about 10)"]["pill"] == "waiting"           # (its stones wait on the stone)
    assert steps["Make Copper Bracers until 105 (about 5)"].get("pill") in (None, "from 100")          # yours to do meanwhile, or not yet
    assert any(r.get("pill") == "from 100" for r in steps.values() if r["title"].endswith("Copper Bracers until 110 (about 5)"))


def test_a_step_counts_down_as_you_craft_and_says_one_more_past_its_count():
    """2026-12-14, the owner: "I made 3 daggers but it stays on my list, I'd expect this to remove one each time it's
    done"; "yes do the countdown\""""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    L.eval("""function(ns)
      ns.data.names[2847] = "Copper Dagger"; ns.data.names[2840] = "Copper Bar"
      MOCK.bsRank = 90
      ns.LiveProfessions = function() return { Blacksmithing = { rank = MOCK.bsRank, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 90, milestones = { { skill = 125, net = 0, steps = {
        { item = 2847, spell = 8880, n = 3, from = 90, to = 91, made = 1, learn = 0, reagents = { { item = 2840, qty = 6 } } },
        { item = 2847, spell = 8880, n = 3, from = 91, to = 92, made = 1, learn = 0, reagents = { { item = 2840, qty = 6 } } } },
        mats = { { item = 2840, qty = 36, price = 199 } } } } } } }
    end""")(ns)
    MOCK = L.globals().MOCK
    MOCK.counts[2840] = 100

    def first_make():
        L.execute("SlashCmdList.GOLDFANG('crafting')")
        rows = [strip(dict(r).get("title") or "") for r in L.execute("return GoldfangCurrentItems()").values()]
        return next(t.split(". ", 1)[1] for t in rows if ". Make " in t)
    assert first_make() == "Make Copper Dagger until 91 (about 3)"
    ns.CraftedNote(8880); ns.CraftedNote(8880)
    assert first_make() == "Make Copper Dagger until 91 (about 1 more, 2 made)"
    ns.CraftedNote(8880); ns.CraftedNote(8880)
    assert first_make() == "Make Copper Dagger until 91: about 2 more, a chance each time"           # (no point yet: a chance each time)
    # (2026-12-24, the play review: the count starts again, not one more at a time, a trip to the shops each; and what
    # the bags have mats for comes before buying more)
    MOCK.counts[2840] = 7
    assert first_make() == "Make the 1 Copper Dagger you have mats for first"
    MOCK.counts[2840] = 100
    MOCK.bsRank = 91                                                # the point: the next step, its count afresh
    assert first_make() == "Make Copper Dagger until 92 (about 3)"


def test_crafts_made_come_off_the_batchs_mats_and_post_step_too():
    """2026-12-20, the owner on two Heavy Bronze Maces, one made, banked and posted: "says make 1 then says post 2?"
    (only the Make step counted down; the Post step, the mats and the header counted both); "yes fix the batch counts\""""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    L.eval("""function(ns)
      ns.data.names[3491] = "Heavy Bronze Mace"; ns.data.names[2841] = "Bronze Bar"
      ns.LiveProfessions = function() return { Blacksmithing = { rank = 141, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 141, milestones = { { skill = 150, net = 0, steps = {
        { item = 3491, spell = 3296, n = 2, from = 141, to = 142, made = 1, learn = 0, ah = 5, sale = 3000, vendor = 500,
          reagents = { { item = 2841, qty = 8 } } } },
        mats = { { item = 2841, qty = 16, price = 199 } } } } } } }
    end""")(ns)
    MOCK = L.globals().MOCK
    MOCK.counts[2841] = 16

    def look():
        L.execute("SlashCmdList.GOLDFANG('crafting')")
        rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
        make = next(r["title"].split(". ", 1)[1] for r in rows if ". Make " in (r.get("title") or ""))
        post = next(r["sub"] for r in rows if (r.get("title") or "").endswith("Post them on the AH"))
        mats = next(r["text"] for r in rows if (r.get("text") or "").startswith("Mats you have"))
        return make, post, mats
    assert look() == ("Make Heavy Bronze Mace until 142 (about 2)", "AH: Heavy Bronze Mace x2", "Mats you have: Bronze Bar 16/16")
    ns.CraftedNote(3296); MOCK.counts[2841] = 8; MOCK.counts[3491] = 1      # one made: no point yet, in your bags
    assert look() == ("Make Heavy Bronze Mace until 142 (about 1 more, 1 made)", "AH: Heavy Bronze Mace x2", "Mats you have: Bronze Bar 8/8")
    MOCK.counts[3491] = 0                                                   # banked elsewhere and posted
    assert look()[1] == "AH: Heavy Bronze Mace x1"
    tip = ns.ProfCoachAdvice("Blacksmithing", 141, 150)
    assert tip.title == "Next: Heavy Bronze Mace until 142 (about 1)" and tip.sub == "mats for the last 1"


def test_ore_worth_more_than_the_bars_it_makes_is_posted_not_smelted():
    """2026-12-14, the owner: "Why does this say to buy silverbars when I have ore?"; "yes do that\""""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000; MOCK.counts[2775] = 11
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    L.eval("""function(ns)
      ns.data.names[2775] = "Silver Ore"; ns.data.names[2842] = "Silver Bar"; ns.data.names[20] = "Bracers"
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 100, milestones = { { skill = 125, net = 0, steps = {
        { item = 20, n = 4, from = 100, to = 104, made = 1, learn = 0, reagents = { { item = 2842, qty = 1 } } } },
        mats = { { item = 2842, qty = 4, price = 537, buyOver = { item = 2775, qty = 4, each = 840 } } } } } } } }
    end""")(ns)
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    post = next(r for r in rows if (r.get("title") or "").endswith("Post your Silver Ore x11"))
    assert post["sub"].startswith("Worth ~8s 40c each on the AH: more than making Silver Bar from it")
    assert [int(x.item) for x in ns.BuyOverHeld().values()] == [2775]


def test_the_skill_up_panel_lists_the_whole_stretch_and_opens_from_the_guide_box_in_town():
    """2026-12-14, the owner: "the guide needs a professions tab or something so I dont have to open details everytime
    to see the list"; "yes build the panel version\""""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000; MOCK.counts[2840] = 100
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    L.eval("""function(ns)
      ns.data.names[2847] = "Copper Dagger"; ns.data.names[2840] = "Copper Bar"
      ns.LiveProfessions = function() return { Blacksmithing = { rank = 90, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 90, milestones = { { skill = 125, net = 0, steps = {
        { item = 2847, spell = 8880, n = 3, from = 90, to = 91, made = 1, learn = 0, reagents = { { item = 2840, qty = 6 } } } },
        mats = { { item = 2840, qty = 18, price = 199 } } } } } } }
    end""")(ns)
    items = ns.CraftingStretchItems("Blacksmithing")
    titles = [strip(dict(r).get("title") or "") for r in items.values()]
    assert any(t.endswith("Make Copper Dagger until 91 (about 3)") for t in titles)
    L.execute("IsResting = function() return true end")
    row = ns.ProfClimbRow()
    assert row and strip(row.text).startswith("Blacksmithing 90/150: Copper Dagger until 91 (about 3)")
    row.onClick()   # (2026-12-26: the guide box's Professions tab, on that one)
    assert ns.BoxProf() == "Blacksmithing" and L.eval("GoldfangDB.settings.boxTab") == "prof"
    L.execute("IsResting = function() return false end")


def test_the_skill_up_panel_grows_with_its_text():
    """2026-12-14, the owner's screenshot, "box breaks": the next craft's mats on three lines ran out of the panel"""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 1000000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')""")
    L.eval("""function(ns)
      ns.LiveProfessions = function() return { Blacksmithing = { rank = 107, max = 150 } } end
      ns.ProfCoachAdvice = function() return { title = "Next: Heavy Bronze Mace x7 (107 -> 114)",
        sub = "learn it at the trainer first · mats for 0, need 7 Moss Agate, 7 Shadowgem, 14 Medium Leather, 28 Bronze Bar, 4 Strong Flux" } end
    end""")(ns)
    ns.ProfCoachOpen("Blacksmithing")
    short = L.eval("GoldfangProfCoachFrame:GetHeight()")
    L.execute("""local f = GoldfangProfCoachFrame; f.t2.GetStringHeight = function() return 36 end""")   # (three lines)
    ns.ProfCoachOpen("Blacksmithing")
    assert L.eval("GoldfangProfCoachFrame:GetHeight()") == short + 24


def _steps(L):
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    return rows, [r["title"] for r in rows if (r.get("title") or "")[:1].isdigit()]


def test_a_batch_stays_as_it_was_set_till_its_made():
    """2026-12-14, the owner: "these instructions are changing all the time, set a plan so I can follow it, I go buy
    everything on the buy list, collect it and then all of a sudden there's more items on my buy list\""""
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    for i, n in {3241: "Heavy Weightstone", 3848: "Big Bronze Knife", 2838: "Heavy Stone", 2841: "Bronze Bar", 2880: "Weak Flux"}.items():
        ns.data.names[i] = n
    L.execute("""MOCK.counts[2838] = 28; MOCK.money = 6000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    pl = ns.data.plan.profPlans["Tarn Ember"]["Blacksmithing"]
    first = ns.ProfNext("Tarn Ember", "Blacksmithing", pl)
    knives = next(x for x in first.steps.values() if x.step.item == 3848).n
    assert first.fixed and first.later                                   # (50s buys part of the knives)
    # you buy the batch's mats: no new buys come on, the batch is the same
    L.execute("MOCK.counts[2841] = 200; MOCK.counts[2880] = 200; MOCK.money = 6000")
    again = ns.ProfNext("Tarn Ember", "Blacksmithing", pl)
    assert next(x for x in again.steps.values() if x.step.item == 3848).n == knives and len(again.buys) == 0
    # the hourly plan swaps a recipe: the batch you're on stays, and says nothing yet
    L.execute("""local ns = ...; local st = ns.data.plan.profPlans['Tarn Ember'].Blacksmithing.milestones[1].steps
      st[2] = { item = 9999, spell = 1, n = 5, from = 115, to = 125, ah = 0, sale = 0, vendor = 1, made = 1, learn = 0, reagents = {} }
      ns.data.plan.profPlans['Tarn Ember'].Blacksmithing.changed = { from = 'Big Bronze Knife', to = 'Thing', at = 115, pct = 30 }""", ns)
    kept = ns.ProfNext("Tarn Ember", "Blacksmithing", ns.data.plan.profPlans["Tarn Ember"]["Blacksmithing"])
    assert any(x.step.item == 3848 for x in kept.steps.values()) and kept.changed is None
    # past its end: the next batch, from the plan now, says what changed
    L.execute("local ns = ...; ns.LiveProfessions = function() return { Blacksmithing = { rank = 125, max = 150 } } end", ns)
    L.execute("local ns = ...; ns.data.plan.profPlans['Tarn Ember'].Blacksmithing.milestones[2] = "
              "{ skill = 150, net = 0, steps = { { item = 9999, spell = 1, n = 5, from = 125, to = 150, reagents = {} } }, mats = {} }", ns)
    nxt = ns.ProfNext("Tarn Ember", "Blacksmithing", ns.data.plan.profPlans["Tarn Ember"]["Blacksmithing"])
    assert nxt.rank == 125 and nxt.steps[1].step.item == 9999 and nxt.changed.to == "Thing"
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows, _ = _steps(L)
    assert any((r.get("text") or "").startswith("Changed: Thing instead of Big Bronze Knife, about 30% cheaper") for r in rows)


def test_tight_bags_bank_the_later_steps_mats_sell_first_and_say_what_wont_fit():
    """2026-12-14, the owner: "it's not managing bag space very well while crafting"; "yes add the bag steps too\""""
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    for i, n in {3241: "Heavy Weightstone", 3848: "Big Bronze Knife", 2838: "Heavy Stone", 2841: "Bronze Bar", 2880: "Weak Flux"}.items():
        ns.data.names[i] = n
    L.execute("""MOCK.counts[2838] = 28; MOCK.counts[2880] = 100; MOCK.money = 10000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    # the batch is the Heavy Weightstones only (to 115): the Weak Flux is for the knives after it
    L.execute("""local ns = ...; ns.BagsFree = function() return 2 end
      ns.ProfSpare = function() return { { item = 2838, qty = 3, text = 'spare' } } end""", ns)
    L.execute("""local ns = ...; local m = ns.data.plan.profPlans['Tarn Ember'].Blacksmithing.milestones[1]
      table.insert(ns.data.plan.profPlans['Tarn Ember'].Blacksmithing.milestones, 2, { skill = 125, net = 0, steps = { m.steps[2] }, mats = m.mats })
      m.skill = 115; m.steps = { m.steps[1] }""", ns)
    ns.CraftBatchReset("Blacksmithing")                                     # (the one set at login: the plan before)
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows, steps = _steps(L)
    assert steps[0].endswith("Not needed for the climb: sell it")              # (sold first)
    bank = next(r for r in rows if (r.get("title") or "").endswith("Put in the bank"))
    assert "Weak Flux x100" in bank["sub"] and "2 free slots" in bank["tip"]
    # buys that won't fit say so
    L.execute("MOCK.counts[2838] = 0; MOCK.counts[2880] = 0; local ns = ...; ns.BagsFree = function() return 1 end", ns)
    ns.CraftBatchReset("Blacksmithing")
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows, _ = _steps(L)
    buy = next(r for r in rows if (r.get("title") or "").endswith("buy on the AH"))
    assert buy["sub"].endswith("Heavy Stone x28 · needs ~2 bag slots, 1 free")


def _mace_plan(L, ns, later_item=5541, later_name="Iridescent Hammer"):
    """Blacksmithing at 143, a stretch to 150: Heavy Bronze Mace to 147 (yellow from 135, gray at 165), then a recipe to
    150; mats priced, and the Bronze Bars the mace takes at 1g each"""
    L.eval("""function(ns, later, lname)
      ns.data.names[3491] = "Heavy Bronze Mace"; ns.data.names[2841] = "Bronze Bar"; ns.data.names[later] = lname
      MOCK.bsRank = 143
      ns.LiveProfessions = function() return { Blacksmithing = { rank = MOCK.bsRank, max = 150 } } end
      ns.Price = function(i) return MOCK.prices and MOCK.prices[i] end
      MOCK.prices = { [2841] = 10000, [9998] = 10000 }
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 143, milestones = { { skill = 150, net = 0, steps = {
        { item = 3491, spell = 3296, n = 6, from = 143, to = 147, made = 1, learn = 0, ah = 5, sale = 30000, vendor = 500,
          yg = { 135, 165 }, reagents = { { item = 2841, qty = 8 } } },
        { item = later, spell = 6518, n = 4, from = 147, to = 150, made = 1, learn = 0, ah = 3, sale = 30000, vendor = 500,
          yg = { 145, 165 }, reagents = { { item = 9998, qty = 4 } } } },
        mats = { { item = 2841, qty = 48, price = 10000 }, { item = 9998, qty = 16, price = 10000 } } } } } } }
    end""")(ns, later_item, later_name)


def test_a_make_step_counts_to_a_skill_by_the_chance_of_each_point():
    """2026-12-20, the owner: "crafting is pretty bad ... its counts are well off"; "yes do the skill-target counts".
    Heavy Bronze Mace is yellow from 135 to gray at 165: at 143 a point is 22 in 30, at 146 19 in 30, so 143 to 147
    takes about 6 crafts; the step is done when you're at 147, however many that took"""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 100000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    _mace_plan(L, ns)
    ex = lambda lo, hi, rank: L.eval("function(ns, lo, hi, r) return ns.CraftExpectLeft({ step = { yg = { 135, 165 }, from = lo, to = hi }, n = 99, lo = lo, hi = hi }, r) end")(ns, lo, hi, rank)
    assert ex(143, 147, 143) == 6 and ex(143, 147, 145) == 4 and ex(120, 130, 120) == 10   # (orange: a point each)
    MOCK = L.globals().MOCK
    MOCK.counts[2841] = 100; MOCK.counts[9998] = 100

    def make():
        L.execute("SlashCmdList.GOLDFANG('crafting')")
        rows = [strip(dict(r).get("title") or "") for r in L.execute("return GoldfangCurrentItems()").values()]
        return [t.split(". ", 1)[1] for t in rows if ". Make " in t]
    assert make()[0] == "Make Heavy Bronze Mace until 147 (about 6)"
    MOCK.bsRank = 145
    assert make()[0] == "Make Heavy Bronze Mace until 147 (about 4)"
    MOCK.bsRank = 147
    assert make()[0].startswith("Make Iridescent Hammer until 150")
    assert ns.ProfCoachAdvice("Blacksmithing", 147, 150).title.startswith("Next: Iridescent Hammer until 150 (about ")


def test_bad_luck_keeps_the_step_till_the_skill_comes_and_buys_for_the_extra_crafts():
    """crafts at yellow given a point by chance (seeded): the step stays until 147 whatever the luck, never says zero,
    and asks for the mats of one more craft at a time once the crafts run past its count"""
    import random
    rng = random.Random(20261220)
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 100000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    _mace_plan(L, ns)
    MOCK = L.globals().MOCK
    for trial in range(20):
        ns.CraftBatchReset("Blacksmithing"); ns.CraftLockReset("Blacksmithing")
        MOCK.bsRank = 143
        crafts = 0
        while MOCK.bsRank < 147:
            nx = ns.ProfNext(ns.PlayerName(), "Blacksmithing", ns.data.plan.profPlans[ns.PlayerName()]["Blacksmithing"])
            first = nx.steps[1]
            assert first.step.item == 3491 and first.n >= 1 and first.hi == 147
            bars = next((m for m in nx.mats.values() if m.item == 2841), None)
            assert bars and bars.need >= 8                               # (the mats of the crafts still to go)
            ns.CraftedNote(3296); crafts += 1
            if rng.random() < (165 - MOCK.bsRank) / 30:
                MOCK.bsRank += 1
            assert crafts < 40
        nx = ns.ProfNext(ns.PlayerName(), "Blacksmithing", ns.data.plan.profPlans[ns.PlayerName()]["Blacksmithing"])
        assert all(x.step.item != 3491 for x in nx.steps.values())        # at 147: the mace is done


def test_the_stretchs_recipes_stay_till_youre_past_it_whatever_the_hourly_plan_says():
    """2026-12-20, the owner: "the plan changes randomly"; "yes do the ... locked recipes". A batch of what your gold
    share buys, then the next batch of the same stretch from the recipes it started with; the hourly plan's swap shows
    only once you're past the stretch, or when a locked mat can't be bought any more"""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 200000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    _mace_plan(L, ns)
    pl = lambda: ns.data.plan.profPlans[ns.PlayerName()]["Blacksmithing"]
    nx = lambda: ns.ProfNext(ns.PlayerName(), "Blacksmithing", pl())
    first = nx()
    assert [x.step.item for x in first.steps.values()][-1] in (3491,) and first.later   # (20g buys part of it)
    assert ns.CraftLock("Blacksmithing").skill == 150
    # the hourly plan swaps the second recipe for another, with a note
    L.execute("""local ns = ...; local p = ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing
      p.milestones[1].steps[2] = { item = 7777, spell = 1, n = 4, from = 147, to = 150, made = 1, learn = 0, reagents = { { item = 2841, qty = 1 } } }
      p.changed = { from = 'Iridescent Hammer', to = 'Thing', at = 147, pct = 30 }""", ns)
    L.globals().MOCK.bsRank = 147                     # the mace done: the next batch, from the stretch as it started
    nxt = nx()
    assert nxt.steps[1].step.item == 5541 and nxt.changed is None
    # a locked mat that can't be bought any more (no price, none held): the plan's recipe now
    L.execute("MOCK.prices[9998] = nil; MOCK.counts[9998] = 0")
    swapped = nx()
    assert swapped.steps[1].step.item == 7777 and ns.CraftLock("Blacksmithing").skill == 150
    # past the stretch: a new one from the plan
    L.execute("""local ns = ...; ns.data.plan.profPlans[ns.PlayerName()].Blacksmithing.milestones[2] =
      { skill = 175, net = 0, steps = { { item = 7777, spell = 1, n = 9, from = 150, to = 175, made = 1, learn = 0, reagents = {} } }, mats = {} }""", ns)
    L.globals().MOCK.bsRank = 150
    assert nx().steps[1].hi == 175 and ns.CraftLock("Blacksmithing").skill == 175


def test_a_batch_cut_below_one_skill_point_stays_as_set():
    """2026-12-22, the product review: gold for a few crafts, under one skill point's worth, set a batch ending at your
    rank, read as done at once: a new one each look, with more to buy once you'd bought the first"""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("""MOCK.money = 5000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      GoldfangDB.settings.craftShare = 1""")
    L.eval("""function(ns)
      ns.data.names[2847] = "Copper Dagger"; ns.data.names[2840] = "Copper Bar"
      ns.LiveProfessions = function() return { Blacksmithing = { rank = 38, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 38, milestones = { { skill = 48, net = -1,
        steps = { { item = 2847, spell = 8880, n = 30, from = 38, to = 48, made = 1, learn = 0,
          reagents = { { item = 2840, qty = 2 } } } }, mats = { { item = 2840, qty = 60, price = 1000 } } } } } } }
    end""")(ns)
    pl = ns.data.plan.profPlans["Tarn Ember"]["Blacksmithing"]
    first = ns.ProfNext("Tarn Ember", "Blacksmithing", pl)
    n = first.steps[1].n
    assert 0 < n < 3 and first.steps[1].hi == 39
    L.execute("MOCK.money = 25000; MOCK.counts[2840] = 4")          # (bought, then something sold)
    again = ns.ProfNext("Tarn Ember", "Blacksmithing", pl)
    assert again.steps[1].n == n and len(again.buys) == 0


def test_the_gold_plans_profession_step_is_the_first_above_your_skill():
    """2026-12-22, the product review: "Level Blacksmithing to 50" at skill 80"""
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.eval("""function(ns)
      ns.LiveProfessions = function() return { Blacksmithing = { rank = 80, max = 150 } } end
      ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 40, milestones = {
        { skill = 50, net = -1, capital = 100 }, { skill = 125, net = -1, capital = 100 } } } } }
    end""")(ns)
    assert L.eval("function(ns) local _, _, m = ns.ProfNextStep(ns.PlayerName(), 500) return m.skill end")(ns) == 125


def test_gf_check_doesnt_count_the_optional_companion_as_missing():
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    data = next(c for c in ns.SelfCheck().values() if c.what == "Companion data")
    assert data.st.endswith("+|r") and "works on its own" in data.detail
