"""What to aim for next (2026-11-15: "when the level-40 mount is bought, the goal ends"): a few goal ideas for the goal's
character, each a name, gold, optional level and why, so Goldfang can offer them once the current goal is reached (and
any time in Settings). One click in game sets it, as the Settings goal fields do.

  * Level 60: the class training to 60 (cmangos trainer data via addon.class_training_by_level)
  * <profession> to <skill>: the next milestone of each crafting profession's climb, and the gold it takes
    (wowgold.profplan's capital)
  * Epic mount at 60: Classic's price (900g riding + 100g mount); Forever's isn't confirmed, so it says so
  * Raid-week stock-up: what Raid prep says is worth buying now, when anything is
"""
from __future__ import annotations

EPIC_MOUNT = 10000000      # 1000g: Classic's epic riding (900g) + mount (100g)


def ideas(goal: dict, training: dict, prof_plans: dict, raid: dict, owner_level: int | None) -> list[dict]:
    """[{name, character, gold, level, why}] for the goal's character, the current goal left out."""
    owner = goal.get("character") or goal.get("owner")
    out = []
    lvl = owner_level or 0
    t = (training or {}).get(owner) or {}
    if lvl < 60:
        cost = sum(v.get("req", 0) for k, v in (t.get("levels") or {}).items() if int(k) <= 60)
        out.append({"name": "Level 60", "character": owner, "gold": int(cost) or 10000, "level": 60,
                    "why": "the class training on the way to 60" + (f" ({cost // 10000}g)" if cost else "")})
    for prof, plan in sorted((prof_plans or {}).get(owner, {}).items()):
        ms = [m for m in (plan.get("milestones") or []) if m.get("skill")]
        if ms:
            m = ms[-1]
            out.append({"name": f"{prof} to {m['skill']}", "character": owner, "gold": max(10000, int(m.get("capital") or 0)), "level": None,
                        "why": f"the gold the climb to {m['skill']} needs at today's prices"})
    out.append({"name": "Epic mount at 60", "character": owner, "gold": EPIC_MOUNT, "level": 60,
                "why": "Classic's price (900g riding + 100g mount); Forever's isn't confirmed"})
    buys = [x for x in (raid or {}).get("list", []) if x.get("verdict") == "buy" and x.get("cost")]
    if buys:
        cost = sum(int(x["cost"]) for x in buys)
        out.append({"name": "Raid-week stock-up", "character": owner, "gold": cost, "level": None,
                    "why": f"{len(buys)} raid consumables worth buying now, to sell in raid week"})
    cur = (goal.get("name") or "").lower()
    return [i for i in out if i["name"].lower() != cur]
