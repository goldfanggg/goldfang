from wowgold import groups, skillup


def test_table_end_skips_strings_and_comments():
    text = 'ns.A = { [1] = "}", -- } comment\n [2] = { 3 } }\nns.B = {}'
    start = text.index("{")
    assert text[skillup._table_end(text, start) - 1] == "}"
    assert text[: skillup._table_end(text, start)].endswith("{ 3 } }")


def test_load_tables(tmp_path):
    p = tmp_path / "Recipes.lua"
    p.write_text('local _, ns = ...\n-- header\nns.RecipeData = {\n\t[2670] = { skillLine = 164, reagents = { { itemID = 2841, quantity = 7 } }, '
                 'output = { itemID = 2866, quantity = 1 } }, -- Rough Bronze Cuirass\n}\nns.ItemSellPrices = { [118] = 5 }\n', encoding="utf-8")
    t = skillup.load_tables(p)
    r = skillup.recipes(t)
    assert r[2670] == {"skill_line": 164, "profession": "Blacksmithing", "reagents": [(2841, 7)], "output": (2866, 1),
                       "cooldown": 0}
    assert t["ItemSellPrices"] == {118: 5}


def test_tiers():
    assert groups.tier_name(25) == "1 Apprentice (1-75)"
    assert groups.tier_name(75) == "2 Journeyman (75-150)"
    assert groups.tier_name(224) == "3 Expert (150-225)"
    assert groups.tier_name(300) == "4 Artisan (225-300)"


def test_unique_assignment_and_import_string():
    g = {"4 Leveling Mats`Blacksmithing`1 Apprentice (1-75)": {2770, 2840},
         "1 My Gathered Mats`Mining": {2770},
         "2 My Crafts`Blacksmithing": {2840, 2853}}
    u = groups.assign_unique(g)
    assert u["2 My Crafts`Blacksmithing"] == [2840, 2853]
    assert u["1 My Gathered Mats`Mining"] == [2770]
    assert "4 Leveling Mats`Blacksmithing`1 Apprentice (1-75)" not in u  # everything claimed by higher priority
    s = groups.tsm_import_string(u)
    assert s.startswith("group:Forever Overlay`1 My Gathered Mats`Mining,i:2770,group:Forever Overlay`2 My Crafts`Blacksmithing,")
    assert "``" not in s  # no commas in names here


def test_learned_decoding(tmp_path):
    ds = tmp_path / "DataStore.lua"
    ds.write_text('DataStore_CharacterIDs = { ["Set"] = { ["Default.Realm.Tarn Ember"] = 1 } }\n', encoding="utf-8")
    cr = tmp_path / "DataStore_Crafts.lua"
    learned = (2670 << 7) | 0b0101100   # bit 2 set = learned
    unlearned = (2663 << 7) | 0b0100000
    cr.write_text('DataStore_Crafts_Characters = { { ["Professions"] = { { ["Name"] = "Blacksmithing", '
                  f'["Crafts"] = {{ [2461] = {{ {learned}, {unlearned} }} }} }} }}, ["Ranks"] = {{ {(150 << 16) | 105} }} }} }}\n',
                  encoding="utf-8")
    out = groups.learned_by_character(ds, cr)
    assert out["Tarn Ember"]["Blacksmithing"] == {"rank": 105, "max": 150, "spells": {2670}}
