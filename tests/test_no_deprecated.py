"""No deprecated game calls in the addon (2026-12-13, the owner: "yes do the github installer and deprecated cleanup").
r/wowaddons' rule 1 audits releases with Ketho's WoW API extension, which flags the old globals even as a fallback that
never runs; Forever's client is today's game's and has the newer calls (C_Item, C_AddOns, C_Container, C_Spell,
C_SpellBook, C_QuestLog, C_MerchantFrame). A name here in Goldfang's Lua, outside a comment, fails this."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPRECATED = (
    "GetSpellInfo", "GetItemInfo", "GetItemCount", "GetItemIcon", "GetItemSpell", "GetItemCooldown", "GetItemInfoInstant",
    "PickupContainerItem", "UseContainerItem", "GetContainerNumSlots", "GetContainerItemInfo", "GetContainerItemLink",
    "GetAddOnMetadata", "IsAddOnLoaded", "GetNumSpellTabs", "GetSpellTabInfo", "GetSpellBookItemName",
    "GetNumQuestLogEntries", "GetQuestLogTitle", "GetQuestLogIndexByID", "GetQuestLogLeaderBoard", "GetMerchantItemInfo",
    "GetSpellSubtext", "IsSpellKnown", "UnitAura", "UnitBuff", "UnitDebuff", "GetSpellCooldown", "GetSpellTexture",
    "GetFactionInfoByID", "GetQuestGreenRange", "GetNumPartyMembers", "GetNumRaidMembers",
)
CALL = re.compile(r"(?<![.\w:])(" + "|".join(DEPRECATED) + r")\b")


def code(line: str) -> str:
    """the line without its comment and strings (a name in either isn't a call)"""
    line = re.sub(r'"(?:[^"\\]|\\.)*"', '""', line)
    line = re.sub(r"'(?:[^'\\]|\\.)*'", "''", line)
    return line.split("--", 1)[0]


def test_the_addon_asks_only_the_newer_calls():
    found = []
    for folder in ("Goldfang", "Goldfang_Guide"):
        for p in sorted((ROOT / "addon" / folder).glob("*.lua")):
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                for m in CALL.finditer(code(line)):
                    found.append(f"{folder}/{p.name}:{n}: {m.group(1)}")
    assert found == []


def test_your_standing_comes_from_the_newer_reputation_call():
    """2026-12-13: C_Reputation.GetFactionDataByID, not GetFactionInfoByID: its name, the standing's label and how far
    into it you are"""
    from tests.test_addon_lua import load_addon
    L, ns = load_addon(None, setup="""FACTION_STANDING_LABEL5 = 'Friendly'
C_Reputation = { GetFactionDataByID = function(id) return { name = 'Booty Bay', reaction = 5,
  currentReactionThreshold = 3000, nextReactionThreshold = 9000, currentStanding = 4200 } end }""")
    name, label, into, size = ns.RepStanding(21)
    assert (name, label, into, size) == ("Booty Bay", "Friendly", 1200, 6000)
