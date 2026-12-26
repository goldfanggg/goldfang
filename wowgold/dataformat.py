"""Which data files the addon in the game can read, and whether this companion may write them (2026-12-07, the owner
approved: the addon also comes from CurseForge, so the addon and the companion can be at different versions).

Each file the companion writes into the addon folders carries a stamp: its kind's data format and the companion's
version (stamp()). The addon declares the formats it reads, lowest to highest, per kind (addon/Goldfang/Formats.lua,
ns.DATA_READS); this module reads that declaration from the installed addon. An addon from before 2026-12-07 has none:
it reads format 1 of each kind (DEFAULT_READS), the format every file was in then. A file without a stamp is format 1.

The companion writes a kind only when the addon reads its format (plan()); the quest data and the levelling route
(quests, guide) also only when the addon isn't newer than this companion: a newer addon came with a newer route. What
it doesn't write stays as it is, and the addon falls back to the quest data it shipped with (QuestsShipped.lua,
GuideDataShipped.lua: names no companion writes, so an older companion can't overwrite them either). Status.lua says
which version wrote it and what it kept (the game's one line: Formats.lua's ns.DataMismatch).

WHEN TO BUMP A FORMAT (FORMAT below; and the addon's ns.DATA_READS in the same commit, with a test): a change an older
addon can't read: a field moved, renamed, re-typed or re-ordered in a row, a table's shape or packing changed, a
value's meaning changed. Not for an added field an older reader ignores, nor one a newer reader falls back on when it's
missing. When bumping, keep the addon reading the format before for a while (its lowest), so an older companion's
files still load; once that's dropped, an older companion's file is ignored and the addon says to update it.
Keep the status kind additive only: it's how the game hears about a mismatch at all. A file the addon can't read stops
at its stamp line (ns.DataRejected) before it runs anything else; an older companion's files (no stamp, format 1) run
in full, so keep the helpers they call (Pack.lua's ns.Packed, ns.PackedRecords, ns.Lazy, ns.RulesetSet) while the
addon still reads format 1.
"""
from __future__ import annotations

import re
from pathlib import Path

FORMAT = {"data": 1, "prices": 1, "quests": 3, "guide": 2, "status": 1}   # the formats this companion writes
# (quests 2, 2026-12-22: spawn coordinates two characters each, questdb._sppack; quests 3, 2026-12-23: a side's races as
# its letter, questdb.SIDE_RACES; guide 2, the same day: an area's camps by name, nine characters each, camps.pack)
OLDEST = {"quests": 1, "guide": 1}   # the oldest format it can still write of a kind, for an addon that reads no newer (else FORMAT's own)
DEFAULT_READS = {k: (1, 1) for k in FORMAT}   # an addon without Formats.lua (from before 2026-12-07)
FILES = {"data": "Data.lua", "prices": "Prices.lua", "quests": "Quests.lua", "guide": "GuideData.lua",
         "status": "Status.lua"}
ROUTE_KINDS = ("quests", "guide")   # the quest data and the levelling route: written together or not at all
READS_FILE = "Formats.lua"
SHIPPED = {"quests": "QuestsShipped.lua", "guide": "GuideDataShipped.lua"}   # the addon's own: never written hourly
GUIDE_ADDON = "Goldfang_Guide"
ADDON_NEWER, ADDON_OLDER = "addon newer", "addon older"


def write_format(kind: str, reads: tuple) -> int | None:
    """the format to write a kind in for an addon that reads (lowest, highest): the newest both know, None without one"""
    f = min(FORMAT[kind], reads[1])
    return f if f >= max(OLDEST.get(kind, FORMAT[kind]), reads[0]) else None


def stamp(kind: str, version: str | None = None, fmt: int | None = None) -> str:
    """the Lua line a companion-written file of this kind carries, right after `local _, ns = ...`: plain assignments,
    so an addon from before this (which never reads them) loads the file as before; and the file goes no further in an
    addon that can't read its format (Formats.lua's ns.DataRejected), so nothing in it can break that addon as it
    loads (a function it calls that the addon hasn't got)"""
    if version is None:
        from .questdb import writer_version
        version = writer_version()
    v = str(version).replace("\\", "").replace('"', "")
    return (f"ns.dataFormat = ns.dataFormat or {{}}; ns.dataFormat.{kind} = {fmt or FORMAT[kind]}; "
            f"ns.dataBy = ns.dataBy or {{}}; ns.dataBy.{kind} = \"{v}\"; "
            f"if ns.DataRejected and ns.DataRejected(\"{kind}\") then return end\n")


STAMP_START = "ns.dataFormat = "   # (a stamp line starts so: shipped_text takes the release's out)


def toc_version(folder: Path) -> str | None:
    """the addon's ## Version (folder: AddOns/Goldfang), or None when it isn't installed"""
    try:
        text = (Path(folder) / "Goldfang.toc").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"^## Version:\s*(\S+)", text, re.M)
    return m.group(1) if m else None


