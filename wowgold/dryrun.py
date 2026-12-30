"""Dry run (2026-11-15: "nothing from 0.15-0.17 has run in game yet"): load Goldfang the way the client does, with the
real generated files from the installed addon folder and a copy of the real GoldfangDB, then open every view, fire the
events a play session fires, and measure memory and refresh time. Errors surface here instead of after a /reload.

    python -m wowgold.dryrun          # prints the report
    pytest tests/test_dryrun.py       # the same checks as a test (skipped without a game install)

The pipeline runs it after every export (check()): if the fresh data breaks a view, the last good data files go back
in place and Status.lua says why, so Goldfang never loads data that errors.

Read-only on the game: the SavedVariables file is copied to work/dryrun/ first (hard rule 1)."""
from __future__ import annotations

import re
import shutil
import sys
import time
from pathlib import Path

import lupa.lua51 as lupa

from .paths import project_root, resource_root

ROOT = resource_root()                       # the addon source and the test client (read-only)
SRC = ROOT / "addon" / "Goldfang"
WORK = project_root() / "work" / "dryrun"    # the SavedVariables copy (where the data lives)
GENERATED = ("Data.lua", "Prices.lua", "Quests.lua", "Status.lua", "Migrate.lua")

# A fuller client than the unit-test mock: the APIs the addon reaches for in a real session (quest log, map, minimap,
# nameplates, AH, mail, merchant, loot), each returning plausible values so the code paths behind them actually run.
GAME = r"""
MOCK.calls = {}
local function log(...) table.insert(MOCK.calls, table.concat({ ... }, " ")) end
MOCK.timers = {}
C_Timer.After = function(_, fn) table.insert(MOCK.timers, fn) end
function MOCK.runTimers(n)
  for _ = 1, (n or 5) do
    local t = MOCK.timers; MOCK.timers = {}
    if #t == 0 then return end
    for _, fn in ipairs(t) do fn() end
  end
end
function MOCK.tick() for _, fn in ipairs(MOCK.tickers) do fn() end end
UnitClass = function() return 'Warrior', 'WARRIOR', 1 end
-- race and faction from MOCK.race (run(race=...): RACES), as the client gives them: name, file name, id; faction both ways
MOCK.race = MOCK.race or { 'Orc', 'Orc', 2, 'Horde' }
UnitRace = function() return MOCK.race[1], MOCK.race[2], MOCK.race[3] end
UnitFactionGroup = function() return MOCK.race[4], MOCK.race[4] end
UnitXPMax = function() return MOCK.xpmax or 36400 end
UnitExists = function(u) return u == 'player' end
UnitGUID = function() return nil end
UnitIsPlayer = function() return false end
UnitIsDead = function() return false end
UnitAffectingCombat = function() return false end
IsResting = function() return false end
IsInInstance = function() return false, 'none' end
IsFishingLoot = function() return false end
GetLootSourceInfo = function() return nil end
GetNumLootItems = function() return 0 end
GetZoneText = function() return GetRealZoneText() end
GetSubZoneText = function() return '' end
GetMinimapZoneText = function() return GetRealZoneText() end
InCombatLockdown = function() return false end
IsShiftKeyDown = function() return false end
IsControlKeyDown = function() return false end
IsAltKeyDown = function() return false end
GetCursorPosition = function() return 0, 0 end
PlaySound = function() end
SOUNDKIT = {}
GetCVar = function() return '0' end
GetCVarBool = function() return false end
GetBuildInfo = function() return '1.15.8', '60000', 'Nov 1 2026', 16001 end
C_AddOns = { IsAddOnLoaded = function() return false end, GetAddOnEnableState = function() return 0 end,
  GetAddOnMetadata = function(_, k) return k == 'Version' and 'dry' or nil end }
IsAddOnLoaded = C_AddOns.IsAddOnLoaded
GetAddOnMetadata = C_AddOns.GetAddOnMetadata
C_Secrets = { HasSecretRestrictions = function() return true end }
EventRegistry = { RegisterCallback = function() end }
ERR_ITEM_NOT_FOUND, ERR_AUCTION_DATABASE_ERROR = 'Item not found', 'Internal auction error'
-- (a quest item, MOCK.questItems, is class 12 as the game says: 2026-12-06, the owner's stutter with ~15 in the bags;
-- others have no class, as one the game hasn't loaded)
MOCK.questItems = MOCK.questItems or {}
GetItemInfo = function(id) return 'item ' .. tostring(id), '|Hitem:' .. tostring(id) .. '|h', 2, 30, 25, 'Trade Goods', 'Metal', 20, '', 134400, 50,
  MOCK.questItems[id] and 12 or nil end
GetItemIcon = function() return 134400 end
C_Item.GetItemInfo = GetItemInfo
C_Item.GetItemNameByID = function(id) return nil end   -- (an item the game hasn't loaded: no name yet)
-- the game fetches an item it hasn't loaded when asked (C_Item.RequestLoadItemDataByID), and names it from then on
-- (2026-11-23: a new character's vendor sales read "item 4917" here; Goldfang now asks: Core.lua's ns.ItemName)
MOCK.loadedItems = {}
C_Item.RequestLoadItemDataByID = function(id) MOCK.loadedItems[id] = true end
do
  local gi, gn = GetItemInfo, C_Item.GetItemNameByID
  local named = function(id) if MOCK.loadedItems[id] then return 'Loaded Item ' .. tostring(id) end end
  GetItemInfo = function(id) local n = named(id); if n then return n, select(2, gi(id)) end return gi(id) end
  C_Item.GetItemInfo = GetItemInfo
  C_Item.GetItemNameByID = function(id) return named(id) or gn(id) end
end
C_Item.GetItemIconByID = function() return 134400 end
C_Item.DoesItemExistByID = function() return true end
Item = { CreateFromItemID = function(_, id) return { ContinueOnItemLoad = function(_, fn) fn() end, GetItemName = function() return 'item ' .. id end } end }
GetTradeSkillLine = function() return 'Blacksmithing', 125, 150 end
GetNumSkillLines = function() return MOCK.noProfessions and 0 or 2 end
GetSkillLineInfo = function(i) if i == 1 then return 'Blacksmithing', false, false, 125, 0, 0, 150 else return 'Mining', false, false, 134, 0, 0, 150 end end
GetSpellInfo = function(id) return 'spell ' .. tostring(id) end
IsSpellKnown = function() return false end
C_Spell = { GetSpellInfo = function(id) return { name = 'spell ' .. tostring(id) } end }
-- quest log: two quests, one done
MOCK.qlog = MOCK.newChar and {} or {
  { id = 4904, title = 'Free at Last', level = 29, done = false, objectives = { { text = 'Escort Lakota', finished = false } } },
  { id = 1110, title = 'Rocket Car Parts', level = 30, done = true, objectives = { { text = 'Rocket Car Parts: 30/30', finished = true } } },
}
C_QuestLog = {
  -- (Forever's log holds 40, not Classic's 20: 2026-11-27, the owner, "yes swap it to 40"; the play-through too)
  GetMaxNumQuestsCanAccept = function() return 40 end,
  GetNumQuestLogEntries = function() return #MOCK.qlog end,
  GetInfo = function(i) local q = MOCK.qlog[i]; if q then return { title = q.title, questID = q.id, level = q.level, isHeader = false } end end,
  GetLogIndexForQuestID = function(id) for i, q in ipairs(MOCK.qlog) do if q.id == id then return i end end end,
  IsComplete = function(id) for _, q in ipairs(MOCK.qlog) do if q.id == id then return q.done end end return false end,
  ReadyForTurnIn = function(id) return C_QuestLog.IsComplete(id) end,
  GetQuestObjectives = function(id) for _, q in ipairs(MOCK.qlog) do if q.id == id then return q.objectives end end return {} end,
  IsQuestFlaggedCompleted = function(id) return id < 300 end,
  GetQuestsCompleted = function() return {} end,
  GetQuestIDForLogIndex = function(i) return MOCK.qlog[i] and MOCK.qlog[i].id end,
  IsOnQuest = function(id) return C_QuestLog.GetLogIndexForQuestID(id) ~= nil end,
  GetTitleForQuestID = function(id) return 'quest ' .. id end,
  -- (a failed one and a timed one's clock: allowed, elapsed; the stress character has both)
  IsFailed = function(id) for _, q in ipairs(MOCK.qlog) do if q.id == id then return q.failed or false end end return false end,
  GetTimeAllowed = function(id) for _, q in ipairs(MOCK.qlog) do if q.id == id and q.timed then return 900, 120 end end end,
}
GetNumQuestLogEntries = function() return #MOCK.qlog, #MOCK.qlog end
GetQuestLogTitle = function(i) local q = MOCK.qlog[i]; if q then return q.title, q.level, nil, false, false, q.done and 1 or nil, nil, q.id end end
GetQuestLogRewardMoney = function() return 1500 end
GetQuestLogLeaderBoard = function(j, i) local o = MOCK.qlog[i] and MOCK.qlog[i].objectives[j]; if o then return o.text, 'monster', o.finished end end
GetNumQuestLeaderBoards = function(i) return MOCK.qlog[i] and #MOCK.qlog[i].objectives or 0 end
SelectQuestLogEntry = function() end
GetQuestLogSelection = function() return 0 end
GetQuestReward = function() end
-- map and minimap
MOCK.mapID = MOCK.mapID or 1441   -- Thousand Needles (run(): the zone's map, ZONE_MAPS)
C_Map = {
  GetBestMapForUnit = function() return MOCK.mapID end,
  GetPlayerMapPosition = function() return { x = 0.5, y = 0.5, GetXY = function() return 0.5, 0.5 end } end,
  GetMapInfo = function(id) return { mapID = id, name = 'map ' .. id, mapType = 3, parentMapID = 1414 } end,
  GetWorldPosFromMapPos = function() return 0, { x = 0, y = 0 } end,
  GetMapWorldSize = function() return 4400, 2933 end,
}
C_Minimap = { GetViewRadius = function() return 233 end }
local function child() return CreateFrame('Frame') end
WorldMapFrame = CreateFrame('Frame', 'WorldMapFrame'); WorldMapFrame._shown = false
WorldMapFrame.ScrollContainer = CreateFrame('Frame'); WorldMapFrame.ScrollContainer.Child = child()
WorldMapFrame.ScrollContainer.Child.GetWidth = function() return 1000 end
WorldMapFrame.ScrollContainer.Child.GetHeight = function() return 667 end
WorldMapFrame.GetMapID = function() return MOCK.mapID end
WorldMapFrame.AddDataProvider = function() end
WorldMapFrame.RegisterCallback = function() end
Minimap = CreateFrame('Frame', 'Minimap')
for _, f in ipairs({ UIParent, Minimap, WorldMapFrame, WorldMapFrame.ScrollContainer.Child }) do f.GetEffectiveScale = function() return 1 end end
Minimap.GetWidth = function() return 140 end
Minimap.GetHeight = function() return 140 end
Minimap.GetZoom = function() return 0 end
GetPlayerFacing = function() return 0 end
-- nameplates: two players nearby
C_NamePlate = { GetNamePlates = function() return { { namePlateUnitToken = 'nameplate1' }, { namePlateUnitToken = 'nameplate2' } } end }
-- AH
ItemLocation = { CreateEmpty = function() return { SetBagAndSlot = function() end, IsValid = function() return true end } end }
Enum.ItemCommodityStatus = { Item = 1, Commodity = 2 }
Enum.AuctionStatus = { Active = 0, Sold = 1 }
Enum.AuctionHouseNotification = { AuctionSold = 4, AuctionExpired = 5 }
Enum.AuctionHouseTimeLeftBand = { Short = 0, Medium = 1, Long = 2, VeryLong = 3 }
C_AuctionHouse = {
  MakeItemKey = function(id) return { itemID = id } end, SendSearchQuery = function() end, SendBrowseQuery = function() end,
  GetNumOwnedAuctions = function() return 0 end, GetOwnedAuctionInfo = function() end, QueryOwnedAuctions = function() end,
  GetNumCommoditySearchResults = function() return 0 end, GetCommoditySearchResultInfo = function() end,
  GetNumItemSearchResults = function() return 0 end, GetItemSearchResultInfo = function() end,
  StartCommoditiesPurchase = function(id, q) log('quote', id, q) end, ConfirmCommoditiesPurchase = function(id, q) log('buy', id, q) end,
  CancelCommoditiesPurchase = function() end, PlaceBid = function() end, PostItem = function() log('post') end, PostCommodity = function() log('post') end,
  CalculateItemDeposit = function() return 100 end, CalculateCommodityDeposit = function() return 100 end,
  GetItemCommodityStatus = function() return 2 end, HasSearchResults = function() return false end,
  IsThrottledMessageSystemReady = function() return true end, GetBrowseResults = function() return {} end,
}
-- mail
AUCTION_SOLD_MAIL_SUBJECT, AUCTION_EXPIRED_MAIL_SUBJECT, AUCTION_REMOVED_MAIL_SUBJECT = 'Auction successful: %s', 'Auction expired: %s', 'Auction cancelled: %s'
MOCK.inbox = {
  { subject = 'Auction successful: Tin Ore', sender = 'Auction House', money = 4500, name = 'Tin Ore', sold = true, count = 20 },
  { subject = 'Auction expired: Copper Bar', sender = 'Auction House', items = 1, name = 'Copper Bar', id = 2840, count = 10 },
}
GetInboxNumItems = function() return #MOCK.inbox, #MOCK.inbox end
GetInboxHeaderInfo = function(i) local m = MOCK.inbox[i]; if m then return nil, nil, m.sender, m.subject, m.money or 0, 0, 29, m.items end end
GetInboxItem = function(i) local m = MOCK.inbox[i]; if m and m.items then return m.name, m.id, nil, m.count end end
GetInboxItemLink = function() return nil end
GetInboxInvoiceInfo = function(i) local m = MOCK.inbox[i]; if m and m.sold then return 'seller', m.name, 'Bob', 0, m.money, 0, 0, 0, 0, 0, m.count end end
TakeInboxMoney = function(i) log('takemoney', i); local m = table.remove(MOCK.inbox, i) end
TakeInboxItem = function(i) log('takeitem', i); table.remove(MOCK.inbox, i) end
AutoLootMailItem = function(i) log('autoloot', i); table.remove(MOCK.inbox, i) end
C_Mail = { IsCommandPending = function() return false end, HasInboxMoney = function(i) return (MOCK.inbox[i] and MOCK.inbox[i].money or 0) > 0 end }
CheckInbox = function() end
ClearSendMail = function() end
ClickSendMailItemButton = function() end
SetSendMailMoney = function() end
SetSendMailCOD = function() end
SendMail = function(to) log('send', to) end
CalculateTotalNumberOfFreeBagSlots = function() return 10 end
C_Container.GetContainerNumFreeSlots = function() return 10, 0 end
C_Container.UseContainerItem = function() end
-- what the game says of a bag slot's quest item (MOCK.questItems: true, or the quest it starts) and its item
C_Container.GetContainerItemID = function(bag, slot) local c = C_Container.GetContainerItemInfo(bag, slot); return c and c.itemID end
C_Container.GetContainerItemQuestInfo = function(bag, slot)
  local c = C_Container.GetContainerItemInfo(bag, slot)
  local q = c and MOCK.questItems[c.itemID]
  return { isQuestItem = q ~= nil, questID = type(q) == 'number' and q or nil, isActive = false }
end
C_Container.PickupContainerItem = function() end
-- merchant
MOCK.merchant = { { id = 3857, price = 500, stack = 1, available = -1 } }
GetMerchantNumItems = function() return #MOCK.merchant end
GetMerchantItemLink = function(i) return MOCK.merchant[i] and ('|Hitem:' .. MOCK.merchant[i].id .. '::|h') end
GetMerchantItemInfo = function(i) local m = MOCK.merchant[i]; if m then return 'x', nil, m.price, m.stack, m.available end end
C_MerchantFrame = { GetItemInfo = function(i) local m = MOCK.merchant[i]; if m then return { price = m.price, stackCount = m.stack, numAvailable = m.available } end end }
BuyMerchantItem = function(i, q) log('buymerchant', i, q) end
GameTooltip = CreateFrame('GameTooltip', 'GameTooltip')
ItemRefTooltip = CreateFrame('GameTooltip', 'ItemRefTooltip')
-- the Blizzard frames our panels sit beside (hidden until their NPC opens them)
for _, n in ipairs({ 'MailFrame', 'SendMailFrame', 'InboxFrame', 'MerchantFrame', 'AuctionHouseFrame' }) do
  CreateFrame('Frame', n); _G[n]._shown = false
end
ATTACHMENTS_MAX_SEND = 12
ERR_AUCTION_BID_OWN, ERR_ITEM_MAX_COUNT, ERR_AUCTION_HIGHER_BID, ERR_NOT_ENOUGH_MONEY =
  'You cannot bid on your own auction', 'You can\'t carry any more of those items.', 'There is already a higher bid', 'You don\'t have enough money.'
UnitIsAFK = function() return false end
GetProfessions = function() if MOCK.noProfessions then return nil, nil end return 1, 2 end
GetProfessionInfo = function(i) if i == 1 then return 'Blacksmithing', 136240, 125, 150 else return 'Mining', 136248, 134, 150 end end
if MOCK.tsm then
  TSM_API = {
    GetGroupPathByItem = function(s) return s == 'i:2772' and 'Mats`Ore' or nil end,
    GetCustomPriceValue = function(src, s) return 1000 end,
    CraftingQueueIterator = function() return function() end end,
  }
end
-- every global the addon reads that this client doesn't define: reported, not an error (the addon checks for most)
MOCK.missing = {}
setmetatable(_G, { __index = function(_, k)
  if type(k) == 'string' and k:match('^[%u_]') then MOCK.missing[k] = (MOCK.missing[k] or 0) + 1 end
end })
"""


