"""Gold methods by WoW Forever's own rules (2026-12-08, reports/WoW Forever gold methods update.md, its
recommendations approved by the owner): three small tables, one place each, written into the addon as
addon/Goldfang/GoldMethods.lua (render_lua; `python -m wowgold.goldmethods` writes it, tests/test_goldmethods.py checks
the file matches).

  * VENDOR_CAPS: items a vendor sells at a fixed price, so they're never worth more than that to anyone, whatever the
    auction house shows. Advice (gathering gold an hour, farm and plan values, what loot is worth) uses
    min(price, cap); a price shown as a price stays the auction house's (capped_prices, cap_frame, capped).
  * CLASS_QUEST_RIDING: classes whose class quests give the riding (and the mount) Mount money would save for.
  * CLASS_FARMS: level 60 class farms players report, as optional suggestions (Details > Gold): a reported range, where,
    what it needs, the last nerf and a short risk note. A farm that pays by broken pathing or bugged loot, or is reported
    above OUTLIER_GPH, is never offered (offered(): one rule, so the next one is kept out too).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

# ---------------------------------------------------------------------------------------------------- vendor caps
# The Black Market's reagent vendor (Mister Graphed, Powderfuse Port, Riverglades) sells Black Lotus and Arcane Crystal
# for 50g each with no limit: Blizzard's developers call it a cap on reagent prices. Sources: research_notes/WoW Forever
# gold methods/forever_ruleset.md (beta: "Black Lotus 50g, Arcane Crystal 50g, no purchase limit"; ~45g with the
# Bartering perk), level_60_methods.md, research_notes/Raid unlock price moves/notes.md, and the 2026-12-07 update
# (reports/WoW Forever gold methods update.md: "The Black Market vendor still sells Black Lotus and Arcane Crystal at 50g
# each with no reported limit"). Not seen in Goldfang's own data (no vendor list carries it): from reports only.
VENDOR_CAPS = {
    13468: 500_000,   # Black Lotus: 50g
    12363: 500_000,   # Arcane Crystal: 50g
}
# the price columns advice reads (analytics.current_prices'): what something sells for, or costs to buy
PRICE_COLUMNS = ("price", "api_market", "api_min", "DBMarket", "DBMinBuyout", "DBRegionMarketAvg", "DBRegionSaleAvg")


def capped(item_id, value):
    """value (copper) held to the item's vendor cap, if it has one; value unchanged otherwise (None and NaN too)"""
    try:
        cap = VENDOR_CAPS.get(int(item_id))
    except (TypeError, ValueError):
        return value
    if cap is None or value is None or value != value:
        return value
    return min(value, cap)


def capped_prices(prices: dict) -> dict:
    """{item: price} with each vendor-capped item held to its cap (a new dict)"""
    out = dict(prices)
    for iid, cap in VENDOR_CAPS.items():
        for k in (iid, float(iid)):
            v = out.get(k)
            if v is not None and v == v and v > cap:
                out[k] = cap
    return out


def cap_frame(p):
    """a prices frame (analytics.current_prices', item_id as a column or the index) with its price columns held to the
    vendor caps: for advice. A copy; the frame's own prices (shown as prices) are left alone."""
    p = p.copy()
    ids = p.index if "item_id" not in p.columns else p["item_id"]
    for iid, cap in VENDOR_CAPS.items():
        rows = (ids == iid)
        if not getattr(rows, "any", lambda: False)():
            continue
        for c in PRICE_COLUMNS:
            if c in p.columns:
                p.loc[rows, c] = p.loc[rows, c].where(~(p.loc[rows, c] > cap), cap)
    return p


# ---------------------------------------------------------------------------------------------------- riding
# CLASS_QUEST_RIDING: Paladins and Warlocks pay no riding at 40 or 60 (researched 2026-12-08, the owner: "did we fix the
# pala warlock mount situation?"; "yes do both"):
#   * 60: Blizzard's 25 Nov 2026 hotfix, quoted by several sites: "Paladins and Warlocks should now be granted their
#     Journeyman Riding Skill when completing" Judgment and Redemption, Justice and Retribution (Forsaken) or Dreadsteed
#     of Xoroth; who'd finished them earlier claims it from their class NPC. Confirmed.
#   * 40: the class mount quests (Summon Felsteed 4490, A Paladin's Steed 94971 / Duthorian Rall 1661) cost no gold, and
#     Forever's quest data (QuestieDB) gives them no required spell (the other classes' first-mount quests need
#     Apprentice Riding, 33388). The 9 Nov hotfix made the Felsteed quest grant Apprentice Riding too; for the Warhorse
#     the guides disagree, but the Warhorse summons without it.
# So Mount money has nothing to save at 40 for them, and at 60 the epic quest chain's own costs (CLASS_MOUNT), not the
# 1,000g riding. CLASS_QUEST_RIDING_ON turns it all off, should a hotfix change it.
CLASS_QUEST_RIDING_ON = True
CLASS_QUEST_RIDING = {"PALADIN": (40, 60), "WARLOCK": (40, 60)}   # class: the mount levels its class quests pay for
# ...and the level 40 quests that give it, the last of each chain (the Lua twin: GuideOrder.lua's MOUNT_QUESTS, with the
# chains' first steps): handed in, you ride (the play-through's riding, 2026-12-13)
CLASS_MOUNT_QUESTS_40 = {"PALADIN": (1661, 94971), "WARLOCK": (4490,)}


