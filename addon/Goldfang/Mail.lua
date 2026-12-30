-- What Goldfang does about your mail whether or not its panel is open: what's for the AH in your bags, what each mailbox
-- holds and what you've sent, written down. The panel at the mailbox is MailPanel.lua's.
local _, ns = ...

local POSTAGE = 30                 -- copper per mail
local MAX_ATTACH = ATTACHMENTS_MAX_SEND or 12
local secret = ns.Secret
local mailOpen = false
function ns.MailIsOpen() return mailOpen end

-- what in your bags is for the AH, to mail to your bank character (2026-11-25 in game, the owner: "Can also suggest
-- mailing anything for the ah to the bank alt?"): unbound, not grey, not a quest item, nothing you use (the companion's
-- "ns" flag) or craft with (the plan's reagents) or the plan already mails to an alt, priced, the AH netting more than a
-- vendor pays, and the stack worth the postage. { {bag, slot, item, count, net}, ... } (MAX_ATTACH of the best: one
-- mail), and their net in all
function ns.ForTheAH()
	local out, total = {}, 0
	if not (C_Container and C_Container.GetContainerNumSlots and ns.data and ns.data.items) then return out, 0 end
	local keep = ns.PlanMats()
	local me = ns.PlayerName and ns.PlayerName()
	local kept = ns.CraftKeep and ns.CraftKeep(me) or {}   -- (what the Post tab and the vendor panel keep)
	local ap = me and ns.data.plan and ns.data.plan.altPlans and ns.data.plan.altPlans[me]
	for _, x in ipairs(ap and ap.todo or {}) do if x.item then keep[x.item] = true end end
	-- ...and what your own profession climbs use: their steps' reagents and what their mats are made from (2026-12-14, the
	-- owner: "my warrior just auto-mailed my coarse stone to my bank and my bank is saying to send my stone back", the
	-- Coarse Stone his Blacksmithing climb grinds into stones)
	for _, pl in pairs(me and ns.data.plan and ns.data.plan.profPlans and ns.data.plan.profPlans[me] or {}) do
		for _, m in ipairs(pl.milestones or {}) do
			for _, st in ipairs(m.steps or {}) do
				for _, r in ipairs(st.reagents or {}) do keep[r.item] = true end
			end
			for _, x in ipairs(m.mats or {}) do
				keep[x.item] = true
				for _, way in ipairs({ x.own or {}, x.make or {} }) do
					for _, r in ipairs(way.recipes or {}) do
						for _, inp in ipairs(r.inputs or {}) do keep[inp.item] = true end
					end
				end
			end
		end
	end
	for bag = 0, NUM_BAG_SLOTS or 4 do
		for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
			local info = ns.BagSlot(bag, slot)   -- (kept for the moment: Common.lua)
			local id = info and info.itemID
			local it = id and ns.data.items[id]
			if it and it.p and not it.ns and not keep[id] and (kept[id] or 0) <= 0 and not ns.IsKept(id) and not (ns.QuestNeedsItem and ns.QuestNeedsItem(id)) and not info.isBound and (info.quality or 0) >= 1
					and not secret(info.isBound) and not secret(info.stackCount) and ns.PostVerdict(id) ~= "vendor" then
				local get = C_Item and C_Item.GetItemInfo
				local classID = get and select(12, get(id))
				local net = ns.AHNet(id, it.p)
				local count = info.stackCount or 1
				-- (a vendor's by the one rule the vendor panel goes by: it was "sell it" there and "mail it" here)
				if classID ~= 12 and net and not ns.VendorIsBest(id, it.p, count) and net * count >= POSTAGE then
					out[#out + 1] = { bag = bag, slot = slot, item = id, count = count, net = net * count }
				end
			end
		end
	end
	table.sort(out, function(a, b) return a.net > b.net end)
	while #out > MAX_ATTACH do table.remove(out) end
	for _, x in ipairs(out) do total = total + x.net end
	return out, math.floor(total)
end

-- ---------------------------------------------------------------- your mailboxes, kept right
-- what each of your characters' mailboxes holds (GoldfangDB.mailbox[name] = { t, items = { [id] = n }, sent = { { t,
-- items } } }): what the mailbox showed when it was last opened, and what was mailed to it since. The companion counts
-- a character's mail from this (wowgold.analytics.goldfang_mailboxes). 2026-12-14, the owner: the inventory addon's mail
-- record for his bank still listed 241 items, 210 Coarse Stone among them, after he'd opened its empty mailbox and
-- logged out ("we should still count mailbox, but figure out a way for it to be correct"): it adds what's sent and
-- never takes out what's collected
local ATTACH_IN, ATTACH_OUT = ATTACHMENTS_MAX_RECEIVE or 16, ATTACHMENTS_MAX_SEND or 12
local SENT_KEEP = 30 * 86400   -- (a mail's life in the game)
local function mailbook(name)
	ns.db.mailbox = ns.db.mailbox or {}
	local b = ns.db.mailbox[name]
	if not b then b = {}; ns.db.mailbox[name] = b end
	return b
end
local function snapMailbox()
	if not (GetInboxNumItems and GetInboxItem and ns.db) then return end
	local me = ns.PlayerName and ns.PlayerName()
	if not me then return end
	local items = {}
	for i = 1, GetInboxNumItems() or 0 do
		for a = 1, ATTACH_IN do
			local _, id, _, count = GetInboxItem(i, a)
			if type(id) == "number" and not secret(id) and not secret(count) then items[id] = (items[id] or 0) + (tonumber(count) or 1) end
		end
	end
	local b = mailbook(me)
	b.t, b.items, b.sent = time(), items, nil   -- (what was sent here before now is in it, or was taken)
end
local ownSend = false   -- (Goldfang's own send notes it first: the hook below skips it)
-- ...and what this character has mailed another since the companion read your save, so a letter it asked for is counted
-- however it was sent: GoldfangDB.letters = { { t, from, to, items = { [id] = n }, gold } }. (2026-12-24, the play review:
-- mailed by hand, "Mail Mageweave Cloth x14 to Tarn" was asked again, and again, till none were left)
local lastLetter
local function noteLetter(to, items, gold)
	local keep, read = {}, ns.ReadUntil()
	for _, x in ipairs(ns.db.letters or {}) do
		if (x.t or 0) > read and time() - x.t < SENT_KEEP then keep[#keep + 1] = x end
	end
	lastLetter = { t = time(), from = ns.PlayerName(), to = to, items = items, gold = gold }
	keep[#keep + 1] = lastLetter
	ns.db.letters = keep
end
local function letterFailed()
	for i, x in ipairs(ns.db.letters or {}) do
		if x == lastLetter and time() - x.t < 30 then table.remove(ns.db.letters, i); break end
	end
	lastLetter = nil
end
function ns.Mailed(to, item, from)   -- (item: its id, or "gold"; from: which of yours, this one unless said)
	local n, me, read = 0, from or ns.PlayerName(), nil
	for _, x in ipairs(ns.db and ns.db.letters or {}) do
		read = read or ns.ReadUntil()
		if x.from == me and x.to == to and (x.t or 0) > read then
			n = n + (item == "gold" and x.gold or item ~= "gold" and x.items and x.items[item] or 0)
		end
	end
	return n
end
local function noteSent(to)
	if not (to and GetSendMailItem and ns.db) then return end
	to = (tostring(to):gsub("%-.*$", ""))
	local items, any = {}, false
	for a = 1, ATTACH_OUT do
		local _, id, _, count = GetSendMailItem(a)
		if type(id) == "number" and not secret(id) and not secret(count) then items[id] = (items[id] or 0) + (tonumber(count) or 1); any = true end
	end
	local gold = GetSendMailMoney and GetSendMailMoney()
	gold = not secret(gold) and tonumber(gold) or 0
	if any or gold > 0 then noteLetter(to, items, gold > 0 and gold or nil) end
	if not any then return end
	local b = mailbook(to)
	local keep = {}
	for _, x in ipairs(b.sent or {}) do if time() - (x.t or 0) < SENT_KEEP then keep[#keep + 1] = x end end
	keep[#keep + 1] = { t = time(), items = items }
	b.sent = keep
end
-- (mail sent by hand, or by another addon: the game's own send, after it's called, while its attachments are still there)
if hooksecurefunc and SendMail then
	hooksecurefunc("SendMail", function(to) if not ownSend then pcall(noteSent, to) end end)
end
-- (Goldfang's own letter, its attachments and gold already in: noted, then sent, with no body)
function ns.MailSend(to, subject)
	pcall(noteSent, to)
	ownSend = true
	SendMail(to, subject, "")
	ownSend = false
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", "MAIL_INBOX_UPDATE",
	"MAIL_SEND_SUCCESS", "MAIL_FAILED", "UI_ERROR_MESSAGE", "BAG_UPDATE_DELAYED", "PLAYER_MONEY" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event, a1, a2)
	if not ns.db then return end
	local T = Enum and Enum.PlayerInteractionType
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" or event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		if not T or a1 ~= T.MailInfo then return end
		mailOpen = event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW"
		if mailOpen then
			if ns.db.settings.mailPanel ~= false then ns.MailShow() end
		elseif ns.MailClosed then ns.MailClosed() end
		return
	end
	if event == "MAIL_FAILED" then letterFailed() end
	if event == "MAIL_INBOX_UPDATE" and mailOpen then pcall(snapMailbox) end
	if ns.MailEvent then ns.MailEvent(event, a1, a2) end
end)