# Races the dry run can play (2026-11-22): name, file name and id as UnitRace gives them, and the faction
RACES = {"Orc": ("Orc", "Orc", 2, "Horde"), "Undead": ("Undead", "Scourge", 5, "Horde"), "Tauren": ("Tauren", "Tauren", 6, "Horde"),
         "Troll": ("Troll", "Troll", 8, "Horde"), "Human": ("Human", "Human", 1, "Alliance"), "Dwarf": ("Dwarf", "Dwarf", 3, "Alliance"),
         "Night Elf": ("Night Elf", "NightElf", 4, "Alliance"), "Gnome": ("Gnome", "Gnome", 7, "Alliance")}
# The zone's map (C_Map.GetBestMapForUnit), so ns.CurrentZone reads the zone run() is told; others stay Thousand Needles
ZONE_MAPS = {"Durotar": 1411, "Mulgore": 1412, "The Barrens": 1413, "Tirisfal Glades": 1420, "Eastern Plaguelands": 1423,
             "Dun Morogh": 1426, "Burning Steppes": 1428, "Elwynn Forest": 1429, "Westfall": 1436, "Teldrassil": 1438,
             "Thousand Needles": 1441, "Silithus": 1451, "Winterspring": 1452, "Stormwind City": 1453, "Orgrimmar": 1454,
             "Ironforge": 1455, "Thunder Bluff": 1456, "Darnassus": 1457, "Undercity": 1458}
# Forever's XP to the next level (UnitXPMax) at the levels the scenarios play
XP_MAX = {1: 400, 2: 900, 30: 36400, 31: 38000}


ODD = re.compile(r"\bnil\b|\bnan\b|\binf\b|\+-|\+0c\b|\?\?|%[sd]\b|\bitem \d+\b|(table|function): (0x)?[0-9A-Fa-f]{6}"
                 r"|(?<![\d.,])(?<!level )\b1 (days|hours|minutes|quests|items|mails|auctions|times|steps|zones)\b")   # (2026-11-23: "1 days")


def plain(s: str) -> str:
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r|\|T[^|]*\|t", "", s)


def odd(texts: dict) -> list[str]:
    """Rows whose text looks broken: nil/nan/inf, format codes left in, unnamed items, a table printed."""
    out = []
    for view, rows in texts.items():
        for r in rows:
            if ODD.search(plain(r)):
                out.append(f"{view}: {plain(r)[:200]}")
    return out


SHIPPED = ("QuestsShipped.lua",)   # the quest data a version came with (a release's, or the companion's install's)
GUIDE_SHIPPED = ("GuideData.lua", "GuideDataShipped.lua")   # the guide's: the installed ones, else the source's


def real_files(addon_dir: Path) -> dict[str, str]:
    """The installed generated files (what the client loads), else the source stubs; and the installed shipped quest
    data (2026-12-07, wowgold.dataformat), else the source's placeholder."""
    out = {}
    for name in GENERATED:
        p = addon_dir / name
        out[name] = (p if p.is_file() else SRC / name).read_text(encoding="utf-8")
    for name in SHIPPED:
        if (addon_dir / name).is_file():
            out[name] = (addon_dir / name).read_text(encoding="utf-8")
    return out


def copy_sv(sv: Path | None) -> Path | None:
    if not sv or not sv.is_file():
        return None
    WORK.mkdir(parents=True, exist_ok=True)
    dest = WORK / sv.name
    shutil.copy2(sv, dest)
    return dest


def toc_files(src: Path = SRC, toc_name: str = "Goldfang.toc") -> list[str]:
    toc = (src / toc_name).read_text(encoding="utf-8")
    return [l.strip() for l in toc.splitlines() if l.strip().endswith(".lua") and not l.startswith("#")]


# Every packed and lazy table (Pack.lua) made a plain one again, right after the generated files load and before any
# code file can keep one: run(plain=True) against a normal run of the same files shows the packing changes nothing a
# view, click or chat line shows (2026-11-22; test_dryrun's plain-vs-packed test)
UNPACK = """local ns = ...
local seen = {}
local function plain(t)
  if type(t) ~= 'table' or seen[t] then return t end
  local mt = getmetatable(t)
  if mt and (mt.packed or mt.lazy) then
    local out = {}
    for k, v in ns.Rows(t) do out[k] = plain(v) end
    seen[out] = true
    return out
  end
  seen[t] = true
  for k, v in pairs(t) do
    local p = plain(v)
    if p ~= v then rawset(t, k, p) end
  end
  return t
end
for _, k in ipairs({ 'data', 'prices', 'postRules', 'qdb' }) do
  if type(ns[k]) == 'table' then ns[k] = plain(ns[k]) end
end"""


# Learning from play and the party's routes (2026-11-22, the owner: rehearse the day's new parts before the game does):
# walking with the position moving, into a cave and out of it with the map open, talking to someone indoors, a quest
# accepted and handed in twelve minutes later, a quest skipped twice and left out, routes sent to the party and theirs
# received (a broken message and a stranger's whisper too), then /gf learned
FRAMES = "for _, f in ipairs(MOCK.frames) do local u = f._scripts.OnUpdate; if u then u(f, 0.5) end end"
WALK = f"""
MOCK.px, MOCK.py, MOCK.inside = 0.40, 0.50, false
IsIndoors = function() return MOCK.inside end
C_Map.GetPlayerMapPosition = function() return {{ x = MOCK.px, y = MOCK.py, GetXY = function() return MOCK.px, MOCK.py end }} end
function MOCK.go(x, y, inside)
  MOCK.px, MOCK.py, MOCK.inside = x, y, inside; MOCK.gametime = MOCK.gametime + 0.5
  {FRAMES}
end
for i = 0, 40 do MOCK.go(0.40 + i * 0.005, 0.50, false) end
for i = 0, 6 do MOCK.go(0.60 + i * 0.002, 0.50 + i * 0.003, true) end    -- into a cave
for i = 1, 4 do MOCK.go(0.612 + i * 0.003, 0.518 + i * 0.002, false) end -- out of its mouth
MOCK.runTimers()"""
MAP_OPEN = """
WorldMapFrame:Show(); if WorldMapFrame._scripts.OnShow then WorldMapFrame._scripts.OnShow(WorldMapFrame) end
MOCK.fire('WORLD_MAP_OPEN')
for i = 0, 6 do MOCK.go(0.60 + i * 0.002, 0.50 + i * 0.003, i > 0) end    -- back in with the map open: the line from the door
for i = 1, 6 do MOCK.go(0.612 + i * 0.004, 0.518, false) end
WorldMapFrame:Hide(); if WorldMapFrame._scripts.OnHide then WorldMapFrame._scripts.OnHide(WorldMapFrame) end
MOCK.runTimers()"""
NPC_INDOORS = """
MOCK.inside = true
UnitGUID = function(u) if u == 'npc' then return 'Creature-0-1-2-3-4-3441-0000ABCD' end end
MOCK.fire('GOSSIP_SHOW'); MOCK.fire('QUEST_DETAIL'); MOCK.fire('QUEST_ACCEPTED', 4904)
MOCK.go(MOCK.px, MOCK.py, true)                      -- the arrow and the Next box with you indoors
MOCK.now = MOCK.now + 720
MOCK.fire('QUEST_TURNED_IN', 4904, 1000, 500)
for i, q in ipairs(MOCK.qlog) do if q.id == 4904 then table.remove(MOCK.qlog, i) break end end
MOCK.fire('QUEST_REMOVED', 4904); MOCK.fire('QUEST_LOG_UPDATE')
UnitGUID = function() return nil end; MOCK.inside = false
MOCK.runTimers()"""
# (past the training and travel steps first, a step of its own, not gated: how many there are is the route's, not the code's
# speed. 2026-12-26: an escort now held put a flight first, one skip more, and the moment read 86% slower)
SKIP_QUEST = """
local ns = GOLDFANG_NS
local function quest(s) return s and s.st and s.st.k ~= 'train' and s.st.k ~= 'grind' and not (s.special and s.special.skipKey)
  and (s.quests or (s.st.q and s.st.q > 0)) end
local cur = ns.GuideSteps and ns.GuideSteps(1)[1]
for _ = 1, 5 do   -- (a skip only puts those off)
  if not cur or quest(cur) then break end
  ns.GuideSkip(); cur = ns.GuideSteps(1)[1]
end
local nxt = cur and ns.GuideSteps(2)[2]
MOCK.skipFrom = (cur and cur.title or '') .. ' / ' .. (nxt and nxt.title or '')
"""
SKIP_TWICE = """
local ns = GOLDFANG_NS
local function quest(s) return s and s.st and s.st.k ~= 'train' and s.st.k ~= 'grind' and not (s.special and s.special.skipKey)
  and (s.quests or (s.st.q and s.st.q > 0)) end
local cur = ns.GuideSteps and ns.GuideSteps(1)[1]
if quest(cur) and ns.GuideSkip then   -- (that step's own quests back: your saved skips may be stamped later than this clock)
  ns.GuideSkip()
  for _, q in ipairs(cur.quests or { cur.st and cur.st.q }) do ns.GuideUnskip(q) end
  ns.GuideSkip()
end
MOCK.leaveAsk = ns.GuideLeaveAsk and ns.GuideLeaveAsk() ~= nil or false
if ns.RefreshTracker then ns.RefreshTracker() end
SlashCmdList.GOLDFANG('today'); MOCK.runTimers()
MOCK.leaveRows = {}
for _, d in ipairs(GoldfangCurrentItems and GoldfangCurrentItems() or {}) do
  MOCK.leaveRows[#MOCK.leaveRows + 1] = table.concat({ d.title or '', d.sub or '', d.pill or '' }, ' | ')
end
if MOCK.leaveAsk then SlashCmdList.GOLDFANG('leaveout yes') end
SlashCmdList.GOLDFANG('steps'); MOCK.runTimers()"""
PARTY = f"""
MOCK.sent = {{}}
IsInGroup = function() return true end; IsInRaid = function() return false end; UnitInParty = function() return true end
C_ChatInfo = C_ChatInfo or {{}}
C_ChatInfo.SendAddonMessage = function(prefix, msg, chan) table.insert(MOCK.sent, {{ prefix = prefix, msg = msg, chan = chan }}) end
MOCK.fire('GROUP_ROSTER_UPDATE')
for i = 1, 160 do MOCK.gametime = MOCK.gametime + 0.5; {FRAMES} end
local n = 0
for _, m in ipairs(MOCK.sent) do
  if m.msg:sub(1, 3) == 'P1|' then   -- back as a partymate's, for a map you haven't walked (yours would add nothing)
    n = n + 1; MOCK.fire('CHAT_MSG_ADDON', m.prefix, (m.msg:gsub('^P1|%d+|', 'P1|1413|')), 'PARTY', 'Partymate-Realm')
  end
end
MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'P1|garbage|e|zz', 'PARTY', 'Partymate-Realm')     -- broken: ignored
MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'P1|1441|e|000001', 'WHISPER', 'Stranger-Realm')   -- not the party: ignored
MOCK.partySent = n
IsInGroup = function() return false end; UnitInParty = function() return false end
MOCK.fire('GROUP_ROSTER_UPDATE'); MOCK.runTimers()"""


def play_learning(step, L, ns, coverage: dict, texts: dict) -> None:
    """The steps above, and what they did as coverage (Today with the skip question asked: texts, for the odd-text check)."""
    L.globals().GOLDFANG_NS = ns
    stats = L.eval("function(ns) return ns.PathStats and ns.PathStats(MOCK.mapID) end")
    before = stats(ns)
    step("walking + a cave", WALK)
    step("world map line indoors", MAP_OPEN)
    step("NPC indoors + quest times", NPC_INDOORS)
    step("skip to a quest (setup)", SKIP_QUEST)
    step("skip twice + leave out", SKIP_TWICE)
    step("party route sharing", PARTY)
    step("/gf learned", "SlashCmdList.GOLDFANG('learned')")
    after = stats(ns)
    if before is not None and after is not None:
        coverage["stretches walked"] = after.edges - before.edges
        coverage["ways out found"] = after.exits - before.exits
        coverage["from the party"] = after.partyEdges - before.partyEdges
        coverage["ways out from the party"] = after.partyExits - before.partyExits
    coverage["party messages sent"] = L.execute("return MOCK.partySent or 0")
    coverage["leave-out asked"] = bool(L.execute("return MOCK.leaveAsk"))
    coverage["skip began on"] = str(L.execute("return MOCK.skipFrom or ''") or "")
    texts["today, skip question"] = [str(x) for x in (L.execute("return MOCK.leaveRows") or {}).values()]


# Lua's own libraries a dry run may use: the clock and the date, nothing that reaches files, programs or Python
# (2026-11-29, the security pass: character names from the saved files were pasted into Lua source, and the runtime had
# os.execute, io and lupa's python bridge, so a "name" another addon wrote could run commands on the PC every hour)
# 2026-11-30, the second security pass: the globals alone weren't enough. debug.getregistry()._LOADED still held os, io
# and python, and loadstring took Lua bytecode (which can break out of any Lua sandbox). So the loaded modules go too,
# debug keeps only traceback (the profiler's hook and getinfo, and the memory walk's getupvalue, are handed back privately
# to Python), string.dump and load go, and loadstring refuses bytecode.
SANDBOX = """
local reg = debug.getregistry()
local loaded = reg and reg._LOADED
if type(loaded) == "table" then
  for _, k in ipairs({ "os", "io", "package", "debug", "python" }) do loaded[k] = nil end
end
local private = { sethook = debug.sethook, getinfo = debug.getinfo, getupvalue = debug.getupvalue }
os = { time = os.time, date = os.date, clock = os.clock, difftime = os.difftime }
io, package, require, dofile, loadfile, python, load = nil, nil, nil, nil, nil, nil, nil
string.dump = nil
debug = { traceback = debug.traceback }
-- (type and byte held here: the globals are the loaded files' to replace, and a type or string.byte that lied let
-- bytecode through. 2026-12-22, the PC security review)
local compile, type, byte = loadstring, type, string.byte
loadstring = function(s, name)
  if type(s) ~= "string" then return nil, "only text is compiled" end
  if byte(s, 1) == 27 then return nil, "binary chunks are refused" end
  return compile(s, name)
end
return private
"""


def _no_private_attributes(obj, name, is_setting):
    """lupa's filter on Python objects seen from Lua: none of their _ or __ names (the way out to Python's internals)"""
    if isinstance(name, str) and name.startswith("_"):
        raise AttributeError("not reachable from Lua")
    return name


def runtime(with_debug: bool = False):
    """the test client, sandboxed: no eval or builtins from Python, no files, programs or Python from Lua.
    with_debug: also hand back the debug hook and getinfo the profiler needs (and getupvalue, run(attribute=True)'s
    walk), which Lua itself no longer has"""
    L = lupa.LuaRuntime(unpack_returned_tuples=True, register_eval=False, register_builtins=False,
                        attribute_filter=_no_private_attributes)
    L.execute((ROOT / "tests" / "wow_mock.lua").read_text(encoding="utf-8"))
    private = L.execute(SANDBOX)
    return (L, private) if with_debug else L


def identity(L, char: tuple[str, str], zone: str) -> None:
    """who you are and where: values set as data (never pasted into Lua source: a name could hold code)"""
    g = L.globals()
    g.MOCK.charName, g.MOCK.charRealm, g.MOCK.zoneName = str(char[0]), str(char[1]), str(zone)
    L.execute("UnitName = function() return MOCK.charName, MOCK.charRealm end;"
              " GetRealZoneText = function() return MOCK.zoneName end")


# Real places (run(real_map=True), the default since 2026-12-04): each map its own 4,000-yard box on one continent and
# CreateVector2D, so distances are real ones. GAME alone puts every point in one spot and has no CreateVector2D, so
# nothing is ever placed: the minimap route's, the nearest vendor's and the camps' costs (the owner's stutter) never
# showed. It was opt-in while memory after login with it was over the budget (13 MB); the owner: "Let's trim and
# optimize", and it's ~11.7 MB now
# 2026-12-05 (the owner's profiler running round the Barrens): Durotar and the Barrens where the game has them (width,
# height, west and north edges in world yards; the sizes are the ones the owner's game measured, GoldfangDB.mapYards),
# so they lie on Walk.lua's walking map (WalkData.lua, Forever's terrain) and the searches on foot run as they do in
# game; the boxes are off it (no walking map: no search ever ran there)
REAL_MAP = """
local REAL = { [1411] = { 5287.5, 3525.0, -1962.5, 1808.333 }, [1413] = { 10133.333, 6756.25, 2622.917, 1612.5 } }
C_Map.GetWorldPosFromMapPos = function(m, v) local c, r = m % 10, math.floor(m / 10) % 10
  local z = REAL[m]
  if z then return 1, { x = z[4] - v.y * z[2], y = z[3] - v.x * z[1] } end
  return 1, { x = -(r * 4000 + v.y * 4000), y = -(c * 4000 + v.x * 4000) } end
CreateVector2D = function(x, y) return { x = x, y = y, GetXY = function(v) return v.x, v.y end } end
"""


