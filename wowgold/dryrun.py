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
GetItemInfo = function(id) return 'item ' .. tostring(id), '|Hitem:' .. tostring(id) .. '|h', 2, 30, 25, 'Trade Goods', 'Metal', 20, '', 134400, 50 end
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
                 r"|(?<![\d.,])(?<!level )\b1 (days|hours|minutes|quests|items|mails|auctions|times)\b")   # (2026-11-23: "1 days")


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


def real_files(addon_dir: Path) -> dict[str, str]:
    """The installed generated files (what the client loads), else the source stubs."""
    out = {}
    for name in GENERATED:
        p = addon_dir / name
        out[name] = (p if p.is_file() else SRC / name).read_text(encoding="utf-8")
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
SKIP_TWICE = """
local ns = GOLDFANG_NS
local function quest(s) return s and s.st and s.st.k ~= 'train' and s.st.k ~= 'grind' and not (s.special and s.special.skipKey)
  and (s.quests or (s.st.q and s.st.q > 0)) end
local cur = ns.GuideSteps and ns.GuideSteps(1)[1]
for _ = 1, 5 do   -- past training and travel steps (a skip only puts those off) to the first quest step
  if not cur or quest(cur) then break end
  ns.GuideSkip(); cur = ns.GuideSteps(1)[1]
end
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
    texts["today, skip question"] = [str(x) for x in (L.execute("return MOCK.leaveRows") or {}).values()]


# Lua's own libraries a dry run may use: the clock and the date, nothing that reaches files, programs or Python
# (2026-11-29, the security pass: character names from the saved files were pasted into Lua source, and the runtime had
# os.execute, io and lupa's python bridge, so a "name" another addon wrote could run commands on the PC every hour)
# 2026-11-30, the second security pass: the globals alone weren't enough. debug.getregistry()._LOADED still held os, io
# and python, and loadstring took Lua bytecode (which can break out of any Lua sandbox). So the loaded modules go too,
# debug keeps only traceback (the profiler's hook and getinfo are handed back privately), string.dump and load go, and
# loadstring refuses bytecode.
SANDBOX = """
local reg = debug.getregistry()
local loaded = reg and reg._LOADED
if type(loaded) == "table" then
  for _, k in ipairs({ "os", "io", "package", "debug", "python" }) do loaded[k] = nil end
end
local private = { sethook = debug.sethook, getinfo = debug.getinfo }
os = { time = os.time, date = os.date, clock = os.clock, difftime = os.difftime }
io, package, require, dofile, loadfile, python, load = nil, nil, nil, nil, nil, nil, nil
string.dump = nil
debug = { traceback = debug.traceback }
local compile = loadstring
loadstring = function(s, name)
  if type(s) == "string" and s:byte(1) == 27 then return nil, "binary chunks are refused" end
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
    with_debug: also hand back the debug hook and getinfo the profiler needs, which Lua itself no longer has"""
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
REAL_MAP = """
C_Map.GetWorldPosFromMapPos = function(m, v) local c, r = m % 10, math.floor(m / 10) % 10
  return 1, { x = -(r * 4000 + v.y * 4000), y = -(c * 4000 + v.x * 4000) } end
CreateVector2D = function(x, y) return { x = x, y = y, GetXY = function(v) return v.x, v.y end } end
"""


# The speed check's count (run(count=True)): a tick every 1,000 Lua instructions, and the game's millisecond clock made of
# them, COUNT_PER_MS thousand to the millisecond (about what the game's Lua does on a middling PC), so slicing's the same
COUNT_PER_MS = 100
COUNT_HOOK = """function(debug)
  local m = MOCK
  m.k = 0
  debug.sethook(function() m.k = m.k + 1 end, "", 1000)
  debugprofilestop = function() return m.k / %d end
