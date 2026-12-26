-- Minimal WoW API mock for testing Goldfang in plain Lua 5.1 (via lupa).
MOCK = { money = 10000, now = 1794500000, gametime = 100, counts = {}, bankcounts = {}, frames = {},
         chat = {}, tooltipPostCalls = {}, tickers = {}, reported = {} }
-- errors an addon reports without stopping (geterrorhandler()(msg)); the dry run counts them as errors. No
-- seterrorhandler: Core.lua's own handler isn't installed here.
function geterrorhandler() return function(msg) table.insert(MOCK.reported, tostring(msg)) end end

local function noop() end
local FrameMT = {}
-- Widget methods the real client has (frames, buttons, scroll frames, textures, font strings, tooltips) that the addon
-- uses: a capitalised name not in this list is an error, so a misspelled or made-up API fails the tests instead of
-- failing in game. Lowercase keys are the addon's own fields (nil until set, as in game).
local API = {}
for name in ([[SetPoint SetText SetScript Hide CreateFontString SetTextColor SetHeight CreateTexture ClearAllPoints Show
  SetShown SetColorTexture IsShown RegisterEvent SetJustifyH SetJustifyV SetWidth SetSize SetAllPoints SetWordWrap GetWidth
  GetHeight AddLine EnableMouse SetMovable SetClampedToScreen GetStringWidth StopMovingOrSizing SetVerticalScroll SetSpacing
  SetScale GetScale SetBackdropColor SetBackdrop HighlightText GetStringHeight GetPoint AddMessage UnregisterEvent StartSizing
  StartMoving SetTexture SetTexCoord SetScrollChild SetResizeBounds SetResizable SetPushedTexture SetOwner SetNormalTexture
  SetItemByID SetHighlightTexture SetFocus SetEnabled SetDesaturated SetBackdropBorderColor SetAutoFocus RegisterForDrag SetShadowOffset SetVertexColor SetRotation SetBlendMode
  GetVerticalScrollRange GetVerticalScroll GetText EnableMouseWheel AddDoubleLine SetFrameStrata GetScript GetParent
  SetNormalFontObject SetHighlightFontObject SetDisabledFontObject SetMultiLine SetFontObject ClearFocus SetCursorPosition
  SetFrameLevel GetFrameLevel IsMouseOver RegisterForClicks SetAlpha GetAlpha Disable Enable IsEnabled SetMaxLetters
  SetTextInsets SetHitRectInsets GetName SetParent GetLeft GetRight GetTop GetBottom GetCenter SetToplevel Raise Lower
  SetStartPoint SetEndPoint SetThickness GetEffectiveScale GetZoom SetMaxLines SetClampRectInsets SetOrientation
  SetValueStep NumLines SetTradeSkillItem SetCraftItem SetCraftSpell GetFrameStrata IsTruncated]]):gmatch("%S+") do
	API[name] = true
end
FrameMT.__index = function(t, k)
	local v = rawget(FrameMT, k)
	if v ~= nil then return v end
	if type(k) == "string" and k:match("^%u") then
		if API[k] then return noop end
		error("not a WoW widget API: " .. k, 2)
	end
	return nil