# The speed check's count (run(count=True)): a tick every 1,000 Lua instructions, and the game's millisecond clock made of
# them, COUNT_PER_MS thousand to the millisecond (about what the game's Lua does on a middling PC), so slicing's the same
COUNT_PER_MS = 100
# Each coroutine counted too (2026-12-07): Lua 5.1's debug.sethook is per thread and a new coroutine has no hook of its
# own, so the guide's passes (Guide.lua, a frame at a time in a coroutine) went uncounted, and the clock stood still in
# them, so a pass never stopped for the frame: the speed check saw none of its work
COUNT_HOOK = """function(debug)
  local m = MOCK
  m.k = 0
  local function hook() m.k = m.k + 1 end
  debug.sethook(hook, "", 1000)
  local create = m.coCreate or coroutine.create
  m.coCreate = create
  coroutine.create = function(f) local co = create(f); debug.sethook(co, hook, "", 1000); return co end
  debugprofilestop = function() return m.k / %d end
end""" % COUNT_PER_MS
# The heavy moments the 2026-12-08 review guessed at, measured (run(heavy=True); the speed check's stress character):
# a price scan of a busy auction house, page by page (AH_BROWSE: 12 pages of 500) and as the whole-AH read (AH_DUMP:
# 30,000 listings), each frame (a page's answer, a timer) counted, the worst kept; and the first route on a map you've
# walked a lot (PATHS_SETUP lays ~13,000 walked stretches on it, not gated; PATHS_FIRST asks for the route once: the
# first graph on a map is built at once)
AH_SCAN = """local ns = GOLDFANG_NS
local A = C_AuctionHouse
local keep = {}
for _, k in ipairs({ "SendBrowseQuery", "RequestMoreBrowseResults", "HasFullBrowseResults", "GetBrowseResults",
  "ReplicateItems", "GetNumReplicateItems", "GetReplicateItemInfo" }) do keep[k] = A[k] end
local pages, per, listings = 12, 500, 30000
local function page(n)
  local out = {}
  for i = 1, per do out[i] = { itemKey = { itemID = 100000 + n * per + i }, minPrice = 100 + i, totalQuantity = 1 + math.fmod(i, 20) } end
  return out
end
MOCK.scanPage, MOCK.scanAsk = 0, false
A.SendBrowseQuery = function() MOCK.scanAsk = true end
A.RequestMoreBrowseResults = function() MOCK.scanAsk = true end
A.HasFullBrowseResults = function() return MOCK.scanPage >= pages end
A.GetBrowseResults = function() return page(1) end
if %s then
  A.ReplicateItems = function() MOCK.scanDump = true end
  A.GetNumReplicateItems = function() return listings end
  A.GetReplicateItemInfo = function(i)
    return "x", nil, 1 + math.fmod(i, 5), 1, true, 1, 0, 0, 0, 1000 + math.fmod(i, 977), 0, false, nil, "o", "o", 0, 2000 + math.fmod(i, 9000), true
  end
  if ns.db then ns.db.lastDump = 0 end
else
  A.ReplicateItems, A.GetNumReplicateItems, A.GetReplicateItemInfo = nil, nil, nil
end
local queued, after = {}, C_Timer.After
C_Timer.After = function(_, fn) queued[#queued + 1] = fn end
local open = ns.AHIsOpen
ns.AHIsOpen = function() return true end
MOCK.worstFrame = 0
local function frame(fn) local k = MOCK.k or 0; fn(); MOCK.worstFrame = math.max(MOCK.worstFrame, (MOCK.k or 0) - k) end
frame(function() ns.ScanStart() end)
for _ = 1, 400 do
  if MOCK.scanDump then
    MOCK.scanDump = false
    frame(function() MOCK.fire('REPLICATE_ITEM_LIST_UPDATE') end)
  elseif MOCK.scanAsk then
    MOCK.scanAsk = false
    MOCK.scanPage = MOCK.scanPage + 1
    local n = MOCK.scanPage
    frame(function()
      if n == 1 then MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_UPDATED') else MOCK.fire('AUCTION_HOUSE_BROWSE_RESULTS_ADDED', page(n)) end
    end)
  elseif #queued > 0 then
    frame(table.remove(queued, 1))
  else
    break
  end
end
MOCK.scanItems = ns.LastScan and ns.LastScan() and ns.LastScan().n or 0
C_Timer.After, ns.AHIsOpen = after, open
for k, v in pairs(keep) do A[k] = v end"""
AH_BROWSE, AH_DUMP = AH_SCAN % "false", AH_SCAN % "true"
PATHS_MAP = 1441   # (Thousand Needles: not where the test characters stand, so nothing asks for its routes first)
PATHS_SETUP = """local ns = GOLDFANG_NS
for r = 20, 180, 2 do
  for c = 20, 180 do ns.PathSample(%d, (c + 0.5) / 200, (r + 0.5) / 200, false) end
  ns.PathSample(%d, 0.01, 0.01, false)   -- (a jump: the next row starts fresh)
end
for c = 20, 180, 8 do
  for r = 20, 180 do ns.PathSample(%d, (c + 0.5) / 200, (r + 0.5) / 200, false) end
  ns.PathSample(%d, 0.01, 0.01, false)
end""" % ((PATHS_MAP,) * 4)
PATHS_FIRST = """local ns = GOLDFANG_NS
MOCK.worstFrame = 0
local k = MOCK.k or 0
MOCK.pathFound = ns.PathRoute(%d, 10.25, 10.25, 85.25, 85.25) ~= nil
MOCK.worstFrame = (MOCK.k or 0) - k""" % PATHS_MAP