def quest_rides(cls: str | None, level: int = 60) -> bool:
    """True when this class's class quests give the riding (and mount) for the mount at `level` (CLASS_QUEST_RIDING)"""
    return CLASS_QUEST_RIDING_ON and level in CLASS_QUEST_RIDING.get(str(cls or "").upper(), ())


# CLASS_MOUNT: what the level 60 class mount's quest chain costs, which is what Mount money saves for at 60 instead
# (2026-12-08). Derived (derive_class_mounts; tests check it still says so) from Classic's quest data, the cmangos dump,
# and Forever's own (QuestieDB): the chain is every quest of the class linked to the last one (Prev/Next, or rewarding
# an item a later quest asks for); `money` is the gold its quests ask for plus what its vendor-sold items cost; `mats`
# the tradeable items it asks for, priced from your auction house where they're spent. Items you loot on the way
# (Stratholme Holy Water, Raging Beast's Blood, the quest drops) cost time, not gold, and are left out.
#   * Charger: 150g censer donation + 150g with the materials + 50g with the horse feed, and 20 Enriched Manna
#     Biscuits (60s each, Argent Dawn); 40 Runecloth, 6 Arcanite Bars, 10 Arthas' Tears, an Azerothian and a Pristine
#     Black Diamond. Forever's quest texts say the same for both factions: its Forsaken chain (Danitha Morr, Zayus's
#     censer, Ott in Tarren Mill, Nathanos's horse feed, Justice and Retribution 97185) is the Alliance one quest for
#     quest, the same gold and materials (checked 2026-12-08, the owner: "Can you research the chains?").
#   * Dreadsteed: Xorothian Stardust (150g, Ur'dan), the ritual's Black Lodestone, J'eevee's Jar and Xorothian Glyphs
#     (50g + 150g + 50g, Gorzeeki: in Forever's data, not the dump's) and a Shadowy Potion (6g) = 406g, as guides put it
#     ("about 400 gold at vendors plus materials"); 35 Black Dragonscale, 10 Elixirs of Shadow Power, 25 Dark Iron Ore,
#     6 Large Brilliant Shards, 3 Arcanite Bars. A warlock who already has the ritual tools can summon it for you (250g
#     less); not counted.
CLASS_MOUNT = {
    "PALADIN": {"name": "Charger", "quest": 7647, "money": 3_620_000,
                "mats": {8836: 10, 12360: 6, 12800: 1, 14047: 40, 18335: 1}},
    "WARLOCK": {"name": "Dreadsteed", "quest": 7631, "money": 4_060_000,
                "mats": {9264: 10, 11370: 25, 12360: 3, 14344: 6, 15416: 35}},
}


def _forever_quests(addons) -> dict:
    """{quest: (items it needs you to hold, its objective text)} from Forever's quest database (wowgold.questie: field 21
    requiredSourceItems, field 8 objectives); {} without it"""
    import re

    from . import questie as QZ
    if addons is None:
        try:
            from .paths import find_forever_client
            addons = str(find_forever_client() / "Interface" / "AddOns")
        except Exception:  # noqa: BLE001
            return {}
    meta = QZ._meta(addons)
    out = {}
    for k in meta:
        m = re.fullmatch(r"X-Quest-(\d+)-(8|21)", k)
        if m:
            held, text = out.get(int(m.group(1)), ((), ""))
            v = QZ._row(meta, k)
            out[int(m.group(1))] = (tuple(v or ()), text) if m.group(2) == "21" else (held, " ".join(str(x) for x in v or ()))
    return out


