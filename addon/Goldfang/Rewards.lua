-- Reward marks (release plan 8c, 2026-11-17): when a quest offers a choice of rewards, each one shows what it sells for
-- and the best is marked: at the vendor, or at the auction house if it can be sold there (not bound when picked up) and
-- that pays more. It never chooses for you: the pick stays one click by you.
local _, ns = ...

local GREEN, GREY = "|cff5fbf5f", "|cff8d8b85"

-- what a reward is worth to sell: copper, and where ("vendor", "AH"); nil if the game hasn't the item's details yet
function ns.RewardValue(link, count)
	if not link then return nil end
	local _, _, _, _, _, _, _, _, _, _, sell, _, _, bind = ns.ItemInfo(link)
	if sell == nil then return nil end
	local id = tonumber(link:match("item:(%d+)"))
	local ah = (bind ~= 1 and id and ns.Price) and ns.Price(id) or nil   -- (1: bound when picked up, no auction)
	count = (type(count) == "number" and count > 0) and count or 1   -- (a choice can be a stack: 5 potions)
	local net = ah and math.floor(ah * count * (ns.AH_KEEP or 0.95))   -- (what the AH leaves you)
	sell = (sell or 0) * count
	if net and net > sell then return net, "AH" end
	return sell, "vendor"
end

-- the quest's choices: { {i, link, value, where, best}, ... }
function ns.RewardMarks()
	local n = GetNumQuestChoices and GetNumQuestChoices() or 0
	local out, best = {}, nil
	for i = 1, n do
		local link = GetQuestItemLink and GetQuestItemLink("choice", i)
		local count
		if GetQuestItemInfo then count = select(3, GetQuestItemInfo("choice", i)) end
		local v, where = ns.RewardValue(link, count)
		out[i] = { i = i, link = link, value = v, where = where }
		if v and v > 0 and (not best or v > out[best].value) then best = i end
	end
	if best and n > 1 then out[best].best = true end
	return out
end

local marks = {}
-- 2026-11-22: a choice whose details the game hadn't loaded when the window opened had no value, and nothing looked
-- again. waiting: a choice still unknown (marked again when GET_ITEM_INFO_RECEIVED says an item arrived); said: the
-- chat line for this window is out (once, when every choice is known)
local waiting, said = false, false
local function button(i)
	return (QuestInfoRewardsFrame and QuestInfoRewardsFrame.RewardButtons and QuestInfoRewardsFrame.RewardButtons[i])
		or _G["QuestInfoRewardsFrameQuestInfoItem" .. i] or _G["QuestInfoItem" .. i]
end

local function clear()
	for _, fs in pairs(marks) do fs:Hide() end
end

function ns.MarkRewards()
	clear()
	waiting = false
	if not ns.db or ns.db.settings.rewardMarks == false then return end
	local list = ns.RewardMarks()
	if #list < 2 then return end
	for _, r in ipairs(list) do
		if r.value == nil then waiting = true end
		local b = button(r.i)
		if b and b.CreateFontString and r.value then
			local fs = marks[r.i]
			if not fs then
				fs = b:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
				fs:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", -4, 2)
				marks[r.i] = fs
			end
			fs:SetText((r.best and (GREEN .. "best · ") or GREY) .. ns.UI.PlainShort(r.value) ..
				(r.where == "AH" and " AH" or "") .. "|r")
			fs:Show()
		end
	end
	if waiting or said then return end
	for _, r in ipairs(list) do
		if r.best and ns.Print then
			said = true
			ns.Print(string.format("Rewards: %s sells for the most, %s (%s).", r.link or "?", ns.UI.PlainShort(r.value),
				r.where == "AH" and "auction house" or "vendor"))
		end
	end
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "QUEST_COMPLETE", "QUEST_FINISHED", "GET_ITEM_INFO_RECEIVED" }) do pcall(f.RegisterEvent, f, e) end
f:SetScript("OnEvent", function(_, event)
	if event == "QUEST_FINISHED" then clear(); waiting = false return end
	if event == "GET_ITEM_INFO_RECEIVED" and not waiting then return end   -- (it fires for every item the game loads)
	if event == "QUEST_COMPLETE" then said = false end
	if ns.db then pcall(ns.MarkRewards) end
end)
