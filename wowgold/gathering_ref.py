"""Mining node reference: what each node yields and where it spawns.

* Skill requirements come from FOREVER data at runtime (SkillUpForever NodeSkills, read from the client's
  Lock DB2). Iron Deposit = 125, Tin Vein = 65, Silver Vein = 75, etc.
* Yields below are CLASSIC (1.x) reference knowledge. Where to gather: the zones with most of a node up at once
  (wowgold.gamedata.node_zones, 2026-12-08: the quest data's spots, the Classic dump's spawn shares and pools); the
  addon also shows where YOU have gathered each item (from Ledgerwright's own gathering log), which is
  Forever-accurate by construction. MINING_ZONES, by hand, only without the game's data.
"""

# node -> primary yields (item ids), most valuable/common first
MINING_NODES = {
    "Copper Vein": [2770, 2835, 774, 818, 1210],            # Copper Ore, Rough Stone, Malachite, Tigerseye, Shadowgem
    "Tin Vein": [2771, 2836, 1210, 1206, 1705, 1529],       # Tin Ore, Coarse Stone, Shadowgem, Moss Agate, Lesser Moonstone, Jade
    "Silver Vein": [2775, 1210, 1206, 1705],                # Silver Ore (+ the Tin-tier gems)
    "Iron Deposit": [2772, 2838, 1529, 3864, 1705, 7909],   # Iron Ore, Heavy Stone, Jade, Citrine, Lesser Moonstone, Aquamarine
    "Gold Vein": [2776, 1529, 3864, 7909],                  # Gold Ore, Jade, Citrine, Aquamarine
    "Mithril Deposit": [3858, 7912, 3864, 7909, 7910],      # Mithril Ore, Solid Stone, Citrine, Aquamarine, Star Ruby
    "Truesilver Deposit": [7911, 7909, 7910, 12361],        # Truesilver Ore, Aquamarine, Star Ruby, Blue Sapphire
    "Small Thorium Vein": [10620, 12365, 7910, 12361, 12799],  # Thorium Ore, Dense Stone, gems
    "Rich Thorium Vein": [10620, 12365, 12361, 12799, 12800],
    "Dark Iron Deposit": [11370],                           # Dark Iron Ore (Blackrock Depths / Burning Steppes)
    # Forever's own, in Mount Hyjal (2026-12-22): its ore only. Whether Fel Crystal (48g) and Torbernite come from it, and
    # how often, isn't known, so they aren't counted
    "Heavy Thorium Vein": [248815],
}

# the skill each gathering node needs (Classic's; 2026-11-17, the profession guide): ("M" mining | "H" herbalism, skill)
GATHER_NODES = {
    "Copper Vein": ("M", 1), "Tin Vein": ("M", 65), "Silver Vein": ("M", 75), "Iron Deposit": ("M", 125),
    "Gold Vein": ("M", 155), "Mithril Deposit": ("M", 175), "Truesilver Deposit": ("M", 230), "Dark Iron Deposit": ("M", 230),
    "Small Thorium Vein": ("M", 245), "Rich Thorium Vein": ("M", 275),
    "Peacebloom": ("H", 1), "Silverleaf": ("H", 1), "Earthroot": ("H", 15), "Mageroyal": ("H", 50), "Briarthorn": ("H", 70),
    "Stranglekelp": ("H", 85), "Bruiseweed": ("H", 100), "Wild Steelbloom": ("H", 115), "Grave Moss": ("H", 120),
    "Kingsblood": ("H", 125), "Liferoot": ("H", 150), "Fadeleaf": ("H", 160), "Goldthorn": ("H", 170),
    "Khadgar's Whisker": ("H", 185), "Wintersbite": ("H", 195), "Firebloom": ("H", 205), "Purple Lotus": ("H", 210),
    "Arthas' Tears": ("H", 220), "Sungrass": ("H", 230), "Blindweed": ("H", 235), "Ghost Mushroom": ("H", 245),
    "Gromsblood": ("H", 250), "Golden Sansam": ("H", 260), "Dreamfoil": ("H", 270), "Mountain Silversage": ("H", 280),
    "Plaguebloom": ("H", 285), "Icecap": ("H", 290), "Black Lotus": ("H", 300),
    # Forever's own, in Mount Hyjal (2026-12-22): the game's data has the vein and Demonsage; Marefoil's skill is Demonsage's
    "Heavy Thorium Vein": ("M", 300), "Demonsage": ("H", 300), "Marefoil": ("H", 300),
}