# walking (run(walk=True)): 120 frames, a quarter second each, moving ~0.0005 of the map a frame; the worst frame's kept
WALK_FRAMES = """MOCK.px, MOCK.py = MOCK.px or 0.40, MOCK.py or 0.45
C_Map.GetPlayerMapPosition = function() return { x = MOCK.px, y = MOCK.py, GetXY = function() return MOCK.px, MOCK.py end } end
%s
MOCK.worstFrame = 0
for i = 1, 120 do
  local k = MOCK.k or 0
  MOCK.gametime = MOCK.gametime + 0.25; MOCK.px = MOCK.px + 0.0005; MOCK.py = MOCK.py + 0.0002
  for _, f in ipairs(MOCK.frames) do local u = f._scripts.OnUpdate; if u then u(f, 0.25) end end
  MOCK.worstFrame = math.max(MOCK.worstFrame, (MOCK.k or 0) - k)
end
WorldMapFrame:Hide()"""
# Questing in a camp with a full log (run(camp=True); 2026-12-05, the owner's profiler at level 20 in the Barrens with
# 36 quests in the log: spikes of 30-80 ms, "the stutter seems to happen after I kill a mob or loot it"). A log of up to
# CAMP_LOG quests near your level (the zone's first; MOCK.campQuests: given ids), each with its objectives as Forever
# writes them ("0/8 Razormane Water Seeker slain"), a quarter of them done. Then CAMP_KILLS kills of the current step's
# mobs, each as the game plays it: target, pull, a fight with your spells, the kill (credit, XP: the events of one frame),
# out of combat, the loot (window, items, coin, bags), the target cleared, a few seconds' walk to the next; an objective
# finished and a quest done along the way. Frames a tenth of a second; timers run when due (C_Timer.After's delay), the
# 10 s tickers every 10 s. Each moment (a frame's events and its OnUpdates) is counted: MOCK.campWorst is the heaviest,
# MOCK.campMoments the worst of each kind. MOCK.campDetail (with MOCK.getinfo): the cost by handler too (MOCK.campBy),
# and whose code it was (MOCK.fileAddon: each file's addon; MOCK.campAddons: per addon, its frames' work as the game's
# addon profiler shows it, the innermost addon function's owner counted). PLAY is the part both scenes share (the
# counting, the log, the settle); the "camp" names are the play's results for either
CAMP_LOG, CAMP_KILLS = 36, 10
PLAY = """
local ns, M = GOLDFANG_NS, MOCK
local LOG, KILLS, DT = %d, %d, %s
-- (the addon's functions as they were, and the tooltip's: put back after, for the rest of the dry run)
local orig = {}
for _, t in ipairs({ (getmetatable(ns) or {}).__index or {}, ns }) do   -- (Speed.lua: the shared table's two parts)
  for k, v in pairs(t) do if type(v) == 'function' then orig[k] = v end end
end
local function restore()
  for k, v in pairs(orig) do ns[k] = v end
  GameTooltip.NumLines, _G.GameTooltipTextLeft1 = nil, nil
  if M.play and M.play.mapOpen then WorldMapFrame:Hide() end
  collectgarbage('restart')
end
M.combat, M.target = false, nil
InCombatLockdown = function() return M.combat end
UnitAffectingCombat = function(u) return u == 'player' and M.combat end
UnitExists = function(u) return u == 'player' or (u == 'target' and M.target ~= nil) end
local nameOf = UnitName
UnitName = function(u) if u == 'target' then if M.target then return M.target.name end return nil end return nameOf(u) end
UnitGUID = function(u) if u == 'target' and M.target then return 'Creature-0-1-2-3-' .. M.target.id .. '-0000ABCD' end end
UnitIsDead = function(u) return u == 'target' and M.target ~= nil and M.target.dead or false end
UnitCanAttack = function(_, u) return u == 'target' and M.target ~= nil end
M.px, M.py = M.px or 0.45, M.py or 0.45
C_Map.GetPlayerMapPosition = function() return { x = M.px, y = M.py, GetXY = function() return M.px, M.py end } end
local src, measure
-- timers when due, not at once (the Next box's 2 s wait, a pass a second after an event)
local timed = {}
local after = C_Timer.After
C_Timer.After = function(d, fn) timed[#timed + 1] = { at = GetTime() + (tonumber(d) or 0), fn = fn } end
local function runDue()
  local now, due, keep = GetTime(), {}, {}
  for _, t in ipairs(timed) do if t.at <= now then due[#due + 1] = t else keep[#keep + 1] = t end end
  timed = keep
  for _, t in ipairs(due) do measure('timer', t.fn) end
end
-- the cost by handler (MOCK.campDetail): "event file:line" and "OnUpdate file:line", {n, total, max} in thousands of
-- instructions, and the game's calls each made: widget calls (SetText, SetPoint, Show: free here, not in game) and API
-- calls (the quest log, the map, items)
local by = {}
M.campBy = by
M.wc, M.api, M.callBy, M.apiBy = 0, 0, {}, {}
-- (in detail, each call the game answers counted to the addon function that made it, M.apiBy: what costs in game that
-- the count doesn't see)
local function caller()
  local own, gi = M.fileAddon, M.getinfo
  if not (own and gi) then return end
  local lvl = 3
  while true do
    local i = gi(lvl, 'Sn')
    if not i then return end
    local a = own[i.short_src]
    if a then
      local key = a .. ' ' .. i.short_src .. ':' .. (i.linedefined or 0) .. ' ' .. tostring(i.name or '?')
      M.apiBy[key] = (M.apiBy[key] or 0) + 1
      return
    end
    if i.what ~= 'C' then return end
    lvl = lvl + 1
  end
end
if M.campDetail then
  local mt = getmetatable(UIParent)
  for name, fn in pairs(mt) do
    if type(fn) == 'function' and name:match('^%%u') then mt[name] = function(...) M.wc = M.wc + 1; M.callBy[name] = (M.callBy[name] or 0) + 1; caller(); return fn(...) end end
  end
  local idx = mt.__index
  mt.__index = function(t, k)
    local v = idx(t, k)
    if type(v) == 'function' and type(k) == 'string' and k:match('^%%u') and rawget(mt, k) == nil then
      return function() M.wc = M.wc + 1; M.callBy[k] = (M.callBy[k] or 0) + 1; caller() end
    end
    return v
  end
  local LUA = { pairs = 1, ipairs = 1, type = 1, tostring = 1, tonumber = 1, select = 1, unpack = 1, next = 1, rawget = 1,
    rawset = 1, rawequal = 1, setmetatable = 1, getmetatable = 1, pcall = 1, xpcall = 1, error = 1, assert = 1,
    loadstring = 1, collectgarbage = 1, print = 1, gcinfo = 1, newproxy = 1, setfenv = 1, getfenv = 1, time = 1, date = 1,
    geterrorhandler = 1, strtrim = 1, CreateFrame = 1, hooksecurefunc = 1, debugprofilestop = 1, GetTime = 1, issecretvalue = 1 }
  local function wrapAll(t, deep)
    for k, fn in pairs(t) do
      if type(k) == 'string' and type(fn) == 'function' and not LUA[k] and k:match('^%%u') then
        local name = (t == _G and '' or 'C.') .. k
        t[k] = function(...) M.api = M.api + 1; M.callBy[name] = (M.callBy[name] or 0) + 1; caller(); return fn(...) end
      elseif deep and type(k) == 'string' and k:match('^C_') and type(fn) == 'table' then
        wrapAll(fn, false)
      end
    end
  end
  wrapAll(_G, true)
end
-- (and while each handler runs, its stack every 1,000 instructions: its heaviest call's functions, b.prof)
M.ownK, M.selfK, M.entryK = {}, {}, {}
if M.campDetail and M.sethook then
  local gi = M.getinfo
  local own = M.fileAddon
  M.sethook(function()
    M.k = M.k + 1
    if own then   -- (whose: the innermost function's file; the test client's own code counts as no addon's)
      local i = gi(2, 'S')
      local lvl = 2
      while i and i.what == 'C' do lvl = lvl + 1; i = gi(lvl, 'S') end
      local a = i and own[i.short_src]
      if a then
        M.ownK[a] = (M.ownK[a] or 0) + 1
        local key = a .. ' ' .. i.short_src .. ':' .. (i.linedefined or 0)
        M.selfK[key] = (M.selfK[key] or 0) + 1
        -- (and where that addon's code was entered: the outermost of its own functions round this one, M.entryK)
        local top, l2 = i, lvl
        while true do
          l2 = l2 + 1
          local o = gi(l2, 'Sn')
          if not o then break end
          if o.what ~= 'C' then
            if own[o.short_src] ~= a then break end
            top = o
            top.nm = o.name
          end
        end
        local ek = a .. ' ' .. top.short_src .. ':' .. (top.linedefined or 0) .. ' ' .. tostring(top.nm or '?')
        M.entryK[ek] = (M.entryK[ek] or 0) + 1
        if M.entryF then M.entryF[ek] = (M.entryF[ek] or 0) + 1 end
      end
    end
    local buf = M.sampleBuf
    if buf then
      local seen, lvl = {}, 2
      while true do
        local i = gi(lvl, 'Sn')
        if not i then break end
        local key = i.short_src .. ':' .. (i.linedefined or 0) .. ' ' .. (i.name or '?')
        if not seen[key] then seen[key] = true; buf[key] = (buf[key] or 0) + 1 end
        lvl = lvl + 1
      end
    end
  end, '', 1000)
end
src = function(fn)
  if not M.getinfo then return '?' end
  local i = M.getinfo(fn, 'S')
  return i and (i.short_src .. ':' .. (i.linedefined or 0)) or '?'
end
measure = function(kind, fn, ...)
  if not M.campDetail then return fn(...) end
  local before = {}
  for n, c in pairs(M.callBy) do before[n] = c end
  local k, wc, api, kb = M.k or 0, M.wc, M.api, collectgarbage('count')
  local outer = M.sampleBuf
  M.sampleBuf = {}
  fn(...)
  local samples = M.sampleBuf
  M.sampleBuf = outer
  local key = kind:match('^ns%%.') and kind or (kind .. ' ' .. src(fn))
  local b = by[key]
  if not b then b = { n = 0, total = 0, max = 0, wc = 0, wcmax = 0, api = 0, apimax = 0, kb = 0, kbmax = 0 }; by[key] = b end
  local dk, dw, da, dkb = (M.k or 0) - k, M.wc - wc, M.api - api, math.max(0, collectgarbage('count') - kb)
  b.kb, b.kbmax = b.kb + dkb, math.max(b.kbmax, dkb)
  if dw + da > (b.wcmax + b.apimax) and dw + da > 200 then   -- (its busiest call: what it called)
    local d = {}
    for n, c in pairs(M.callBy) do if c - (before[n] or 0) > 0 then d[#d + 1] = n .. ' ' .. (c - (before[n] or 0)) end end
    table.sort(d, function(x, y) return tonumber(x:match('%%d+$')) > tonumber(y:match('%%d+$')) end)
    b.top = table.concat(d, ', ', 1, math.min(#d, 20))
  end
  if dk > b.max and dk >= 50 then
    local p = {}
    for name, c in pairs(samples) do p[#p + 1] = { name, c } end
    table.sort(p, function(x, y) return x[2] > y[2] end)
    local t = {}
    for i = 1, math.min(#p, 30) do t[i] = p[i][2] .. ' ' .. p[i][1] end
    b.prof = table.concat(t, string.char(10))
  end
  -- (and over all its calls, b.cum: where its work goes on the whole, not only in its heaviest call)
  b.cumT = b.cumT or {}
  for name, c in pairs(samples) do b.cumT[name] = (b.cumT[name] or 0) + c end
  b.n, b.total, b.max = b.n + 1, b.total + dk, math.max(b.max, dk)
  b.wc, b.wcmax, b.api, b.apimax = b.wc + dw, math.max(b.wcmax, dw), b.api + da, math.max(b.apimax, da)
end
-- (and the addon's own redraws and log reads, wherever they're called from)
if M.campDetail then
  for _, name in ipairs({ 'GuideChanged', 'RefreshTracker', 'RefreshPins', 'UpdateGuideButtons', 'UpdateTargetRow',
      'QuestLogEntries', 'RefreshPlan', 'ArrowTarget', 'PartySend', 'RestockLine', 'BuildPins', 'GuideUnneeded',
      'GuideAsYouGo', 'SummaryText', 'GuideTargetNames', 'GuideTargetRow', 'MountLine', 'BagsRow' }) do
    local fn = ns[name]
    if type(fn) == 'function' then
      ns[name] = function(...)
        local out
        measure('ns.' .. name, function(...) out = { fn(...) } end, ...)
        return unpack(out)
      end
    end
  end
end
local fire = M.fire
local function fireCounted(event, ...)
  if not M.campDetail then return fire(event, ...) end
  for _, f in ipairs(M.frames) do
    local h = f._events[event] and f._scripts.OnEvent
    if h then measure(event, h, f, event, ...) end
  end
end
local tickAt = GetTime() + 10
M.campWorst, M.campMoments, M.campSpikes = 0, {}, {}
M.campSpikeWhat = {}
-- (the frames over 1, 5 and 10 ms, and per addon in detail: frames, work, worst, those over 1/5/10 ms, the work of the
-- frames over 1 ms; and its functions' own work in those frames, M.campBusy)
M.campFrames, M.campOver = 0, { 0, 0, 0 }
M.campAddons, M.campBusy = {}, {}
local function busy(a, cost, selfK)
  local s = M.campAddons[a]
  if not s then s = { frames = 0, total = 0, worst = 0, over1 = 0, over5 = 0, over10 = 0, spike = 0 }; M.campAddons[a] = s end
  if cost > s.worst then   -- (the worst frame's own functions: s.what)
    local t = {}
    for key, n in pairs(selfK) do if key:sub(1, #a + 1) == a .. ' ' then t[#t + 1] = { key, n } end end
    table.sort(t, function(x, y) return x[2] > y[2] end)
    local w = { M.frameLabel or '' }
    for j = 1, math.min(#t, 12) do w[#w + 1] = t[j][2] .. ' ' .. t[j][1] end
    s.what = table.concat(w, '; ')
  end
  s.total, s.worst = s.total + cost, math.max(s.worst, cost)
  if cost >= 100 then
    s.over1, s.spike = s.over1 + 1, s.spike + cost
    for key, n in pairs(selfK) do
      if key:sub(1, #a + 1) == a .. ' ' then M.campBusy[key] = (M.campBusy[key] or 0) + n end
    end
  end
  if cost >= 500 then s.over5 = s.over5 + 1 end
  if cost >= 1000 then s.over10 = s.over10 + 1 end
end
local function frame(label, events)
  local k0 = M.k or 0
  M.frameLabel = label .. ' ' .. M.campFrames
  local own0 = {}
  for a, n in pairs(M.ownK) do own0[a] = n end
  M.selfK = {}
  if M.fileAddon then M.entryF = {} end
  if events then events() end
  M.gametime = M.gametime + DT
  runDue()
  if GetTime() >= tickAt then tickAt = GetTime() + 10; M.tick() end
  for _, f in ipairs(M.frames) do
    local u = f._scripts.OnUpdate
    if u and f._shown then
      measure('OnUpdate', u, f, DT)
    end
  end
  local cost = (M.k or 0) - k0
  if cost > M.campWorst then M.campWorst, M.campWorstAt = cost, M.frameLabel end
  if cost > (M.campMoments[label] or 0) then M.campMoments[label] = cost end
  if cost >= 300 then M.campSpikes[#M.campSpikes + 1] = label .. ' ' .. cost end
  -- (in detail, a heavy frame's addon code by where it was entered: M.campSpikeWhat)
  if M.entryF and cost >= 500 then
    local t = {}
    for key, n in pairs(M.entryF) do t[#t + 1] = { key, n } end
    table.sort(t, function(x, y) return x[2] > y[2] end)
    local w = { label .. ' ' .. M.campFrames .. ': ' .. cost }
    for j = 1, math.min(#t, 6) do w[#w + 1] = t[j][2] .. ' ' .. t[j][1] end
    M.campSpikeWhat = M.campSpikeWhat or {}
    M.campSpikeWhat[#M.campSpikeWhat + 1] = table.concat(w, '; ')
  end
  M.campFrames = M.campFrames + 1
  for j, lim in ipairs({ 100, 500, 1000 }) do if cost >= lim then M.campOver[j] = M.campOver[j] + 1 end end
  if M.fileAddon then
    for _, a in ipairs({ 'core', 'guide' }) do
      busy(a, (M.ownK[a] or 0) - (own0[a] or 0), M.selfK)
      M.campAddons[a].frames = M.campAddons[a].frames + 1
    end
  end
end
local function frames(label, n) for _ = 1, n do frame(label) end end

-- what the camp allocates (the collector's work in game): it doesn't run meanwhile
collectgarbage('collect')
collectgarbage('stop')
local kb0 = collectgarbage('count')
-- how often the addon's passes and redraws ran (MOCK.campCalls)
M.campCalls = {}
for _, name in ipairs({ 'GuideRefreshLater', 'GuideChanged', 'RefreshTracker', 'RefreshPins', 'UpdateGuideButtons',
    'UpdateTargetRow', 'QuestLogEntries', 'WalkLater', 'WalkPath', 'WalkFrom', 'WayTerrain', 'PathLeg', 'WalkPump' }) do
  local fn = ns[name]
  if type(fn) == 'function' then
    ns[name] = function(...) M.campCalls[name] = (M.campCalls[name] or 0) + 1; return fn(...) end
  end
end
-- questing with the Next box (Details closed: it's opened earlier in the dry run)
if ns.HideDetails then ns.HideDetails() end
-- what you hold and have chosen (MOCK.play, run(play=...): PLAY_STATE says what it can hold, made up or a character's
-- real state; its log, bags, settings and spot were there from login, PLAY_SETUP): else the play's own, a log near
-- your level, a few gray, a quarter finished, the bags' quest items
local P = M.play or {}
local LOGN = P.logSize or LOG
local area = ns.AreaOfMap and ns.AreaOfMap(M.mapID)
-- the settings again (the stress character: every display option on), as they were at login
for k, v in pairs(P.settings or {}) do if ns.db and ns.db.settings then ns.db.settings[k] = v end end
-- Dungeon quests answered yes and a run planned (2026-12-06, the owner's stutter at level 23 with Wailing Caverns
-- planned: the route's dungeon quests wait for their run, GuideRoute.lua): the dungeon nearest your level with quests,
-- or P.dungeon's (false: none)
local runQuests = {}
if P.dungeon ~= false and ns.db and ns.db.settings and ns.DungeonList and ns.PlanDungeon then
  ns.db.settings.dungeonQuests = true
  local best
  for _, d in ipairs(ns.DungeonList()) do
    if (type(P.dungeon) == 'number' and d.id == P.dungeon) or (type(P.dungeon) ~= 'number'
        and M.level >= d.lo - 3 and M.level <= d.hi and (not best or math.abs(d.lo - M.level) < math.abs(best.lo - M.level))) then best = d end
  end
  if best then
    -- (as a click in Details > Dungeons plans it: its redraw before the play's frames, as the click's own)
    local planned = ns.DungeonPlanned and ns.DungeonPlanned()
    if not (planned and planned.id == best.id) then ns.PlanDungeon(best.id); M.campCalls = {} end   -- (the click's, not the play's)
    for _, s in ipairs(ns.DungeonSteps and ns.DungeonSteps(best.id) or {}) do
      if s.k == 'a' and #runQuests < 3 and not ns.QuestDone(s.q) then runQuests[#runQuests + 1] = s.q end
    end
  end
end
-- the log's quests: given (M.campQuests, P.log), else near your level, a few gray, the run's, and with P.special a
-- timed one, an escort and a failed one
local given = {}
for _, g in ipairs(P.log or {}) do given[g.id] = g end
local ids = M.campQuests
if not ids and P.log then ids = {}; for _, g in ipairs(P.log) do ids[#ids + 1] = g.id end end
if not ids then
  local here, near, gray, timed, escort = {}, {}, {}, {}, {}
  local grey = ns.GreyLevel and ns.GreyLevel(M.level) or 0
  for id in ns.Rows(ns.qdb and ns.qdb.quests or {}) do
    local lvl = type(id) == 'number' and ns.QuestLevelOf and ns.QuestLevelOf(id)
    if lvl and lvl >= M.level - 4 and lvl <= M.level + 3 then
      local q = ns.Quest(id)
      if q and q.obj and q.counts then
        if q.zone == area then here[#here + 1] = id else near[#near + 1] = id end
      end
      if q and q.timer then timed[#timed + 1] = id elseif q and q.escort then escort[#escort + 1] = id end
    elseif lvl and lvl <= grey and lvl >= grey - 4 then   -- (and a few gray ones, kept in the log)
      local q = ns.Quest(id)
      if q and q.obj and q.counts and q.zone == area then gray[#gray + 1] = id end
    end
  end
  table.sort(here); table.sort(near); table.sort(gray); table.sort(timed); table.sort(escort)
  ids = {}
  for i = 1, math.min(P.gray or 2, #gray) do ids[#ids + 1] = gray[i] end
  if P.special then
    if timed[1] then ids[#ids + 1] = timed[1]; given[timed[1]] = { id = timed[1], timed = true, done = false } end
    if escort[1] then ids[#ids + 1] = escort[1]; given[escort[1]] = { id = escort[1], done = false } end
  end
  local seen = {}
  for _, id in ipairs(ids) do seen[id] = true end
  for _, l in ipairs({ runQuests, here, near }) do
    for _, id in ipairs(l) do if #ids < LOGN and not seen[id] then seen[id] = true; ids[#ids + 1] = id end end
  end
  -- (with P.special, one failed: the last)
  if P.special and #ids > 0 then given[ids[#ids]] = { id = ids[#ids], failed = true } end
end
local log, kills = {}, {}
for n, id in ipairs(ids) do
  local q = ns.Quest(id)
  local g = given[id] or {}
  if q and #log < LOGN then
    local e = { id = id, title = q.name or ('Quest ' .. id), level = q.lvl or M.level, done = false, objectives = {},
      failed = g.failed, timed = g.timed or (q.timer and true) or nil }
    -- (each kind, 1 to 3: ipairs stopped at a quest with no kill objective, so item and object quests had none)
    for kind = 1, 3 do local list = q.obj and q.obj[kind] or {}
      for _, oid in ipairs(list) do
        local need = q.counts and q.counts[oid] or 1
        local t = kind == 1 and ns.QNpc(oid) or kind == 2 and ns.QObject(oid) or kind == 3 and ns.QItem(oid) or nil
        local name = t and t.name or ('Thing ' .. oid)
        local o = { type = kind == 1 and 'monster' or kind == 2 and 'object' or 'item', numFulfilled = 0, numRequired = need,
          finished = false, name = name, suffix = kind == 1 and ' slain' or '', item = kind == 3 and oid or nil }
        o.text = '0/' .. need .. ' ' .. name .. o.suffix
        e.objectives[#e.objectives + 1] = o
        local mob = kind == 1 and oid or kind == 3 and t and t.npcs and t.npcs[1] or nil
        local m = mob and (kind == 1 and t or ns.QNpc(mob))
        local sp = m and m.spawns and area and m.spawns[area]
        if sp and #sp >= 2 then kills[#kills + 1] = { e = e, o = o, id = mob, name = m.name, item = kind == 3 and oid or nil, x = sp[1], y = sp[2] } end
      end
    end
    if q.escort and #e.objectives == 0 then
      e.objectives[1] = { type = 'event', numFulfilled = 0, numRequired = 1, finished = false, name = 'Escort', suffix = '', text = 'Escort ' .. e.title }
    end
    -- (a quarter done, waiting for their hand-in; or as given)
    local fin = g.done
    if fin == nil then fin = (n %% 4 == 0) end
    if fin and #e.objectives > 0 and not e.failed then
      e.done = true
      for _, o in ipairs(e.objectives) do o.numFulfilled = o.numRequired; o.finished = true; o.text = o.numRequired .. '/' .. o.numRequired .. ' ' .. o.name .. o.suffix end
    end
    log[#log + 1] = e
  end
end
-- quest items in the bags (2026-12-06, the owner's profiler at level 23 with ~15 of them, the item button showing): what
-- the log's item objectives have so far, the items quests gave you or need used (with a use: the item button and the
-- step's "use" text), and a few left from quests long done (the Bags row's leftover look); on top of P's bags, quest
-- items and usable items (in the bags from login: PLAY_SETUP)
local function bagQuestItem(id, n, use)
  M.counts[id] = (M.counts[id] or 0) + n
  M.questItems[id] = M.questItems[id] or true
  if use then M.itemSpells = M.itemSpells or {}; M.itemSpells[id] = 'Use: item ' .. id end
end
for _, e in ipairs(log) do
  local q = ns.Quest(e.id)
  if q and q.src then bagQuestItem(q.src, 1, true) end
  for _, iid in ipairs(q and q.need or {}) do bagQuestItem(iid, 1, true) end
  for _, o in ipairs(e.objectives) do
    if o.item then
      if not o.finished then   -- (part way)
        o.numFulfilled = math.floor(o.numRequired / 2)
        o.text = o.numFulfilled .. '/' .. o.numRequired .. ' ' .. o.name
      end
      if o.numFulfilled > 0 then bagQuestItem(o.item, o.numFulfilled, P.usableObjectives) end
    end
  end
end
local old, inLog0 = 0, {}
for _, e in ipairs(log) do inLog0[e.id] = true end
for id in ns.Rows(ns.qdb and ns.qdb.quests or {}) do
  local lvl = old < (P.leftover or 4) and type(id) == 'number' and not inLog0[id] and ns.QuestLevelOf and ns.QuestLevelOf(id)
  if lvl and lvl < M.level - 10 then
    local q = ns.Quest(id)
    local iid = q and q.obj and q.obj[3] and q.obj[3][1]
    if iid and not M.questItems[iid] then bagQuestItem(iid, 3); old = old + 1 end
  end
end
if P.usableObjectives then   -- (every quest item in the bags with a use)
  for id in pairs(M.questItems) do if (M.counts[id] or 0) > 0 then M.itemSpells = M.itemSpells or {}; M.itemSpells[id] = 'Use: item ' .. id end end
end
-- (the world map open the whole time: the stress character fights and loots with it up)
if P.mapOpen then WorldMapFrame:Show(); if WorldMapFrame._scripts.OnShow then WorldMapFrame._scripts.OnShow(WorldMapFrame) end end
-- (a rogue, the stress character: every mob in the log has pockets, so the Next box's "Pick Pocket first" looks at each
-- redraw: Pickpocket.lua, 2026-12-08)
if M.rogue and ns.qdb then local t = {}; for _, k in ipairs(kills) do t[#t + 1] = k.id end; ns.qdb.pp = table.concat(t, ',') end
M.qlog = log
if M.playProgress then M.playProgress(log) end   -- (the log's own progress, P.log's: PLAY_SETUP)
M.campLog = #log
-- (what it held: quest items in the bags, those with a use, the run planned; the result's camp "held")
M.campHeld = { questItems = 0, usable = 0, run = 0, failed = 0, timed = 0, done = 0 }
for id, n in pairs(M.counts) do
  if n > 0 and M.questItems[id] then M.campHeld.questItems = M.campHeld.questItems + 1 end
  if n > 0 and M.itemSpells and M.itemSpells[id] then M.campHeld.usable = M.campHeld.usable + 1 end
end
local planned = ns.DungeonPlanned and ns.DungeonPlanned()
M.campHeld.run = planned and planned.id or 0
for _, e in ipairs(log) do
  if e.failed then M.campHeld.failed = M.campHeld.failed + 1 end
  if e.timed then M.campHeld.timed = M.campHeld.timed + 1 end
  if e.done then M.campHeld.done = M.campHeld.done + 1 end
end
fireCounted('QUEST_LOG_UPDATE')
frames('settle', 40)
"""
CAMP = (PLAY + """
-- the step's mobs (else the first in the zone), and you at their camp
local cur = ns.GuideSteps and ns.GuideSteps(1)[1]
local mine = {}
for _, q in ipairs(cur and (cur.quests or { cur.st and cur.st.q }) or {}) do mine[q] = true end
local open = {}
for _, k in ipairs(kills) do if not k.e.done and not k.o.finished then open[#open + 1] = k end end
table.sort(open, function(a, b)
  local ma, mb = mine[a.e.id] and 1 or 0, mine[b.e.id] and 1 or 0
  if ma ~= mb then return ma > mb end
  return (a.o.numRequired - a.o.numFulfilled) < (b.o.numRequired - b.o.numFulfilled)
end)
M.campKills, M.campOpen, M.campStep = 0, #open, cur and cur.title or ''
if #open == 0 then restore(); C_Timer.After = after; for _, t in ipairs(timed) do t.fn() end; M.runTimers(); return end
local k = open[1]
M.px, M.py = k.x / 100, k.y / 100
frames('settle', 30)
-- a vein on the way: the mouse over it (the tooltip's OnShow, its name the first line), again a second later, and a
-- minute on (2026-12-05, the owner: "it just lagged as I approached and hovered over a copper vein")
local tipText = 'Copper Vein'
_G.GameTooltipTextLeft1 = { GetText = function() return tipText end }
GameTooltip.NumLines = function() return 1 end
local function hover() GameTooltip:Hide(); GameTooltip:Show() end
local function hoverNode(label)
  frame(label, hover)
  frames('mouse on the node', 10)
  frame(label .. ' again', hover)
  frame('mouse off', function() GameTooltip:Hide() end)
end
hoverNode('hover a node')
local xp = M.xp
for n = 1, KILLS do
  if n == 4 then hoverNode('hover a node later') end
  if k.o.finished then   -- (that one's done: the next open objective)
    local nxt
    for _, c in ipairs(open) do if not c.o.finished then nxt = c; break end end
    -- (every objective here done: the same mobs for nothing, the kill and the loot's events all the same)
    k = nxt or { id = k.id, name = k.name, e = { id = k.e.id, objectives = {} }, o = { finished = false }, none = true }
  end
  frame('target', function() M.target = { id = k.id, name = k.name }; fireCounted('PLAYER_TARGET_CHANGED', 'down') end)
  for i = 1, 8 do frame('walk to it', function() M.px = M.px + 0.0003 end) end
  frame('pull', function() M.combat = true; fireCounted('PLAYER_REGEN_DISABLED'); fireCounted('UNIT_SPELLCAST_SUCCEEDED', 'player', 'Cast-1', 100) end)
  for i = 1, 60 do
    frame('fight', i %% 15 == 0 and function() fireCounted('UNIT_SPELLCAST_SUCCEEDED', 'player', 'Cast-2', 78) end or nil)
  end
  -- the kill: credit, XP, the corpse (one frame), then out of combat
  frame('kill', function()
    M.target.dead = true
    if not k.item and not k.none then
      k.o.numFulfilled = math.min(k.o.numRequired, k.o.numFulfilled + 1)
      k.o.finished = k.o.numFulfilled >= k.o.numRequired
      k.o.text = k.o.numFulfilled .. '/' .. k.o.numRequired .. ' ' .. k.o.name .. k.o.suffix
      local all = true
      for _, o in ipairs(k.e.objectives) do if not o.finished then all = false end end
      k.e.done = all
      fireCounted('UNIT_QUEST_LOG_CHANGED', 'player'); fireCounted('QUEST_WATCH_UPDATE', k.e.id)
    end
    xp = xp + 150; M.xp = xp
    fireCounted('PLAYER_XP_UPDATE', 'player'); fireCounted('QUEST_LOG_UPDATE')
  end)
  frame('out of combat', function() M.combat = false; fireCounted('PLAYER_REGEN_ENABLED') end)
  frames('after the kill', 5)
  -- (the corpse's loot: two slots, from this mob)
  local guid = 'Creature-0-1-2-3-' .. k.id .. '-0000' .. (1000 + n)
  GetNumLootItems = function() return 2 end
  GetLootSourceInfo = function() return guid, 1 end
  frame('loot', function()
    fireCounted('LOOT_READY', true); fireCounted('LOOT_OPENED', true)
  end)
  frame('looted', function()
    if k.item and not k.none then
      M.counts[k.item] = (M.counts[k.item] or 0) + 1; M.questItems[k.item] = true
      k.o.numFulfilled = math.min(k.o.numRequired, k.o.numFulfilled + 1)
      k.o.finished = k.o.numFulfilled >= k.o.numRequired
      k.o.text = k.o.numFulfilled .. '/' .. k.o.numRequired .. ' ' .. k.o.name
      local all = true
      for _, o in ipairs(k.e.objectives) do if not o.finished then all = false end end
      k.e.done = all
      fireCounted('UNIT_QUEST_LOG_CHANGED', 'player'); fireCounted('QUEST_WATCH_UPDATE', k.e.id)
    end
    M.counts[2589] = (M.counts[2589] or 0) + 1
    fireCounted('CHAT_MSG_LOOT', 'You receive loot: [Linen Cloth].'); fireCounted('BAG_UPDATE', 0)
    M.money = M.money + 37; fireCounted('CHAT_MSG_MONEY', 'You loot 37 Copper'); fireCounted('PLAYER_MONEY')
    fireCounted('LOOT_SLOT_CLEARED', 1); fireCounted('LOOT_CLOSED')
    GetNumLootItems = function() return 0 end
    GetLootSourceInfo = function() return nil end
  end)
  frame('bags settle', function() fireCounted('BAG_UPDATE_DELAYED'); fireCounted('QUEST_LOG_UPDATE') end)
  frame('target cleared', function() M.target = nil; fireCounted('PLAYER_TARGET_CHANGED', 'up') end)
  for i = 1, 40 do frame('walk on', function() M.px = M.px - 0.0001; M.py = M.py + 0.00005 end) end
  M.campKills = n
end
frames('after', 60)
M.campAllocKB = math.floor(collectgarbage('count') - kb0)
restore()
C_Timer.After = after
for _, t in ipairs(timed) do t.fn() end
M.runTimers()
""") % (CAMP_LOG, CAMP_KILLS, "0.1")
# Running around (run(around=True); 2026-12-05, the owner at level 21 in the Barrens, questing and running about, the
# addon profiler for 30 s: Goldfang over 1 ms 155 times, peaks of 15 ms). AROUND_SECS seconds' running at 7 yards a
# second from one of the log's mob camps to the next with a full log (PLAY's), the Next box and the minimap's route
# shown, the map closed, 30 frames a second. On the way what the game fires while you run: nameplates coming and going,
# the mouse over a mob (its tooltip), a target now and then, the quest log's updates, a subzone's name, something looted
# into the bags; and two stops at NPCs: a quest taken (into the log), one handed in (out of it, XP and money). Counted as
# the camp is (its "camp" results: the worst frame, frames over 1/5/10 ms, per addon in detail)
AROUND_LOG, AROUND_SECS, AROUND_FPS = 35, 180, 30

