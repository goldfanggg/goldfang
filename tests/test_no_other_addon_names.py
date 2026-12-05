"""Nothing Goldfang shows in game names another addon (2026-11-16, the owner: "why would we post with tsm when we post
with our addon"). A string that is only an addon's name is allowed: that's a check whether it's loaded, or a key."""
import re
from pathlib import Path

ADDON = Path(__file__).resolve().parent.parent / "addon" / "Goldfang"
NAMES = re.compile(r"\b(TSM|TradeSkillMaster|Questie|Auctionator|Zygor|RestedXP|Syndicator|DataStore|SkillUp\w*)\b", re.I)
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')


def test_no_displayed_text_names_another_addon():
    found = []
    for f in sorted([*ADDON.glob("*.lua"), *ADDON.parent.joinpath("Goldfang_Guide").glob("*.lua")]):
        if f.name in ("Data.lua", "Prices.lua", "Quests.lua", "Status.lua", "Migrate.lua"):
            continue   # written by the companion: covered by its own text
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("--", 1)[0] if not line.lstrip().startswith("--") else ""
            for s in STRING.findall(code):
                if NAMES.search(s) and not NAMES.fullmatch(s.strip()):
                    found.append(f"{f.name}:{n}: {s[:80]}")
    assert found == []


def test_no_comment_in_the_addon_names_another_addon():
    """2026-11-22: the addon's Lua ships to players, comments too: they describe the thing ("another guide's route
    order"), not the addon. Code that checks for an addon or reads its keys keeps the name."""
    names = re.compile(NAMES.pattern[:-3] + r"|LibTSM\w*|Polestar)\b", re.I)
    found = []
    for f in sorted([*ADDON.glob("*.lua"), *ADDON.parent.joinpath("Goldfang_Guide").glob("*.lua")]):
        if f.name in ("Data.lua", "Prices.lua", "Quests.lua", "Status.lua", "Migrate.lua"):
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if "--" in line and names.search(line.split("--", 1)[1]):
                found.append(f"{f.name}:{n}: {line.strip()[:80]}")
    assert found == []