def derive_class_mounts(path=None, addons=None) -> dict:
    """CLASS_MOUNT worked out from the cmangos dump (classicdb) and Forever's quest database (_forever_quests):
    {cls: {name, quest, money, mats}}; {} without the dump. Besides what each quest of the chain asks you to hand in
    (ReqItem) and the gold it asks (RewOrReqMoney), what it needs you to hold (ReqSource, Forever's requiredSourceItems:
    the Dreadsteed ritual's Black Lodestone, J'eevee's Jar and Xorothian Glyphs, 250g at Gorzeeki, which the dump leaves
    out) and what its objective says to purchase from a vendor ("Purchase Shadowy Potions from Gorzeeki": one each)."""
    import re

    from . import classicdb as C
    path = path or C.dump_path()
    if not path:
        return {}
    forever = _forever_quests(addons)
    data, cols = C._read(path, {"quest_template", "item_template", "npc_vendor", "npc_vendor_template"})
    qi = {c: i for i, c in enumerate(cols["quest_template"])}
    ii = {c: i for i, c in enumerate(cols["item_template"])}
    Q = {int(r[qi["entry"]]): r for r in data["quest_template"]}
    items = {int(r[ii["entry"]]): r for r in data["item_template"]}
    vendor = {int(r[1]) for t in ("npc_vendor", "npc_vendor_template") for r in data[t]}
    by_name = {}
    for i in sorted(vendor):
        if i in items:
            by_name.setdefault(str(items[i][ii["name"]]).lower(), i)

    def g(q, c):
        return int(Q[q][qi[c]])

    def asks(q):
        return [(g(q, f"ReqItemId{k}"), g(q, f"ReqItemCount{k}")) for k in range(1, 5) if g(q, f"ReqItemId{k}") > 0]

    def holds(q):
        """(item, count) it needs you to hold or buy on the way, beyond what it takes"""
        out = [(g(q, f"ReqSourceId{k}"), max(1, g(q, f"ReqSourceCount{k}"))) for k in range(1, 5) if g(q, f"ReqSourceId{k}") > 0]
        held, text = forever.get(q, ((), ""))
        out += [(int(i), 1) for i in held if int(i) not in {o for o, _ in out}]
        for name in re.findall(r"[Pp]urchase (?:an? )?([A-Z][\w' ]+?) from", text):
            i = by_name.get(name.lower()) or by_name.get(name.lower().rstrip("s"))
            if i and i not in {o for o, _ in out}:
                out.append((i, 1))
        return out

    def gives(q):
        return ({g(q, f"RewItemId{k}") for k in range(1, 5)} | {g(q, f"RewChoiceItemId{k}") for k in range(1, 7)}
                | {g(q, "SrcItemId")}) - {0}

    out = {}
    for cls, v in CLASS_MOUNT.items():
        last = v["quest"]
        mine = [q for q in Q if g(q, "RequiredClasses") == g(last, "RequiredClasses")]
        chain, todo = set(), [last]
        while todo:
            q = todo.pop()
            if q in chain:
                continue
            chain.add(q)
            if g(q, "PrevQuestId") > 0:
                todo.append(g(q, "PrevQuestId"))
            todo += [o for o in mine if q in (g(o, "NextQuestId"), g(o, "NextQuestInChain"))]
            need = {i for i, _ in asks(q)} - {g(q, "SrcItemId")}
            todo += [o for o in mine if need & gives(o)]
        given = set().union(*(gives(q) for q in chain))
        money = sum(-g(q, "RewOrReqMoney") for q in chain if g(q, "RewOrReqMoney") < 0)
        mats = {}
        asked = {i for q in chain for i, _ in asks(q)}
        for q in sorted(chain):
            for i, n in asks(q) + [(i, n) for i, n in holds(q) if i not in asked]:
                if i in given:
                    continue
                if i in vendor:
                    money += n * int(items[i][ii["BuyPrice"]])
                elif int(items[i][ii["bonding"]]) not in (1, 4):   # (1 picked up: bound; 4 a quest item)
                    mats[i] = mats.get(i, 0) + n
        out[cls] = {"name": v["name"], "quest": last, "money": money, "mats": dict(sorted(mats.items()))}
    return out


def class_mount_cost(cls: str | None, price) -> tuple[int, list[int]] | None:
    """(copper, items with no price) for this class's level 60 class mount chain (CLASS_MOUNT), or None when its class
    quests don't give the mount. price: item id -> copper or None"""
    c = str(cls or "").upper()
    if not (quest_rides(c, 60) and c in CLASS_MOUNT):
        return None
    m = CLASS_MOUNT[c]
    total, missing = m["money"], []
    for i, n in m["mats"].items():
        p = price(i)
        if p:
            total += int(n * p)
        else:
            missing.append(i)
    return int(total), missing


