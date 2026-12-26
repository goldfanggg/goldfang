-- Goldfang mailbox panel (2026-11-15: the owner asked for mail collecting in the app): beside the mailbox,
-- one button, one mail per click:
--   * collect: the gold from one mail (auction sales first), or everything attached to one mail (COD mails are left)
--   * send: this character's errands from the plan (wowgold.alts): mats to the alt who crafts with them, spare gold to
--     your goal. Whole stacks from your bags, as the mailing addons send them.
-- One click = one mail; nothing runs on a timer. Opens with the mailbox (Settings: Mail panel).
local _, ns = ...

local GREY, WHITE = "|cff8d8b85", "|cffffffff"
local TITLE_H = 24
local POSTAGE = 30                 -- copper per mail
local MAX_ATTACH = ATTACHMENTS_MAX_SEND or 12

local secret = ns.Secret
local function name(id) return ns.ItemName and ns.ItemName(id) or ("item " .. tostring(id)) end

local panel, tasks, mailOpen, sending = nil, {}, false, nil

-- what the mail system calls a character: the full "Name Surname", as mailing addons use on Forever
-- (no first-name fallback: first names can repeat now there are surnames, so a first name alone could be a stranger)
local function recipient(full) return full end

local function pending() return C_Mail and C_Mail.IsCommandPending and C_Mail.IsCommandPending() end