# Classic open-world zones where each node is common (Horde-reachable, roughly by level)
MINING_ZONES = {
    "Copper Vein": ["Durotar", "Mulgore", "Tirisfal Glades", "The Barrens", "Silverpine Forest"],
    "Tin Vein": ["The Barrens", "Stonetalon Mountains", "Hillsbrad Foothills", "Ashenvale", "Thousand Needles"],
    "Silver Vein": ["rare spawn among Tin/Iron nodes: Hillsbrad Foothills", "Stonetalon Mountains", "Ashenvale",
                    "Thousand Needles", "Desolace"],
    "Iron Deposit": ["Arathi Highlands", "Desolace", "Thousand Needles", "Stranglethorn Vale", "Alterac Mountains",
                     "Dustwallow Marsh", "Badlands"],
    "Gold Vein": ["rare spawn among Iron/Mithril nodes: Arathi Highlands", "Desolace", "Stranglethorn Vale",
                  "Tanaris", "Badlands"],
    "Mithril Deposit": ["Badlands", "Tanaris", "Searing Gorge", "Hinterlands", "Feralas", "Azshara"],
    "Truesilver Deposit": ["rare spawn among Mithril nodes: Badlands", "Searing Gorge", "Tanaris", "Un'Goro Crater"],
    "Small Thorium Vein": ["Un'Goro Crater", "Burning Steppes", "Felwood", "Western Plaguelands", "Winterspring", "Silithus"],
    "Rich Thorium Vein": ["Eastern Plaguelands", "Winterspring", "Silithus", "Burning Steppes"],
    "Dark Iron Deposit": ["Burning Steppes", "Searing Gorge (Blackrock Mountain)"],
    "Heavy Thorium Vein": ["Mount Hyjal"],
}


HERB_YIELD = 1.6     # herbs a node, about (Classic gives 1 to 3), before Forever's doubling
# Forever's hotfix of 2026-12-17: "The average number of herbs harvested per node has been increased by 100%. This does not
# apply to scarce resources or special resources that are specific to a zone or quest." Blizzard didn't name the ones left
# out. Taken as these (the owner's auction house, the median listed 12-16 December against 19-22: most herbs 1.5 to 3 times
# as many at 0.3 to 0.5 of the price; Demonsage x1.02 at 1.15 of the price, Marefoil x1.05 at 1.36, Black Lotus x1.07,
# Grave Moss x0.71 at 0.79, Stranglekelp x0.92 at 0.86). Wintersbite (one zone; x1.19 at 0.58) could be either: left out,
# the lower figure
HERB_TIMES = 2.0
HERBS_NOT_DOUBLED = frozenset(("Black Lotus", "Demonsage", "Marefoil", "Grave Moss", "Stranglekelp", "Wintersbite"))
# the same day: these "have a 1-3% chance to also contain 1 bonus Black Lotus"
BLACK_LOTUS, LOTUS_CHANCE = 13468, 0.02
LOTUS_NODES = frozenset(("Gromsblood", "Golden Sansam", "Dreamfoil", "Mountain Silversage", "Plaguebloom", "Icecap",
                         "Black Lotus", "Demonsage", "Marefoil"))


def herb_times(node: str) -> float:
    """how many times Classic's herbs a node gives on Forever (HERB_TIMES, the scarce ones 1)"""
    return 1.0 if node in HERBS_NOT_DOUBLED else HERB_TIMES


def herb_value(node: str, price: dict) -> float:
    """copper a herb node brings at these prices after the auction house's cut: its own herb, and the chance of a Black
    Lotus with it (the addon's Gold.lua NodeValue does the same)"""
    from .analytics import AH_CUT

    def worth(i):
        p = price.get(i)
        return p if p and p == p else 0.0
    ids = HERB_NODES.get(node)
    if not ids:
        return 0.0
    v = worth(ids[0]) * HERB_YIELD * herb_times(node)
    if node in LOTUS_NODES:
        v += worth(BLACK_LOTUS) * LOTUS_CHANCE
    return v * (1 - AH_CUT)


