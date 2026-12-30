-- Goldfang AH price scan (release plan section 6, 2026-11-15; the owner chose "full dump, else timer"): every item's
-- cheapest price and how many are listed, saved for the price tooltips, the post floor and the pipeline's own price
-- history (not Battle.net API data, so it can be kept past 30 days, and it works with no PC companion at all).
--   * C_AuctionHouse.ReplicateItems where the client has it: the whole AH in one call (the game allows it every
--     15 minutes), read when REPLICATE_ITEM_LIST_UPDATE says it's ready;
--   * else the browse the Snipe tab uses (every item's cheapest listing), and its next pages on a timer, PAGE_GAP
--     seconds apart, until the AH says it's all there. It stops when you close the AH.
-- One click starts it. It reads prices only: it never buys, bids or posts.
local _, ns = ...

local GREY, GREEN = "|cff8d8b85", "|cff5fbf5f"
local PAGE_GAP = 2            -- seconds between browse pages (the Snipe auto-scan's pace)
local PAGE_WAIT = 45          -- a page the AH hasn't answered in this long: the scan ends with what it has (the 2026-12-08
                              -- review: an unanswered page left it on "Scanning: first page..." for good)
local REPLICATE_EVERY = 15 * 60
local KEEP_SCANS = 4          -- saved scans (each ~5,000 items as one string); older ones go (the companion reads them
                               -- hourly into its history: 12 were ~530 KB of saved data, 2026-11-29 memory pass)
local scan = nil              -- { mode, t, n, rows = {[item] = {min, qty}}, done, total/read (dump), pages (browse) }

-- tell the AH panel how it's going (2026-11-27, the owner: "how do I know when it's done? Can we have some progress
-- feedback?"): the Scan prices button shows it while it runs
local function progress() if ns.OnScanProgress then ns.OnScanProgress() end end

local secret = ns.Secret
local function AH() return C_AuctionHouse end
function ns.ScanCanReplicate() return AH() and AH().ReplicateItems and AH().GetNumReplicateItems and AH().GetReplicateItemInfo and true or false end

local function add(item, unit, qty)
	if not item or not unit or unit <= 0 or secret(item) or secret(unit) then return end
	local r = scan.rows[item]
	if not r then
		r = { min = unit, qty = 0 }
		scan.rows[item] = r
		scan.n = scan.n + 1
	elseif unit < r.min then
		r.min = unit
	end
	r.qty = r.qty + (qty or 1)
	local w = scan.want and scan.want[item]   -- (each listing of what the Buy tab would check: finish)
	if w then w[#w + 1] = { unit, qty or 1 } end
end

-- the finished scan: live prices for everything seen, and one compact row per scan ("item:min:qty;..."). FINISH_BATCH
-- items a frame (the 2026-12-08 speed check: all ~9,000 of a busy auction house at once was an 11 ms frame); the
-- scan's rows let go once saved
local FINISH_BATCH = 1500
local function finish(stopped, why)
	if not (scan and ns.db) or scan.finishing then return end
	local this = scan
	this.finishing = true
	local items, parts, i = {}, {}, 0
	for item in pairs(this.rows) do items[#items + 1] = item end
	local function step()
		local to = math.min(#items, i + FINISH_BATCH)
		for j = i + 1, to do
			local item = items[j]
			local r = this.rows[item]
			local min = math.max(1, math.floor(r.min))   -- (a stack at under a copper each: a price of 0 is none)
			ns.SetLive(item, min, this.t, r.qty)
			parts[#parts + 1] = item .. ":" .. min .. ":" .. r.qty
		end
		i = to
		if i < #items then
			C_Timer.After(0, step)
			return
		end
		this.done, this.rows = true, {}
		-- (the whole AH, every listing: that's the Buy tab's price check done too. The browse only has the cheapest of each)
		if this.want and not stopped then
			for item, levels in pairs(this.want) do ns.CheckSave(item, levels) end
			this.want = nil
			ns.AHInvalidate("buy")
		end
		ns.db.scans = ns.db.scans or {}
		-- (r: the ruleset whose auction house it was, when not Normal; 2026-11-27, each ruleset has its own)
		local rs = ns.HouseKey()
		table.insert(ns.db.scans, { t = this.t, mode = this.mode, n = this.n, d = table.concat(parts, ";"),
			r = rs ~= "Normal" and rs or nil })
		while #ns.db.scans > KEEP_SCANS do table.remove(ns.db.scans, 1) end
		ns.db.lastScan = { t = this.t, mode = this.mode, n = this.n, r = rs ~= "Normal" and rs or nil }
		if ns.Print then
			ns.Print(stopped and string.format("AH scan stopped (%s): kept the %d items it had priced. Scan again for the rest.",
					why or "auction house closed", this.n)
				or string.format("AH scan done: %d items priced (%s). %s", this.n,
					this.mode == "dump" and "whole-market scan" or "browse",
					-- (no companion: what the scan did for you, not where it goes. 2026-12-15, the addon-only review)
					(ns.HasCompanion and ns.HasCompanion()) and "/reload or log out to save it for the companion."
						or "Your tooltips, bag worth and the AH panel now use your own realm's prices."))
		end
		progress()
	end
	step()
end

-- the dump, DUMP_BATCH rows a frame (2026-11-15 review: all at once froze the client on a busy realm)
local DUMP_BATCH, DUMP_WAIT = 1000, 30
local function readDump(from)
	local A = AH()
	local total = A.GetNumReplicateItems() or 0
	scan.total = total
	local to = math.min(total - 1, from + DUMP_BATCH - 1)
	local me = UnitName and UnitName("player")
	for i = from, to do
		-- name, texture, count, quality, usable, level, levelType, minBid, minIncrement, buyout, bid, highBidder,
		-- bidderFullName, owner, ownerFullName, saleStatus, itemID, hasAllInfo
		local _, _, count, _, _, _, _, _, _, buyout, _, _, _, owner, _, _, itemID = A.GetReplicateItemInfo(i)
		-- (never your own listings, as the browse leaves them out: the Post tab would undercut you)
		if owner and (secret(owner) or owner ~= me) then owner = nil end
		if not owner and itemID and buyout and buyout > 0 and count and count > 0 then add(itemID, buyout / count, count) end
	end
	scan.read = to + 1
	if to >= total - 1 then
		finish()
	else
		progress()
		C_Timer.After(0, function() if scan and not scan.done then readDump(to + 1) end end)
	end
end

local startBrowse

-- a browse page asked for: if no answer comes in PAGE_WAIT, the scan ends with what it has (only this scan, this page)
local function armPage()
	local this, page = scan, scan.pages or 0
	C_Timer.After(PAGE_WAIT, function()
		if scan == this and not this.done and this.pending and (this.pages or 0) == page then
			this.pending = false
			if this.n > 0 then
				finish(true, "the auction house stopped answering")
			else   -- (nothing read: no empty scan saved)
				this.done = true
				if ns.Print then ns.Print("AH scan: the auction house didn't answer. Try Scan prices again in a minute.") end
				progress()
			end
		end
	end)
end

-- browse pages: only the ones this scan asked for (one request out at a time), not Snipe's pages or your own searches
local function onBrowse(results)
	if not scan.pending then return end
	scan.pending = false
	scan.pages = (scan.pages or 0) + 1
	for _, r in ipairs(results or {}) do
		local id = r.itemKey and r.itemKey.itemID
		if id and not r.containsOwnerItem then add(id, r.minPrice, r.totalQuantity) end
	end
	local A = AH()
	local full = A.HasFullBrowseResults and A.HasFullBrowseResults()
	if full or not A.RequestMoreBrowseResults then
		finish()
	else
		progress()
		C_Timer.After(PAGE_GAP, function()
			if scan and not scan.done and not scan.pending and ns.AHIsOpen and ns.AHIsOpen() then
				scan.pending = true
				A.RequestMoreBrowseResults()
				armPage()
			end
		end)
	end
end

-- start a scan: the full dump when the client has it and it's been 15 minutes, else the paged browse
function ns.ScanStart()
	if not (ns.AHIsOpen and ns.AHIsOpen()) then return false, "open the auction house first" end
	if scan and not scan.done then return false, "a scan is already running" end
	if ns.SnipeAutoOn and ns.SnipeAutoOn() then return false, "stop Snipe's auto-scan first (both page through the AH)" end
	local A = AH()
	scan = { t = time(), n = 0, rows = {} }
	local last = ns.db and ns.db.lastDump or 0
	if ns.ScanCanReplicate() and time() - last >= REPLICATE_EVERY then
		scan.mode, scan.want = "dump", {}
		for _, x in ipairs(ns.CheckTodo()) do scan.want[x.item] = {} end
		if ns.db then ns.db.lastDump = time() end
		A.ReplicateItems()
		local this = scan
		C_Timer.After(DUMP_WAIT, function()   -- no dump came (the server may ignore it): browse instead
			if scan == this and not this.done and this.mode == "dump" and this.n == 0 then
				if ns.Print then ns.Print("AH scan: the whole-AH read didn't come, so it's browsing page by page instead (a few minutes; keep the AH open).") end
				startBrowse()
			end
		end)
		progress()
		return true, "reading the whole AH in one go (keep it open; the Scan prices button shows how far it's got)"
	end
	startBrowse()
	return true, "browsing the AH page by page (a few minutes; keep it open; the Scan prices button shows how far it's got)"
end

-- /gf scan: started, and said
function ns.ScanSay()
	local ok, why = ns.ScanStart()
	ns.Print(ok and ("AH scan: " .. why .. ".") or ("Can't scan: " .. why .. "."))
end

startBrowse = function()
	local A = AH()
	scan.mode, scan.pending, scan.want = "browse", true, nil
	progress()
	local F, S = Enum.AuctionHouseFilter, Enum.AuctionHouseSortOrder
	local filters = {}
	if F and F.PoorQuality and F.ArtifactQuality then
		for i = F.PoorQuality, F.ArtifactQuality do filters[#filters + 1] = i end
	end
	A.SendBrowseQuery({ searchString = "", sorts = { { sortOrder = S and S.Price or 0, reverseSort = false },
		{ sortOrder = S and S.Name or 1, reverseSort = false } }, filters = filters, itemClassFilters = {} })
	armPage()
end

-- the last full scan, if it was of the auction house of the ruleset you're on (r: none = Normal)
function ns.LastScan()
	local l = ns.db and ns.db.lastScan
	if not l then return nil end
	return (l.r or "Normal") == ns.HouseKey() and l or nil
end

function ns.ScanStatus()
	if not scan then
		local l = ns.LastScan()
		return l and string.format("%sLast scan: %d items, %s|r", GREY, l.n or 0, ns.Ago(l.t)) or (GREY .. "Not scanned yet|r")
	end
	if scan.done then return string.format("%sScanned %d items|r", GREEN, scan.n) end
	return string.format("%sScanning (%s): %d items so far|r", GREY, scan.mode == "dump" and "full dump" or "page by page", scan.n)
end
function ns.ScanRunning() return scan ~= nil and not scan.done end

-- the Scan prices button's label: how far the scan has got while it runs
local function thousands(n) return (tostring(math.floor(n)):reverse():gsub("(%d%d%d)", "%1,"):reverse():gsub("^,", "")) end
function ns.ScanLabel()
	if not ns.ScanRunning() then return "Scan prices" end
	if scan.finishing then return "Scanning: saving..." end
	if scan.mode == "dump" then
		if not scan.total or scan.total == 0 then return "Scanning: waiting for the AH..." end
		return string.format("Scanning: %d%%", math.floor(100 * (scan.read or 0) / scan.total))
	end
	if (scan.pages or 0) == 0 then return "Scanning: first page..." end
	return string.format("Scanning: page %d, %s items", scan.pages + 1, thousands(scan.n))
end

local f = CreateFrame("Frame")
for _, e in ipairs({ "REPLICATE_ITEM_LIST_UPDATE", "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED", "AUCTION_HOUSE_BROWSE_RESULTS_ADDED",
	"AUCTION_HOUSE_CLOSED", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event, a1)
	if not scan or scan.done or scan.finishing then return end   -- (finishing: being saved, a frame at a time)
	if event == "REPLICATE_ITEM_LIST_UPDATE" and scan.mode == "dump" and not scan.dumping then
		scan.dumping = true
		readDump(0)
	elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED" and scan.mode == "browse" then
		onBrowse(AH().GetBrowseResults())
	elseif event == "AUCTION_HOUSE_BROWSE_RESULTS_ADDED" and scan.mode == "browse" then
		onBrowse(a1)
	elseif event == "AUCTION_HOUSE_CLOSED" or (event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE"
		and a1 == (Enum.PlayerInteractionType and Enum.PlayerInteractionType.Auctioneer or 21)) then
		if scan.n > 0 then finish(true) else scan.done = true; progress() end   -- keep what it had read
	end
end)
