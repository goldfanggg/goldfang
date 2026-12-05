"""Which items exist in WoW Forever? Built from local, read-only sources.

1. The Forever quest database's items (QuestieDB's, wowgold.questie): every item the game has, a few hundred never put
   in it among them.
2. Items currently listed on the Forever AH according to TSM AppHelper data.

(2026-12-02, the owner cut the item database another addon kept, whose licence file says all rights reserved: Goldfang
no longer reads it.)

Neither source is exact (the quest database has items never put in the game; the AH only shows tradable items that
someone posted), so callers should treat "not found" as "probably not in Forever", and confirm in-game
(C_Item.GetItemInfoInstant) before deleting anything.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


def _db_items(addons_dir: Path) -> set[int]:
    from . import questie as Q
    meta = Q._meta(str(addons_dir))
    out = set()
    for k in meta:
        if k.startswith("X-Item-") and k.endswith("-S"):
            try:
                out.add(int(k.split("-")[2]))
            except ValueError:
                pass
    return out


@dataclass
class ForeverItemIndex:
    db_items: set[int]
    ah_seen: set[int]

    @classmethod
    def build(cls, addons_dir: Path, ah_item_strings: set[str] | None = None) -> "ForeverItemIndex":
        seen = {item_id(s) for s in (ah_item_strings or set())}
        seen.discard(None)
        return cls(_db_items(addons_dir), seen)

    def status(self, iid: int) -> str:
        if iid in self.ah_seen:
            return "on_forever_ah"
        if iid in self.db_items:
            return "in_forever_db"
        return "not_found"

    def exists(self, iid: int) -> bool:
        return self.status(iid) in ("on_forever_ah", "in_forever_db")


def item_id(item_string: str) -> int | None:
    m = re.match(r"^[ip]:(\d+)", item_string)
    return int(m.group(1)) if m else None
