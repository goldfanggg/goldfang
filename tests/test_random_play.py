"""Random play (2026-12-22, the product review): 1,500 random events, clicks and page opens on what a release ships,
fixed seeds, no Lua error allowed. It found nothing at first; what it guards is an order of things no one thought to test."""
import re

import pytest

pytest.importorskip("lupa.lua51")
from wowgold import dryrun as D  # noqa: E402

EVENTS = """BAG_UPDATE_DELAYED={} GOSSIP_SHOW={} MAIL_INBOX_UPDATE={} MERCHANT_SHOW={} PLAYER_DEAD={} PLAYER_MONEY={}
PLAYER_REGEN_ENABLED={} PLAYER_REGEN_DISABLED={} PLAYER_TARGET_CHANGED={} QUEST_ACCEPTED={Q} QUEST_TURNED_IN={Q,100,200}
QUEST_REMOVED={Q} QUEST_LOG_UPDATE={} QUEST_DETAIL={} SKILL_LINES_CHANGED={} SPELLS_CHANGED={} TRAINER_SHOW={}
GET_ITEM_INFO_RECEIVED={I,true} UPDATE_MOUSEOVER_UNIT={} PLAYER_ENTERING_WORLD={false,true} ZONE_CHANGED_NEW_AREA={}
PLAYER_INTERACTION_MANAGER_FRAME_SHOW={P} PLAYER_INTERACTION_MANAGER_FRAME_HIDE={P} UPDATE_FACTION={}
COMMODITY_PRICE_UPDATED={G,G} COMMODITY_PURCHASE_SUCCEEDED={} COMMODITY_PURCHASE_FAILED={} COMMODITY_PRICE_UNAVAILABLE={}
COMMODITY_SEARCH_RESULTS_UPDATED={I} OWNED_AUCTIONS_UPDATED={} AUCTION_HOUSE_BROWSE_RESULTS_UPDATED={}"""

PLAY = """
local ns, seed = GOLDFANG_NS, SEED
local function rnd(n) seed = (seed * 16807) % 2147483647; return seed % n + 1 end
local quests, items = {}, {}
for id in pairs(ns.qdb and ns.qdb.quests or {}) do quests[#quests + 1] = id end
for id in ns.Rows(ns.prices) do if type(id) == 'number' then items[#items + 1] = id end end
table.sort(quests); table.sort(items)
local function Q() return quests[rnd(#quests)] or 1 end
local function I() return items[rnd(#items)] or 1 end
local function G() return rnd(20000) end
local function P() return ({ 17, 21, 8, 5, 1, 10 })[rnd(6)] end
local EV, names = { %s }, {}
for e in pairs(EV) do names[#names + 1] = e end
table.sort(names)
if C_AuctionHouse then C_AuctionHouse.RequestMoreBrowseResults = C_AuctionHouse.RequestMoreBrowseResults or function() end end
local errs, last, clicks = {}, "", 0
local function guard(what, f, ...)
  local ok, e = pcall(f, ...)
  if not ok then errs[#errs + 1] = what .. " after " .. last .. ": " .. tostring(e) end
  last = what
end
local VIEWS = { 'today', 'plan', 'route', 'quests', 'crafting', 'market', 'flips', 'characters', 'review', 'settings guide',
  'settings money', 'page guide', 'page dungeons', 'page classquests', 'page reputation', 'page hoard', 'page professions' }
for _ = 1, 1500 do
  local r = rnd(100)
  if r <= 50 then
    local e, a = names[rnd(#names)], {}
    for j, v in ipairs(EV[e]) do if type(v) == "function" then a[j] = v() else a[j] = v end end
    guard(e, MOCK.fire, e, unpack(a, 1, #EV[e]))
  elseif r <= 65 then
    local v = VIEWS[rnd(#VIEWS)]
    local p = v:match('^page (.+)')
    guard("open " .. v, p and ns.ShowDetails or SlashCmdList.GOLDFANG, p or v)
  elseif r <= 90 then
    for _ = 1, 40 do
      local f = MOCK.frames[rnd(#MOCK.frames)]
      local on, up = f._scripts and f._scripts.OnClick, f
      while on and up do if up._shown == false then on = nil end; up = up._parent end
      if on then clicks = clicks + 1; guard("click", on, f, rnd(5) == 1 and "RightButton" or "LeftButton"); break end
    end
  elseif r <= 94 then
    MOCK.combat = rnd(2) == 1
  elseif r <= 97 then
    MOCK.px, MOCK.py = rnd(100) / 100, rnd(100) / 100
  else
    MOCK.gametime = MOCK.gametime + rnd(600)
    guard("timers", MOCK.runTimers)
  end
end
MOCK.combat = false
if clicks < 100 then errs[#errs + 1] = "only " .. clicks .. " clicks: the test no longer plays" end
if #errs > 0 then error(#errs .. " errors, the first: " .. errs[1], 0) end
"""


@pytest.mark.parametrize("seed,kw", [(101, dict(level=1, race="Orc", zone="Durotar")), (202, dict(level=23, race="Human", zone="Redridge Mountains")),
                                     (303, dict(level=60, race="Tauren", zone="The Barrens"))])
def test_random_play_has_no_errors(tmp_path, monkeypatch, seed, kw):
    gf = D.shipped_install(tmp_path / "shipped")
    if gf is None:
        pytest.skip("no release-data/ (run from the source)")
    events = ", ".join(f"{e} = {a}" for e, a in re.findall(r"(\w+)=(\{[^}]*\})", EVENTS))
    monkeypatch.setattr(D, "AROUND", PLAY.replace("SEED", str(seed), 1).replace("%s", events, 1))
    assert D.run(gf, None, around=True, **kw)["errors"] == []