# ---------------------------------------------------------------------------------------------------- class farms
# What the update reports (its table "Rogues and hunters top a solo table capped near 100g", figures from guide sites
# and players, 26 Nov to 7 Dec 2026; none measured). Every dungeon farm is under the 20 Nov hotfix: 5 entries an hour
# per dungeon (was 10), so that's a farm's last nerf where nothing newer hit it.
DUNGEON_CAP = ("2026-11-20", "5 dungeon entries an hour (was 10)")
OUTLIER_GPH = 100   # reported above this: a hotfix candidate (every Forever farm past ~100g/h was patched or clawed back)

CLASS_FARMS = [
    {"key": "rogue_brd", "cls": "ROGUE", "level": 58, "low": 45, "high": 55, "zone": "blackrock depths",
     "title": "Pickpocket Blackrock Depths", "where": "Blackrock Depths, a stealth lap of its pockets",
     "needs": "Rogue 58+, Master of Deception 3/3; Lockpicking 250 for the boxes",
     "nerf": ("2026-11-25", "poisons and Blinding Powder bind on pickup, for now"),
     "risk": "Low; a death costs most of the hour",
     "more": "70-100g/h with Loregrain and Plugger killed too (a boss farm); about 80% of it is coin"},
    {"key": "hunter_dmn", "cls": "HUNTER", "level": 60, "low": 55, "high": 90, "zone": "dire maul",
     "title": "Dire Maul North Tribute", "where": "Dire Maul North, the Tribute run",
     "needs": "Hunter 60, and a second player outside to reset it",
     "nerf": ("2026-12-07", "the Tribute chest's bind-on-pickup loot only goes to players there for the kill"),
     "risk": "Nerfed twice (hunter damage cut Dec 4); shares the hourly cap with Dire Maul East",
     "more": "Selling Tribute runs to others is a gray area: keep to your own loot"},
    {"key": "druid_brd", "cls": "DRUID", "level": 60, "low": 50, "high": 60, "zone": "blackrock depths",
     "title": "Blackrock Depths bosses", "where": "Blackrock Depths, five bosses",
     "needs": "Feral Druid 60", "nerf": None, "risk": "Low", "more": ""},
    {"key": "warlock_mara", "cls": "WARLOCK", "level": 60, "low": 45, "high": 45, "zone": "maraudon",
     "title": "Maraudon last bosses", "where": "Maraudon, the last bosses",
     "needs": "Warlock 60", "nerf": None,
     "risk": "Resetting from the water reportedly ports you to Orgrimmar", "more": ""},
    {"key": "priest_mara", "cls": "PRIEST", "level": 60, "low": 45, "high": 45, "zone": "maraudon",
     "title": "Maraudon last bosses", "where": "Maraudon, the last bosses",
     "needs": "Shadow Priest 60, the Scepter of Celebras", "nerf": None,
     "risk": "Resetting from the water reportedly ports you to Orgrimmar", "more": ""},
    {"key": "warrior_kroldok", "cls": "WARRIOR", "level": 60, "low": 45, "high": 55, "zone": "krol'dok stronghold",
     "title": "Krol'dok Stronghold full clear", "where": "Krol'dok Stronghold, the whole dungeon",
     "needs": "Warrior 60", "nerf": None, "risk": "An hour-long run",
     "more": "Part of it is bind-on-equip Warplate"},
    {"key": "paladin_sm", "cls": "PALADIN", "level": 60, "low": 45, "high": 100, "zone": "scarlet monastery",
     "title": "Scarlet Monastery Armory and Cathedral", "where": "Scarlet Monastery, Armory and Cathedral",
     "needs": "Protection Paladin 60, damage-on-block gear", "nerf": None,
     "risk": "The Monastery's chest farm was already hotfixed",
     "more": "Consecration hits only 4 targets at full damage, so Stratholme pays ~6-12g/h now (vendor value)"},
    {"key": "mage_dmn", "cls": "MAGE", "level": 60, "low": 35, "high": 50, "zone": "dire maul",
     "title": "Dire Maul North hyenas", "where": "Dire Maul North, hyena pulls",
     "needs": "Frost Mage 60", "nerf": None,
     "risk": "Frost Nova breaks on Blizzard damage; shares the hourly cap with Dire Maul East", "more": ""},
    # never offered (offered()): kept here so the rule is seen working, and the next one like them is kept out too
    {"key": "mage_kroldok", "cls": "MAGE", "level": 60, "low": 100, "high": 109, "zone": "krol'dok stronghold",
     "title": "Krol'dok Stronghold mega-pulls", "where": "Krol'dok Stronghold", "needs": "Frost Mage 60", "nerf": None,
     "risk": "Under review", "more": "", "relies_on": "broken pathing"},
    {"key": "blackmaw", "cls": None, "level": 60, "low": 100, "high": 100, "zone": "blackmaw hold",
     "title": "Blackmaw Hold room", "where": "Blackmaw Hold", "needs": "", "nerf": ("2026-11-17", "gold from it removed"),
     "risk": "Accounts suspended", "more": "", "relies_on": "bugged loot"},
]