# What a character holds and has chosen (run(play=...), MOCK.play): the one way a character's state reaches the test
# client, made up (STRESS, a test's own) or real (2026-12-06: a snapshot saved at logout, wowgold.replay makes one from
# it). 2026-12-06, the owner's stutter at level 23 with ~15 quest items in the bags, the item button showing and Wailing
# Caverns planned. Any of:
#   log: [{id, done, failed, timed, title, level, objectives: [{have, need, done, type, text}]}, ...]   the log's
#       quests (else near your level, PLAY's own); done: finished; a title, level and objectives: the quest as it is
#       in the log (the game's log from login, and the play's progress), else the quest data's with PLAY's progress
#   logSize, gray: how many quests and gray ones   special: a timed one, an escort and a failed one among them
#   bags: {item: count}   questItems: {item: True or the quest it starts}   usable: {item: True} (C_Item.GetItemSpell)
#   free: free bag slots   usableObjectives: every quest item in the bags has a use   leftover: quest items from quests
#   long done (4)   settings: {key: value} (GoldfangDB.settings)   dungeon: a dungeon id planned, False for none
#   (default: the one nearest your level)   mapOpen: the world map open the whole time   map, x, y: where you stand (the
#   map, percent)   cap: the log's size the game allows   path, money: your guide route and Mount money   group:
#   {quest: choice} (GoldfangDB.groupChoice)
#   rogue: a rogue who knows Pick Pocket, every mob in the log with pockets (the Next box's "Pick Pocket first")
# Your log, bags, settings, spot and choices are there from login (PLAY_SETUP, before the addon's files load), as a
# character logs in with them; the rest is the play's (the camp and the run round the zone). Without it the play's own:
# quest items from the log, its quests' given items with a use, a run planned
PLAY_STATE = ("log", "logSize", "gray", "special", "bags", "questItems", "usable", "usableObjectives", "leftover",
              "settings", "dungeon", "dungeonLeft", "mapOpen", "free", "map", "x", "y", "cap", "path", "money", "group",
              "rogue")
PLAY_LOG = ("id", "done", "failed", "timed", "title", "level", "objectives")
PLAY_OBJECTIVE = ("have", "need", "done", "type", "text")


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def play_state(log=None, bags=None, settings=None, **more) -> dict:
    """run(play=...) from a character's state: log [{id, done, failed, timed, title, level, objectives}], bags {item:
    count}, settings {key: value}, and any other PLAY_STATE key (questItems, usable, dungeon, mapOpen, map...). Unknown
    keys are refused; values are made plain ones (a saved file's are the game's: data, never Lua)"""
    bad = set(more) - set(PLAY_STATE)
    if bad:
        raise ValueError(f"not play state: {sorted(bad)}")
    out = {k: v for k, v in more.items() if v is not None}
    if log is not None:
        out["log"] = []
        for e in log:
            if set(e) - set(PLAY_LOG):
                raise ValueError(f"not a log entry: {sorted(set(e) - set(PLAY_LOG))}")
            g = {k: v for k, v in e.items() if v is not None}
            g["id"] = int(g["id"])
            if "objectives" in g:
                g["objectives"] = [{k: o[k] for k in PLAY_OBJECTIVE if o.get(k) is not None} for o in g["objectives"]]
            out["log"].append(g)
        out.setdefault("logSize", len(out["log"]))
    if bags is not None:
        out["bags"] = {int(k): int(v) for k, v in bags.items()}
    for k in ("questItems", "usable"):
        if k in out:
            out[k] = {int(i): v for i, v in out[k].items()}
    if settings is not None:
        out["settings"] = {str(k): v for k, v in settings.items() if isinstance(v, (bool, int, float, str))}
    if "group" in out:
        out["group"] = {int(q): str(v) for q, v in out["group"].items()}
    for k in ("map", "x", "y", "cap", "free"):
        if k in out and _num(out[k]) is None:
            raise ValueError(f"{k}: not a number")
    return out


# The test client as the character's state has it, before the addon's files load (run(play=...) with any of
# PLAY_CLIENT): the log (MOCK.qlog, with Forever's objectives: text, type, counts), the bags (one slot a kind of item,
# the free slots after; quest items answer C_Container.GetContainerItemQuestInfo, usable ones C_Item.GetItemSpell), the
# map and spot, the log's size, the settings and your choices into GoldfangDB. MOCK.playProgress: the play's log (PLAY,
# made from the quest data) given the log's own titles, done and failed, and objectives' counts. Each value's type is
# checked here (2026-11-29, the security pass: a saved file's values reach the test client as data, never pasted into
# Lua source)
PLAY_SETUP = r"""
local P = ...
local M = MOCK
local function num(v) return type(v) == 'number' and v or nil end
local function str(v) return type(v) == 'string' and v or nil end
local function tab(v) return type(v) == 'table' and v or nil end
-- the log
if tab(P.log) then
  local byId, log = {}, {}
  for _, g in ipairs(P.log) do
    local id = tab(g) and num(g.id)
    if id then
      local objs = {}
      for _, o in ipairs(tab(g.objectives) or {}) do
        if tab(o) then
          objs[#objs + 1] = { text = str(o.text) or '', finished = o.done == true, type = str(o.type) or 'monster',
            numFulfilled = num(o.have), numRequired = num(o.need) }
        end
      end
      log[#log + 1] = { id = id, title = str(g.title) or ('Quest ' .. id), level = num(g.level) or M.level,
        done = g.done == true, failed = g.failed == true, objectives = objs }
      byId[id] = { g = g, objectives = objs }
    end
  end
  M.qlog = log
  C_QuestLog.IsFailed = function(id) for _, q in ipairs(M.qlog) do if q.id == id then return q.failed or false end end return false end
  function M.playProgress(entries)
    for _, e in ipairs(entries) do
      local s = byId[e.id]
      if s then
        if str(s.g.title) then e.title = s.g.title end
        if type(s.g.done) == 'boolean' then e.done = s.g.done end
        if type(s.g.failed) == 'boolean' then e.failed = s.g.failed end
        for i, o in ipairs(e.objectives) do
          local so = s.objectives[i]
          if so then
            o.numFulfilled = so.numFulfilled or o.numFulfilled
            o.numRequired = so.numRequired or o.numRequired
            o.finished, o.text = so.finished, so.text
          end
        end
      end
    end
  end
end
if num(P.cap) then C_QuestLog.GetMaxNumQuestsCanAccept = function() return P.cap end end
-- quest items (a quest item is one to the game's item info too: its class, 12) and items with a use
if tab(P.questItems) or tab(P.usable) then
  M.questItems, M.itemSpells = {}, M.itemSpells or {}
  for id, v in pairs(tab(P.questItems) or {}) do if num(id) and (v == true or num(v)) then M.questItems[id] = v end end
  for id, v in pairs(tab(P.usable) or {}) do if num(id) and v then M.itemSpells[id] = 'Use' end end
  local info = GetItemInfo
  GetItemInfo = function(id)
    local a, b, c, d, e, f, g, h, i, j, k = info(id)
    local n = tonumber(id)
    if n and M.questItems[n] then return a, b, 1, d, e, 'Quest', 'Quest', h, i, j, 0, 12, 0 end
    return a, b, c, d, e, f, g, h, i, j, k
  end
  C_Item.GetItemInfo = GetItemInfo
end
-- the bags: a slot each kind of item (a new kind gets one when it comes), then the free ones
if tab(P.bags) or num(P.free) then
  local slots, dirty = {}, true
  local counts = {}
  for id, n in pairs(tab(P.bags) or {}) do if num(id) and num(n) then counts[id] = n end end
  for id, n in pairs(M.counts) do if counts[id] == nil then counts[id] = n end end
  M.counts = setmetatable(counts, { __newindex = function(t, k, v) rawset(t, k, v); dirty = true end })
  local free = num(P.free) or 10
  local function layout()
    if not dirty then return slots end
    dirty = false
    local seen = {}
    for _, id in ipairs(slots) do seen[id] = true end
    local new = {}
    for id in pairs(counts) do if not seen[id] then new[#new + 1] = id end end
    table.sort(new)
    for _, id in ipairs(new) do slots[#slots + 1] = id end
    return slots
  end
  local function idAt(bag, slot)
    local id = bag == 0 and layout()[slot]
    if id and (counts[id] or 0) > 0 then return id end
  end
  local C = C_Container
  C.GetContainerNumSlots = function(bag) return bag == 0 and #layout() + free or 0 end
  C.GetContainerItemID = function(bag, slot) return idAt(bag, slot) end
  C.GetContainerItemInfo = function(bag, slot)
    local id = idAt(bag, slot)
    if id then return { itemID = id, stackCount = counts[id], isBound = M.bound[id] or false,
      quality = M.quality and M.quality[id] } end
  end
  C.GetContainerItemQuestInfo = function(bag, slot)
    local id = idAt(bag, slot)
    local q = id and M.questItems[id]
    return { isQuestItem = q ~= nil and q ~= false, questID = num(q), isActive = false }
  end
  C.GetContainerNumFreeSlots = function(bag) return bag == 0 and free or 0, 0 end
  CalculateTotalNumberOfFreeBagSlots = function() return free end
end
-- a rogue who knows Pick Pocket (the stress character: Pickpocket.lua's row looked at each redraw, 2026-12-08)
if P.rogue == true then
  M.rogue = true
  UnitClass = function() return 'Rogue', 'ROGUE', 4 end
  IsPlayerSpell = function(id) return id == 921 end
end
-- the map and the spot
if num(P.map) then M.mapID = P.map end
if num(P.x) and num(P.y) then
  M.px, M.py = P.x / 100, P.y / 100
  C_Map.GetPlayerMapPosition = function() local x, y = M.px or 0.5, M.py or 0.5
    return { x = x, y = y, GetXY = function() return x, y end } end
end
-- the settings (yours, account-wide) and this character's choices
GoldfangDB = type(GoldfangDB) == 'table' and GoldfangDB or {}
local db = GoldfangDB
if tab(P.settings) then
  db.settings = type(db.settings) == 'table' and db.settings or {}
  for k, v in pairs(P.settings) do
    if type(k) == 'string' and (type(v) == 'boolean' or type(v) == 'number' or type(v) == 'string') then db.settings[k] = v end
  end
end
local n, s = UnitName('player')
local me = (s and s ~= '') and (n .. ' ' .. s) or n
if str(P.path) then db.guidePath = type(db.guidePath) == 'table' and db.guidePath or {}; db.guidePath[me] = P.path end
if type(P.money) == 'boolean' then db.guideMoney = type(db.guideMoney) == 'table' and db.guideMoney or {}; db.guideMoney[me] = P.money end
if num(P.dungeon) then db.dungeonPlan = type(db.dungeonPlan) == 'table' and db.dungeonPlan or {}; db.dungeonPlan[me] = P.dungeon end
-- (the runs that are over with hand-ins left: Dungeons.lua's db.dungeonLeft)
if tab(P.dungeonLeft) then
  db.dungeonLeft = type(db.dungeonLeft) == 'table' and db.dungeonLeft or {}; db.dungeonLeft[me] = {}
  for _, id in ipairs(P.dungeonLeft) do if num(id) then db.dungeonLeft[me][id] = true end end
end
if tab(P.group) then
  db.groupChoice = type(db.groupChoice) == 'table' and db.groupChoice or {}
  for q, v in pairs(P.group) do if num(q) and str(v) then db.groupChoice[q] = v end end
end
"""
# (the keys PLAY_SETUP sets the client up from: with none of them it isn't run, and the client is the dry run's own)
PLAY_CLIENT = ("log", "bags", "questItems", "usable", "free", "settings", "map", "x", "y", "cap", "path", "money",
               "dungeon", "dungeonLeft", "group", "rogue")


def setup_play(L, play: dict) -> None:
    """the test client (a dryrun runtime, after the saved data and before the addon's files) as the character's state
    (run(play=...), PLAY_STATE) has it: its log, bags, spot, settings and choices"""
    if any(k in play for k in PLAY_CLIENT):
        L.execute(PLAY_SETUP, L.table_from(play, recursive=True))


# The worst case (2026-12-06, the owner: "yes do all three"): a full 40-quest log with gray, finished, escort, timed
# and failed ones, bags full of quest items that all have a use, Dungeon quests on with a run planned, every display
# option on (the map's and minimap's pins and route, the arrow, the target row and buttons, the Bags row always), the
# world map open while fighting and looting
STRESS = {"logSize": 40, "gray": 6, "special": True, "usableObjectives": True, "leftover": 12, "mapOpen": True,
          "settings": {"minimapPins": True, "mapPins": True, "routeLines": True, "arrow": True, "guideButtons": True,
                       "guideTargetRow": True, "guideMark": True, "bagsRow": True, "questTracker": True,
                       "trackerCollapsed": False, "dungeonQuests": True},
          "rogue": True}   # (2026-12-08: a rogue, so the "Pick Pocket first" row is looked at too)