end
function FrameMT:RegisterEvent(e) self._events[e] = true end
function FrameMT:RegisterUnitEvent(e) self._events[e] = true end
function FrameMT:SetChecked(v) self._checked = v and true or false end   -- (a CheckButton's)
function FrameMT:GetChecked() return self._checked end
function FrameMT:UnregisterEvent(e) self._events[e] = nil end
function FrameMT:SetScript(name, fn) self._scripts[name] = fn end
function FrameMT:GetScript(name) return self._scripts[name] end
function FrameMT:HookScript(name, fn)   -- (runs after the frame's own script, as in game)
	self._hooks = self._hooks or {}
	self._hooks[name] = self._hooks[name] or {}
	table.insert(self._hooks[name], fn)
end
function FrameMT:Show()
	local was = self._shown; self._shown = true
	if not was then
		if self._scripts.OnShow then self._scripts.OnShow(self) end
		for _, h in ipairs(self._hooks and self._hooks.OnShow or {}) do h(self) end
	end
end
function FrameMT:Hide() self._shown = false end
function FrameMT:IsShown() return self._shown end
function FrameMT:SetShown(v) if v then self:Show() else self:Hide() end end
function FrameMT:GetParent() return self._parent end
function FrameMT:GetName() return self._name end   -- (a frame's global name, nil without one: Speed.lua tells Goldfang's by it)
function FrameMT:CreateTexture()
	return setmetatable({ _events = {}, _scripts = {}, _parent = self }, FrameMT)
end
function FrameMT:CreateLine()   -- a Line region (charts): SetStartPoint / SetEndPoint / SetThickness
	local ln = setmetatable({ _events = {}, _scripts = {}, _parent = self }, FrameMT)
	MOCK.lines = (MOCK.lines or 0) + 1
	return ln
end
-- an animation group (the flight map's pulse): its animations take their settings and do nothing
local ANIM = { SetLooping = 1, Play = 1, Stop = 1, SetFromAlpha = 1, SetToAlpha = 1, SetDuration = 1, SetStartDelay = 1,
	SetSmoothing = 1, IsPlaying = 1 }
local function animStub()
	local a = {}
	for k in pairs(ANIM) do a[k] = function() end end
	a.CreateAnimation = function() return animStub() end
	return a
end
function FrameMT:CreateAnimationGroup() return animStub() end
function FrameMT:SetPoint(...) self._point = { ... } end
function FrameMT:SetAttribute(k, v) self._attr = self._attr or {}; self._attr[k] = v end
function FrameMT:GetAttribute(k) return self._attr and self._attr[k] end
function FrameMT:GetPoint() if self._point then local p = self._point; return p[1], p[2], p[3], p[4], p[5] end end
function FrameMT:SetSize(w, h) self._w, self._h = w, h end
function FrameMT:GetWidth() return self._w end
function FrameMT:GetHeight() return self._h end
function FrameMT:SetHeight(h) self._h = h end
-- scroll frames (the scroll child, the offset and its range, as the client works them out) and sliders (a value in
-- its range, OnValueChanged when it changes, as in game; the thumb texture)
function FrameMT:SetScrollChild(c) self._child = c end
function FrameMT:GetScrollChild() return self._child end
function FrameMT:GetVerticalScrollRange()
	local c = self._child
	return math.max(0, (c and c._h or 0) - (self._h or 0))
end
function FrameMT:GetVerticalScroll() return self._vscroll or 0 end
function FrameMT:SetVerticalScroll(v)
	local was = self._vscroll or 0
	self._vscroll = v
	if v ~= was and self._scripts.OnVerticalScroll then self._scripts.OnVerticalScroll(self, v) end
end
function FrameMT:SetMinMaxValues(lo, hi) self._min, self._max = lo, hi end
function FrameMT:GetMinMaxValues() return self._min or 0, self._max or 0 end
function FrameMT:GetValue() return self._value or 0 end
function FrameMT:SetValue(v)
	v = math.max(self._min or v, math.min(self._max or v, v))
	local was = self._value
	self._value = v
	if v ~= was and self._scripts.OnValueChanged then self._scripts.OnValueChanged(self, v) end
end
function FrameMT:SetTexture(t) self._texture = t end
function FrameMT:GetTexture() return self._texture end
function FrameMT:SetThumbTexture(t) self._thumb = t end
function FrameMT:GetThumbTexture() return self._thumb end
function FrameMT:SetScale(v) self._scale = v end
function FrameMT:GetScale() return self._scale or 1 end
function FrameMT:CreateFontString()
	local fs = setmetatable({ _events = {}, _scripts = {}, _parent = self, _text = "" }, FrameMT)
	-- (MOCK.campDetail: counted as the game's widget calls, the dry run's camp)
	fs.SetText = function(s, txt) s._text = txt; if MOCK.campDetail then MOCK.wc = MOCK.wc + 1 end end
	fs.GetText = function(s) return s._text end
	fs.GetStringHeight = function(s) if MOCK.campDetail then MOCK.wc = MOCK.wc + 1 end return 12 end
	return fs
end

function CreateFrame(kind, name, parent, template)
	local f = setmetatable({ _events = {}, _scripts = {}, _parent = parent, _shown = true, _kind = kind, _template = template }, FrameMT)
	table.insert(MOCK.frames, f)
	f._at = #MOCK.frames
	if name then _G[name] = f; f._name = name end
	if kind == "EditBox" then   -- an edit box keeps its text, as in game
		f.SetText = function(s, t) s._text = t end
		f.GetText = function(s) return s._text or "" end
	end
	return f
end
UIParent = CreateFrame("Frame", "UIParent")
-- the frames in the order they were made, as the game hands them out (Speed.lua knows Goldfang's own by it)
-- (each frame knows its place: the next one is found at once, so Speed.lua's look for new frames costs the same here
-- whoever asked last)
function EnumerateFrames(f)
	local list = MOCK.frames
	if not f then return list[1] end
	local at = rawget(f, "_at")
	if not at or list[at] ~= f then
		at = nil
		for i = 1, #list do if list[i] == f then at = i; break end end
		if not at then return nil end
	end
	return list[at + 1]
end

function MOCK.fire(event, ...)
	for _, f in ipairs(MOCK.frames) do
		if f._events[event] and f._scripts.OnEvent then f._scripts.OnEvent(f, event, ...) end
	end
end

function GetMoney() return MOCK.money end
function InCombatLockdown() return MOCK.combat or false end
-- (no GetItemSpell or GetItemIcon: Forever's client has only C_Item's, below; 2026-12-06 the item button never showed)
function GetTime() return MOCK.gametime end
time = function() return MOCK.now end
date = os.date
-- Forever returns first name and surname separately (verified in TSM's SessionInfo.lua and Syndicator)
function UnitName() return "Tarn", "Ember" end
Constants = { CharacterNameSeparatorConsts = { CHARACTERNAME_SURNAME_SEPARATOR = " " } }
MOCK.level, MOCK.xp = 26, 20000
function UnitLevel() return MOCK.level end
function UnitXP() return MOCK.xp end
function GetRealmName() return "CAMWOW US1 Realm 5 PvE" end
-- the client's language (2026-11-30: tests/test_locale.py runs the guide and professions on "deDE" and others)
MOCK.locale = "enUS"
function GetLocale() return MOCK.locale end
-- the names the game gives in the client's language (2026-12-13, Locale.lua): MOCK.names.q/i/area[id]. A quest's title
-- and an item's name come once loaded, as in game: asked for (RequestLoad...), they arrive with MOCK.deliverNames(),
-- which fires QUEST_DATA_LOAD_RESULT and GET_ITEM_INFO_RECEIVED; MOCK.namesLoaded marks one the client has already.
-- MOCK.useNames() puts the calls in place (after a test's own C_QuestLog: tests set that table whole)
MOCK.names, MOCK.namesLoaded, MOCK.namesAsked = { q = {}, i = {}, area = {} }, { q = {}, i = {} }, { q = {}, i = {} }
function MOCK.useNames()
	C_QuestLog = C_QuestLog or {}
	C_QuestLog.GetTitleForQuestID = function(id) if MOCK.namesLoaded.q[id] then return MOCK.names.q[id] end end
	C_QuestLog.RequestLoadQuestByID = function(id) MOCK.namesAsked.q[id] = true end
	C_Item.GetItemNameByID = function(id) if MOCK.namesLoaded.i[id] then return MOCK.names.i[id] end end
	C_Item.RequestLoadItemDataByID = function(id) MOCK.namesAsked.i[id] = true end
	C_Map = C_Map or {}
	C_Map.GetAreaInfo = function(id) return MOCK.names.area[id] end
end
function MOCK.deliverNames()
	local asked = MOCK.namesAsked
	MOCK.namesAsked = { q = {}, i = {} }
	for id in pairs(asked.q) do MOCK.namesLoaded.q[id] = true; MOCK.fire("QUEST_DATA_LOAD_RESULT", id, MOCK.names.q[id] ~= nil) end
	for id in pairs(asked.i) do MOCK.namesLoaded.i[id] = true; MOCK.fire("GET_ITEM_INFO_RECEIVED", id, MOCK.names.i[id] ~= nil) end
end
function GetRealZoneText() return "The Barrens" end
function strtrim(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) table.insert(MOCK.chat, m) end }
SlashCmdList = {}
MOCK.bound, MOCK.equipped = {}, {}
-- like the real API, GetItemCount also counts what you're wearing
C_Item = { GetItemCount = function(id, includeBank) return (MOCK.counts[id] or 0) + (MOCK.equipped[id] or 0) + (includeBank and (MOCK.bankcounts[id] or 0) or 0) end }
C_Item.GetItemSpell = function(id) return MOCK.itemSpells and MOCK.itemSpells[tonumber(tostring(id):match("%d+"))] or nil end
C_Item.GetItemIconByID = function(id) return MOCK.itemIcons and MOCK.itemIcons[id] or 134400 end
local function bagIDs()
	local ids = {}
	for id, n in pairs(MOCK.counts) do if n > 0 then ids[#ids + 1] = id end end
	table.sort(ids)
	return ids
end
C_Container = {
	GetContainerNumSlots = function(bag) return bag == 0 and #bagIDs() or 0 end,
	GetContainerItemInfo = function(bag, slot)
		local id = bag == 0 and bagIDs()[slot]
		if id then return { itemID = id, stackCount = MOCK.counts[id], isBound = MOCK.bound[id] or false,
			quality = MOCK.quality and MOCK.quality[id] } end
	end,
}
C_Timer = { NewTicker = function(_, fn)
	table.insert(MOCK.tickers, fn)
	return { Cancel = function()
		for i, g in ipairs(MOCK.tickers) do if g == fn then table.remove(MOCK.tickers, i); break end end
	end }
end, After = function(_, fn) fn() end }
Enum = { PlayerInteractionType = { MailInfo = 17, Auctioneer = 21, Banker = 8, Merchant = 5, TradePartner = 1, GuildBanker = 10 },
         TooltipDataType = { Item = 0 } }
TooltipDataProcessor = { AddTooltipPostCall = function(kind, fn) MOCK.tooltipPostCalls[kind] = fn end }

function MOCK.tooltip()
	local tt = { lines = {} }
	function tt:AddLine(s) table.insert(self.lines, s) end
	function tt:AddDoubleLine(l, r) table.insert(self.lines, l .. " | " .. r) end
	return tt
end

-- hooksecurefunc([table,] name, fn): a post-hook, as in the client (the original runs, then fn with the same args)
function hooksecurefunc(a, b, c)
	local t, name, fn
	if type(a) == "table" then t, name, fn = a, b, c else t, name, fn = _G, a, b end
	local orig = t[name]
	if type(orig) ~= "function" then error("hooksecurefunc: no function " .. tostring(name), 2) end
	t[name] = function(...)
		local r = { orig(...) }
		fn(...)
		return unpack(r)
	end
end

-- (2026-12-13, the deprecated calls taken out of Goldfang: Forever's client is today's, and r/wowaddons audits for the old
-- ones. Goldfang asks the newer calls only; here they hand over to the old names a test may have set, so tests that
-- stand in a GetItemInfo, a GetAddOnMetadata and the like keep working)
C_Item.GetItemInfo = C_Item.GetItemInfo or function(...) if GetItemInfo then return GetItemInfo(...) end end
C_AddOns = C_AddOns or {}
C_AddOns.GetAddOnMetadata = C_AddOns.GetAddOnMetadata or function(...) if GetAddOnMetadata then return GetAddOnMetadata(...) end end
C_AddOns.IsAddOnLoaded = C_AddOns.IsAddOnLoaded or function(...) if IsAddOnLoaded then return IsAddOnLoaded(...) end return false end
C_Container.PickupContainerItem = C_Container.PickupContainerItem or function(...) if PickupContainerItem then return PickupContainerItem(...) end end
C_Spell = C_Spell or {}
C_Spell.GetSpellSubtext = C_Spell.GetSpellSubtext or function(...) if GetSpellSubtext then return GetSpellSubtext(...) end end
-- (the spellbook and the merchant the same way: C_SpellBook's lines over a GetNumSpellTabs a test set, C_MerchantFrame's
-- item over a GetMerchantItemInfo)
C_SpellBook = C_SpellBook or {}
C_SpellBook.GetNumSpellBookSkillLines = C_SpellBook.GetNumSpellBookSkillLines
	or function() return GetNumSpellTabs and GetNumSpellTabs() or 0 end
C_SpellBook.GetSpellBookSkillLineInfo = C_SpellBook.GetSpellBookSkillLineInfo or function(t)
	if not GetSpellTabInfo then return nil end
	local _, _, offset, count = GetSpellTabInfo(t)
	return { itemIndexOffset = offset or 0, numSpellBookItems = count or 0 }
end
C_SpellBook.GetSpellBookItemName = C_SpellBook.GetSpellBookItemName
	or function(i) if GetSpellBookItemName then return GetSpellBookItemName(i, "spell") end end
C_MerchantFrame = C_MerchantFrame or {}
C_MerchantFrame.GetItemInfo = C_MerchantFrame.GetItemInfo or function(i)
	if not GetMerchantItemInfo then return nil end
	local _, _, price, stack, available = GetMerchantItemInfo(i)
	return { price = price, stackCount = stack, numAvailable = available }
end
C_Spell.GetSpellName = C_Spell.GetSpellName or function(id) if GetSpellInfo then return (GetSpellInfo(id)) end end

-- a tooltip's lines as plain text, one a line, as the addon's UI.TipText (sections, label and value, notes, the click)
function TIPTEXT(tip)
	local out = {}
	for _, l in ipairs(tip or {}) do
		if type(l) == "string" then out[#out + 1] = l
		elseif type(l) == "table" then
			out[#out + 1] = l.head and (l.head .. (l.right and ("  " .. l.right) or ""))
				or l.l and (l.l .. ": " .. (l.r or "")) or l.note or l.click or ""
		end
	end
	return table.concat(out, "\n")
end
