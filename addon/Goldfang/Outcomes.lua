-- Goldfang auction outcomes: how each of your auctions ended, read from your mailbox. Every auction ends in a
-- mail: "Auction successful: X" (with the gold), "Auction expired: X" or "Auction cancelled: X" (with the item back).
-- These mails arrive even for auctions that ended while you were offline, so this is the complete record.
-- Read-only: it lists the inbox headers when the mailbox opens; it never opens, takes or deletes mail.
-- The pipeline uses these to learn which items actually sell for you (ns.SellStats / ns.PostVerdict).
local _, ns = ...

local KEEP_SEEN = 40 * 86400   -- mail lasts 30 days

local function secret(v) return issecretvalue and issecretvalue(v) end

-- "Auction expired: %s" -> "^Auction expired: (.+)$" (the game's own localized subjects)
local function pattern(fmt)
	if type(fmt) ~= "string" or not fmt:find("%%s") then return nil end
	local p = fmt:gsub("[%^%$%(%)%.%[%]%*%+%-%?]", "%%%0"):gsub("%%s", "(.+)")
	return "^" .. p .. "$"
end

local PATTERNS
local function patterns()
	if not PATTERNS then
		PATTERNS = {}
		for result, global in pairs({ sold = "AUCTION_SOLD_MAIL_SUBJECT", expired = "AUCTION_EXPIRED_MAIL_SUBJECT",
			cancelled = "AUCTION_REMOVED_MAIL_SUBJECT" }) do
			local p = pattern(_G[global])
			if p then PATTERNS[result] = p end
		end
	end
	return PATTERNS
end

local byName
local function itemByName(itemName)
	if not byName then
		byName = {}
		for id, n in ns.Rows(ns.data and ns.data.names) do byName[n] = id end   -- (packed: ns.Rows)
	end
	if byName[itemName] then return byName[itemName] end
	local id = C_Item and C_Item.GetItemInfoInstant and C_Item.GetItemInfoInstant(itemName)
	return type(id) == "number" and id or nil
end

-- Mail has no ID, so a mail is known by its result, subject, money and the hour it expires (now + days left).
-- Identical mails (two stacks of Tin Ore expiring together) are counted, not merged: seen[key] = how many.
function ns.ScanMailOutcomes()
	if not (ns.db and GetInboxNumItems and GetInboxHeaderInfo) then return 0 end
	ns.db.outcomes = ns.db.outcomes or {}
	ns.db.outcomeSeen = ns.db.outcomeSeen or {}
	local seen, now, pats, counts, new = ns.db.outcomeSeen, time(), patterns(), {}, 0
	for i = 1, GetInboxNumItems() or 0 do
		local _, _, _, subject, money, _, daysLeft, _, _, _, _, canReply = GetInboxHeaderInfo(i)
		-- (only the auction house's own mail: it can't be replied to, and a sale's invoice is the seller's. 2026-12-02, the
		-- security review: any player could mail you "Auction successful: Arcanite Bar" with 1c in it, logged as a sale
		-- of yours at 1c and shared as one)
		local invType = GetInboxInvoiceInfo and GetInboxInvoiceInfo(i)
		local fromAH = canReply == false or invType == "seller" or invType == "seller_temp_invoice"
		if fromAH and type(subject) == "string" and not secret(subject) then
			for result, pat in pairs(pats) do
				local itemName = subject:match(pat)
				-- a sold mail with no money left is one whose gold you've just taken: it was logged (with its money)
				-- when it arrived, and it disappears in a moment. Logging it again counted every sale twice.
				if itemName and result == "sold" and not ((money or 0) > 0) then itemName = nil end
				if itemName then
					local base = result .. "|" .. subject .. "|" .. (money or 0) .. "|"
					local hour = math.floor((now + (daysLeft or 0) * 86400) / 3600)
					-- the same mail read a little later can land in the next hour: use the bucket we've already seen
					local key = base .. hour
					for _, h in ipairs({ hour, hour - 1, hour + 1 }) do
						if seen[base .. h] then key = base .. h; break end
					end
					counts[key] = (counts[key] or 0) + 1
					local prev = seen[key] and seen[key].n or 0
					if counts[key] > prev then
						local item, qty
						if result == "sold" then
							if GetInboxInvoiceInfo then
								local _, invName, _, _, _, _, _, _, _, _, count = GetInboxInvoiceInfo(i)
								item, qty = itemByName(invName or itemName), count
							end
							item = item or itemByName(itemName)
						elseif GetInboxItem then
							local _, id, _, count = GetInboxItem(i, 1)
							item, qty = (type(id) == "number" and id) or itemByName(itemName), count
						end
						table.insert(ns.db.outcomes, { t = now, c = ns.CharKey(), k = key .. "#" .. counts[key], i = item,
							q = qty or 1, r = result, m = (money and money > 0) and money or nil })
						if ns.ResaleNews then ns.ResaleNews(item, qty or 1, result, money) end
						seen[key] = { n = counts[key], t = now }
						new = new + 1
					end
					break
				end
			end
		end
	end
	for k, v in pairs(seen) do
		if now - (v.t or 0) > KEEP_SEEN then seen[k] = nil end
	end
	if new > 0 and ns.RefreshPlan then ns.RefreshPlan() end
	return new
end

local f = CreateFrame("Frame")
pcall(f.RegisterEvent, f, "MAIL_INBOX_UPDATE")
f:SetScript("OnEvent", function()
	if ns.db then ns.ScanMailOutcomes() end
end)


-- One chat line when something you bought to resell (a flip, snipe, reset or vendor flip in the last 14 days) sells
-- or expires: what it brought in against what you paid. The mail money includes the deposit coming back, so the
-- estimated deposit comes off it.
function ns.ResaleNews(item, qty, result, money)
	if not (item and ns.db and ns.db.purchases) then return end
	local paid, since = nil, time() - 14 * 86400
	for _, x in ipairs(ns.db.purchases) do
		if x.i == item and ns.IsResaleBuy(x.s) and (x.t or 0) >= since then paid = x.u end
	end
	if not paid then return end
	local name = ns.ItemName and ns.ItemName(item) or ("item " .. item)
	if result == "sold" and money and money > 0 then
		local dep = ns.Deposit and ns.Deposit(item, qty) or 0
		local net = money - dep
		local gain = net - paid * qty
		ns.Print(string.format("sold %s x%d for %s (you paid %s): %s%s%s|r", name, qty, ns.Money(net), ns.Money(paid * qty),
			gain >= 0 and "|cff5fbf5f+" or "|cffe06060-", ns.Money(math.abs(gain)), ""))
	elseif result == "expired" then
		ns.Print(string.format("%s x%d expired: it's back in your mail. Repost it from the AH panel's Post tab.", name, qty))
	end
end