AROUND = (PLAY + """
local SECS, FPS = %d, %d
local function mobAt(n) return kills[(n %% math.max(1, #kills)) + 1] end
-- the units the game names on the way: nameplates, the mouse's, the target
local units = {}
local nameOf2, guidOf = UnitName, UnitGUID
UnitName = function(u) local m = units[u]; if m then return m.name end return nameOf2(u) end
UnitGUID = function(u) local m = units[u]; if m then return 'Creature-0-1-2-3-' .. m.id .. '-0000ABCD' end return guidOf(u) end
local existsOf = UnitExists
UnitExists = function(u) return u == 'player' or units[u] ~= nil end
UnitIsDead = function() return false end
local tipText = ''
_G.GameTooltipTextLeft1 = { GetText = function() return tipText end }
GameTooltip.NumLines = function() return 1 end
-- the way: the log's mob camps on this map, one after another (else a loop round the middle)
local spots = {}
for _, k in ipairs(kills) do
  if #spots < 6 and k.x and k.x > 5 and k.x < 95 and k.y > 5 and k.y < 95 then spots[#spots + 1] = { x = k.x / 100, y = k.y / 100 } end
end
if #spots < 2 then spots = { { x = 0.40, y = 0.40 }, { x = 0.55, y = 0.45 }, { x = 0.50, y = 0.60 } } end
local size = ns.MapYards and ns.MapYards(M.mapID)
local yw, yh = size and size.w > 0 and size.w or 4000, size and size.h > 0 and size.h or 4000
M.px, M.py = spots[1].x, spots[1].y
local goal, stopped = 2, 0
local function run()
  if stopped > 0 then stopped = stopped - 1; return end
  local g = spots[goal]
  local dx, dy = (g.x - M.px) * yw, (g.y - M.py) * yh
  local d = math.sqrt(dx * dx + dy * dy)
  local step = 7 / FPS
  if d <= step then M.px, M.py = g.x, g.y; goal = goal %% #spots + 1; return end
  M.px, M.py = M.px + dx / d * step / yw, M.py + dy / d * step / yh
end
-- a quest to take at the first stop (one near your level not in the log) and one to hand in at the second (a done one)
local inLog = {}
for _, e in ipairs(M.qlog) do inLog[e.id] = true end
local take
for id in ns.Rows(ns.qdb and ns.qdb.quests or {}) do
  local lvl = type(id) == 'number' and not inLog[id] and ns.QuestLevelOf and ns.QuestLevelOf(id)
  if lvl and lvl >= M.level - 2 and lvl <= M.level + 1 and (not take or id < take) then
    local q = ns.Quest(id)
    if q and q.obj and q.zone == area then take = id end
  end
end
local hand
for _, e in ipairs(M.qlog) do if e.done then hand = e; break end end
local function npc(id) units.target = { id = id or 3441, name = 'Quest Giver' }; fireCounted('PLAYER_TARGET_CHANGED', 'down') end
local function npcGone() units.target = nil; fireCounted('PLAYER_TARGET_CHANGED', 'up') end
local plates, plateN = {}, 0
local total = SECS * FPS
local xp = M.xp
for i = 1, total do
  local t = i / FPS
  local ev = {}
  local function at(every, offset) return (i - math.floor((offset or 0) * FPS)) %% math.floor(every * FPS) == 0 end
  -- nameplates: one comes into range or goes, every second
  if at(1) then
    if plateN < 4 or (i / FPS) %% 2 == 0 then
      plateN = plateN + 1
      local u = 'nameplate' .. plateN
      units[u] = mobAt(plateN) or { id = 3100, name = 'Plainstrider' }
      ev[#ev + 1] = function() fireCounted('NAME_PLATE_UNIT_ADDED', u) end
    else
      local u = 'nameplate' .. (plateN - 3)
      units[u] = nil
      ev[#ev + 1] = function() fireCounted('NAME_PLATE_UNIT_REMOVED', u) end
    end
  end
  -- the mouse over a mob, its tooltip, a second later off it
  if at(3, 0.5) then
    local m = mobAt(i) or { id = 3100, name = 'Plainstrider' }
    ev[#ev + 1] = function()
      units.mouseover = m; tipText = m.name
      fireCounted('UPDATE_MOUSEOVER_UNIT'); GameTooltip:Hide(); GameTooltip:Show()
    end
  elseif at(3, 1.5) then
    ev[#ev + 1] = function() units.mouseover = nil; GameTooltip:Hide() end
  end
  -- the quest log's updates (the game sends them often: loot, objectives, givers nearby)
  if at(6, 2) then ev[#ev + 1] = function() fireCounted('QUEST_LOG_UPDATE') end end
  -- a target now and then, and off it
  if at(20, 7) then ev[#ev + 1] = function() units.target = mobAt(i) or { id = 3100, name = 'Plainstrider' }; fireCounted('PLAYER_TARGET_CHANGED', 'down') end end
  if at(20, 10) then ev[#ev + 1] = function() units.target = nil; fireCounted('PLAYER_TARGET_CHANGED', 'up') end end
  -- something into the bags (a herb, a drop), its update a moment later
  if at(30, 15) then ev[#ev + 1] = function()
    M.counts[2589] = (M.counts[2589] or 0) + 1
    fireCounted('CHAT_MSG_LOOT', 'You receive item: [Linen Cloth].'); fireCounted('BAG_UPDATE', 0)
  end end
  if at(30, 15.1) then ev[#ev + 1] = function() fireCounted('BAG_UPDATE_DELAYED'); fireCounted('QUEST_LOG_UPDATE') end end
  -- a subzone's name
  if at(45, 20) then ev[#ev + 1] = function() fireCounted('ZONE_CHANGED'); fireCounted('ZONE_CHANGED_INDOORS') end end
  -- the first stop: a quest taken
  if i == 60 * FPS then stopped = 8 * FPS; ev[#ev + 1] = function()
    fireCounted('PLAYER_STOPPED_MOVING'); npc(3441); fireCounted('GOSSIP_SHOW'); fireCounted('QUEST_DETAIL')
  end end
  if i == 63 * FPS and take then ev[#ev + 1] = function()
    local q = ns.Quest(take)
    local e = { id = take, title = q.name or ('Quest ' .. take), level = q.lvl or M.level, done = false, objectives = {} }
    -- (each kind, 1 to 3: ipairs stopped at a quest with no kill objective, so item and object quests had none)
    for kind = 1, 3 do local list = q.obj and q.obj[kind] or {}
      for _, oid in ipairs(list) do
        local need = q.counts and q.counts[oid] or 1
        e.objectives[#e.objectives + 1] = { type = kind == 1 and 'monster' or 'item', numFulfilled = 0, numRequired = need,
          finished = false, text = '0/' .. need .. ' Thing ' .. oid }
      end
    end
    M.qlog[#M.qlog + 1] = e
    fireCounted('QUEST_ACCEPTED', take); fireCounted('QUEST_LOG_UPDATE'); fireCounted('QUEST_FINISHED'); fireCounted('GOSSIP_CLOSED')
  end end
  if i == 66 * FPS then ev[#ev + 1] = function() npcGone(); fireCounted('PLAYER_STARTED_MOVING') end end
  -- the second: one handed in
  if i == 120 * FPS then stopped = 8 * FPS; ev[#ev + 1] = function()
    fireCounted('PLAYER_STOPPED_MOVING'); npc(3442); fireCounted('GOSSIP_SHOW')
    if hand then fireCounted('QUEST_PROGRESS'); fireCounted('QUEST_COMPLETE') end
  end end
  if i == 123 * FPS and hand then ev[#ev + 1] = function()
    xp = xp + 600; M.xp = xp; M.money = M.money + 1500
    fireCounted('QUEST_TURNED_IN', hand.id, 600, 1500)
    for n, e in ipairs(M.qlog) do if e == hand then table.remove(M.qlog, n); break end end
    fireCounted('QUEST_REMOVED', hand.id); fireCounted('QUEST_LOG_UPDATE'); fireCounted('PLAYER_XP_UPDATE', 'player')
    fireCounted('PLAYER_MONEY'); fireCounted('QUEST_FINISHED'); fireCounted('GOSSIP_CLOSED')
  end end
  if i == 126 * FPS then ev[#ev + 1] = function() npcGone(); fireCounted('PLAYER_STARTED_MOVING') end end
  frame(stopped > 0 and 'at an NPC' or (#ev > 0 and 'events' or 'running'), function()
    run()
    for _, f in ipairs(ev) do f() end
  end)
end
M.campKills = 0
M.campAllocKB = math.floor(collectgarbage('count') - kb0)
restore()
UnitName, UnitGUID, UnitExists = nameOf2, guidOf, existsOf
GameTooltip:Hide()
C_Timer.After = after
for _, t in ipairs(timed) do t.fn() end
M.runTimers()
""") % (AROUND_LOG, 0, repr(1 / AROUND_FPS), AROUND_SECS, AROUND_FPS)


# run(attribute=True) (2026-12-07, the memory pass: "measure first"): where the memory is, at load and after login. Each
# file's load (the heap after it, collected: the result's attribution["files"]), and the heap walked from the quest
# database, the guide's and Goldfang's tables and the globals, in that order, breadth first ("held at load", "held"):
# each table, string and function counted once, under the first top-level key it's reached from, or under the file's
# local it's reached through ("upv File.lua:name"); attribute="deep": a level further ("upv Services.lua:placed/repair").
# Sizes are estimates (a 64-bit Lua 5.1's: a table 56 bytes, 16 an array slot and 40 a hash slot, each part a power of 2;
# a string 25 and its length; a closure 40 and 8 an upvalue); the code itself isn't counted: the files' loads have it.
# python -m wowgold.dryrun --memory prints it for a fresh install (shipped_install)
HEAPWALK = """function(dbg, ns, gns, deep)
  local seen, size, queue, head, tail = {}, {}, {}, 1, 0
  local function pow2(n) if n == 0 then return 0 end local p = 1 while p < n do p = p * 2 end return p end
  local function push(v, label, top)
    local tv = type(v)
    if tv == 'string' then
      if not seen[v] then seen[v] = true; size[label] = (size[label] or 0) + 25 + #v end
    elseif (tv == 'table' or tv == 'function') and not seen[v] then
      seen[v] = true; tail = tail + 1; queue[tail] = { v, label, top }
    end
  end
  push(ns.qdb or {}, 'qdb')
  for k, v in pairs(ns.qdb or {}) do push(v, 'qdb.' .. tostring(k), true) end
  for k, v in pairs(gns) do push(v, 'gns.' .. tostring(k), true) end
  for k, v in pairs(ns) do push(v, 'ns.' .. tostring(k), true) end
  for k, v in pairs((getmetatable(ns) or {}).__index or {}) do push(v, 'ns.' .. tostring(k), true) end
  for k, v in pairs(_G) do push(v, 'G.' .. tostring(k), true) end
  while queue[head] do
    local v, label, top = queue[head][1], queue[head][2], queue[head][3]
    queue[head] = nil; head = head + 1
    local bytes
    if type(v) == 'table' then
      local n = 0
      while rawget(v, n + 1) ~= nil do n = n + 1 end
      local h = 0
      for k, x in next, v do
        if not (type(k) == 'number' and k >= 1 and k <= n and k % 1 == 0) then h = h + 1 end
        push(k, label); push(x, (deep and top and type(k) ~= 'table') and (label .. '/' .. tostring(k)) or label)
      end
      bytes = 56 + 16 * pow2(n) + 40 * pow2(h)
      local mt = getmetatable(v)
      if type(mt) == 'table' then push(mt, label) end
    else
      local info = dbg.getinfo(v, 'S')
      local src = info and info.short_src or '?'
      local i, nups = 1, 0
      while true do
        local name, x = dbg.getupvalue(v, i)
        if name == nil then break end
        nups = nups + 1
        if src ~= '[C]' and (type(x) == 'table' or type(x) == 'function') and not seen[x] then
          push(x, 'upv ' .. src:match('[^/]*$') .. ':' .. name, true)
        else
          push(x, label)
        end
        i = i + 1
      end
      bytes = 40 + 8 * nups
    end
    size[label] = (size[label] or 0) + bytes
  end
  local out = {}
  for k, b in pairs(size) do if b > (deep and 1024 or 4096) then out[k] = b / 1024 end end
  return out
end"""


DETAIL_PAGES = ("guide", "dungeons", "classquests", "events", "reputation", "hoard", "professions", "speed")


# run(count=True): the zones the guide chose in each moment ({moment: [area, ...]}), and, given another run's, those chosen
# here too where they're open (2026-12-28: a change of which zone is next made the test character walk to another zone, and
# the moments of that were compared with standing in the one before: +236% with the code no slower)
ZONES = """function(ns, want)
  local choose = ns.GuideChooseZone
  if not choose then return end
  local to = {}
  MOCK.zonesTo = to
  function ns.GuideChooseZone(legs, ...)
    local chosen, why, best = choose(legs, ...)
    local at = MOCK.moment or ""
    local t = to[at] or {}
    to[at] = t
    local w = want[at]
    local area = w and (w[#t + 1] or w[#w])
    if area and chosen and chosen.area ~= area then
      for _, L in pairs(legs) do if L.area == area then chosen, best = L, nil break end end
    end
    t[#t + 1] = chosen and chosen.area or 0
    return chosen, why, best
  end
end"""


