"""Each ruleset is its own world for your characters (2026-11-27, the owner on a new PvP-ruleset priest: Goldfang said
"Mail 6 AH items to Bank Ember", a Normal-ruleset character, and pooled the Normal characters' gold toward the mount).

On WoW Forever one realm holds several rulesets (Normal, PvP, RP, RP-PvP, Hardcore): the game refuses mail between them
("You can't send mail to that ruleset.") and each has its own auction houses. Goldfang records the ruleset each character
is on at login (GoldfangDB.chars[...].ruleset, read in by wowgold.ingest into addon_characters.ruleset), and nothing that
moves gold or items, or counts gold toward a goal, crosses rulesets.

A character with no ruleset recorded counts as Normal: the owner's older characters predate the field (their realm was
"... PvE"), and each tags itself at its next login.

Prices too (2026-11-27, the owner: "now do the PvP auction house prices"): the game keeps the AH prices it sees per
ruleset (GoldfangDB.liveSets, scans marked r), pipeline.resolve_ruleset_houses finds each other ruleset's house from
them in the price feed, and addon.export writes a plan and prices per ruleset (addon.priced_for); the game builds only
its own ruleset's (Pack.lua's ns.RulesetSet).
"""
from __future__ import annotations

import sqlite3

NORMAL = "Normal"
KNOWN = ("Normal", "PvP", "RP", "RPPvP", "Hardcore")


def of_row(ruleset, realm) -> str | None:
    """A saved character row's ruleset: as it said at login, else Normal for a row from before the field whose realm was
    the old "... PvE" one; None when neither says."""
    if isinstance(ruleset, str) and ruleset:
        return ruleset
    if isinstance(realm, str) and realm.endswith("PvE"):
        return NORMAL
    return None


def by_character(con: sqlite3.Connection) -> dict[str, str]:
    """{character: ruleset} for every character Goldfang has seen log in (unknown ones as Normal)."""
    try:
        rows = con.execute("SELECT character, ruleset, realm FROM addon_characters").fetchall()
    except sqlite3.OperationalError:   # (an old database before the column: everyone is Normal)
        return {}
    return {c: of_row(rs, realm) or NORMAL for c, rs, realm in rows}


def of(con: sqlite3.Connection, char: str | None, known: dict | None = None) -> str:
    """One character's ruleset (Normal when nothing says)."""
    known = by_character(con) if known is None else known
    return known.get(char, NORMAL) if char else NORMAL


def same(known: dict, a: str | None, b: str | None) -> bool:
    return known.get(a, NORMAL) == known.get(b, NORMAL)


def keeper(con: sqlite3.Connection, ruleset: str | None, known: dict | None = None):
    """A test for "is this character on `ruleset`?" (everyone, with no ruleset): each ruleset's plan, Stats and review
    count only its own characters (2026-11-27, the owner on the PvP priest saw the Normal characters as "Other
    characters" with crafts to make). Names may come as "Name - Realm" (sales records): the part before the dash counts."""
    if not ruleset:
        return lambda c: True
    known = by_character(con) if known is None else known
    return lambda c: known.get(str(c or "").split(" - ")[0], NORMAL) == ruleset