def offered(f: dict) -> bool:
    """a farm Goldfang suggests: not one that pays by broken pathing or bugged loot (relies_on), and not one reported over
    OUTLIER_GPH (Blizzard has hotfixed, clawed back or flagged every one so far; recommending it is recommending next
    week's hotfix, and maybe a clawback for the player who followed it)"""
    return not f.get("relies_on") and (f.get("high") or 0) <= OUTLIER_GPH


def last_nerf(f: dict) -> tuple:
    """(date, what) of the farm's latest nerf: its own, or the dungeon entry cap where that's newer (or it has none)"""
    own = f.get("nerf")
    return own if own and own[0] >= DUNGEON_CAP[0] else DUNGEON_CAP


def farms_for(cls: str | None) -> list:
    """the farms offered to a class, best reported first"""
    c = str(cls or "").upper()
    return sorted((f for f in CLASS_FARMS if offered(f) and f["cls"] == c), key=lambda f: -(f["low"] + f["high"]))


def _day(iso: str) -> str:
    """"Nov 25" (US: 2026-12-05, the owner)"""
    d = dt.date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}"


# ---------------------------------------------------------------------------------------------------- the addon's copy
FIELDS = ("cls", "level", "low", "high", "zone", "title", "where", "needs", "nerf", "risk", "more")


def _row(f: dict) -> str:
    """one farm as one string, its FIELDS joined by "|" ("|" never inside: the game's escape character)"""
    d, what = last_nerf(f)
    vals = dict(f, nerf=f"{_day(d)}: {what}")
    out = []
    for k in FIELDS:
        s = str(vals.get(k) if vals.get(k) is not None else "")
        assert "|" not in s and '"' not in s and "\\" not in s, (f["key"], k)
        out.append(s)
    return "|".join(out)


def render_lua() -> str:
    caps = ", ".join(f"[{i}] = {c}" for i, c in sorted(VENDOR_CAPS.items()))
    rides = ", ".join(f"{c} = {{ " + ", ".join(f"[{lv}] = true" for lv in levels) + " }"
                      for c, levels in sorted(CLASS_QUEST_RIDING.items())) if CLASS_QUEST_RIDING_ON else ""
    mounts = ", ".join(f"{c} = {{ name = \"{m['name']}\", money = {m['money']}, mats = {{ "
                       + ", ".join(f"[{i}] = {n}" for i, n in m["mats"].items()) + " } }"
                       for c, m in sorted(CLASS_MOUNT.items())) if CLASS_QUEST_RIDING_ON else ""
    farms = [f for f in CLASS_FARMS if offered(f)]
    return ("-- Gold methods by WoW Forever's rules (wowgold/goldmethods.py; reports/WoW Forever gold methods update.md).\n"
            "-- Generated: python -m wowgold.goldmethods. Don't edit.\n"
            "local _, ns = ...\n"
            "ns.goldMethods = {\n"
            "\t-- a vendor sells these at a fixed price (copper): advice values them at no more than that\n"
            f"\tcaps = {{ {caps} }},\n"
            "\t-- classes whose class quests give the riding and mount at these levels (the .py's CLASS_QUEST_RIDING)\n"
            f"\tclassRiding = {{ {rides} }},\n"
            "\t-- the level 60 class mount's quest chain: gold its quests and vendors ask (copper), and the materials it takes\n"
            f"\tclassMount = {{ {mounts} }},\n"
            "\t-- class farms players report (not measured): \"" + "|".join(FIELDS) + "\"\n"
            "\tfarms = {\n" + "".join(f"\t\t\"{_row(f)}\",\n" for f in farms) + "\t},\n"
            "}\n")


ADDON_FILE = Path(__file__).resolve().parents[1] / "addon" / "Goldfang" / "GoldMethods.lua"


def main(argv=None) -> int:
    ADDON_FILE.write_text(render_lua(), encoding="utf-8", newline="\n")
    print(f"wrote {ADDON_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