def run(addon_dir: Path, sv: Path | None, char: tuple[str, str] = ("Tarn", "Ember"), zone: str = "Thousand Needles",
        tsm: bool = False, src: Path = SRC, plain: bool = False, level: int = 30, race: str = "Orc", new: bool = False,
        clock: int | None = None, profile: str | None = None, guide: bool = True, real_map: bool = True,
        count: bool = False, walk: bool = False, camp: bool = False, camp_quests: list[int] | None = None,
        camp_detail: bool = False, unsliced: bool = False, around: bool = False, play: dict | None = None,
        attribute: bool | str = False, heavy: bool = False, shift: int = 0, login_min: int = 10,
        zones: dict[str, list[int]] | None = None) -> dict:
    """Load, play, measure. Returns {errors, missing, memory_kb, timings_ms, views}. plain: the packed and lazy
    tables made plain tables first (UNPACK). 2026-11-22: level, race (RACES: the faction follows) and new (a
    character made today: no quests in the log, no professions, no money, no XP); the addon-only install is
    run(SRC, None): the source stubs as the generated files, no SavedVariables. clock (2026-11-23): the game's time
    (epoch seconds) instead of a minute after the data was written, to play days on from it (the raid-week rehearsal).
    profile: a step's label; its time is sampled (every 1000 Lua instructions) by function, and the result's "profile"
    has the top 40 as (count, "file:line function") over the whole stack (a function counts once per sample).
    count (2026-12-04, the speed check, tools/speedcheck.py): the work each step does in thousands of Lua instructions
    (the result's "work_k"), the same on any PC and any run, and the game's clock for slicing (debugprofilestop) runs
    on them too (COUNT_PER_MS), so where a long search pauses is the same each time. walk: two minutes' walking added
    ("walk, minimap" and "walk, map open", 120 frames each), with each one's worst frame ("worst_frame_k"). camp
    (2026-12-05): questing in a camp with a full log (CAMP: "questing in a camp", its worst moment in "worst_frame_k";
    the result's "camp" has the worst of each kind of moment, the log's size and the kills); camp_quests: the log's
    quest ids; camp_detail: the cost by handler too (camp["by"]: {"EVENT file:line": {n, total, max, wc, wcmax, api, apimax}}),
    and per addon (camp["addons"]: {"core"/"guide": {frames, total, worst, over1, over5, over10, spike}}, the innermost
    addon function's owner counted, as the game's addon profiler does; camp["busy"]: each function's own work in that
    addon's frames over 1 ms). around (2026-12-05): running around the zone with a full log (AROUND: "running around",
    its worst frame in "worst_frame_k", the frames over 1 ms in "busy_frames"; the result's "around", as "camp" is).
    play (2026-12-06): what the character holds and has chosen, the one way a character's state comes in, made up
    (STRESS, the worst case) or real (a snapshot the addon saved at logout, GoldfangDB.replay: wowgold.replay makes one):
    the log, bags, settings, spot and choices set up before the addon loads (PLAY_SETUP), and the camp's and the run's
    log, quest items, dungeon run and the map open from it (PLAY_STATE)
    unsliced (2026-12-05): the game's millisecond clock stands still, so every search that's run a slice a frame
    (Walk.lua, the guide's passes) runs to its end in one go: otherwise the clock is the PC's own (os.clock), and where a
    search pauses, so what's on show when a view is read, changes from run to run with the PC's load (the plain-vs-packed
    test's row clicks, 77 one run and 74 the next)"""
    L, dbg = runtime(with_debug=True)
    L.execute("MOCK.tsm = " + ("true" if tsm else "false"))
    r_name, r_file, r_id, faction = RACES[race]
    L.execute(f"MOCK.race = {{ '{r_name}', '{r_file}', {r_id}, '{faction}' }}; MOCK.mapID = {ZONE_MAPS.get(zone, 1441)};"
              f" MOCK.newChar = {'true' if new else 'false'}; MOCK.noProfessions = MOCK.newChar")
    L.execute(GAME)
    if real_map:
        L.execute(REAL_MAP)
    identity(L, char, zone)
    xp = 0 if new or level >= 60 else 12000
    L.execute(f"MOCK.money = {0 if new else 227500}; MOCK.level = {level}; MOCK.xp = {xp}; MOCK.xpmax = {XP_MAX.get(level, 36400)}")
    errors: list[str] = []
    timings: dict[str, float] = {}
    work: dict[str, int] = {}
    worst: dict[str, int] = {}
    if count and profile:
        raise ValueError("count and profile both use the debug hook: one at a time")
    if count:   # (set before any file loads: the coroutines made after it are hooked as they're made)
        L.eval(COUNT_HOOK)(dbg)
    if unsliced:
        if count:
            raise ValueError("count and unsliced both set the game's clock: one at a time")
        L.execute("debugprofilestop = function() return 0 end")
    counted = L.eval("function() return MOCK.k or 0 end")
    pcall = L.eval("function(f, ...) local a = { ... }; local n = select('#', ...)"
                   "  local ok, e = xpcall(function() return f(unpack(a, 1, n)) end, debug.traceback); return ok, e end")

    prof: list = []
    hook_on = L.eval("""function(debug) return function()
      PROF = {}
      debug.sethook(function()
        local seen, lvl = {}, 2
        while true do
          local i = debug.getinfo(lvl, "Sn")
          if not i then break end
          local k = i.short_src .. ":" .. (i.linedefined or 0) .. " " .. (i.name or "?")
          if not seen[k] then seen[k] = true; PROF[k] = (PROF[k] or 0) + 1 end
          lvl = lvl + 1
        end
      end, "", 1000)
    end end""")(dbg)
    hook_off = L.eval("function(debug) return function() debug.sethook(); local t = PROF; PROF = nil; return t end end")(dbg)

    gc = L.eval("function() collectgarbage('collect') end")
    gc_stop, gc_go = L.eval("function() collectgarbage('stop') end"), L.eval("function() collectgarbage('restart') end")
    # (counting: the addon's own slow moments by tag, as Details > Settings > Help > Speed lists them in game (Speed.lua),
    # on the test client's clock: each step's own (the list emptied after each), {step: {tag: [worst ms, times]}};
    # 2026-12-07, the stutters by tag)
    speed: dict[str, dict] = {}
    speed_tags = L.eval("""function() local S = GoldfangDB and GoldfangDB.speed; local o = {}
      for k, r in pairs(type(S) == 'table' and type(S.tags) == 'table' and S.tags or {}) do
        if type(r) == 'table' then o[tostring(k)] = { r.worst or 0, r.n or 0 } end end
      if type(GoldfangDB) == 'table' then GoldfangDB.speed = nil end
      return o end""")

    def note_speed(label):
        got = {tag: [float(r[1]), int(r[2])] for tag, r in speed_tags().items()}
        if got:
            speed[label] = got

    def step(label, lua):
        # (counting, every moment starts from a collected heap: a collection landing inside one emptied the weak quest
        # cache there and it decoded its quests again, +40% on that moment from one build to the next with no new work;
        # 2026-12-06, the travel clock's merge. And none runs until the moment is over: a long one still met its own, and a
        # single empty function added to the addon moved it, +60% on "skip twice + leave out"; 2026-12-22)
        if count:
            gc()
            gc_stop()
        L.globals().MOCK.moment = label
        t = time.perf_counter()   # the compile counted too (2026-11-22: the SavedVariables step showed 4 ms for a 2 MB
        k = counted()
        fn = L.eval("loadstring")(lua, "=" + label)   # file the client takes 45 ms to compile and run)
        if label == profile:
            hook_on()
        # (a file that doesn't compile: loadstring gives nil and why, two values)
        ok, err = (False, fn[1]) if isinstance(fn, tuple) else pcall(fn)
        if label == profile:
            got = hook_off()
            prof.extend(sorted(((int(n), str(k)) for k, n in got.items()), reverse=True)[:40])
        timings[label] = round((time.perf_counter() - t) * 1000, 1)
        if count:
            work[label] = int(counted() - k)
            gc_go()
        note_speed(label)
        if not ok:
            errors.append(f"{label}: {err}")
        return ok

    mem = L.eval("function() collectgarbage('collect'); return collectgarbage('count') end")
    base = mem()
    gen = real_files(addon_dir)
    svp = copy_sv(sv)
    if svp:
        step("SavedVariables", svp.read_text(encoding="utf-8"))
        L.execute("if type(GoldfangDB) == 'table' then GoldfangDB.speed = nil end")   # (the game's own, not this run's)
        # (and its What's new seen as this build's own version: a window that opens once a version isn't play. 2026-12-15,
        # the 0.29.94 speed check: the owner's saved data had seen 0.29.93, so only the new build opened What's new at
        # login and /gf today counted it, +755%; every version gets the same login now)
        import re as _re
        _v = _re.search(r"## Version: *(\S+)", (src / "Goldfang.toc").read_text(encoding="utf-8"))
        if _v:
            L.execute(f"if type(GoldfangDB) == 'table' and GoldfangDB.whatsNewSeen then GoldfangDB.whatsNewSeen = '{_v.group(1)}' end")
    if play:   # (what the character holds and has chosen, there from login)
        setup_play(L, play)
    ns = L.table()
    load = L.eval("function(src, name, ns) local f, e = loadstring(src, '@' .. name); if not f then error(e) end; f('Goldfang', ns) end")
    t = time.perf_counter()
    k_load = counted()
    by_file: dict[str, float] = {}
    loaded_from = mem() if attribute else 0
    for name in toc_files(src):
        code = gen.get(name) or (src / name).read_text(encoding="utf-8")
        ok, err = pcall(load, code, name, ns)
        if not ok:
            errors.append(f"load {name}: {err}")
        if attribute:
            by_file[name] = mem()
        if plain and name == "Migrate.lua":   # the last generated file (Goldfang.toc)
            ok, err = pcall(L.eval("function(src, ns) return assert(loadstring(src, '=unpack'))(ns) end"), UNPACK, ns)
            if not ok:
                errors.append(f"unpack: {err}")
    # the levelling guide, its own addon (2026-11-29, the split): loaded after Goldfang, as the game does when it's ticked,
    # with its own table that its Link.lua ties to Goldfang's. guide=False: unticked
    gdir = src.parent / "Goldfang_Guide"
    gns = L.table()
    # (shift: that many steps of a loop run here, between the two addons' files, as Goldfang's files doing a little more
    # at load would. What the game's clock reads as the guide loads, and so how its first passes are sliced and what's
    # kept by a later moment, follows it: a moment's work can swing by a pass. The speed check runs a failing one at a
    # few shifts, tools/speedcheck.py. 2026-12-14: questing in a camp read 691.6 or 839.7 ms in both 0.29.85 and 0.29.86
    # by the work a file did at load, the sampled profile of both within 0.5%)
    if shift:
        L.execute(f"local x = 0 for i = 1, {int(shift)} do x = x + i end")
    if guide and (gdir / "Goldfang_Guide.toc").is_file():
        gload = L.eval("function(src, name, ns) local f, e = loadstring(src, '@' .. name); if not f then error(e) end; f('Goldfang_Guide', ns) end")
        installed = addon_dir.parent / "Goldfang_Guide"   # (its generated and shipped parts: what the client loads)
        for name in toc_files(gdir, "Goldfang_Guide.toc"):
            path = installed / name if (name in GUIDE_SHIPPED and (installed / name).is_file()) else gdir / name
            ok, err = pcall(gload, path.read_text(encoding="utf-8"), name, gns)
            if not ok:
                errors.append(f"load {name}: {err}")
            if attribute:
                by_file["Goldfang_Guide/" + name] = mem()
    timings["load files"] = round((time.perf_counter() - t) * 1000, 1)
    if count:
        work["load files"] = int(counted() - k_load)
    # the clock a minute after the newest data file was written (2026-11-22: the test client's fixed time was days
    # before the installed data, so /gf check said "-14003 min old" and every age read as in the future)
    L.execute("local ns = ...; MOCK.now = math.max(MOCK.now, (ns.data and ns.data.generated or 0) + 60, (ns.pricesAt or 0) + 60,"
              " (ns.qdbAt or 0) + 60)", ns)
    if clock:
        L.execute(f"MOCK.now = {int(clock)}")
    loaded = mem()
    L.globals().GOLDFANG_NS = ns   # (the login's frames ask whether the guide's first pass is done)
    if count:   # (the zones the guide chose, moment by moment, and another version's to choose here: ZONES)
        L.eval(ZONES)(ns, L.table_from({k: L.table_from(v) for k, v in (zones or {}).items()}))
    held_at_load = L.eval(HEAPWALK)(dbg, ns, gns, attribute == "deep") if attribute else None
    # (and the login's next frames till the guide's first pass is done: since 0.29.74 it runs a frame at a time after a
    # login, GuideWarm, and the moment after paid for it all, /gf today +4,000%. Every version gets the same frames)
    step("ADDON_LOADED + PLAYER_LOGIN", "MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.fire('PLAYER_ENTERING_WORLD', true, false); MOCK.runTimers()"
         "; for i = 1, LOGIN_FRAMES do MOCK.gametime = MOCK.gametime + 0.02; for _, f in ipairs(MOCK.frames) do"
         " local u = f._scripts.OnUpdate; if u then u(f, 0.02) end end"
         " if not (GOLDFANG_NS and GOLDFANG_NS.GuideWarming and GOLDFANG_NS.GuideWarming()) and i >= LOGIN_MIN then break end end"
         .replace("LOGIN_FRAMES", "300").replace("LOGIN_MIN", str(int(login_min))))
    # (and the seconds after it: work put off to a timer after timer, a few blocks at a time, QuestDB.lua's KeepYourPart)
    L.execute("MOCK.runTimers(60)")
    logged_in = mem()   # after Goldfang's own prune of the saved data
    # (the map pins' first look: since 0.29.138 the quests near your level are read for it a frame at a time, and a later
    # moment paid for them. Every version gets the same frames; after the memory's read, as the walking map loads here)
    step("the map's first look", "for i = 1, 60 do MOCK.gametime = MOCK.gametime + 0.02; for _, f in ipairs(MOCK.frames) do"
         " local u = f._scripts.OnUpdate; if u then u(f, 0.02) end end end")   # (60 whatever: a few more for one version
    # put the box's next redraw inside a later moment, +136%)
    if count and "the map's first look" in work:   # (the login's work, whichever of the two a version does it in)
        work["ADDON_LOADED + PLAYER_LOGIN"] += work.pop("the map's first look")
    if attribute:   # (where the memory is: each file's load, and what each table holds after login)
        files, last = {}, loaded_from
        for name, kb in by_file.items():
            files[name] = round(kb - last)
            last = kb
        held = L.eval(HEAPWALK)(dbg, ns, gns, attribute == "deep")
        attribution = {"files": files, "held": {str(k): round(v) for k, v in held.items()},
                       "held at load": {str(k): round(v) for k, v in held_at_load.items()}}
    # every view
    views, texts = {}, {}
    # (the Settings, in the Details window by category since 2026-11-27: each category is a view)
    for cmd in ("today", "plan", "welcome", "new", "settings goal", "settings guide", "settings quests", "settings money",
                "settings characters", "settings display", "gold", "trophies", "route", "quests", "crafting", "market", "flips",
                "characters", "review", "alts", "week", "stats", "check"):
        if step(f"/gf {cmd}", f"SlashCmdList.GOLDFANG('{cmd}'); MOCK.runTimers()"):
            rows = L.execute("return GoldfangCurrentItems and GoldfangCurrentItems() or {}")
            views[cmd] = len(rows)
            texts[cmd] = [" | ".join(str(d[k]) for k in ("header", "note", "title", "sub", "text", "pill", "value", "click") if d[k])
                          for d in rows.values()]
    # the Details pages no command opens (2026-12-22, the product review: the guide's, Hoard and Speed never were, so an error
    # there went unseen, and a row clicked through to one read as memory a new build had added)
    for key in DETAIL_PAGES:
        if step(f"Details > {key}", f"GOLDFANG_NS.ShowDetails('{key}'); MOCK.runTimers()"):
            rows = L.execute("return GoldfangCurrentItems and GoldfangCurrentItems() or {}")
            views["page " + key] = len(rows)
            texts["page " + key] = [" | ".join(str(d[k]) for k in ("header", "note", "title", "sub", "text", "pill", "value", "click") if d[k])
                                    for d in rows.values()]
    step("/gf hour", "SlashCmdList.GOLDFANG('hour 30'); SlashCmdList.GOLDFANG('watch 2772'); SlashCmdList.GOLDFANG('watch 2772')")
    step("/gf (toggle)", "SlashCmdList.GOLDFANG(''); SlashCmdList.GOLDFANG('')")
    # a play session's events
    step("Next box", "MOCK.fire('QUEST_LOG_UPDATE'); MOCK.fire('PLAYER_XP_UPDATE', 'player'); MOCK.runTimers()")
    step("loot + bags", "MOCK.counts[2772] = 6; MOCK.fire('LOOT_READY'); MOCK.fire('LOOT_CLOSED'); MOCK.fire('BAG_UPDATE_DELAYED'); MOCK.runTimers()")
    step("money", "MOCK.money = MOCK.money + 1234; MOCK.fire('PLAYER_MONEY'); MOCK.runTimers()")
    step("zone change", "MOCK.fire('ZONE_CHANGED_NEW_AREA'); MOCK.runTimers()")
    step("crowd ticker", "for i = 1, 3 do MOCK.tick() end; MOCK.runTimers()")
    step("world map", "WorldMapFrame:Show(); if WorldMapFrame._scripts.OnShow then WorldMapFrame._scripts.OnShow(WorldMapFrame) end; MOCK.fire('WORLD_MAP_OPEN'); MOCK.runTimers()")
    step("tooltips", "local f = MOCK.tooltipPostCalls[0]; if f then for _, id in ipairs({ 2772, 2840, 2589, 4306, 3575 }) do"
                     " local tt = MOCK.tooltip(); tt.GetItem = function() return 'x', '|Hitem:' .. id .. '|h' end; f(tt, { id = id }) end end")
    step("mailbox", "MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 17); MailFrame:Show(); InboxFrame:Show(); MOCK.fire('MAIL_SHOW'); MOCK.fire('MAIL_INBOX_UPDATE'); MOCK.runTimers()")
    if ns.MailTakeAll:
        try:
            ns.MailTakeAll("all")
            L.execute("for i = 1, 10 do MOCK.fire('MAIL_INBOX_UPDATE'); MOCK.fire('MAIL_SUCCESS'); MOCK.runTimers(1) end")
        except Exception as e:  # noqa: BLE001
            errors.append(f"mail take all: {e}")
    step("close mailbox", "MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 17); MailFrame:Hide(); MOCK.fire('MAIL_CLOSED'); MOCK.runTimers()")
    step("auction house", "MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 21); AuctionHouseFrame:Show(); MOCK.fire('AUCTION_HOUSE_SHOW'); MOCK.runTimers();"
                          "MOCK.fire('OWNED_AUCTIONS_UPDATED'); MOCK.fire('COMMODITY_SEARCH_RESULTS_UPDATED', 2772); MOCK.runTimers();"
                          "MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 21); AuctionHouseFrame:Hide(); MOCK.fire('AUCTION_HOUSE_CLOSED')")
    # a grey item in the bags, so the vendor panel has something to do (it stays closed otherwise)
    step("merchant", "MOCK.counts[4865] = 2; MOCK.quality = MOCK.quality or {}; MOCK.quality[4865] = 0; "
                     "MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5); MerchantFrame:Show(); MOCK.fire('MERCHANT_SHOW'); MOCK.runTimers();"
                     "MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', 5); MerchantFrame:Hide(); MOCK.fire('MERCHANT_CLOSED')")
    step("quest turn-in", "MOCK.fire('QUEST_TURNED_IN', 1110, 2000, 1500); table.remove(MOCK.qlog, 2); MOCK.fire('QUEST_REMOVED', 1110); MOCK.fire('QUEST_LOG_UPDATE'); MOCK.runTimers()")
    coverage: dict = {}
    play_learning(step, L, ns, coverage, texts)
    if level < 60:   # (no level up at the cap)
        step("level up", f"MOCK.level = {level + 1}; MOCK.xp = 0; MOCK.xpmax = {XP_MAX.get(level + 1, 36400)};"
                         f" MOCK.fire('PLAYER_LEVEL_UP', {level + 1}); MOCK.runTimers()")
    # refresh cost: what one Today/Next box/pins rebuild takes with the real data
    for label, lua in (("refresh Today x10", "for i = 1, 10 do SlashCmdList.GOLDFANG('today') end"),
                       ("refresh Plan x10", "for i = 1, 10 do SlashCmdList.GOLDFANG('plan') end"),
                       ("refresh Quests x10", "for i = 1, 10 do SlashCmdList.GOLDFANG('quests') end"),
                       ("Next box x10", "for i = 1, 10 do MOCK.fire('PLAYER_MONEY'); MOCK.runTimers() end")):
        step(label, lua)
    # the frames' OnUpdate scripts (pins ticker, timers): in game they pcall, here they run bare
    step("OnUpdate x20", "for i = 1, 20 do MOCK.gametime = MOCK.gametime + 0.5; for _, f in ipairs(MOCK.frames) do"
                         " local u = f._scripts.OnUpdate; if u then u(f, 0.5) end end end")
    L.globals().GOLDFANG_NS = ns
    if walk:   # two minutes' walking north-east, a frame each quarter second, the minimap's then the world map's
        for label, open_map in (("walk, minimap", False), ("walk, map open", True)):
            step(label, WALK_FRAMES % ("WorldMapFrame:Show();" if open_map else ""))
            worst[label] = int(L.execute("return MOCK.worstFrame or 0"))
    if heavy:   # (a busy auction house's price scan, both ways, and the first route on a well-walked map: AH_SCAN)
        for label, lua in (("AH price scan, page by page", AH_BROWSE), ("AH price scan, whole AH", AH_DUMP)):
            if step(label, lua):
                worst[label] = int(L.execute("return MOCK.worstFrame or 0"))
        step("well-walked map (setup)", PATHS_SETUP)
        if step("first route on a well-walked map", PATHS_FIRST):
            worst["first route on a well-walked map"] = int(L.execute("return MOCK.worstFrame or 0"))
    camp_out, around_out, busy_frames = {}, {}, {}
    files = {n: "core" for n in toc_files(src)}
    if (src.parent / "Goldfang_Guide" / "Goldfang_Guide.toc").is_file():
        files.update({n: "guide" for n in toc_files(src.parent / "Goldfang_Guide", "Goldfang_Guide.toc")})
    for on, label, lua in ((camp, "questing in a camp", CAMP), (around, "running around", AROUND)):
        if not on:
            continue
        g = L.globals()
        g.MOCK.campQuests = L.table_from([int(q) for q in camp_quests]) if camp_quests else None
        g.MOCK.play = L.table_from(play, recursive=True) if play else None
        if camp_detail:
            g.MOCK.campDetail = True
            g.MOCK.getinfo, g.MOCK.sethook = dbg.getinfo, dbg.sethook
            g.MOCK.fileAddon = L.table_from(files)
        if step(label, lua):
            worst[label] = int(L.execute("return MOCK.campWorst or 0"))
            busy_frames[label] = int(L.execute("return MOCK.campOver and MOCK.campOver[1] or 0"))
        g.MOCK.campDetail, g.MOCK.getinfo, g.MOCK.sethook, g.MOCK.fileAddon = None, None, None, None
        if camp_detail and count:   # (the plain counting hook back: the sampling one stays otherwise)
            L.eval(COUNT_HOOK.replace("m.k = 0", "m.k = m.k or 0"))(dbg)
        out = {"log": int(L.execute("return MOCK.campLog or 0")),
               "held": {str(k): int(v) for k, v in (L.execute("return MOCK.campHeld or {}") or {}).items()}, "kills": int(L.execute("return MOCK.campKills or 0")),
               "open": int(L.execute("return MOCK.campOpen or 0")), "alloc_kb": int(L.execute("return MOCK.campAllocKB or 0")),
               "calls": dict(L.execute("return MOCK.campCalls or {}").items()), "step": str(L.execute("return MOCK.campStep or ''")),
               "moments": dict(L.execute("return MOCK.campMoments or {}").items()),
               "spikes": list(L.execute("return MOCK.campSpikes or {}").values()),
               "spike_what": list(L.execute("return MOCK.campSpikeWhat or {}").values()),
               "frames": int(L.execute("return MOCK.campFrames or 0")), "worst_at": str(L.execute("return MOCK.campWorstAt or ''")),
               "over": list(L.execute("return MOCK.campOver or {}").values()),
               "addons": {str(a): dict(v.items()) for a, v in (L.execute("return MOCK.campAddons or {}") or {}).items()},
               "busy": dict(sorted(((str(k), int(v)) for k, v in (L.execute("return MOCK.campBusy or {}") or {}).items()),
                                   key=lambda kv: -kv[1])[:60]),
               "entry": dict(sorted(((str(k), int(v)) for k, v in (L.execute("return MOCK.entryK or {}") or {}).items()),
                                    key=lambda kv: -kv[1])[:60]),
               "api_calls": dict(L.execute("return MOCK.callBy or {}").items()),
               "api_by": dict(sorted(((str(k), int(v)) for k, v in (L.execute("return MOCK.apiBy or {}") or {}).items()),
                                     key=lambda kv: -kv[1])[:60]),
               "by": {str(k): dict({f: int(v[f]) for f in ("n", "total", "max", "wc", "wcmax", "api", "apimax", "kb", "kbmax")}, top=str(v.top or ""), prof=str(v.prof or ""),
                                   cum=dict(sorted(((str(a), int(c)) for a, c in (v.cumT or {}).items()), key=lambda kv: -kv[1])[:40]))
                      for k, v in (L.execute("return MOCK.campBy or {}") or {}).items()}}
        if lua is CAMP:
            camp_out = out
        else:
            around_out = out
    # pins on every zone the quest data maps (RefreshPins is pcall'd in game, so errors there are silent)
    n_maps = 0
    L.globals().HOME_MAP = ZONE_MAPS.get(zone, 1441)
    if step("pins on every mapped zone", """
        local seen = {}
        WorldMapFrame:Show()
        for _, m in pairs(GOLDFANG_NS.qdb and GOLDFANG_NS.qdb.maps or {}) do
          if not seen[m] then seen[m] = true; MOCK.mapID = m; if GOLDFANG_NS.RefreshPins then GOLDFANG_NS.RefreshPins() end end
        end
        MOCK.mapID = HOME_MAP; WorldMapFrame:Hide()
        MOCK.pinMaps = 0; for _ in pairs(seen) do MOCK.pinMaps = MOCK.pinMaps + 1 end"""):
        n_maps = L.execute("return MOCK.pinMaps")
    # a tooltip for every priced item
    step("tooltip every item", """
        local n = 0
        for id in GOLDFANG_NS.Rows(GOLDFANG_NS.prices) do
          if type(id) == 'number' then GOLDFANG_NS.TooltipLines(id); n = n + 1 end
        end
        for id in GOLDFANG_NS.Rows(GOLDFANG_NS.data and GOLDFANG_NS.data.names) do GOLDFANG_NS.TooltipLines(id); n = n + 1 end   -- packed: ns.Rows (pairs saw none, 2026-11-21 to 22)
        MOCK.tips = n""")
    n_tips = L.execute("return MOCK.tips")
    # click every row of every view (then reopen the view: a click may switch it); right-clicks too
    clicks = L.execute("""
        local errs, n = {}, 0
        for _, view in ipairs({ 'today', 'plan', 'settings goal', 'settings guide', 'settings quests', 'settings money',
            'settings characters', 'settings display', 'route', 'quests', 'crafting', 'market', 'flips', 'characters', 'review',
            'page guide', 'page dungeons', 'page classquests', 'page events', 'page reputation', 'page hoard', 'page professions', 'page speed' }) do
          local page = view:match('^page (.+)')
          -- (the quest page from its list each time: a quest a click before opened stayed open, so the list was never built)
          local function open() GOLDFANG_NS.questPick = nil; if page then GOLDFANG_NS.ShowDetails(page) else SlashCmdList.GOLDFANG(view) end end
          local okOpen, rows = pcall(function() open(); MOCK.runTimers(); return GoldfangCurrentItems() or {} end)
          if not okOpen then errs[#errs + 1] = view .. ': ' .. tostring(rows); rows = {} end
          for i = 1, #rows do
            pcall(open)
            local d = (GoldfangCurrentItems() or {})[i]
            for _, h in ipairs({ 'onClick', 'onRightClick' }) do
              if d and d[h] then
                n = n + 1
                local ok, e = xpcall(function() d[h](d); MOCK.runTimers() end, debug.traceback)
                if not ok then errs[#errs + 1] = view .. ' row ' .. i .. ' (' .. tostring(d.title or d.header) .. ') ' .. h .. ': ' .. e end
              end
            end
          end
        end
        MOCK.clicks = n
        return errs""")
    errors += [str(e) for e in clicks.values()]
    n_clicks = L.execute("return MOCK.clicks")
    coverage.update({"maps with pins drawn": n_maps, "tooltips": n_tips, "row clicks": n_clicks})
    step("PLAYER_LOGOUT", "MOCK.fire('PLAYER_LOGOUT')")
    end = mem()
    if attribute and attribution is not None:   # (and after the session: what grew while playing, 2026-12-09)
        held_end = L.eval(HEAPWALK)(dbg, ns, gns, attribute == "deep")
        attribution["held after session"] = {str(k): round(v) for k, v in held_end.items()}
    # every lazy section of Data.lua built, not only the ones this run read (2026-11-22): one that won't build is
    # reported (Pack.lua's ns.Lazy) and counted below; after the memory's measured, as the game wouldn't build them all
    n_lazy = L.execute("""local ns, seen, n = ...
        seen, n = {}, 0
        local function walk(t, depth)
          if type(t) ~= 'table' or seen[t] or depth > 6 then return end
          seen[t] = true
          local mt = getmetatable(t)
          if mt and mt.lazy then n = n + 1; for _ in ns.Rows(t) do end end
          if mt and mt.packed then return end
          for _, v in pairs(t) do walk(v, depth + 1) end
        end
        walk(ns.data, 0)
        return n""", ns)
    coverage["lazy tables built"] = n_lazy
    errors += [f"reported: {m}" for m in L.execute("return MOCK.reported").values()]
    missing = dict(sorted(L.execute("return MOCK.missing").items(), key=lambda kv: -kv[1]))
    chat = list(L.execute("return MOCK.chat").values())
    calls = list(L.execute("return MOCK.calls").values())
    panels = {n: bool(L.execute(f"return {n} ~= nil")) for n in ("GoldfangMailFrame", "GoldfangVendorFrame", "GoldfangAHFrame",
                                                               "GoldfangTracker", "GoldfangDetailsFrame")}   # (no middle window since 2026-12-03)
    tracker = [str(L.execute(f"return GoldfangTracker and GoldfangTracker.head and GoldfangTracker.head:GetText() or ''"))]
    tracker += [str(x) for x in L.execute("local o = {} for _, f in ipairs(MOCK.frames) do if f._parent and f._parent._parent == GoldfangTracker and f.title and f:IsShown() then o[#o+1] = (f.title:GetText() or '') .. ' || ' .. (f.body and f.body:GetText() or '') .. (f.tip and (' || tip: ' .. (function() local t = {} for i, l in ipairs(f.tip) do t[i] = type(l) == 'table' and tostring(l[1] or l.text or '') or tostring(l) end return table.concat(t, ' / ') end)()) or '') end end return o").values()]   # (2026-11-23: the detail is in the tooltips now)
    # its buttons (2026-11-25: Skip and Open on the status line, a question's answers)
    tracker += [str(x) for x in L.execute("local o = {} for _, b in ipairs(GoldfangTracker and GoldfangTracker._buttons or {}) do "
                                          "if b:IsShown() then o[#o + 1] = '[' .. tostring(b.text) .. ']' end end "
                                          "return #o > 0 and { table.concat(o, ' ') } or {}").values()]
    texts["next box"] = tracker
    # the arrow's lines and its hover (2026-11-25, the trimmed default: "120 yd · who", the rest on hover); hidden: so
    texts["arrow"] = [str(x) for x in L.execute("local o = {} if GoldfangArrow and not GoldfangArrow:IsShown() then o[1] = '(hidden)' "
                                                "elseif GoldfangArrow then o[1] = GoldfangArrow.dist:GetText() or ''; "
                                                "o[2] = GoldfangArrow.text:GetText() or ''; for _, l in ipairs(GOLDFANG_NS and GOLDFANG_NS.ArrowTip and "
                                                "GOLDFANG_NS.ArrowTip() or {}) do o[#o + 1] = 'tip: ' .. l end end return o").values()]
    chosen = L.execute("return MOCK.zonesTo")
    chosen = {str(k): [int(a) for a in v.values()] for k, v in chosen.items()} if chosen else {}
    return {"zones": chosen, "work_k": work, "worst_frame_k": worst, "busy_frames": busy_frames, "speed": speed, "camp": camp_out, "around": around_out, "profile": prof, "errors": errors, "coverage": coverage, "calls": calls, "texts": texts, "odd": odd(texts), "panels": panels, "missing": missing, "timings_ms": timings, "views": views, "chat": chat,
            "memory_kb": {"mock": round(base), "after load": round(loaded - base), "after login": round(logged_in - base),
                          "after session": round(end - base)},
            "sv": str(svp) if svp else None, "attribution": attribution if attribute else None}