end""" % COUNT_PER_MS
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


def run(addon_dir: Path, sv: Path | None, char: tuple[str, str] = ("Tarn", "Ember"), zone: str = "Thousand Needles",
        tsm: bool = False, src: Path = SRC, plain: bool = False, level: int = 30, race: str = "Orc", new: bool = False,
        clock: int | None = None, profile: str | None = None, guide: bool = True, real_map: bool = True,
        count: bool = False, walk: bool = False) -> dict:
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
    ("walk, minimap" and "walk, map open", 120 frames each), with each one's worst frame ("worst_frame_k")"""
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
    if count:   # (set before any file loads: coroutines take the hook of the thread that makes them)
        L.eval(COUNT_HOOK)(dbg)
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

    def step(label, lua):
        t = time.perf_counter()   # the compile counted too (2026-11-22: the SavedVariables step showed 4 ms for a 2 MB
        k = counted()
        fn = L.eval("loadstring")(lua, "=" + label)   # file the client takes 45 ms to compile and run)
        if label == profile:
            hook_on()
        ok, err = pcall(fn)
        if label == profile:
            got = hook_off()
            prof.extend(sorted(((int(n), str(k)) for k, n in got.items()), reverse=True)[:40])
        timings[label] = round((time.perf_counter() - t) * 1000, 1)
        if count:
            work[label] = int(counted() - k)
        if not ok:
            errors.append(f"{label}: {err}")
        return ok

    mem = L.eval("function() collectgarbage('collect'); return collectgarbage('count') end")
    base = mem()
    gen = real_files(addon_dir)
    svp = copy_sv(sv)
    if svp:
        step("SavedVariables", svp.read_text(encoding="utf-8"))
    ns = L.table()
    load = L.eval("function(src, name, ns) local f, e = loadstring(src, '@' .. name); if not f then error(e) end; f('Goldfang', ns) end")
    t = time.perf_counter()
    k_load = counted()
    for name in toc_files(src):
        code = gen.get(name) or (src / name).read_text(encoding="utf-8")
        ok, err = pcall(load, code, name, ns)
        if not ok:
            errors.append(f"load {name}: {err}")
        if plain and name == "Migrate.lua":   # the last generated file (Goldfang.toc)
            ok, err = pcall(L.eval("function(src, ns) return assert(loadstring(src, '=unpack'))(ns) end"), UNPACK, ns)
            if not ok:
                errors.append(f"unpack: {err}")
    # the levelling guide, its own addon (2026-11-29, the split): loaded after Goldfang, as the game does when it's ticked,
    # with its own table that its Link.lua ties to Goldfang's. guide=False: unticked
    gdir = src.parent / "Goldfang_Guide"
    if guide and (gdir / "Goldfang_Guide.toc").is_file():
        gns = L.table()
        gload = L.eval("function(src, name, ns) local f, e = loadstring(src, '@' .. name); if not f then error(e) end; f('Goldfang_Guide', ns) end")
        installed = addon_dir.parent / "Goldfang_Guide" / "GuideData.lua"   # (its generated part: what the client loads)
        for name in toc_files(gdir, "Goldfang_Guide.toc"):
            path = installed if (name == "GuideData.lua" and installed.is_file()) else gdir / name
            ok, err = pcall(gload, path.read_text(encoding="utf-8"), name, gns)
            if not ok:
                errors.append(f"load {name}: {err}")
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
    step("ADDON_LOADED + PLAYER_LOGIN", "MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.fire('PLAYER_ENTERING_WORLD', true, false); MOCK.runTimers()")
    logged_in = mem()   # after Goldfang's own prune of the saved data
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
            'settings characters', 'settings display', 'route', 'quests', 'crafting', 'market', 'flips', 'characters', 'review' }) do
          local okOpen, rows = pcall(function() SlashCmdList.GOLDFANG(view); MOCK.runTimers(); return GoldfangCurrentItems() or {} end)
          if not okOpen then errs[#errs + 1] = view .. ': ' .. tostring(rows); rows = {} end
          for i = 1, #rows do
            pcall(SlashCmdList.GOLDFANG, view)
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
    tracker += [str(x) for x in L.execute("local o = {} for _, f in ipairs(MOCK.frames) do if f._parent and f._parent._parent == GoldfangTracker and f.title and f:IsShown() then o[#o+1] = (f.title:GetText() or '') .. ' || ' .. (f.body and f.body:GetText() or '') .. (f.tip and (' || tip: ' .. table.concat(f.tip, ' / ')) or '') end end return o").values()]   # (2026-11-23: the detail is in the tooltips now)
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
    return {"work_k": work, "worst_frame_k": worst, "profile": prof, "errors": errors, "coverage": coverage, "calls": calls, "texts": texts, "odd": odd(texts), "panels": panels, "missing": missing, "timings_ms": timings, "views": views, "chat": chat,
            "memory_kb": {"mock": round(base), "after load": round(loaded - base), "after login": round(logged_in - base),
                          "after session": round(end - base)},
            "sv": str(svp) if svp else None}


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


def main(argv=None) -> int:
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