-- the stacks of an item in your bags (not bound, none in `used`: what a letter above takes) that come nearest to qty:
-- {bag, slot, count}, their total, and what to split off which stack for exactly qty ({bag, slot, n}, nil: no need, or it
-- can't be). The biggest that fit first, then the smallest that covers the rest. (2026-12-23, the panel check: 6
-- Stranglekelp for a craft took all 30, the 24 the Post tab had up for sale with them)
local function stacks(itemID, qty, used)
	local all, out, total = {}, {}, 0
	for bag = 0, NUM_BAG_SLOTS or 4 do
		for slot = 1, (C_Container.GetContainerNumSlots(bag) or 0) do
			local info = C_Container.GetContainerItemInfo(bag, slot)
			if info and info.itemID == itemID and not info.isBound and not info.isLocked and not used[bag * 1000 + slot] then
				all[#all + 1] = { bag = bag, slot = slot, count = info.stackCount or 1 }
			end
		end
	end
	table.sort(all, function(a, b)
		if a.count ~= b.count then return a.count > b.count end
		return a.bag * 1000 + a.slot < b.bag * 1000 + b.slot
	end)
	local over
	for _, s in ipairs(all) do
		if #out >= MAX_ATTACH or total >= qty then break end
		if s.count <= qty - total then out[#out + 1], total = s, total + s.count else over = s end   -- (over: the smallest too big)
	end
	local split
	if total < qty and over and #out < MAX_ATTACH then
		split = { bag = over.bag, slot = over.slot, n = qty - total }
		out[#out + 1], total = over, total + over.count
	end
	return out, total, split
end

-- an empty slot of an ordinary bag, for a stack split off
local function freeSlot()
	if not (C_Container.SplitContainerItem and C_Container.GetContainerNumFreeSlots) then return nil end
	for bag = 0, NUM_BAG_SLOTS or 4 do
		local n, family = C_Container.GetContainerNumFreeSlots(bag)
		if type(n) == "number" and not secret(n) and n > 0 and (family == nil or family == 0) then
			for slot = 1, C_Container.GetContainerNumSlots(bag) or 0 do
				if not C_Container.GetContainerItemInfo(bag, slot) then return bag, slot end
			end
		end
	end
end
local splitOnce = {}   -- (this visit: one try a letter; if the game wouldn't, whole stacks go as before)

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
			if it and it.p and not it.ns and not keep[id] and (kept[id] or 0) <= 0 and not (ns.QuestNeedsItem and ns.QuestNeedsItem(id)) and not info.isBound and (info.quality or 0) >= 1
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

local function build()
	tasks = {}
	if not mailOpen then return end
	-- collect: one mail each
	local n = GetInboxNumItems and GetInboxNumItems() or 0
	local money, items = {}, {}
	for i = 1, n do
		local _, _, sender, subject, cash, cod, _, hasItem = GetInboxHeaderInfo(i)
		if not secret(cash) and not secret(cod) and (cod or 0) == 0 then
			if (cash or 0) > 0 then
				money[#money + 1] = { kind = "money", index = i, value = cash, subject = subject, sender = sender }
			elseif hasItem then
				items[#items + 1] = { kind = "items", index = i, subject = subject, sender = sender, count = type(hasItem) == "number" and hasItem or 1 }
			end
		end
	end
	for _, t in ipairs(money) do tasks[#tasks + 1] = t end
	for _, t in ipairs(items) do tasks[#tasks + 1] = t end
	-- send: this character's errands for the others
	local me = ns.PlayerName()
	local done, used, firstTo = ns.db and ns.db.mailed or {}, {}, {}   -- (used: the slots a letter above takes; firstTo: whose)
	for _, x0 in ipairs(ns.ErrandsOf(me)) do
		local now = ns.AltErrandNow(x0)
		local x = now or x0   -- (what the Gold page says)
		local key = "alt:" .. x.kind .. ":" .. tostring(x.item or 0) .. ":" .. (x.to or "")
		-- (2026-11-27: never to another ruleset's character: the game refuses that mail, ns.Ruleset)
		if now and (x.kind == "mail" or x.kind == "gold") and x.to and x.to ~= me and ns.CanMail(x.to)   -- (ruleset and side)
				and not (done[key] and time() - done[key] < 86400) then
			if x.kind == "mail" then
				local st, have, split = stacks(x.item, x.qty or 1, used)
				for _, s in ipairs(st) do used[s.bag * 1000 + s.slot] = true end
				if splitOnce[key] or not (split and freeSlot()) then split = nil end
				tasks[#tasks + 1] = { kind = "send", key = key, to = x.to, item = x.item, qty = x.qty or 1, stacks = st, have = have, sub = x.sub,
					split = split, after = have == 0 and firstTo[x.item] or nil }
				if have > 0 then firstTo[x.item] = firstTo[x.item] or x.to end
			else
				tasks[#tasks + 1] = { kind = "gold", key = key, to = x.to, value = x.value or 0, sub = x.sub, keep = x.keep or 0 }
			end
		end
	end
	-- ...and what's for the AH to your bank character, one mail (ns.ForTheAH)
	local bank = ns.BankCharacter and ns.BankCharacter()
	if bank then
		local st, net = ns.ForTheAH()
		if #st > 0 then tasks[#tasks + 1] = { kind = "bank", key = "bank:" .. bank, to = bank, stacks = st, net = net } end
	end
end

local function label(t)
	if not t then return nil end
	if t.kind == "money" then return "Take " .. ns.UI.Plain(ns.Money(t.value)) .. ": " .. (t.subject or "mail") end
	if t.kind == "items" then return "Take the items: " .. (t.subject or "mail") end
	if t.kind == "gold" then
		local give = math.min(t.value, GetMoney() - POSTAGE - (t.keep or 0))   -- keeps what the plan said stays here
		return give > 0 and ("Mail " .. ns.UI.Plain(ns.Money(give)) .. " to " .. t.to) or nil
	end
	if t.kind == "bank" then
		return string.format("Mail %d AH item%s to %s (~%s)", #t.stacks, #t.stacks == 1 and "" or "s", t.to, ns.UI.Plain(ns.Money(t.net)))
	end
	if t.have == 0 then return nil end
	if t.split then return string.format("Split off %s x%d to mail", name(t.item), t.split.n) end
	return string.format("Mail %s x%d to %s", name(t.item), math.min(t.have, 999), t.to)
end

local function first()
	for _, t in ipairs(tasks) do
		if label(t) then return t end
	end
end

-- pick: a row's own task (its click: that one, whatever's above it; 2026-12-09, the owner: "if i want to send the cash
-- to the bank char like in this list, I'd need to loot all the items in the mailbox first ... I think being able to
-- click the line should perform that one"). Else the first that can be done, as the big button does.
function ns.MailClick(pick)
	local t = pick or first()
	if not (t and mailOpen) or sending then return end
	if pick then   -- (still on the list, and doable: the list is worked out again as the mailbox changes)
		local still = false
		for _, x in ipairs(tasks) do if x == pick then still = true; break end end
		if not (still and label(pick)) then build(); ns.RefreshMail(); return end
	end
	if pending() then
		panel.noteText = "The mailbox is still busy with the last one: click again in a moment."
		ns.RefreshMail()
		return
	end
	if t.kind == "money" or t.kind == "items" then
		-- the list can be a mail behind (taking one moves the rest up): check it's still the same mail, and never COD
		local _, _, sender, subject, cash, cod = GetInboxHeaderInfo(t.index)
		if sender ~= t.sender or subject ~= t.subject or secret(cod) or (cod or 0) > 0 then
			build()
			ns.RefreshMail()
			return
		end
	end
	if t.split then   -- (this click splits it, the next one mails it)
		splitOnce[t.key] = true
		local s, bag, slot = t.split, freeSlot()
		local c = C_Container.GetContainerItemInfo(s.bag, s.slot)
		if bag and c and c.itemID == t.item and not c.isLocked and (c.stackCount or 1) > s.n then
			if ClearCursor then ClearCursor() end
			C_Container.SplitContainerItem(s.bag, s.slot, s.n)
			C_Container.PickupContainerItem(bag, slot)
		end
		build()
	elseif t.kind == "money" then
		TakeInboxMoney(t.index)
	elseif t.kind == "items" then
		if AutoLootMailItem then AutoLootMailItem(t.index) else TakeInboxItem(t.index, 1) end   -- the rest on the next click
	else
		-- (on the Inbox: the mailbox's own Send Mail tab, as if you'd clicked it, then on; 2026-11-29, the owner: "is it
		-- possible to swap to the correct tab when I press mail?")
		if SendMailFrame and SendMailFrame.IsShown and not SendMailFrame:IsShown() then
			local tab = _G.MailFrameTab2
			if tab and tab.Click then pcall(tab.Click, tab) end
		end
		if SendMailFrame and SendMailFrame.IsShown and not SendMailFrame:IsShown() then
			ns.Print("open the Send Mail tab of the mailbox, then click again")
			return
		end
		-- (each stack still what it was when the list was made: a bag sort or a loot since could have moved another item
		-- into its slot; 2026-11-29, the security pass)
		for _, s in ipairs(t.stacks or {}) do
			local want = s.item or t.item
			local c = C_Container.GetContainerItemInfo and C_Container.GetContainerItemInfo(s.bag, s.slot)
			if want and not (c and c.itemID == want) then
				ns.Print("your bags changed since this was worked out: try again")
				if ns.MailRefresh then ns.MailRefresh() end
				return
			end
		end
		ClearSendMail()
		local subject
		if t.kind == "send" then
			for _, s in ipairs(t.stacks) do
				C_Container.PickupContainerItem(s.bag, s.slot)
				ClickSendMailItemButton()
			end
			subject = string.format("%s x%d", name(t.item), t.have)
			SetSendMailMoney(0)
		elseif t.kind == "bank" then
			for _, s in ipairs(t.stacks) do
				C_Container.PickupContainerItem(s.bag, s.slot)
				ClickSendMailItemButton()
			end
			subject = string.format("For the AH: %d item%s", #t.stacks, #t.stacks == 1 and "" or "s")
			SetSendMailMoney(0)
		else
			local give = math.min(t.value, GetMoney() - POSTAGE - (t.keep or 0))   -- keeps what the plan said stays here
			SetSendMailMoney(give)
			subject = "Gold: " .. ns.UI.Plain(t.sub or "from Goldfang")
		end
		SetSendMailCOD(0)
		local s = { task = t, to = recipient(t.to) }
		sending = s
		-- (no body: a mail with text is kept as a letter once its items are taken, so each had to be deleted by hand;
		-- 2026-12-07 in game, the owner: "when you add the text to the mail I have to delete each mail one by one")
		pcall(noteSent, s.to)
		ownSend = true
		SendMail(s.to, subject, "")
		ownSend = false
		C_Timer.After(10, function()   -- no answer at all (the server dropped it): don't stay on "Sending..."
			if sending == s then
				sending = nil
				if panel then panel.noteText = "No answer from the mailbox: check your sent mail, then try again." end
				ns.RefreshMail()
			end
		end)
	end
	ns.RefreshMail()
end

-- Take all (2026-11-15: "a take all or take just gold option"): one click starts a run that takes one mail after
-- another, each once the mailbox has finished the last (the mailbox takes one at a time). "gold" takes only
-- the money; "all" also the items. COD mail is never touched. It stops when nothing's left, your bags are full, the
-- mailbox closes, or you click again.
local run
local RUN_MAX = 100
local inboxSeq = 0   -- (MAIL_INBOX_UPDATEs seen: a take is judged only once the inbox has come back after it)
local RUN_WAIT = 3   -- (seconds: no inbox update after a take, judged anyway)
local function finishRun(why)
	if not run then return end
	local r = run
	run = nil
	if panel then
		panel.noteText = string.format("Took %d mail%s%s%s.", r.taken, r.taken == 1 and "" or "s",
			r.money > 0 and (" (" .. ns.UI.Plain(ns.Money(r.money)) .. ")") or "", why and (": " .. why) or "")
	end
	build()
	ns.RefreshMail()
end

local nextTake
-- (no inbox update a few seconds after a take: judged as it is, and on to the next)
local function waitInbox()
	local r, seq = run, inboxSeq
	if not (C_Timer and C_Timer.After) then return end
	C_Timer.After(RUN_WAIT, function()
		if run == r and r.atSeq == seq and inboxSeq == seq then
			inboxSeq = inboxSeq + 1
			nextTake()
		end
	end)
end

nextTake = function()
	if not run then return end
	if not mailOpen then run = nil; return end
	if pending() then return end   -- the mailbox's next event brings us back here
	if run.taken >= RUN_MAX then return finishRun("stopped after " .. RUN_MAX) end
	if run.atSeq and run.atSeq == inboxSeq then return end   -- (the money or the bags first: the inbox's update brings us back)
	-- a mail that won't come out is passed over after two tries; mails alike (sender, subject and amount) are told
	-- apart by how many there are: a try that left as many of them as before failed, one that left fewer worked.
	-- (2026-12-15 in game, the owner: "Take all gold doesn't take all gold": five "Auction successful: Golden Rod" at
	-- 26s 64c were one mail to it, tried twice, and the other three left)
	local n, heads = {}, {}
	for i = 1, GetInboxNumItems() or 0 do
		local _, _, sender, subject, cash, cod, _, hasItem = GetInboxHeaderInfo(i)
		local key = tostring(sender) .. "|" .. tostring(subject) .. "|" .. tostring(cash)
		heads[i] = { key = key, cash = cash, cod = cod, hasItem = hasItem }
		n[key] = (n[key] or 0) + 1
	end
	for k, before in pairs(run.left) do
		if (n[k] or 0) >= before then run.fails[k] = (run.fails[k] or 0) + 1 else run.fails[k] = 0 end
		run.left[k] = nil
	end
	for i, h in ipairs(heads) do
		local cash, cod, key = h.cash, h.cod, h.key
		if not secret(cod) and not secret(cash) and (cod or 0) == 0 and (run.fails[key] or 0) < 2 then
			if (cash or 0) > 0 then
				run.left[key] = n[key]
				run.taken, run.money = run.taken + 1, run.money + cash
				run.atSeq = inboxSeq
				TakeInboxMoney(i)
				waitInbox()
				return
			elseif run.mode == "all" and h.hasItem then
				run.left[key] = n[key]
				run.taken = run.taken + 1
				run.atSeq = inboxSeq
				if AutoLootMailItem then AutoLootMailItem(i) else TakeInboxItem(i, 1) end
				waitInbox()
				return
			end
		end
	end
	finishRun()   -- nothing left to take
end

function ns.MailTakeAll(mode)
	if run then return finishRun("stopped") end
	if not mailOpen or sending then return end
	run = { mode = mode, taken = 0, money = 0, left = {}, fails = {} }
	if panel then panel.noteText = mode == "gold" and "Taking the gold..." or "Taking everything..." end
	nextTake()
	ns.RefreshMail()
end

local function rows()
	local items = {}
	for i, t in ipairs(tasks) do
		if i > 30 then break end
		local can = label(t) ~= nil
		if t.kind == "money" then
			items[#items + 1] = { title = t.subject or "Mail", sub = "From " .. (t.sender or "?"), value = ns.UI.Coin(t.value, true),
				pill = "collect", pillStyle = "good", icon = "Interface\\Icons\\INV_Misc_Coin_01" }
		elseif t.kind == "items" then
			items[#items + 1] = { title = t.subject or "Mail", sub = "From " .. (t.sender or "?"), pill = "collect", pillStyle = "info",
				icon = "Interface\\Icons\\INV_Letter_15" }
		elseif t.kind == "gold" then
			items[#items + 1] = { title = "Gold to " .. t.to, sub = t.sub, value = ns.UI.Coin(t.value, true), pill = "send", pillStyle = "warn",
				icon = "Interface\\Icons\\INV_Misc_Coin_01", dim = not can }
		elseif t.kind == "bank" then   -- (what's for the AH, to your bank character: ns.ForTheAH)
			local names = {}
			for _, x in ipairs(t.stacks) do names[#names + 1] = string.format("%s x%d", name(x.item), x.count) end
			items[#items + 1] = { title = string.format("For the AH, to %s", t.to), sub = table.concat(names, ", "),
				value = ns.UI.Coin(t.net, true), pill = "send", pillStyle = "warn", icon = "Interface\\Icons\\INV_Letter_15" }
		else
			local sub = t.sub or ""
			if t.after then sub = "Yours go to " .. t.after .. " first" .. (sub ~= "" and (" · " .. sub) or "")
			elseif t.have == 0 then sub = "None in your bags" .. (sub ~= "" and (" · " .. sub) or "")
			elseif t.split then sub = string.format("Splits off the %d it needs, the rest of the stack stays", t.split.n) .. (sub ~= "" and (" · " .. sub) or "")
			elseif t.have > t.qty then sub = string.format("Sends %d (whole stacks; %d needed)", t.have, t.qty) .. (sub ~= "" and (" · " .. sub) or "")
			elseif t.have < t.qty then sub = string.format("Only %d of %d in your bags", t.have, t.qty) .. (sub ~= "" and (" · " .. sub) or "") end
			items[#items + 1] = { item = t.item, title = string.format("%s x%d to %s", name(t.item), t.qty, t.to), sub = sub,
				pill = t.have == 0 and "not in bags" or "send", pillStyle = t.have == 0 and "mute" or "warn", dim = not can, showItem = true }
		end
	end
	-- (each row: a click does that one, one mailbox action, as the big button would)
	for i, t in ipairs(tasks) do
		local r = items[i]
		if i > 30 or not r then break end
		if label(t) then
			r.click = (t.kind == "money" or t.kind == "items") and "Click: take this one now." or "Click: send this one now."
			r.onClick = function() ns.MailClick(t) end
		end
	end
	if #items == 0 then items[1] = { text = "Nothing to collect or send." } end
	return items
end

local function Build()
	local UI = ns.UI
	panel = CreateFrame("Frame", "GoldfangMailFrame", UIParent, "BackdropTemplate")
	panel:SetSize(360, 320)
	panel:SetFrameStrata("HIGH")
	panel:SetClampedToScreen(true)
	panel:SetMovable(true)
	panel:EnableMouse(true)
	UI.Flat(panel)
	-- (the big "g" over its corner, as every Goldfang window: 2026-11-27, the owner)
	local bar = UI.TitleBar(panel, "Goldfang Mail", nil, true)
	local close = UI.TextButton(bar, "x", function() panel:Hide() end)
	close:SetPoint("RIGHT", -2, 0)
	local action = UI.ActionButton(panel, function() ns.MailClick() end)
	action:SetPoint("TOPLEFT", 10, -(TITLE_H + 10))
	action:SetPoint("TOPRIGHT", -10, -(TITLE_H + 10))
	panel.action = action
	local gold = UI.TextButton(panel, "Take all gold", function() ns.MailTakeAll("gold") end)
	gold:SetPoint("TOPLEFT", action, "BOTTOMLEFT", -4, -4)
	local all = UI.TextButton(panel, "Take everything", function() ns.MailTakeAll("all") end)
	all:SetPoint("LEFT", gold, "RIGHT", 8, 0)
	panel.takeGold, panel.takeAll = gold, all
	local note = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	note:SetPoint("TOPLEFT", gold, "BOTTOMLEFT", 6, -6)
	note:SetPoint("RIGHT", -10, 0)
	note:SetJustifyH("LEFT")
	note:SetTextColor(0.6, 0.6, 0.58)
	panel.note = note
	local scroll, child = UI.ScrollArea(panel)
	panel.scroll = scroll
	scroll:SetPoint("TOPLEFT", note, "BOTTOMLEFT", -2, -6)
	scroll:SetPoint("BOTTOMRIGHT", -1, 6)
	panel.child, panel.rows = child, UI.List(child)
	panel:Hide()
end

function ns.RefreshMail()
	if not panel or not panel:IsShown() then return end
	local t = first()
	-- (with letters listed whose goods are in the bank, "Nothing to collect or send" over them: 2026-12-23)
	local away = false
	for _, x in ipairs(tasks) do away = away or x.have == 0 end
	panel.actionText = sending and "Sending..." or label(t) or (away and "Not in your bags yet: get it from the bank" or "Nothing to collect or send")
	panel.action:SetText(panel.actionText)
	panel.action:SetUsable(t ~= nil and mailOpen and not sending and not run)
	if panel.takeGold.SetLabel then
		panel.takeGold:SetLabel(run and run.mode == "gold" and "Stop" or "Take all gold")
		panel.takeAll:SetLabel(run and run.mode == "all" and "Stop" or "Take everything")
	end
	panel.note:SetText(panel.noteText or "One mail per click. Sold auctions first, then items, then what your other characters need.")
	panel.scroll:FitChild(349)
	panel.rows:Set(rows())
end

local function show()
	if not panel then Build() end
	splitOnce = {}
	build()
	panel:ClearAllPoints()
	if MailFrame and MailFrame:IsShown() then
		panel:SetPoint("TOPLEFT", MailFrame, "TOPRIGHT", 4, 0)
	else
		panel:SetPoint("LEFT", UIParent, "CENTER", 120, 60)
	end
	panel:Show()
	ns.RefreshMail()
end

local ERROR_WAIT = 2   -- (seconds an error waits for the mailbox's own answer to a send)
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
		mailOpen, sending, run = event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", nil, nil
		if mailOpen then
			if ns.db.settings.mailPanel ~= false then show() end
		elseif panel then
			tasks = {}
			panel:Hide()
		end
		return
	end
	if event == "MAIL_FAILED" then letterFailed() end
	if event == "MAIL_INBOX_UPDATE" then inboxSeq = inboxSeq + 1 end
	if event == "MAIL_INBOX_UPDATE" and mailOpen then pcall(snapMailbox) end
	if run then
		if event == "UI_ERROR_MESSAGE" and type(a2) == "string" and (a2 == ERR_INV_FULL or a2 == ERR_BAG_FULL) then
			finishRun("your bags are full")
		elseif event == "MAIL_INBOX_UPDATE" or event == "BAG_UPDATE_DELAYED" or event == "PLAYER_MONEY" then
			nextTake()
		end
		if panel and panel:IsShown() then build(); ns.RefreshMail() end
		return
	end
	if panel and panel.noteText and panel.noteText:find("still busy", 1, true) and not pending() then panel.noteText = nil end
	if event == "MAIL_SEND_SUCCESS" and sending then
		local t = sending.task
		ns.db.mailed = ns.db.mailed or {}
		ns.db.mailed[t.key] = time()
		if ns.SkipStep then ns.SkipStep(t.key) end   -- the Today step for it is done
		panel.noteText = "Sent to " .. sending.to .. "."
		sending = nil
	elseif event == "MAIL_FAILED" and sending then
		panel.noteText = "Not sent to " .. sending.to .. "."
		sending = nil
	elseif event == "UI_ERROR_MESSAGE" and sending and not sending.err then
		-- (any red error lands here, "You are too far away" from another addon too: only a send with no answer in
		-- ERROR_WAIT after it wasn't sent. Before 2026-12-22 a mail that did go was offered again, gold and all)
		local s = sending
		s.err = type(a2) == "string" and not (ns.Secret and ns.Secret(a2)) and (": " .. a2) or ""
		C_Timer.After(ERROR_WAIT, function()
			if sending ~= s then return end
			sending = nil
			if panel then panel.noteText = "Not sent" .. s.err .. "." end
			ns.RefreshMail()
		end)
	end
	if mailOpen and panel and panel:IsShown() then
		build()
		ns.RefreshMail()
	end
end)