def discover(install_dir=None, account=None) -> tuple[Path, Path | None]:
    """The installed addon folder and its SavedVariables, for the configured client (install_dir from wowgold.toml:
    the review found the check could otherwise pick a different install than the one being exported to)."""
    from wowgold import paths
    p = paths.discover(install_dir, account)
    return p.addons / "Goldfang", p.sv("Goldfang.lua")


def runs_for(sv: Path | None) -> dict:
    """The manual dry run's passes: your main without and with TSM, and your bank (or second) character, from the
    saved data (characters_in), so no names are written into the code."""
    chars = characters_in(sv)
    names = list(chars)
    out = {f"{names[0]}, no TSM": dict(chars[names[0]], tsm=False), f"{names[0]}, TSM loaded": dict(chars[names[0]], tsm=True),
           # (Goldfang Guide unticked in the AddOns list: the gold side on its own, 2026-11-29)
           f"{names[0]}, no guide": dict(chars[names[0]], guide=False)}
    if len(names) > 1:
        out[f"{names[1]}"] = chars[names[1]]
    return out


RUNS = {"main, no TSM": {}, "main, TSM loaded": {"tsm": True}, "main, no guide": {"guide": False},   # a test-client character
        "bank": {"char": ("Bank", "Ember"), "zone": "Orgrimmar", "tsm": True}}


# ---------------------------------------------------------------------------- the pipeline's check (2026-11-15)
def reads(sv: Path | None) -> bool:
    """whether the game could read this saved file (True for none)"""
    if not (sv and sv.is_file()):
        return True
    L = lupa.LuaRuntime(unpack_returned_tuples=True, register_eval=False, register_builtins=False)
    got = L.globals().loadstring(sv.read_text(encoding="utf-8", errors="replace"), "=saved")
    return not isinstance(got, tuple) and got is not None


def characters_in(sv: Path | None) -> dict:
    """Run settings for your two most telling characters, from the saved data: the one with the most records (your
    main) and your bank character (roles), else the second most. {label: run kwargs} (release plan: no names in code)."""
    import collections
    text = sv.read_text(encoding="utf-8", errors="replace") if sv and sv.is_file() else ""
    counts = collections.Counter(re.findall(r'\["c"\] = "([^"]+?) - [^"]*"', text))
    bank = re.search(r'\["roles"\] = \{\s*\["([^"]+)"\] = "bank"', text)
    names = [n for n, _ in counts.most_common()]
    main = names[0] if names else "Tarn Ember"
    second = bank.group(1) if bank else (names[1] if len(names) > 1 else None)
    out = {main: {"char": tuple(main.split(" ", 1)) if " " in main else (main, "")}}
    if second and second != main:
        out[second] = {"char": tuple(second.split(" ", 1)) if " " in second else (second, ""), "zone": "Orgrimmar", "tsm": True}
    return out


GUIDE_DATA = "../Goldfang_Guide/GuideData.lua"   # (the guide's half of the export, beside Goldfang's folder)


def snapshot(addon_dir: Path, generated=GENERATED) -> dict[str, bytes]:
    """The generated files as they are now (before an export overwrites them), the guide's GuideData.lua too (2026-12-05,
    the review: a failed dry run put Quests.lua back and left the new GuideData.lua, the two halves mismatched)"""
    return {n: (addon_dir / n).read_bytes() for n in (*generated, GUIDE_DATA) if (addon_dir / n).is_file()}


def check(addon_dir: Path, sv: Path | None, before: dict[str, bytes]) -> tuple[bool, str]:
    """Dry-run the installed addon (its own Lua files, the data just written). If it errors, put `before` back.
    Returns (ok, one line for the log; it contains FAILED when it isn't ok, which Status.lua shows in game)."""
    t = time.perf_counter()
    errs, kb = [], 0
    runs = characters_in(sv)
    if not reads(sv):   # (2026-12-22: saved data cut short, a power cut as the game wrote it, isn't the new data's fault)
        sv = None
    for label, kw in runs.items():
        try:
            r = run(addon_dir, sv, src=addon_dir, **kw)
        except Exception as e:  # noqa: BLE001  (anything that escapes the steps is a failure too)
            errs.append(f"{label}: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
            continue
        errs += [f"{label}: {e.splitlines()[0]}" for e in r["errors"]]
        kb = max(kb, r["memory_kb"]["after load"])
    secs = time.perf_counter() - t
    if not errs:
        return True, f"dry run ok ({len(runs)} characters, {kb / 1024:.1f} MB, {secs:.0f} s)"
    for n, b in before.items():
        (addon_dir / n).write_bytes(b)
    kept = "kept the last good data" if before else "no earlier data to keep"
    return False, f"dry run FAILED ({kept}): {errs[0][:300]}" + (f" (+{len(errs) - 1} more)" if len(errs) > 1 else "")


def shipped_install(root: Path) -> Path | None:
    """An installed-looking addon folder (root/Goldfang, root/Goldfang_Guide) with what a release ships and nothing of
    anyone's own: the companion's files as the source stubs (Data.lua, Prices.lua, Status.lua, Migrate.lua), release-data/'s
    quest data and the guide's part in the shipped names (wowgold.dataformat), as the CurseForge zip has them since
    2026-12-07. Its Goldfang folder; None without release-data/ (not run from the source). The memory budget's install
    (tests/test_dryrun.py's OWN_KB)"""
    from . import dataformat as DF
    rel = ROOT / "release-data"
    if not (rel / "Quests.lua").is_file():
        return None
    gf, guide = Path(root) / "Goldfang", Path(root) / "Goldfang_Guide"
    gf.mkdir(parents=True, exist_ok=True)
    guide.mkdir(parents=True, exist_ok=True)
    for name in GENERATED:
        (gf / name).write_bytes((SRC / name).read_bytes())
    (gf / DF.SHIPPED["quests"]).write_text(DF.shipped_text((rel / "Quests.lua").read_text(encoding="utf-8"), "quests"),
                                           encoding="utf-8")
    (guide / "GuideData.lua").write_bytes((SRC.parent / "Goldfang_Guide" / "GuideData.lua").read_bytes())
    (guide / DF.SHIPPED["guide"]).write_text(DF.shipped_text((rel / "GuideData.lua").read_text(encoding="utf-8"), "guide"),
                                             encoding="utf-8")
    return gf


def memory_report(r: dict, top: int = 40) -> None:
    """run(attribute=True)'s attribution, the biggest first"""
    a = r["attribution"]
    print(f"  memory: {r['memory_kb']} KB")
    print("  each file's load (KB):")
    for k, v in sorted(a["files"].items(), key=lambda kv: -kv[1])[:top]:
        print(f"    {v:6,} {k}")
    held, was = a["held"], a["held at load"]
    print("  held after login (KB, estimated; growth since load):")
    for k, v in sorted(held.items(), key=lambda kv: -kv[1])[:top]:
        print(f"    {v:6,} {k}" + (f"  (+{v - was.get(k, 0):,})" if v != was.get(k, 0) else ""))


def main(argv=None) -> int:
    argv = list(argv or [])
    if "--memory" in argv or "--memory-deep" in argv:   # where a fresh install's memory goes (run(attribute=True))
        import tempfile
        gf = shipped_install(Path(tempfile.mkdtemp(prefix="gfmem")))
        if gf is None:
            print("no release-data/: run from the source")
            return 1
        r = run(gf, None, char=("Newbie", ""), zone="Durotar", level=1, new=True,
                attribute="deep" if "--memory-deep" in argv else True)
        memory_report(r)
        return 1 if r["errors"] else 0
    addon_dir, sv = discover()
    bad = 0
    for label, kw in runs_for(sv).items():
        print(f"== {label}")
        bad += report(run(addon_dir, sv, **kw), addon_dir)
    return 1 if bad else 0


def report(r, addon_dir) -> int:
    print(f"Goldfang dry run: {addon_dir}")
    print(f"  SavedVariables copy: {r['sv']}")
    print(f"  memory: {r['memory_kb']} KB")
    print("  views (rows):", ", ".join(f"{k} {v}" for k, v in r["views"].items()))
    slow = sorted(r["timings_ms"].items(), key=lambda kv: -kv[1])[:8]
    print("  slowest:", ", ".join(f"{k} {v} ms" for k, v in slow))
    print(f"  globals not in the test client ({len(r['missing'])}):", ", ".join(list(r["missing"])[:40]))
    print("  panels built:", ", ".join(k for k, v in r["panels"].items() if v), "| missing:", ", ".join(k for k, v in r["panels"].items() if not v))
    print("  client calls:", ", ".join(r["calls"][:20]))
    print("  chat:", " / ".join(r["chat"][-6:])[:900])
    print("  coverage:", r["coverage"])
    print(f"  odd text ({len(r['odd'])}):")
    for o in r["odd"][:40]:
        print("   ", o)
    print(f"  errors ({len(r['errors'])}):")
    for e in r["errors"]:
        print("   ", e.replace("\n", "\n      ")[:1500])
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
