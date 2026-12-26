-- Sales on the way and mail about to expire (2026-12-21, the rival research's build list #6: sold sounds and "sales
-- on the way" are in most of the AH rivals, and on Forever an auction's gold takes up to an hour to reach the mailbox).
-- When the game says an auction of yours sold: a coin sound, and the sale is kept as "on the way" (its value from your
-- listing) until it's in your mailbox or an hour has gone. At a mailbox, the mail that will expire soon (money or
-- items, under 3 days) is noted for that character; at login on any of your characters, the chat says which of them
-- has mail about to go. Today has a line for each.
local _, ns = ...

local ON_THE_WAY = 3600 + 600   -- (the game says up to an hour: kept a little past it)
local MAIL_LASTS = 30 * 86400   -- (the AH's mail)
local EXPIRE_SOON = 3 * 86400

-- "A buyer has been found for your auction of %s." -> a pattern (the game's own localized message)
local function pattern(fmt)
	if type(fmt) ~= "string" or not fmt:find("%%s") then return nil end
	local p = fmt:gsub("[%^%$%(%)%.%[%]%*%+%-%?]", "%%%0"):gsub("%%s", "(.+)")
	return "^" .. p .. "$"
end
local SOLD, SOLD_MAIL
local function patterns()
	SOLD = SOLD or pattern(ERR_AUCTION_SOLD_S or "A buyer has been found for your auction of %s.")
	SOLD_MAIL = SOLD_MAIL or pattern(AUCTION_SOLD_MAIL_SUBJECT or "Auction successful: %s")
end

-- a stack's mail names its count: "Auction successful: Copper Ore (11)"
local function plain(name) return name:match("^(.-) %(%d+%)$") or name end

local function itemID(name)
	local id = C_Item and C_Item.GetItemInfoInstant and C_Item.GetItemInfoInstant(name)
	if type(id) == "number" then return id end
	for i, n in ns.Rows(ns.data and ns.data.names) do if n == name then return i end end
end

-- what the sale brings, from your listing of it (its buyout, which is per item, less the 5% cut); nil when Goldfang
-- didn't see it posted. auctionID: which one, when the game says
local function saleValue(id, auctionID)
	if not ns.Auctions then return nil end
	local list = ns.Auctions()
	local best = auctionID and (list[auctionID] or list[-auctionID])   -- (Auctions.lua keeps a sold one under -ID)
	if not best and id then
		for _, a in pairs(list) do
			if type(a) == "table" and a.item == id and a.status == "active" and a.buyout and a.buyout > 0
				and (not best or a.buyout < best.buyout) then best = a end   -- (the cheapest of yours sells first)
		end
	end
	if not (best and best.buyout and best.buyout > 0) then return nil end
	return math.floor(best.buyout * (best.qty or 1) * (ns.AH_KEEP or 0.95))
end

local function way()
	if not ns.db then return nil end
	ns.db.onTheWay = ns.db.onTheWay or {}
	local key = ns.CharKey()
	ns.db.onTheWay[key] = ns.db.onTheWay[key] or {}
	return ns.db.onTheWay[key]
end

-- the sales still on the way for this character: { {name, value, t} }. One whose mail is in stays in the saved list,
-- marked with it (mail: when it came), till its time is up, so that mail isn't taken for another sale's
function ns.SalesOnTheWay()
	local list = way()
	if not list then return {} end
	local now, keep, out = time(), {}, {}
	for _, s in ipairs(list) do
		if now - (s.t or 0) < ON_THE_WAY then
			keep[#keep + 1] = s
			if not s.mail then out[#out + 1] = s end
		end
	end
	ns.db.onTheWay[ns.CharKey()] = keep
	return out
end

-- an auction sold: src "chat" (the line in chat) or "ah" (the AH's own notice, which names the auction). One sale can
-- send both, a moment apart: counted once
local function sale(name, src, auctionID)
	local list = way()
	if not list then return end
	name = plain(name)
	local now = time()
	for _, s in ipairs(list) do
		if s.name == name and s.src and s.src ~= src and now - s.t <= 3 then
			s.src = nil   -- (both seen)
			s.auction = s.auction or auctionID
			return
		end
	end
	local id = itemID(name)
	-- (a stack sold in parts: its whole value is on its first sale, so the next ones add none. 2026-12-22, the product review)
	local counted = false
	for _, s in ipairs(list) do counted = counted or (auctionID ~= nil and s.auction == auctionID) end
	list[#list + 1] = { name = name, item = id, value = not counted and saleValue(id, auctionID) or nil, t = now, src = src,
		auction = auctionID }
	if ns.db.settings.saleSound ~= false and PlaySound then
		pcall(PlaySound, (SOUNDKIT and SOUNDKIT.LOOT_WINDOW_COIN_SOUND) or 120)
	end
	if ns.RefreshTodaySoon then ns.RefreshTodaySoon() end
end

function ns.SaleMessage(msg)
	if (ns.Secret and ns.Secret(msg)) or type(msg) ~= "string" then return end
	patterns()
	local sold = SOLD and msg:match(SOLD)
	if sold then sale(sold, "chat") end
end

function ns.SaleNotice(kind, name, auctionID)
	local N = Enum and Enum.AuctionHouseNotification
	if not (N and N.AuctionSold) or kind ~= N.AuctionSold then return end
	if ns.Secret and (ns.Secret(name) or ns.Secret(auctionID)) then return end
	if type(name) == "string" and name ~= "" then sale(name, "ah", auctionID) end
end

-- the mailbox: its sale mails arrived (on the way no more), and the mail that will expire soon
local boxRead = false   -- (it had mail in it since you logged in: empty after that is emptied, not still loading)
function ns.NoteMailbox()
	if not (ns.db and GetInboxNumItems and GetInboxHeaderInfo) then return end
	patterns()
	local count = GetInboxNumItems() or 0
	if count > 0 then boxRead = true elseif not boxRead then return end
	local soonest, n, money, now, arrived = nil, 0, 0, time(), {}
	for i = 1, count do
		local _, _, _, subject, cash, cod, daysLeft, hasItem, _, _, _, canReply = GetInboxHeaderInfo(i)
		local name = not (ns.Secret and ns.Secret(subject)) and type(subject) == "string" and SOLD_MAIL and subject:match(SOLD_MAIL)
		-- (the AH's own mail can't be replied to: a player can send that subject too, as in Outcomes.lua)
		if name and not canReply and not (ns.Secret and ns.Secret(daysLeft)) then
			arrived[#arrived + 1] = { name = plain(name), at = daysLeft and math.min(now, now - MAIL_LASTS + daysLeft * 86400) or now }
		end
		local secretOne = ns.Secret and (ns.Secret(cash) or ns.Secret(daysLeft))
		if not secretOne and (cod or 0) == 0 and ((cash or 0) > 0 or hasItem) and daysLeft and daysLeft * 86400 < EXPIRE_SOON then
			local at = now + math.floor(daysLeft * 86400)
			n, money = n + 1, money + (cash or 0)
			soonest = soonest and math.min(soonest, at) or at
		end
	end
	ns.db.mailExpiry = ns.db.mailExpiry or {}
	ns.db.mailExpiry[ns.CharKey()] = soonest and { at = soonest, n = n, money = money } or nil
	-- (a sale whose mail is here isn't on the way any more: one sale for each mail, the oldest first, and only a mail that
	-- came after it sold. The mailbox says it changed many times a visit: a mail already matched stays that sale's)
	local list = ns.db.onTheWay and ns.db.onTheWay[ns.CharKey()]
	if not list then return end
	table.sort(arrived, function(a, b) return a.at < b.at end)
	local used = {}
	for _, m in ipairs(arrived) do
		local match
		for _, s in ipairs(list) do
			if s.name == m.name and s.mail and not used[s] and math.abs(s.mail - m.at) <= 90 then match = s break end
		end
		if not match then
			for _, s in ipairs(list) do
				if s.name == m.name and not s.mail and s.t <= m.at + 120 and (not match or s.t < match.t) then match = s end
			end
			if match then match.mail = math.floor(m.at) end
		end
		if match then used[match] = true end
	end
end

local function charName(key) return (type(key) == "string" and key:match("^(.-) %- ")) or key end

local function inWords(secs)
	if secs >= 86400 then
		local d = math.floor(secs / 86400 + 0.5)
		return d == 1 and "a day" or (d .. " days")
	end
	local h = math.floor(secs / 3600 + 0.5)
	return h <= 1 and "an hour" or (h .. " hours")
end

-- every character's mail about to expire: { {char, n, money, left} }, soonest first
function ns.MailExpiring()
	local out, now = {}, time()
	for key, e in pairs(ns.db and ns.db.mailExpiry or {}) do
		if type(e) == "table" and e.at > now and (not ns.SameRuleset or ns.SameRuleset(charName(key))) then
			out[#out + 1] = { char = charName(key), key = key, n = e.n or 1, money = e.money or 0, left = e.at - now }
		end
	end
	table.sort(out, function(a, b) return a.left < b.left end)
	return out
end

-- Today's lines: sales on the way here, and mail about to expire anywhere
function ns.SalesTodayRows()
	local rows = {}
	local w = ns.SalesOnTheWay()
	if #w > 0 then
		local total, known, names, times, shown = 0, 0, {}, {}, 0   -- (the same thing sold three times is one name, x3)
		for i, s in ipairs(w) do
			if s.value then total, known = total + s.value, known + 1 end
			if not times[s.name] and #names < 3 then names[#names + 1] = s.name end
			times[s.name] = (times[s.name] or 0) + 1
		end
		for i, n in ipairs(names) do
			shown = shown + times[n]
			if times[n] > 1 then names[i] = n .. " x" .. times[n] end
		end
		local last = w[#w].t + 3600
		local h, m = tonumber(date("%H", last)), date("%M", last)
		rows[#rows + 1] = { title = string.format("Sales on the way (%d)", #w), icon = "Interface\\Icons\\INV_Letter_15",
			sub = table.concat(names, ", ") .. (#w > shown and string.format(" and %d more", #w - shown) or "") ..
				string.format(" · in your mail by %d:%s %s", (h + 11) % 12 + 1, m, h < 12 and "AM" or "PM"),
			value = total > 0 and ns.UI.Coin(total, true) or nil,
			tip = "The auction house sends a sale's gold within an hour." ..
				" A stack sold in parts brings its gold in parts." ..
				(known < #w and " The value counts the sales Goldfang saw you post." or "") }
	end
	for _, e in ipairs(ns.MailExpiring()) do
		rows[#rows + 1] = { title = string.format("Mail expiring on %s", e.char), icon = "Interface\\Icons\\INV_Letter_03",
			sub = string.format("%d mail%s%s, the first in %s. Collect %s at a mailbox.", e.n, e.n == 1 and "" or "s",
				e.money > 0 and (" with " .. ns.UI.PlainShort(e.money)) or "", inWords(e.left), e.n == 1 and "it" or "them"),
			pill = e.left < 86400 and "soon" or nil, pillStyle = "warn" }
	end
	return rows
end

-- the chat at login: mail about to expire on any character (once a day each)
function ns.SayMailExpiring()
	if not ns.db or ns.db.settings.mailExpiry == false then return end
	ns.db.mailExpirySaid = ns.db.mailExpirySaid or {}
	local said, words, today = ns.db.mailExpirySaid, {}, date("%Y-%m-%d")
	for _, e in ipairs(ns.MailExpiring()) do
		if said[e.key] ~= today then
			said[e.key] = today
			words[#words + 1] = string.format("%s (%d mail%s%s, %s left)", e.char, e.n, e.n == 1 and "" or "s",
				e.money > 0 and (" with " .. ns.UI.PlainShort(e.money)) or "", inWords(e.left))
		end
	end
	if #words > 0 and ns.Print then
		ns.Print("mail about to expire: " .. table.concat(words, ", ") .. ". Mail that expires goes back to its sender, or is lost.")
	end
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_LOGIN", "CHAT_MSG_SYSTEM", "AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION", "MAIL_INBOX_UPDATE" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event, msg, text, auctionID)
	if not ns.db then return end
	if event == "CHAT_MSG_SYSTEM" then
		pcall(ns.SaleMessage, msg)
	elseif event == "AUCTION_HOUSE_SHOW_FORMATTED_NOTIFICATION" then
		pcall(ns.SaleNotice, msg, text, auctionID)
	elseif event == "MAIL_INBOX_UPDATE" then
		pcall(ns.NoteMailbox)
	else
		ns.Later("mailExpiringSay", 6, ns.SayMailExpiring)
	end
end)