def node_gph(con, names: list) -> dict:
    """{node: copper an hour gathering it at a route's pace (advisor.NODES_PER_HOUR_DEDICATED)}: ores by the advisor's yields, herbs by the herb's own
    auction price (herb_value), after the auction house's cut (2026-11-24, the owner: "add gathering to the farm
    stops")."""
    from . import advisor as AD
    price, _, _, _ = AD._price_maps(con)
    out = {}
    kinds = node_skills()
    for n in names:
        prof = (kinds.get(n) or ("?",))[0]
        if prof == "M":
            v = AD.node_value(n, price)
        else:
            v = herb_value(n, price)
        if v and v > 0:
            out[n] = v * AD.NODES_PER_HOUR_DEDICATED
    return out


# the herbs each herb node gives (the addon's Gold.lua HERBS, plus the second herbs: Swiftthistle from Mageroyal and
# Briarthorn, Wildvine from Purple Lotus), 2026-12-01
HERB_NODES = {
    "Peacebloom": [2447], "Silverleaf": [765], "Earthroot": [2449], "Mageroyal": [785, 2452], "Briarthorn": [2450, 2452],
    "Stranglekelp": [3820], "Bruiseweed": [2453], "Wild Steelbloom": [3355], "Grave Moss": [3369], "Kingsblood": [3356],
    "Liferoot": [3357], "Fadeleaf": [3818], "Goldthorn": [3821], "Khadgar's Whisker": [3358], "Wintersbite": [3819],
    "Firebloom": [4625], "Purple Lotus": [8831, 8153], "Arthas' Tears": [8836], "Sungrass": [8838], "Blindweed": [8839],
    "Ghost Mushroom": [8845], "Gromsblood": [8846], "Golden Sansam": [13464], "Dreamfoil": [13463],
    "Mountain Silversage": [13465], "Plaguebloom": [13466], "Icecap": [13467], "Black Lotus": [13468],
    "Demonsage": [248821], "Marefoil": [248823],   # (Mount Hyjal's)
}
SKILL_LINES = {182: "H", 186: "M"}   # Forever's skill lines in its node data: Herbalism, Mining


def node_skills(T: dict | None = None) -> dict:
    """{node: ("M" or "H", skill)}: the one place a gathering node's skill comes from (2026-12-01, the owner: "shouldn't
    things like that always pull from the same source?" The plan guessed herbs from their item level and listed
    Briarthorn, 70, at Herbalism 61, while the tooltip had it right). Forever's own figure, from the game's data
    (T["NodeSkills"]: {node: [skill line, skill]}, or one of those a language: {"enUS": {node: ...}, ...}, which none of
    was read until 2026-12-22, so Forever's own nodes were missing), where it has one; else Classic's (GATHER_NODES)."""
    out = dict(GATHER_NODES)
    own = (T or {}).get("NodeSkills") or {}
    if isinstance(own.get("enUS"), dict):
        own = own["enUS"]
    for name, v in own.items():
        if isinstance(v, (list, tuple)) and len(v) == 2 and isinstance(v[1], int):
            prof = SKILL_LINES.get(v[0]) or (GATHER_NODES.get(name) or ("M" if name in MINING_NODES else "H",))[0]
            out[name] = (prof, v[1])
    return out


def has_yield(node: str) -> bool:
    """whether we know what a node gives. The game's data also lists quest veins and the "Ooze Covered" copies: spots
    without a price, left out of the addon's nodes"""
    return node in MINING_NODES or node in HERB_NODES


def herb_skills(T: dict | None = None) -> dict:
    """{herb item id: the least Herbalism a node giving it needs} (from node_skills)"""
    out = {}
    for node, (prof, skill) in node_skills(T).items():
        if prof == "H":
            for i in HERB_NODES.get(node, []):
                out[i] = min(skill, out.get(i, skill))
    return out


def skillup_tables(addons: str | None) -> dict:
    """the game data node_skills reads (Forever's NodeSkills), {} when it can't be read"""
    if not addons:
        return {}
    try:
        from .analytics import _skillup
        return _skillup(addons)[0] or {}
    except Exception:  # noqa: BLE001  (Classic's figures then)
        return {}