def reads(folder: Path) -> dict:
    """{kind: (lowest, highest)}: the formats the addon in `folder` reads (its Formats.lua's ns.DATA_READS)"""
    out = dict(DEFAULT_READS)
    try:
        text = (Path(folder) / READS_FILE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    m = re.search(r"ns\.DATA_READS\s*=\s*\{(.*?)\n\}", text, re.S)
    for kind, lo, hi in re.findall(r"(\w+)\s*=\s*\{\s*(\d+)\s*,\s*(\d+)\s*\}", m.group(1) if m else ""):
        out[kind] = (int(lo), int(hi))
    return out


def shipped_version(folder: Path) -> str | None:
    """the version whose quest data the addon shipped with (its QuestsShipped.lua's written-by line), or None (none)"""
    from .questdb import written_by
    try:
        with open(Path(folder) / SHIPPED["quests"], encoding="utf-8", errors="replace") as fh:
            return written_by(fh.read(2000))
    except OSError:
        return None


def plan(folder: Path, version: str | None = None) -> dict:
    """What this companion (version) may write into the installed addon (folder: AddOns/Goldfang). {addon: its version
    or None, companion, write: {kinds}, kept: {kind: why}, mismatch: ADDON_NEWER | ADDON_OLDER | None}. Not installed:
    everything (export then writes nothing anyway)."""
    from .updater import newer
    if version is None:
        from .questdb import writer_version
        version = writer_version()
    folder = Path(folder)
    av = toc_version(folder)
    out = {"addon": av, "companion": version, "write": set(FORMAT), "kept": {}, "mismatch": None}
    if av is None:
        return out
    r = reads(folder)
    older_reader = newer_reader = False
    for kind, f in FORMAT.items():
        lo, hi = r.get(kind, (1, 1))
        if write_format(kind, (lo, hi)) is None:
            out["kept"][kind] = "format"
            older_reader |= f > hi
            newer_reader |= f < lo
    # the quest data and the route: together, and never over a newer addon's (it came with a newer route)
    shipped = shipped_version(folder)
    if any(k in out["kept"] for k in ROUTE_KINDS):
        for k in ROUTE_KINDS:
            out["kept"].setdefault(k, "format")
    elif newer(av, version) or (shipped and newer(shipped, version)):
        out["kept"].update({k: "newer" for k in ROUTE_KINDS})
    out["write"] -= set(out["kept"])
    if newer(av, version) or newer_reader:
        out["mismatch"] = ADDON_NEWER
    elif newer(version, av) or older_reader:
        out["mismatch"] = ADDON_OLDER
    return out


def words(m: dict) -> str:
    """the plan for the companion's log and window: "" when they match"""
    if not m or not m.get("mismatch"):
        return ""
    kept = sorted(m.get("kept") or {})
    tail = f"; kept the addon's own {', '.join(kept)} data" if kept else ""
    if m["mismatch"] == ADDON_NEWER:
        return f"Your Goldfang addon ({m['addon']}) is newer than this companion ({m['companion']}): checking for an update{tail}."
    return (f"Your Goldfang addon ({m['addon']}) is older than this companion ({m['companion']}): update it (CurseForge, "
            f"or Reinstall the addon here){tail}.")


def shipped_text(text: str, kind: str, version: str | None = None) -> str:
    """the release's quest data (render's Quests.lua, or the guide's GuideData.lua part) as the addon ships it
    (QuestsShipped.lua, GuideDataShipped.lua): loaded after the companion's file of that kind, it steps aside when the
    companion's can be read and isn't older (Formats.lua's ns.UseCompanionQuests, ns.UseCompanionGuide); else it's the
    data. version: whose data it is (its written-by line). Already in that form (a release build's, as the companion
    carries it since 2026-12-07): as it is"""
    from .questdb import GUIDE_KEYS, WRITTEN_BY, written_by
    if "ns.UseCompanion" in text[:3000]:
        return text
    version = version or written_by(text) or "?"
    v = str(version).replace("\\", "").replace('"', "")
    # (its own stamp out: the addon's own data is always readable, and the stamp would overwrite the record of the
    # companion's file just refused, which the game's one line names)
    text = "\n".join(ln for ln in text.split("\n") if not ln.startswith(STAMP_START))
    head = ["-- Goldfang's own quest data, shipped with this version. The companion's file of this kind loads just before",
            "-- it and is used instead when this addon can read it and it isn't older (Formats.lua). Never written hourly.",
            WRITTEN_BY + v, "local _, ns = ..."]
    if kind == "quests":
        head.append(f"if ns.UseCompanionQuests and ns.UseCompanionQuests(\"{v}\") then return end")
    else:
        keys = ", ".join(f'"{k}"' for k in sorted(GUIDE_KEYS))
        head += ["if ns.UseCompanionGuide and ns.UseCompanionGuide() then return end",
                 f"if ns.qdb then for _, k in ipairs({{ {keys} }}) do ns.qdb[k] = nil end end"]
    return "\n".join(head) + "\n" + text
