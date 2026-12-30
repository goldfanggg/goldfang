-- Goldfang Guide: a step's words and its place (GuideWhere, GuideText, GuideGroupText, a stop at one NPC: talkGroup,
-- GuideTalkText), and the mobs to target round you. Split from Guide.lua 2026-12-05 (GuideRoute.lua says how).
local _, ns = ...
local GS = ns.GuideShared
-- (GuideRoute.lua's)
local trigOf, parse, ownDrop, haveItem, startItemStep = GS.trigOf, GS.parse, GS.ownDrop, GS.haveItem, GS.startItemStep
local state, nearest, myArea, giver = GS.state, GS.nearest, GS.myArea, GS.giver
local nearestWithin, offMap = GS.nearestWithin, GS.offMap
-- where a step's spot is picked from: where you stand for the step you're on, where the step before it is for each one
-- after (2026-12-17, the owner: "I noticed map lines moving yesterday, it was on the big map". Every step's spot, a
-- camp's group, the nearest of a giver's spawns, was picked from where you stood, so the big map's later lines moved
-- as you walked). Set by the steps' list a step at a time (ns.GuideFrom) and cleared straight after: anything else that
-- asks where a quest is, the arrow, the target row, asks from you
local from
local function stepFrom()
	if from then return from.area, from.x, from.y end
	return myArea()
end
function ns.GuideFrom(w)
	from = (type(w) == "table" and w.area and w.x and w.y) and w or nil
end
local logMobs   -- (below: your log's mobs on a map, and the quests that need each)
local DROP_FAR = 800    -- yards: and they're gone to first when what's at your level is this much farther
local function dropYards(area)   -- (yards to a map percent, about)
	local m = ns.qdb and ns.qdb.maps and ns.qdb.maps[area]
	local size = m and ns.MapYards and ns.MapYards(m)
	return size and size.w > 0 and size.h > 0 and (size.w + size.h) / 200 or 40
end
-- how far (map percent) the nearest of these mobs mostly are, not one that strayed; nil: none on this map
local function campNear(mobs, area, px, py)
	local best
	for _, n in ipairs(mobs) do
		local pts = (n.spawns or {})[area]
		local p = pts and (ns.SpawnGroup and ns.SpawnGroup(pts, px, py, area) or nearest(n, area, px, py))
		local d = p and math.sqrt((p.x - px) ^ 2 + (p.y - py) ^ 2)
		if d and (not best or d < best) then best = d end
	end
	return best
end
local DROP_OVER = 2     -- levels: an item's droppers this far over you at most are where you're sent (GuideRoute's OWN_OVER)
local WALK_PICK_MAX, WALK_PICK_MIN = 2000, 600   -- yards: the walk looked along for the nearest of an objective's places on foot
local PICK_AGAIN = 2   -- map percent: moved this far, the nearest on foot is asked again
local pickKept, pickN = {}, 0   -- (the nearest on foot, kept: quest, map and your 25-yard square -> its place, or false)
function ns.GuidePickReset() pickKept, pickN = {}, 0 end   -- (tests)
local SHARE_FAR = 1.5   -- (an item's spot where another quest's mobs drop it too: this many times as far as the nearest at most)

-- a camp's deepest target (GuideWhere): a quest's objective with this many spots or fewer (a named mob, a few objects)
-- within CAMP_PCT map percent of one with CAMP_SPREAD or more (mobs all over the camp) is gone for first
local CAMP_TARGET, CAMP_SPREAD, CAMP_PCT = 2, 6, 8
-- map %: a quest's other objectives this close to the step's spot are done here too, and the step lists them
-- (2026-11-25 in game, the owner: Disrupt the Attacks showed only its Water Seekers, the Thornweavers and Hunters in
-- the same camps; "if im going to an area with 5 quests in the same place it show me them so I can do them as I can")
local OBJ_HERE = 6

local TALK_NAMES = 3   -- quest names under a stop at one NPC, then "+N more" (GuideTalkText)

-- 2026-11-22: where.npc = true when who is an NPC (the target button's /targetexact only finds units; it was shown for
-- objects, "the zeppelin to Undercity" and dungeon entrances too). Set here, by the grind and train steps, and travel.
-- a quest's item you hold, but not in your bags: { take = "bank" or "mail", id, n, name } and where that is, the nearest one
-- (Holdings.lua's ns.QuestStock)
local function heldPlace(id, name, n, from)
	local at = n > 0 and ns.NearestService and ns.NearestService(from, true)   -- (by the straight line: no walk searched)
	return at and { take = from, id = id, n = n, name = name } or nil, at
end
local function inBank(id)
	return ns.QuestStock and select(2, ns.QuestStock(id, 1)) > 0
end
-- (an item the hand-in needs used first that's in your bank: useFirst below, for one in your bags)
local function bankFirst(Q)
	for _, iid in ipairs(Q and Q.need or {}) do
		if ns.ItemSpell(iid) and inBank(iid) then return iid end
	end
end

-- the item a quest needs in your bags before its objective can be done, when you haven't got it (Q.need: 2026-11-27 in
-- game, the owner: "this quest says to go to the grave but I need Samuels remains first", Marla's Last Wish). Only while
-- an open objective isn't one of its own mobs or items (the one the item is for, "Samuel's Remains Buried"), and only an
-- item the data says where to get: { id, name, npcs, objects } or nil
local function needFirst(Q, entry)
	if not (Q and Q.need and entry and not entry.complete) then return nil end
	local names = {}
	for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do local n = ns.QNpc(nid); if n and n.name ~= "" then names[#names + 1] = n.name end end
	for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do local it = ns.QItem(iid); if it and it.name ~= "" then names[#names + 1] = it.name end end
	local other = false
	-- (2026-11-30, other languages: the objective's mob or item by ns.ObjectiveTargets, else by name. On a client not in
	-- English one neither can tell goes by the log's type, a kill or an item being one of its own, and with no type it
	-- counts as one of its own: "get X first" only when Goldfang can tell)
	local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, entry.objectives) or {}
	for i, o in ipairs(entry.objectives or {}) do
		if not o.done then
			local t = tg[i]
			local mine = t ~= nil and t.kind ~= "o"
			if not mine then
				for _, nm in ipairs(names) do if (o.text or ""):find(nm, 1, true) then mine = true; break end end
			end
			if not mine and not t and not ns.EnglishClient() then
				mine = o.type == nil or o.type == "monster" or o.type == "item"
			end
			if not mine then other = true; break end
		end
	end
	if not other then return nil end
	for _, iid in ipairs(Q.need) do
		local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(iid)) or 0
		local it = have == 0 and ns.QItem(iid)
		if it and it.name ~= "" and ((it.npcs and #it.npcs > 0) or (it.objects and #it.objects > 0) or inBank(iid)) then return it end
	end
end

-- an item in your bags that the hand-in needs used first, by its name (2026-11-29 in game, the owner, at Deathguard
-- Falgan for A Lesson in Divinity: "I thought an alliance player had killed him and was waiting for him to respawn,
-- but i needed to use the quest item": he lies dead until the Symbol of Life brings him back; the step only said
-- "Hand in"). Q.need's items with a use; the item button holds it (Buttons.lua)
local function useFirst(q)
	local Q = q and ns.Quest(q)
	for _, iid in ipairs(Q and Q.need or {}) do
		local have = (C_Item and C_Item.GetItemCount and C_Item.GetItemCount(iid)) or 0
		if have > 0 and ns.ItemSpell(iid) then
			local it = ns.QItem and ns.QItem(iid)
			local nm = (it and it.name ~= "" and it.name) or ns.ItemInfo(iid)
			return nm and ns.LocalItem and ns.LocalItem(iid, nm) or nm or ns.T("the quest item")
		end
	end
end

-- "Loot Samuel's Remains first" (from a mob) or "Get ... first" (found in something)
-- (the words in the client's language, the names as the game says them: Goldfang's Locale.lua, 2026-12-13)
local T, TF = ns.T, ns.TF
local function itemShown(id, en) return ns.LocalItem and ns.LocalItem(id, en) or en end
local function npcShown(id, en) return ns.LocalNpc and ns.LocalNpc(id, en) or en end
local function questShown(Q, q) return Q and Q.name and (ns.LocalQuest and ns.LocalQuest(Q.id, Q.name) or Q.name) or TF("quest {1}", q) end
local function zoneShown(area) return ns.ZoneShown and ns.ZoneShown(area) or ns.ZoneName(area) end
-- "Thousand Needles 33.1, 40.2" for a step's place, or nil
local function placeWords(w)
	local z = w and zoneShown(w.area)
	return (z and z ~= "") and string.format("%s %.1f, %.1f", z, w.x, w.y) or nil
end
-- "Take 8 Liferoot from your bank", "Get 8 Liferoot from your mail"
local function takeWords(t)
	return TF(t.take == "mail" and "Get {1} from your mail" or "Take {1} from your bank", (t.n > 1 and (t.n .. " ") or "") .. itemShown(t.id, t.name))
end
local function needWords(it, where)
	return TF((where and where.npc) and "Loot {1} first" or "Get {1} first", itemShown(it.id, it.name))
end

function ns.GuideWhere(st, entry)
	local Q = ns.Quest(st.q)
	if not Q then return nil end
	local area, px, py = stepFrom()
	local who, pt, npc
	-- (a quest an item starts, the item not in your bags yet: where it comes from, startItemStep)
	local si = startItemStep(st, entry)
	local getItem = si and not haveItem(si) and ns.QItem(si) or nil
	if getItem then getItem = { id = getItem.id, name = getItem.name, objects = getItem.objects } end   -- (its objects)
	if st.k == "a" and not getItem then
		who, npc = giver(Q.start, st.cls and area, px, py)
		pt = nearest(who, area, px, py)
	elseif st.k == "t" and not getItem then
		who, npc = giver(Q.finish, st.cls and area, px, py)
		pt = nearest(who, area, px, py)
		local iid = bankFirst(Q)
		local it = iid and ns.QItem(iid)
		if it then
			local t, at = heldPlace(iid, it.name, 1, "bank")
			if t then pt, who, npc = { area = at.area, x = at.x, y = at.y, take = t }, { name = at.who }, at.who and true or false end
		end
	else
		-- the open objectives' mobs, objects, or what drops their items: the nearest of them
		-- (each open objective's mob, object or item: ns.ObjectiveTargets, by place in the log and by name; 2026-11-30, a
		-- German client's log never has the data's English names, and every objective but the first lost its target)
		local open, openKeys = {}, {}
		local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, entry and entry.objectives) or {}
		for i, o in ipairs(entry and entry.objectives or {}) do
			if not o.done then
				open[#open + 1] = o.text or ""
				if tg[i] then openKeys[tg[i].key] = true end
			end
		end
		-- (loose: no open objective names any of them, as when the game calls the item something else than the data:
		-- 2026-11-29 in game, Kolkar Leaders' "Kodobane's Head" is the data's "Barak's Head"; the step pointed at the giver)
		local loose = false
		local function wanted(key, name)
			if loose or #open == 0 then return true end
			if key and openKeys[key] then return true end
			if not name then return true end
			for _, t in ipairs(open) do if t:find(name, 1, true) then return true end end
			return false
		end
		-- (goal: which objective a candidate is for: a camp's target, below; gname: that objective's name, the mob, object
		-- or item, for pt.here)
		local cands, isNpc, goal, gname, buy, summon, alts = {}, {}, {}, {}, {}, {}, {}
		local function npcCand(n, g, nm) cands[#cands + 1] = n; isNpc[#cands] = true; goal[#cands] = g; gname[#cands] = nm end
		-- (an item it needs first that you haven't got: where to get it, and nothing else of it yet, needFirst)
		local function heldCand(id, name, n, from)
			local t, at = heldPlace(id, name, n, from)
			if not t then return false end
			npcCand({ name = at.who or T(from == "mail" and "the mailbox" or "the bank"), spawns = { [at.area] = { at.x, at.y } } }, "i" .. id, name)
			buy[#cands], isNpc[#cands] = t, from == "bank" or nil
			return true
		end
		local need = getItem or needFirst(Q, entry)
		if need and inBank(need.id) and heldCand(need.id, need.name, 1, "bank") then
			need = nil   -- (you have it: there, not where it comes from)
		end
		if need then
			for _, nid in ipairs(need.npcs or {}) do local n = ns.QNpc(nid); if n then npcCand(n, "i" .. need.id, need.name) end end
			for _, oid in ipairs(need.objects or {}) do local o = ns.QObject(oid); if o then cands[#cands + 1] = o; goal[#cands] = "i" .. need.id; gname[#cands] = need.name end end
		end
		-- (with no open objective to go by, not taken yet: the ones at the quest's giver are taken with it, the crate and
		-- the manual beside Mebok Mizzyrix, the stick he hands you; the quest's place is where the rest are. 2026-12-06,
		-- Details > Guide had "Do Blueleaf Tubers · Crate with Holes · The Barrens 62.3, 37.7", the tubers in Razorfen Kraul)
		local W = GS.objWhere(Q)
		local function tool(key) return #open == 0 and W.split and W.at[key] end
		for pass = 1, 2 do
		if pass == 2 then loose = #cands == 0 and #open > 0 end
		if #cands == 0 and (pass == 1 or loose) then
		for _, nid in ipairs(Q.obj and Q.obj[1] or {}) do
			local n = ns.QNpc(nid)
			local nm = n and n.name or nil
			-- (one an object summons: the object, "Use the Resonite Cask: Goggeroc appears"; 2026-12-08 in game, the owner
			-- sent to "Kill Goggeroc", who only comes from the cask: "needed to click the stone and spawn goggeroc")
			local objs = Q.use and Q.use[nid]
			if objs and wanted("n" .. nid, nm) and not tool("n" .. nid) then
				for _, oid in ipairs(objs) do
					local o = ns.QObject(oid)
					if o then cands[#cands + 1] = o; goal[#cands] = "n" .. nid; gname[#cands] = nm or o.name; summon[#cands] = nm and npcShown(nid, nm) or T("it") end
				end
			elseif n and wanted("n" .. nid, n.name) and not tool("n" .. nid) then npcCand(n, "n" .. nid, n.name) end
		end
		for _, oid in ipairs(Q.obj and Q.obj[2] or {}) do local o = ns.QObject(oid); if o and not tool("o" .. oid) then cands[#cands + 1] = o; goal[#cands] = "o" .. oid; gname[#cands] = o.name end end
		for _, iid in ipairs(Q.obj and Q.obj[3] or {}) do
			local it = ns.QItem(iid)
			if it and wanted("i" .. iid, it.name) and not tool("i" .. iid) then
				-- (what drops it at a level you can fight, when some of them are: 2026-12-13 in game, the owner's level 29
				-- warrior sent for Hardened Tortoise Shells to Sparkleshell Borers of 32-33 among level 35 basilisks, the
				-- nearest, when the Sparkleshell Tortoises of 30-31 up the Flats drop them too: "the mobs in the area are too
				-- high". The hold's margin, DROP_OVER; all of them when none is, as before)
				-- (your level or under first, then DROP_OVER over, then any: at 30 the Borers of 32 are in reach, but the
				-- Tortoises of 30 drop the same shells away from the basilisks)
				local lvl = UnitLevel and UnitLevel("player") or 1
				-- (and those a level or two over you as well, when the lower ones are DROP_FAR farther: 2026-12-29, the
				-- play-through at 18 beside Matriarchs of 19 in Darkshore's north, sent 3,100 yards south for the Sires of 18
				-- and as far back to hand in)
				-- (how far they are is only looked at when it can change that: some a level or two over, and yours far. Every
				-- dropper's camps twice a pass were a third more frames over a millisecond running around)
				local low, up, rest, both = {}, {}, {}, {}
				for _, nid in ipairs(it.npcs or {}) do
					local n = ns.QNpc(nid)
					if n then
						local over = (n.min or 0) - lvl
						local t = over <= 0 and low or over <= DROP_OVER and up or rest
						t[#t + 1] = n
						if t ~= rest then both[#both + 1] = n end
					end
				end
				local fits = #low > 0 and low or #up > 0 and up or rest
				if #low > 0 and #up > 0 and area and px then
					local far = DROP_FAR / dropYards(area)
					local d = campNear(low, area, px, py)
					if not d or d > far then
						local u = campNear(up, area, px, py)
						if u and (not d or d - u > far) then fits = both end
					end
				end
				-- (an herb or ore you can't gather: bought, at the nearest auctioneer, when there's a price for it)
				local each = #(it.objects or {}) > 0 and ns.CantGather and ns.CantGather(iid) and ns.Price and ns.Price(iid)
				-- (what your bank and your mail have of it first, and only the rest bought, the nearest of those before the
				-- others; one you'd gather or buy from a vendor too, when what you hold is all it takes. Not one mobs drop:
				-- those are killed for the quest anyway)
				local got = false
				if each or #(it.npcs or {}) == 0 then
					local n, bank, mail, alt, altN = ns.QuestStock(iid, Q.counts and Q.counts[iid] or 1)
					if n == 0 or each then
						local b = heldCand(iid, it.name, bank, "bank")
						local m = heldCand(iid, it.name, mail, "mail")
						got = (b or m) and n == 0
					end
					if each and not got then
						local ah = ns.NearestService and ns.NearestService("ah", true)   -- (by the straight line: no walk searched)
						if ah then
							n = math.max(1, n)
							npcCand({ name = ah.who, spawns = { [ah.area] = { ah.x, ah.y } } }, "i" .. iid, it.name)
							buy[#cands] = TF("{1} at the auction house (~{2})", (n > 1 and (n .. " ") or "") .. itemShown(iid, it.name), ns.UI.PlainShort(each * n))
							alts[#cands] = alt and TF("{1} has {2}", alt, altN) or nil
							got = true
						end
					end
				end
				local ah = got
				for _, n in ipairs(ah and {} or fits) do npcCand(n, "i" .. iid, it.name) end
				for _, oid in ipairs(ah and {} or it.objects or {}) do local o = ns.QObject(oid); if o then cands[#cands + 1] = o; goal[#cands] = "i" .. iid; gname[#cands] = it.name end end
				-- (one nothing drops: a vendor of your faction's that sells it, "Buy Coarse Thread": 2026-11-28 in game)
				if not got and #(it.npcs or {}) == 0 and #(it.objects or {}) == 0 then
					local mine = ns.Side() or "H"
					for _, nid in ipairs(it.vendors or {}) do
						local n = ns.QNpc(nid)
						if n and type(n.f) == "string" and n.f:find(mine, 1, true) then
							npcCand(n, "i" .. iid, it.name); buy[#cands] = itemShown(iid, it.name)
						end
					end
				end
			end
		end
		end
		end
		local bd
		local seen = {}   -- (each candidate's place, how far, how many of it here: the camp's deepest target, below)
		for i, c in ipairs(cands) do
			-- where they mostly are (Paths.lua's spawn groups; Learn.lua's where you found them), else the nearest spawn
			local p
			local pts = ns.LearnedSpawns and ns.LearnedSpawns(c, area) or (c.spawns or {})[area]
			local grp = ns.SpawnGroup and area and ns.SpawnGroup(pts, px, py, area)
			if grp then
				-- (a group of mobs: watched, and set aside once worked out: ns.SpawnWatch)
				p = { area = area, x = grp.x, y = grp.y, group = true, ids = isNpc[i] and c.id and { [c.id] = true } or nil }
			else
				-- (a few spots that make no group, a named mob's: the nearest not set aside, watched as a group's are,
				-- so the arrow moves on from one it isn't at; ns.SpawnSpot)
				local spot = isNpc[i] and c.id and area and ns.SpawnSpot and ns.SpawnSpot(pts, px, py, area)
				if spot then
					p = { area = area, x = spot.x, y = spot.y, group = true, spot = true, ids = { [c.id] = true },
						spots = math.floor(#pts / 2) }   -- (how many places it spawns at: the Next box says, Tracker.lua)
				else
					p = nearest(c, area, px, py)
				end
			end
			if p then
				local d = (p.area == area and px) and ((p.x - px) ^ 2 + (p.y - py) ^ 2) or offMap(area, p.area)
				if not bd or d < bd then pt, who, bd, npc = p, c, d, isNpc[i]; if pt then pt.buy, pt.goal, pt.summons = buy[i], goal[i], summon[i] end end
				-- (l: where players found it, not the data's: Learn.lua's spawns, or a record of only those)
				local l = (pts ~= nil and pts ~= (c.spawns or {})[area]) or c.learned == true
				seen[#seen + 1] = { p = p, c = c, d = d, npc = isNpc[i], n = math.floor(#(pts or {}) / 2), g = goal[i], nm = gname[i], i = i, l = l }
			end
		end
		-- the nearest by the walk, where the straight line to the nearest can't be walked (2026-12-18 in game, the owner
		-- under Darkcloud Pinnacle: Grimtotem Spying's three Document Chests, the nearest 184 yards off on the mesa's top,
		-- 1,598 by the way up; another 397 off was 562 on foot). Only then: the walking map's search from you, kept
		-- (Walk.lua's WalkFrom), is 2-12 ms the first time. Asked from you only (the step you're on, the arrow), not the
		-- later steps' chained places, and kept for the quest and your 25-yard square (2026-12-18's speed check: every
		-- step's place each pass, from another spot each, 58-80 ms frames)
		-- (fixed places only, an object's, an NPC's one spot: a camp of mobs is where its group is, and every kill
		-- quest's groups were searched as you ran about, 2026-12-18's speed check)
		local fixed = 0
		for _, x in ipairs(seen) do if (not x.p.group or x.p.spot) and x.p.area == area then fixed = fixed + 1 end end
		local pickKey = GS.pickNow and not from and who and fixed > 1 and area and px and pt and pt.area == area and (not pt.group or pt.spot)
			and (st.q .. ":" .. area) or nil
		local kept = pickKey and pickKept[pickKey]
		-- (kept while you're within PICK_AGAIN map percent of where it was asked: 25-yard squares searched again as you ran
		-- about, 2026-12-18's speed check)
		if kept and (px - kept.fx) ^ 2 + (py - kept.fy) ^ 2 > PICK_AGAIN * PICK_AGAIN then pickKept[pickKey] = nil; kept = nil end
		if kept then kept = kept.p end
		if kept ~= nil then
			for _, x in ipairs(seen) do
				if kept and x.p.area == area and math.abs(x.p.x - kept[1]) < 0.01 and math.abs(x.p.y - kept[2]) < 0.01 then
					pt, who, bd, npc = x.p, x.c, x.d, x.npc
					pt.buy, pt.goal, pt.summons = buy[x.i], x.g, summon[x.i]
					break
				end
			end
		elseif pickKey and ns.WalkFrom and ns.WorldOf and ns.WalkLineOpen then
			if pickN >= 64 then pickKept, pickN = {}, 0 end
			pickKept[pickKey], pickN = { p = false, fx = px, fy = py }, pickN + 1
			local m = ns.qdb and ns.qdb.maps and ns.qdb.maps[area]
			local pc, pn, pw, tc, tn, tw
			if m then   -- (not "m and ns.WorldOf(...)": that keeps only its first value)
				pc, pn, pw = ns.WorldOf(m, px / 100, py / 100)
				tc, tn, tw = ns.WorldOf(m, pt.x / 100, pt.y / 100)
			end
			if pc and pn and tn and tc == pc and ns.WalkLineOpen(pc, pn, pw, tn, tw) == false then
				local pts, of = {}, {}
				local straight0 = math.sqrt((tn - pn) ^ 2 + (tw - pw) ^ 2)
				for _, x in ipairs(seen) do
					if x.p.area == area and (not x.p.group or x.p.spot) then
						local c, n, w = ns.WorldOf(m, x.p.x / 100, x.p.y / 100)
						-- (within 3 times the line to the nearest: one farther can't be nearer on foot by enough to matter)
						if c == pc and math.sqrt((n - pn) ^ 2 + (w - pw) ^ 2) <= 3 * straight0 + 1 then
							pts[#pts + 1] = { n, w }; of[#pts] = x
						end
					end
				end
				-- (a frame at a time, as the arrow's searches, Walk.lua's WalkLater: one search in the open Barrens to 4,000
				-- yards was 50-80 ms in a frame, 2026-12-18's speed check. The nearest in a line meanwhile; the guide's next
				-- pass takes the answer. As far as three times the line to it, at least WALK_PICK_MIN: a place much farther
				-- on foot than that isn't the one to go for)
				local straight = math.sqrt((tn - pn) ^ 2 + (tw - pw) ^ 2)
				local cap = math.min(WALK_PICK_MAX, math.max(WALK_PICK_MIN, 3 * straight))
				local key, here = pickKey, pt
				local function settle(yd)
					local best, by
					for k = 1, #pts do
						local y = yd and yd[k]
						if y and (not by or y < by) then best, by = of[k], y end
					end
					if best and best.p ~= here and pickKept[key] then
						pickKept[key].p = { best.p.x, best.p.y }   -- (the guide's next pass takes it: no pass of its own)
					end
				end
				if #pts > 1 then
					if ns.WalkLater then
						if not ns.WalkLater("pick", function() return ns.WalkFrom(pc, pn, pw, pts, cap) end, settle) then
							pickKept[key], pickN = nil, pickN - 1   -- (one already running: asked again at the next pass)
						end
					else
						settle(ns.WalkFrom(pc, pn, pw, pts, cap))
						local k2 = pickKept[key] and pickKept[key].p
						if k2 then
							for _, x in ipairs(seen) do
								if math.abs(x.p.x - k2[1]) < 0.01 and math.abs(x.p.y - k2[2]) < 0.01 then
									pt, who, bd, npc = x.p, x.c, x.d, x.npc
									pt.buy, pt.goal, pt.summons = buy[x.i], x.g, summon[x.i]
									break
								end
							end
						end
					end
				end
			end
		end
		-- an item many mobs drop, some of them mobs another quest of yours needs too (its kills, or its own drop): where
		-- those are, both done in one go, not the nearest that serves this quest only. 2026-12-12 in game, the owner at
		-- Tarren Mill with Battle of Hillsbrad's peasants and Souvenirs of Death's skulls, which every human in Hillsbrad
		-- drops: the arrow went 785 yards back to a Syndicate Shadow Mage at Durnholde, "couldn't these have been done
		-- together?"
		if who and #seen > 1 and area then
			local _, needs = logMobs(area)
			local function other(s)
				local qs = s.npc and s.c and s.c.id and needs and needs[s.c.id]
				if not qs then return false end
				for q in pairs(qs) do if q ~= st.q then return true end end
				return false
			end
			local cur
			for _, s in ipairs(seen) do if s.c == who and s.p == pt then cur = s; break end end
			if cur and not other(cur) then
				local alt
				-- (SHARE_FAR times as far as the nearest at most: farther, the other quest isn't one you're on now; the
				-- play-through to 60, Human: no limit or 3 times +1.5 h, 1.5 times the same as without the rule)
				for _, s in ipairs(seen) do
					if s.g and s.g:sub(1, 1) == "i" and other(s) and s.p.area == area and s.d <= cur.d * SHARE_FAR ^ 2
						and (not alt or s.d < alt.d) then
						alt = s
					end
				end
				if alt then pt, who, bd, npc = alt.p, alt.c, alt.d, alt.npc; pt.buy, pt.goal, pt.summons = buy[alt.i], alt.g, summon[alt.i] end
			end
		end
		-- a camp with a target of its own (a named mob, a few objects) among mobs all over it: the deepest target first,
		-- the others killed on the way (2026-11-24 in game, the owner: "the guide should route me to the most difficult of
		-- them or the deepest one so I can kill the mobs on the way but yours is having me kill the mobs as the prio":
		-- Lieutenant Benedict in Tiragarde Keep, the sailors and marines on the way in)
		-- (counted per objective: an item that drops from many mobs isn't a target because one of them is rare; 2026-11-24,
		-- the play-through: A Solvent Spirit's eyes went 1,840 yards north to a Corrupted Surf Crawler's two spots)
		local spots = {}
		for _, s in ipairs(seen) do spots[s.g or s] = (spots[s.g or s] or 0) + s.n end
		-- not one of a few spawns when plenty of others drop the same thing (2026-11-29 in game: Centaur Bracers drop from
		-- every Kolkar, and Warlord Krom'zar, an event's boss with one spot by Regthar Deathgate, was the nearest)
		if who then
			local rare = function(s) return s.g and not buy[s.i] and s.n <= CAMP_TARGET and spots[s.g] - s.n >= CAMP_SPREAD end
			local cur
			for _, s in ipairs(seen) do if s.c == who and s.p == pt then cur = s; break end end
			if cur and rare(cur) then
				local alt
				for _, s in ipairs(seen) do if not rare(s) and (not alt or s.d < alt.d) then alt = s end end
				if alt then pt, who, bd, npc = alt.p, alt.c, alt.d, alt.npc; pt.buy, pt.goal, pt.summons = buy[alt.i], alt.g, summon[alt.i] end
			end
		end
		local spot, via = nil, {}
		for _, s in ipairs(seen) do
			-- (a camp of mobs on the map you're sent to: twenty vendors of an item are no camp, nor are another map's mobs
			-- the ones on the way, 2026-12-29: the farthest vial seller among Elwynn's water sellers)
			if spots[s.g or s] >= CAMP_SPREAD and not buy[s.i] and pt and s.p.area == pt.area then
				for _, o in ipairs(seen) do
					if not buy[o.i] and (o.g or o) ~= (s.g or s) and spots[o.g or o] <= CAMP_TARGET and o.p.area == s.p.area
						and (o.p.x - s.p.x) ^ 2 + (o.p.y - s.p.y) ^ 2 <= CAMP_PCT ^ 2 then
						if not spot or o.d > spot.d then spot = o end
						via[#via + 1] = s.npc and npcShown(s.c.id, s.c.name) or s.c.name
						break
					end
				end
			end
		end
		if spot then
			pt, who, npc = spot.p, spot.c, spot.npc
			pt.deep, pt.via, pt.goal = true, #via > 0 and via or nil, spot.g
		end
		-- (how many spawns its objective has here, for a camp across quests: ns.GuideGroupText, 2026-12-01)
		if pt and who then
			for _, s in ipairs(seen) do
				if s.c == who then pt.spread = spots[s.g or s]; break end
			end
		end
		-- the objectives done here: those whose mobs, objects or items are near the spot (ns.GuideOpenObjectives), by
		-- name (here) and by which objective each is for (hereKeys: a log in another language, 2026-11-30)
		if pt then
			local here, keys = {}, {}
			for _, s in ipairs(seen) do
				if s.p.area == pt.area and (s.p.x - pt.x) ^ 2 + (s.p.y - pt.y) ^ 2 <= OBJ_HERE ^ 2 then
					if s.nm and s.nm ~= "" then here[s.nm] = true end
					if s.g then keys[s.g] = true end
				end
			end
			pt.here, pt.hereKeys = here, keys
			-- (the spot from where players found it: the Next box's "found by players" icon, ns.WhereSure, 2026-12-07)
			for _, s in ipairs(seen) do if s.p == pt then pt.learned = s.l or nil; break end end
		end
		-- (an objective that's a place, the data's trigger: there, trigOf above)
		local tg = not pt and trigOf(st.q)
		if tg then pt = { area = tg.area, x = tg.x, y = tg.y, trig = true } end
		-- found only inside a dungeon (2026-12-06 in game, the owner: Blueleaf Tubers' "Collect 6 Blueleaf Tuber" pointed
		-- at Mebok Mizzyrix, the giver, the tubers being in Razorfen Kraul): its entrance, "inside <dungeon>". The
		-- dungeon the quest is done in (ns.DungeonOfQuest, the dungeon guides'), else the one its objective's mob or
		-- object is filed under
		-- (only for a mob, object or item to find: one with none, talk to someone or reach a place, is done outside,
		-- Dungeons.lua's "outside" steps; 2026-12-06, The Glowing Shard's "Speak with someone in Ratchet")
		local targets = Q.obj and ((Q.obj[1] and #Q.obj[1] > 0) or (Q.obj[2] and #Q.obj[2] > 0) or (Q.obj[3] and #Q.obj[3] > 0))
		if not pt and targets and ns.Dungeon and ns.DungeonEntrance then
			local d = ns.DungeonOfQuest and ns.DungeonOfQuest(st.q)
			d = d and ns.Dungeon(d)
			for i = 1, d and 0 or #cands do
				d = cands[i].zone and ns.Dungeon(cands[i].zone)
				if d then break end
			end
			local e = d and ns.DungeonEntrance(d)
			if e then
				pt, npc = { area = e.area, x = e.x, y = e.y, floor = "i", dungeon = d.name }, false
				who = { name = gname[1] or (Q.name or "") }
			end
		end
		-- nowhere in the data (a mob you summon: The Binding's voidwalker, at the circle by its giver; 2026-11-24 in game,
		-- the owner: "the next warlock quest is right where the hand in is"): where it's handed in, else given, and said
		-- so (pt.unknown: "(spot unknown: start here)"), not passed off as where the objective is
		if not pt then
			for _, g in ipairs({ Q.finish, Q.start }) do
				local w, isn = giver(g)
				local p = nearest(w, area, px, py)
				if p then pt, who, npc = p, w, isn; p.near, p.unknown = true, targets or nil; break end
			end
		end
		if pt then
			for i, c in ipairs(cands) do if c == who then pt.alt = alts[i] end end
			if type(pt.buy) == "table" then pt.take, pt.buy = pt.buy, nil end
		end
		if pt then pt.objective = true end   -- (Arrow.lua: no "You're here" for it indoors)
	end
	-- (whoId: the NPC's id, for its name in the client's language on the target button: ns.NpcTargetName, 2026-11-30)
	-- (who: as the game named that NPC to you on a client not in English, ns.LocalNpc; the data's name till then)
	if pt then
		pt.who, pt.npc, pt.whoId = who and (npc and who.id and npcShown(who.id, who.name) or who.name), (who and npc) or nil,
			(who and npc and who.id) or nil
	end
	-- (a giver or hand-in found only where players saw them: ns.WhereSure's icon)
	if pt and who and who.learned and not pt.unknown and pt.floor ~= "i" then pt.learned = true end
	-- an NPC that walks a path (2026-11-23 in game: Lar Prowltusk walks up and down by Sen'jin; the arrow pointed at
	-- the one spot the data has; the owner: "your wording needs to tell the user to look for the npc on the path"): the
	-- arrow points at the nearest point of the path, and says so (pt.walks: Arrow.lua, the Next box)
	-- 2026-11-27 (the owner, Deathguard Bartholomew by Brill): the route itself goes with the step (pt.route), so the
	-- arrow can go along it as you near it (Arrow.lua's ns.RouteAim) and the map can draw it (Pins.lua); a route that
	-- goes round (ns.PathLoops) closes back on its first point
	local path = pt and npc and who and who.path and who.path[pt.area]
	if path and #path >= 4 then
		local loops = ns.PathLoops and ns.PathLoops(path)
		local bx, by, bd = path[1], path[2], nil
		local qx, qy = px or path[1], py or path[2]
		local n = #path
		for i = 1, (loops and n - 1 or n - 3), 2 do
			local ax, ay, cx, cy = path[i], path[i + 1], path[(i + 1) % n + 1], path[(i + 2) % n + 1]
			local dx, dy = cx - ax, cy - ay
			local len = dx * dx + dy * dy
			local t = len > 0 and math.max(0, math.min(1, ((qx - ax) * dx + (qy - ay) * dy) / len)) or 0
			local x, y = ax + t * dx, ay + t * dy
			local d = (x - qx) ^ 2 + (y - qy) ^ 2
			if not bd or d < bd then bx, by, bd = x, y, d end
		end
		if area ~= pt.area or not px then bx, by = pt.x, pt.y end   -- (another map: its spot, until you're there)
		pt.x, pt.y, pt.walks = bx, by, true
		pt.route = { area = pt.area, pts = path, loops = loops or nil }
	end
	-- downstairs or upstairs from the ground round it (2026-11-27 in game, the owner couldn't find the Captured Scarlet
	-- Zealot: he's in the Brill inn's cellar): Arrow.lua and the Next box say so
	if pt and who and who.floor then pt.floor = who.floor end
	-- (inside a dungeon, the spot its entrance: which dungeon, for "Ilsa (inside Alcaz Prison)", 2026-12-02)
	if pt and who and who.floor == "i" then pt.dungeon = ns.ZoneName and zoneShown(who.zone) or nil end
	-- found indoors (Learn.lua): the arrow and the map's line go by its way in (2026-11-22, the owner: quest givers inside
	-- buildings, the arrow should go to the door first)
	-- (2026-11-22 review: the place you found it indoors, the newest of the places kept, not just a spawn: an object in
	-- several places is indoors only at the one you found indoors)
	local at = pt and who and who.inside and who.insideAt
	if at and at[1] == pt.area and (at[2] - pt.x) ^ 2 + (at[3] - pt.y) ^ 2 <= 4 then pt.inside = true end
	-- found outdoors there: not indoors, whatever you've walked into nearby (2026-11-25, the owner: "510 yd the way in ·
	-- Gazrog", who stands outside the Crossroads inn, the inn you'd been in within the grid's reach of his spot)
	local out = pt and who and who.outsideAt
	if out and out[1] == pt.area and (out[2] - pt.x) ^ 2 + (out[3] - pt.y) ^ 2 <= 4 then pt.outside = true end
	return pt
end

-- where a step's open objectives are, every spawn (the map shades them): { {area, x, y}, ... }; none for accept/hand-in
function ns.GuideAreas(step)
	local out = {}
	if not step or not step.st or step.st.k ~= "c" then return out end
	for _, q in ipairs(step.quests or { step.st.q }) do
		local Q = ns.Quest(q)
		local things, done = {}, {}
		-- (not one you've finished: its mobs stayed shaded with the other's; 2026-12-22, a review)
		local objs
		for _, e in ipairs(Q and ns.QuestLogEntries and ns.QuestLogEntries() or {}) do if e.id == q then objs = e.objectives; break end end
		for i, t in pairs(objs and ns.ObjectiveTargets(Q, objs) or {}) do
			if objs[i] and objs[i].done then done[t.key] = true end
		end
		for _, nid in ipairs(Q and Q.obj and Q.obj[1] or {}) do things[#things + 1] = not done["n" .. nid] and ns.QNpc(nid) or nil end
		for _, oid in ipairs(Q and Q.obj and Q.obj[2] or {}) do things[#things + 1] = not done["o" .. oid] and ns.QObject(oid) or nil end
		for _, iid in ipairs(Q and Q.obj and Q.obj[3] or {}) do
			local it = not done["i" .. iid] and ns.QItem(iid) or nil
			for k, nid in ipairs(it and it.npcs or {}) do if k <= 3 then things[#things + 1] = ns.QNpc(nid) end end
			for k, oid in ipairs(it and it.objects or {}) do if k <= 2 then things[#things + 1] = ns.QObject(oid) end end
		end
		for _, t in ipairs(things) do
			for area, pts in pairs(t and t.spawns or {}) do
				for i = 1, #pts - 1, 2 do out[#out + 1] = { area = area, x = pts[i], y = pts[i + 1] } end
			end
		end
	end
	return out
end

-- a quest in a chain of quests of the same name: which part it is, or nil (2026-11-25 review, the play-through: "Accept
-- Sarkoth" twice in a row, "Accept Taming the Beast" three times, "Threat from Below" three times read as the guide stuck
-- on one step). By the chain the guide has (before) and the data's next in chain
local function chainPart(Q)
	if not (Q and Q.name and Q.id) then return nil end
	local c = GS.partCache[Q.id]
	if c ~= nil then return c or nil end
	parse()
	local n, p, seen = 1, Q.id, { [Q.id] = true }
	while true do
		local b = GS.before[p]
		local prev
		for _, x in ipairs(type(b) == "table" and b or { b }) do
			local X = ns.Quest(x)
			if X and X.name == Q.name then prev = x; break end
		end
		if not prev or seen[prev] then break end
		seen[prev], n, p = true, n + 1, prev
	end
	local N = Q.nxt and Q.nxt ~= Q.id and ns.Quest(Q.nxt)
	c = (n > 1 or (N and N.name == Q.name)) and n or false
	GS.partCache[Q.id] = c
	return c or nil
end

-- a list's name for a quest, its part of a chain of the same name said: nine rows of "The Tome of Divinity"
-- (2026-12-24, the play review)
function ns.QuestPartName(q, name)
	local part = chainPart(ns.Quest(q))
	return part and (name .. " " .. ns.TF("(part {1})", part)) or name
end

-- a name's words for "is the quest's name news next to its objective": lower case, no 's or plural s, 4 letters or more
local function nameWords(s)
	local t = {}
	for w in tostring(s or ""):lower():gmatch("[%a']+") do
		w = w:gsub("'s$", ""):gsub("s$", "")
		if #w > 3 then t[w] = true end
	end
	return t
end

-- the words an objective's own text may start with that already say what to do (2026-12-07, the text audit: "Kill
-- Find Mankrik's Wife" took its verb from the target being an NPC): no verb is put before these
local OWN_VERBS = {}
for w in ("Find Speak Talk Bring Escort Explore Investigate Locate Search Protect Defend Use Return Deliver Place Burn " ..
	"Destroy Slay Kill Collect Gather Retrieve Obtain Free Rescue Plant Open Visit Activate Capture Discover " ..
	"Survey Inspect Lure Summon Cleanse Recover Purify Seek Travel Loot Buy Slaughter Hunt Release Feed Wake Track " ..
	"Acquire Steal Fetch Escape Reach Enter Douse"):gmatch("%a+") do OWN_VERBS[w] = true end
local function ownVerb(s)
	local w = type(s) == "string" and s:match("^%s*(%a+)%s") or nil
	return w ~= nil and OWN_VERBS[w] == true
end
ns.GuideOwnVerb = ownVerb   -- (tests)

-- an NPC objective's verb: one friendly to you is found (talked to, escorted), the rest killed
local function npcVerb(n)
	local side = ns.Side()
	if n and side and type(n.f) == "string" and n.f:find(side, 1, true) then return "Find" end
	return "Kill"
end

-- an objective as an instruction (2026-11-25 review: the quest log's words were shown, "Thazz'ril's Pick: Thazz'ril's
-- Pick: 0/1", "Vile Familiars: Vile Familiar Head: 0/6", no verb and the name twice): "Kill Mottled Boar · 0/10",
-- "Loot Vile Familiar Head · 2/6", "Use Sacred Fire". The verb from what the data says the objective is: its NPCs are
-- killed (found, when friendly to you), its objects used, its items looted (a drop) or collected (from an object); none
-- when the objective's own words start with one ("Find Mankrik's Wife", OWN_VERBS). label: the quest's name, added
-- when it says something the objective doesn't; countSep: what goes before "2/6" (" · ")
-- (2026-12-07, the text audit: one count format everywhere, "Verb Name · 2/6": no number before the name, it's in the
-- count, and no "· 0/1" for a single one, the step finishing says it)
-- target: the objective's mob, object or item when Goldfang can tell (ns.ObjectiveTargets), which says the verb on a
-- client in another language, where the names don't match the data's (2026-11-30)
-- named: text is a name from the data (dataWords), not the log's words
local function objectiveWords(Q, text, label, countSep, short, target, named)
	if not text or text == "" then return nil end
	local what, have, need = text:match("^%s*(.-)%s*:%s*(%d+)%s*/%s*(%d+)%s*$")
	if not what then   -- (Forever puts the count first, "0/8 Razormane Water Seeker slain": 2026-11-25 in game it read
		-- "Kill 0/8 Razormane Water Seeker slain")
		have, need, what = text:match("^%s*(%d+)%s*/%s*(%d+)%s+(.-)%s*$")
	end
	local verb
	if what then
		-- (the game's own word for "slain" in another language: "Ebenenschreiter getötet: 2/6", ns.KilledName)
		local mob = what:match("^(.-) slain$") or (ns.KilledName and ns.KilledName(text))
		if mob then what, verb = mob, "Kill" end
	else
		what = text   -- (no count: the game's own words, often an instruction already)
	end
	local own = not verb and ownVerb(what)
	-- (a client not in English: the log's words with no count are the game's own instruction, "Sprecht mit Thrall";
	-- OWN_VERBS are English, so no verb is put before them. 2026-12-13)
	if not verb and not own and not have and not named and not ns.EnglishClient() then own = true end
	if not verb and not own and target then
		local n = target.kind == "n" and target.id and ns.QNpc and ns.QNpc(target.id)
		verb = (target.kind == "n" and npcVerb(n)) or (target.kind == "o" and "Use") or (target.drop and "Loot") or "Collect"
	end
	if not verb and not own and Q and Q.obj then
		-- (the name as it is first, then a name inside the text: "Vile Familiar Head" is the item, not the Vile Familiar)
		for pass = 1, 2 do
			local function named(n)
				return n and n ~= "" and (n == what or (pass == 2 and what:find(n, 1, true) ~= nil))
			end
			for _, iid in ipairs(Q.obj[3] or {}) do
				local it = ns.QItem(iid)
				if it and named(it.name) then
					verb = (it.npcs and #it.npcs > 0) and "Loot" or "Collect"
					break
				end
			end
			if not verb then
				for _, nid in ipairs(Q.obj[1] or {}) do
					local n = ns.QNpc(nid)
					if n and named(n.name) then verb = npcVerb(n); break end
				end
			end
			if not verb then
				for _, oid in ipairs(Q.obj[2] or {}) do
					local o = ns.QObject(oid)
					if o and named(o.name) then verb = "Use"; break end
				end
			end
			if verb then break end
		end
	end
	need = tonumber(need)
	-- (the verb in the client's language: "Kill {1}", Locale.lua)
	local words = verb and TF(verb .. " {1}", what) or what
	if label and label ~= "" then
		local mine, news = nameWords(what), true
		for w in pairs(nameWords(label)) do if mine[w] then news = false; break end end
		if news then words = words .. " (" .. label .. ")" end
	end
	return words, (have and need and need > 1) and string.format("%s%s/%d", countSep or " · ", have, need) or ""
end
ns.GuideObjectiveWords = function(Q, text, label, entry)   -- (the dungeon run's steps; tests)
	local tmap = entry and ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, entry) or {}
	local w, n = objectiveWords(Q, text, label, nil, nil, text and tmap[text])
	return w and (w .. n) or nil
end

-- each objective as an instruction with its count, joined: "Kill Razormane Water Seeker · 1/8, Kill Razormane Hunter · 0/3",
-- and the same as a list, one a line (the Next box's step: stepLines below). tmap: { [text] = target }
local function objectivesWords(Q, opens, tmap)
	local parts = {}
	for _, o in ipairs(opens) do
		local w, c = objectiveWords(Q, o, nil, nil, true, tmap and tmap[o])
		if w then parts[#parts + 1] = w .. c end
	end
	return #parts > 0 and table.concat(parts, ", ") or nil, parts
end

-- a step with no log entry to go by (not taken yet, Details > Guide's list): the data's objective the step's place is
-- for (where.goal), else its first (an item before the mob that drops it), as the Next box would say it: "Loot
-- Thunderhawk Wings (Cry of the Thunderhawk)", not "Do Cry of the Thunderhawk" (2026-12-07, the text audit: the same
-- step read two ways). nil when the data has none
local function dataWords(Q, where, label)
	if not (Q and Q.obj) then return nil end
	local kind, id = nil, nil
	if where and type(where.goal) == "string" then
		kind, id = where.goal:match("^(%a)(%d+)$")
		id = tonumber(id)
	end
	if not id then
		for k, key in ipairs({ "i", "n", "o" }) do
			local first = Q.obj[k == 1 and 3 or k == 2 and 1 or 2]
			first = first and first[1]
			if first and not id then kind, id = key, first end
		end
	end
	local x = id and ((kind == "n" and ns.QNpc(id)) or (kind == "o" and ns.QObject(id)) or (kind == "i" and ns.QItem(id))) or nil
	if not (x and x.name and x.name ~= "") then return nil end
	-- (the name as the game says it, once known: Locale.lua)
	local nm = (kind == "n" and npcShown(id, x.name)) or (kind == "i" and itemShown(id, x.name)) or x.name
	return (objectiveWords(Q, nm, label, nil, nil,
		{ kind = kind, id = id, drop = (kind == "i" and x.npcs and #x.npcs > 0) or nil }, true))
end

-- a step of several objectives on the Next box: one a line, in the step's order (the first is the one it goes for),
-- at most STEP_LINES lines, the last "+N more" past that (2026-11-27, the owner, from a screenshot: "Loot Kreenig
-- Snarlsnout's Tusk 0/1 · Kill Razormane Geomancer 0/8 · K..." was cut off after two lines, the third objective lost).
-- The step's title stays the one line, " · " between them, for chat, the map, the hover and your group
local STEP_LINES = 4
local function stepLines(parts, tags)
	if #parts < 2 then return nil end
	local out = {}
	local keep = #parts > STEP_LINES and STEP_LINES - 1 or #parts
	for i = 1, keep do out[i] = parts[i] end
	if keep < #parts then out[#out + 1] = TF("+{1} more", #parts - keep) end
	if tags and tags ~= "" then out[keep] = out[keep] .. tags end
	return out
end
ns.GuideStepLines = stepLines   -- (tests)

-- what an item starts, after its name: "(starts Cortello's Riddle)", or "(starts a quest)" when the quest has the item's
-- name (2026-12-07, the text audit: "Get Chen's Empty Keg (it starts Chen's Empty Keg)")
local function startsWords(iname, qname)
	return (iname == qname or not qname or qname == "") and T("(starts a quest)") or TF("(starts {1})", qname)
end
ns.GuideStartsWords = startsWords   -- (tests)

-- the step's words: title and a line under it
-- a quest an item starts, on its first step (startItemStep): "Get Chen's Empty Keg (starts a quest)" where it comes
-- from, "Kill X for ..." from a mob, or "Use Chen's Empty Keg to start the quest" once it's in your bags (the item
-- button holds it: an instruction, not a description)
local function startItemWords(si, where, qname, tags, place)
	local it = ns.QItem(si)
	local iname = it and it.name ~= "" and itemShown(si, it.name) or T("the quest item")
	if haveItem(si) then
		return ((iname == qname or not qname) and TF("Use {1} to start the quest", iname) or TF("Use {1} to start {2}", iname, qname))
			.. tags, T("Click the item button"), where
	end
	local title = ((where and where.npc and where.who) and TF("Kill {1} for {2}", where.who, iname) or TF("Get {1}", iname))
		.. " " .. startsWords(iname, qname) .. tags
	return title, ((where and where.who) or "") .. (place and (" · " .. place) or ""), where
end

function ns.GuideText(st, entry)
	local Q = ns.Quest(st.q)
	-- (the quest's title as the game says it on a client not in English, once known; the data's till then. Locale.lua)
	local name = questShown(Q, st.q)
	local part = st.k ~= "c" and chainPart(Q)
	if part then name = name .. " " .. TF("(part {1})", part) end
	local tags = ""
	if Q and Q.grp and st.k ~= "t" then   -- (a group or elite quest: you may want company)
		tags = tags .. " " .. (Q.grp > 2 and TF("(group of {1})", Q.grp) or T("(group quest)"))
	end
	if Q and Q.timer and st.k ~= "t" then   -- (a timed quest: the route does it at once; 2026-11-23)
		-- (in your log, the time left: 2026-12-05, "no urgency given on it")
		local left = st.k == "c" and ns.QuestTimeLeft and ns.QuestTimeLeft(st.q)
		tags = tags .. " " .. (left and TF("({1} min left!)", math.floor(left / 60)) or TF("(timed: {1} min)", Q.timer))
	end
	if Q and Q.escort and st.k ~= "t" then   -- (an escort: started at its own step, stay with them; 2026-11-23)
		tags = tags .. " " .. T("(escort)")
	end
	local label = Q and Q.name and questShown(Q, st.q) or nil
	name = name .. tags
	local where = ns.GuideWhere(st, entry)
	local place = placeWords(where)
	if where and where.take then   -- (an item for it that's in your bank or mail: there first)
		return takeWords(where.take) .. tags, (where.who or "") .. " · " .. TF("for {1}", label or name) .. (place and (" · " .. place) or ""), where
	end
	if st.k == "a" then
		local si = startItemStep(st, entry)
		if si then return startItemWords(si, where, label or name, tags, place) end
		-- taken now for later: where it's done, and whether it may be too hard for you yet (2026-11-23, the owner: "give
		-- suggestion where they may be too hard")
		local S = parse()
		if S.later[st.q] or st.forLater then   -- (st.forLater: a later round's, picked up on a town visit, Visit.lua)
			local zone = S.doneIn[st.q] and zoneShown(S.doneIn[st.q])
			local level = UnitLevel and UnitLevel("player") or 1
			local hard = Q and Q.grp and T("a group quest: bring help or leave it")
				or (Q and Q.lvl and Q.lvl >= level + 5 and TF("level {1}, may be too hard", Q.lvl)) or nil
			return TF("Accept {1} (for later)", name), (where and where.who and TF("from {1}", where.who) or "")
				.. (zone and (" · " .. TF("do it in {1}", zone)) or "") .. (hard and (" · " .. hard) or ""), where
		end
		-- (a poster named as its quest: "Accept Dangerous! | from Dangerous!", 2026-12-24)
		local who = where and where.who and where.who ~= (Q and Q.name) and where.who ~= name and TF("from {1}", where.who) or ""
		return TF("Accept {1}", name), who .. (place and ((who ~= "" and " · " or "") .. place) or ""), where
	elseif st.k == "t" then
		local si = startItemStep(st, entry)
		if si then return startItemWords(si, where, label or name, tags, place) end
		local use = useFirst(st.q)
		if use then
			return TF("Use {1} on {2}, then hand in {3}", use, where and where.who or T("them"), name),
				T("the item first (it's on your item button)") .. (place and (" · " .. place) or ""), where
		end
		return TF("Hand in {1}", name), (where and where.who and TF("to {1}", where.who) or "") .. (place and (" · " .. place) or ""), where
	end
	local opens = ns.GuideOpenObjectives(entry, where)
	-- (objectives well over you: say so, 2026-11-23)
	local level = UnitLevel and UnitLevel("player") or 1
	local hard = Q and Q.lvl and not Q.grp and Q.lvl >= level + 3 and (" · " .. TF("level {1}, may be too hard", Q.lvl)) or ""
	-- (verb first, the count last: objectiveWords above; no objective to go by, the quest)
	local tmap = ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, entry) or {}
	local words, count = objectiveWords(Q, opens[1], label, nil, nil, opens[1] and tmap[opens[1]])
	-- (no objective to go by: the data's, as the Next box words it once it's in your log, dataWords)
	local dw = not words and dataWords(Q, where, label)
	local title = words and (words .. tags .. count) or (dw and (dw .. tags)) or TF("Do {1}", name)
	local whom = where and where.who or ""
	-- (inside a dungeon, or a place the data hasn't: said so, ns.WhoWords; in words here, as this line goes to chat and
	-- the hover, which have no icon)
	if where and (where.unknown or (where.floor == "i" and where.dungeon)) and ns.WhoWords then whom = ns.WhoWords(where, nil, true) or whom end
	local lines   -- (several: one a line on the Next box, stepLines)
	if #opens > 1 then   -- (several here: each with its count, the quest's name under them in place of one mob's)
		local joined, parts = objectivesWords(Q, opens, tmap)
		if joined then
			title = joined .. tags
			lines = stepLines(parts, tags)
		end
		whom = label or name
	end
	local need = needFirst(Q, entry)
	if need then   -- (an item it needs first: that, from where it comes)
		title, lines, whom = needWords(need, where) .. tags, nil, (where and where.who or "") .. " · " .. TF("for {1}", label or name)
	elseif where and where.buy then   -- (an item a vendor sells and nothing drops: buy it)
		hard = ""
		title, lines, whom = TF("Buy {1}", where.buy) .. tags, nil, (where.who or T("a vendor")) .. " · " .. TF("for {1}", label or name)
			.. (where.alt and (" · " .. where.alt) or "")
	elseif where and where.summons then   -- (a target an object summons: the object first, GuideWhere)
		title, lines = TF("Use the {1}: {2} appears", where.who or T("object"), where.summons) .. tags, nil
		whom = TF("then kill {1}", where.summons) .. " · " .. TF("for {1}", label or name)
	end
	local item = not entry and ownDrop(st.q)
	if item then   -- (not in your log yet: what drops the item that starts it, ownDrop)
		local it = ns.QItem(item)
		local iname = it and it.name ~= "" and itemShown(item, it.name) or T("the item")
		title = (where and where.npc and where.who and TF("Kill {1} for {2}", where.who, iname) or TF("Do {1} for {2}", name, iname))
			.. " " .. startsWords(iname, label or name) .. tags
		lines = nil
		local with = ns.GuideSummonWith(st.q)   -- (its mob comes only when you call it with this, and you have it)
		if with and haveItem(with) and not haveItem(item) then
			title = TF("Use the {1}: {2} appears", itemShown(with, ns.ItemName(with)),
				where and where.who or T("it")) .. tags
		end
	end
	local si = not item and startItemStep(st, entry)
	if si then return startItemWords(si, where, label or name, tags, place) end
	return title, whom .. (place and (" · " .. place) or "") .. hard
		.. ns.GuideOnTheWay(where), where, lines
end

-- the objective a step is for: the camp's deepest target's when it's gone for first, else the first not done; and
-- true when it's the deepest target's. That one by name, or by which objective the target is for (where.goal and
-- ns.ObjectiveTargets: a log in another language, 2026-11-30)
local function targetsOf(entry)
	local Q = entry and entry.id and ns.Quest(entry.id)
	return (Q and ns.ObjectiveTargets) and ns.ObjectiveTargets(Q, entry.objectives) or {}
end
function ns.GuideOpenObjective(entry, where)
	local first
	local tg = (where and where.deep and where.goal) and targetsOf(entry) or {}
	for i, o in ipairs(entry and entry.objectives or {}) do
		if not o.done then
			first = first or o.text
			if where and where.deep and o.text and ((where.who and o.text:find(where.who, 1, true))
				or (tg[i] and tg[i].key == where.goal)) then
				return o.text, true
			end
		end
	end
	return first, false
end

-- every open objective done at the step's spot: the one it goes for first (above), then the others whose mobs, objects
-- or items are there too (where.here by name, where.hereKeys by target), in the quest log's order. Objectives
-- somewhere else wait for the arrow to get there
function ns.GuideOpenObjectives(entry, where)
	local first = ns.GuideOpenObjective(entry, where)
	local out = { first }
	if not first then return out end
	local keys = where and where.hereKeys
	local tg = keys and targetsOf(entry) or {}
	for i, o in ipairs(entry and entry.objectives or {}) do
		if not o.done and o.text and o.text ~= first then
			local here = tg[i] and keys[tg[i].key]
			if not here then
				for nm in pairs(where and where.here or {}) do
					if o.text:find(nm, 1, true) then here = true; break end
				end
			end
			if here then out[#out + 1] = o.text end
		end
	end
	return out
end

-- " · kill <mobs> on the way" for a camp's deepest target (GuideWhere's via), else "": what to do with them, and the
-- first word they share said once, "kill Tiragarde Sailor, Marine on the way" (2026-12-07, the text audit)
function ns.GuideOnTheWay(where)
	if not (where and where.via) then return "" end
	local seen, names = {}, {}
	for _, n in ipairs(where.via) do if not seen[n] then seen[n] = true; names[#names + 1] = n end end
	local pre = #names > 1 and names[1]:match("^(%S+ )%S") or nil
	for i = 2, #names do if pre and names[i]:sub(1, #pre) ~= pre then pre = nil end end
	if pre then for i = 2, #names do names[i] = names[i]:sub(#pre + 1) end end
	return " · " .. TF("kill {1} on the way", table.concat(names, ", "))
end

-- one step for objectives in one spot: each quest's next objective, where the nearest of them is
function ns.GuideGroupText(group, log)
	local area, px, py = stepFrom()
	-- (each quest's objective as an instruction with its count, "Kill Lieutenant Benedict, Loot Canvas Scraps · 0/8",
	-- the quests' names under it: 2026-11-25 review, it was the log's "Lieutenant Benedict slain: 0/1 · Canvas Scraps: 0/8")
	local parts, each, names, best, bd = {}, {}, {}, nil, nil   -- (each: a quest's objectives, a list, for the lines)
	local ws = {}   -- (each quest's place: a camp across quests, below)
	for _, t in ipairs(group) do
		ns.GuideSlice("a step of several quests")
		local entry = log[t.st.q]
		local Q = ns.Quest(t.st.q)
		local w = t.where or t.beside and ws[#ws] or ns.GuideWhere(t.st, entry)   -- (beside: where the one it's done beside is)
		local words, list = objectivesWords(Q, ns.GuideOpenObjectives(entry, w), ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, entry))
		local need = needFirst(Q, entry)
		if need then words = needWords(need, w); list = { words } end   -- (the item it needs first)
		parts[#parts + 1] = words or dataWords(Q, w) or TF("Do {1}", questShown(Q, t.st.q))
		each[#each + 1] = words and list or { parts[#parts] }
		names[#names + 1] = questShown(Q, t.st.q)
		if w then
			-- (the nearest, but a camp's deepest target before anything: the rest are on the way to it)
			local dd = (w.area == area and px) and ((w.x - px) ^ 2 + (w.y - py) ^ 2) or 1e9
			if w.deep then dd = -1 / (dd + 1) end
			-- (a quest whose objectives aren't in the data points at its giver, w.near: only when none of the others
			-- has a place; 2026-11-29 in game, Regthar Deathgate 12 yd off beat the centaurs for Centaur Bracers)
			if w.near then dd = dd + 1e10 end
			if not bd or dd < bd then best, bd = w, dd end
			ws[#ws + 1] = w
		end
	end
	-- a camp across quests (2026-12-01 in game, the owner at Chief Sharptusk Thornmantle: "point to the chief and then
	-- kill the mobs as side quests ... kill that dude and then clean up any mobs on my way out"): one quest's target has
	-- a spawn or two, another's mobs are all round it. The rule in GuideWhere only saw one quest's objectives, so the
	-- step went to the nearest boar. The target first, the others on the way
	if best and not best.deep then
		local target, via
		for _, w in ipairs(ws) do
			if w.spread and w.spread <= CAMP_TARGET then
				local on = {}
				for _, o in ipairs(ws) do
					if o ~= w and o.spread and o.spread >= CAMP_SPREAD and o.area == w.area and o.who
						and (o.x - w.x) ^ 2 + (o.y - w.y) ^ 2 <= CAMP_PCT ^ 2 then
						on[#on + 1] = o.who
					end
				end
				if #on > 0 and (not target or ((w.x - (px or 0)) ^ 2 + (w.y - (py or 0)) ^ 2) > ((target.x - (px or 0)) ^ 2 + (target.y - (py or 0)) ^ 2)) then
					target, via = w, on
				end
			end
		end
		if target then
			best = {}
			for k, v in pairs(target) do best[k] = v end
			best.deep, best.via = true, via
		end
	end
	if best and best.deep then   -- (its objective first)
		for i, t in ipairs(group) do
			local o, isDeep = ns.GuideOpenObjective(log[t.st.q], best)   -- (by name or by target: 2026-11-30)
			if o and isDeep and i > 1 then
				table.insert(parts, 1, table.remove(parts, i))
				table.insert(each, 1, table.remove(each, i))
				break
			end
		end
	end
	local flat = {}   -- (every objective, one a line, in the same order)
	for _, l in ipairs(each) do for _, x in ipairs(l) do flat[#flat + 1] = x end end
	local place = placeWords(best)
	return table.concat(parts, ", "), table.concat(names, ", ") .. (place and (" · " .. place) or "") .. ns.GuideOnTheWay(best), best,
		stepLines(flat)
end

-- accepts and hand-ins at one NPC as one step (2026-11-25, the owner, "1/2/3/4/6 are good to go", approving "Group
-- accepts and hand-ins at one NPC into a single step ('Accept 3 quests from Gadrin')"): the route's next steps, one after
-- another, that are accepts or hand-ins at the same NPC (or object) go as one stop; hand-ins first, then accepts (as the
-- game has it: a hand-in can open the next part of its chain), and a next part that NPC gives and the route takes there
-- goes in too. Each finishes on its own as the game says; the step is there until they're all done. Not class quests
-- (they have their own place in the route), nor the travel, item and other steps of their own (t.special)

-- who gives (a) or takes (t) a quest: "n<npc>" or "o<object>", the one the step's where goes by (giver, above), or nil
local function talkKey(k, q)
	local Q = ns.Quest(q)
	local g = Q and ((k == "a" and Q.start) or (k == "t" and Q.finish))
	if not g then return nil end
	local n = g[1] and g[1][1]
	if n and ns.QNpc(n) then return "n" .. n end
	local o = g[2] and g[2][1]
	return (o and ns.QObject(o)) and ("o" .. o) or nil
end

local function talkable(t)
	return t and not t.special and t.key ~= "class" and t.st and not t.st.cls and not t.st.grp
		and (t.st.k == "a" or t.st.k == "t") and t.st.q and t.st.q > 0
		-- (not a step for the item that starts a quest: it goes where the item is, not to the hand-in's NPC; 2026-12-01,
		-- the play-through: Cortello's Riddle's went as a stop at its hand-in in the Swamp of Sorrows while the item was
		-- in Stranglethorn, and the guide flew between the two for ever)
		and not startItemStep(t.st, ns.QuestInLog and ns.QuestInLog(t.st.q))
end

-- the steps of order from at on that go as one stop with order[at] (talkGroup); { order[at] } if it's on its own.
-- The next part of a chain a hand-in opens there: its accept as the route has it, if the route takes it in this zone and
-- it's yours once that hand-in's done (the quest data's "next in chain")
local function talkGroup(order, at, log, level, skipped, listed)
	local t = order[at]
	local key = talkable(t) and talkKey(t.st.k, t.st.q)
	if not key then return { t, took = 1 } end
	local group, seen = { t }, { [t.st.k .. t.st.q] = true }
	local j = at + 1
	while talkable(order[j]) and talkKey(order[j].st.k, order[j].st.q) == key do
		local u = order[j]
		if not seen[u.st.k .. u.st.q] then seen[u.st.k .. u.st.q] = true; group[#group + 1] = u end
		j = j + 1
	end
	local took = j - at
	local ins, outs = {}, {}
	for _, g in ipairs(group) do if g.st.k == "t" then ins[#ins + 1] = g else outs[#outs + 1] = g end end
	-- (the hand-ins in the route's order: the ones ready nearby come sorted by how far, all as far, and their names
	-- shouldn't change places as you walk up)
	table.sort(ins, function(a, b)
		if (a.i or 0) ~= (b.i or 0) then return (a.i or 0) < (b.i or 0) end
		return a.st.q < b.st.q
	end)
	local S = parse()
	local opened = {}
	for _, h in ipairs(ins) do
		local H = ns.Quest(h.st.q)
		local x = H and H.nxt and H.nxt ~= H.id and H.nxt
		local i = x and S.acceptAt[x]
		if i and not seen["a" .. x] and not listed[x] and not log[x] and not skipped[x] and not ns.QuestDone(x)
			and talkKey("a", x) == key then
			local leg = math.floor(S.kq[i] % 8192 / 4)
			local where = ns.GuideWhere({ k = "a", q = x })
			if not GS.legClass[leg] and not (GS.legRace[leg] and ns.RaceIn and not ns.RaceIn(GS.legRace[leg]))
				and where and GS.legArea[leg] == where.area then
				local st = { k = "a", q = x, leg = leg }
				-- (yours once the hand-in's done: what the game says of it as if it were)
				local real, done = ns.QuestDone, h.st.q
				ns.QuestDone = function(q) return q == done or real(q) end
				local ok, s = ns.GuideWhole(state, st, log, level, skipped)
				ns.QuestDone = real
				if ok and s == "todo" and not (ns.GuideLoopWaits and ns.GuideLoopWaits(st, i, level)) then
					seen["a" .. x] = true
					opened[#opened + 1] = { st = st, i = i, key = t.key, where = where, opened = h.st.q }
				end
			end
		end
	end
	if #group + #opened == 1 then group.took = took; return group end
	local out = { took = took }   -- (took: how many of order it went over; the opened accepts aren't in it)
	for _, g in ipairs(ins) do out[#out + 1] = g end
	for _, g in ipairs(outs) do out[#out + 1] = g end
	for _, g in ipairs(opened) do out[#out + 1] = g end
	return out
end

-- a stop's words: "Hand in quest at Gadrin", "Accept 3 quests at Gadrin", "Hand in and accept at Gadrin", and the
-- quests a line each under it on the Next box, "Isha Awak · hand in" (2026-12-07 in game, the owner: "wouldnt this be
-- better if it was like Hand in quest at Darsok Swiftdagger / {quest name} / {yds/time}"; the text audit's "Gadrin:
-- hand in 2, accept 3" named no quest). The names in a line too (sub), hand-ins first, then where
function ns.GuideTalkText(group, log)
	local ins, outs, where = {}, {}, nil
	local S = parse()
	for _, g in ipairs(group) do
		local Q = ns.Quest(g.st.q)
		local name = questShown(Q, g.st.q)
		local part = chainPart(Q)
		if part then name = name .. " " .. TF("(part {1})", part) end
		if g.st.k == "a" and Q and Q.grp then name = name .. " " .. T("(group quest)") end
		if g.st.k == "a" and (S.later[g.st.q] or g.st.forLater) then name = name .. " " .. T("(for later)") end
		if g.st.k == "t" then ins[#ins + 1] = name else outs[#outs + 1] = name end
		where = where or g.where or ns.GuideWhere(g.st, log[g.st.q])
	end
	local who = where and where.who or T("the quest giver")
	local use
	for _, g in ipairs(group) do if g.st.k == "t" then use = use or useFirst(g.st.q) end end
	local function n(k, t) return #t == 1 and T(k .. " quest") or TF(k .. " {1} quests", #t) end
	local what = (#ins == 0 and n("accept", outs)) or (#outs == 0 and n("hand in", ins)) or T("hand in and accept")
	what = use and TF("use {1}, then {2}", use, what) or what
	-- (the first letter a capital: "{1} at {2}" may put who first in another language, "Gadrin: Quest annehmen")
	local title = (TF("{1} at {2}", what, who):gsub("^%l", string.upper))
	-- (a line each, hand-ins first: TALK_NAMES of them, then "+N more")
	local rows = { title }
	for _, x in ipairs(ins) do rows[#rows + 1] = TF("{1} · hand in", x) end
	for _, x in ipairs(outs) do rows[#rows + 1] = TF("{1} · accept", x) end
	if #rows > TALK_NAMES + 2 then
		local more = #rows - 1 - TALK_NAMES
		for i = #rows, TALK_NAMES + 2, -1 do rows[i] = nil end
		rows[#rows + 1] = TF("+{1} more", more)
	end
	-- (TALK_NAMES of them, then "+N more": 2026-11-27, every text of a play-through: "Accept 14 quests from Field
	-- Captain Arunnel" had all 14 names under it, ~690 characters)
	local function list(t)
		if #t <= TALK_NAMES + 1 then return table.concat(t, ", ") end
		return table.concat(t, ", ", 1, TALK_NAMES) .. " " .. TF("+{1} more", #t - TALK_NAMES)
	end
	local names = (#ins > 0 and #outs > 0) and TF("hand in {1} · accept {2}", list(ins), list(outs))
		or list(#ins > 0 and ins or outs)
	local place = placeWords(where)
	return title, names .. (place and (" · " .. place) or ""), where, rows
end

-- the mobs of your log's unfinished objectives that live on a map, in the log's order: { npc id, its record, ... }; an
-- objective already done left out. Kept while the log's the same (ns.QuestLogVersion) on the same map and quest data
-- (2026-12-06, the owner's profiler at 23 in the Barrens with 27 quests: the target row each second and the target button
-- each redraw went through every quest's mobs, decoding them, ~2 ms a time)
local mobsKept
logMobs = function(area)
	local entries = ns.QuestLogEntries and ns.QuestLogEntries() or {}
	local v = ns.QuestLogVersion and ns.QuestLogVersion()
	local c = mobsKept
	if c and v and c.v == v and c.area == area and c.qdb == ns.qdb and c.db == ns.db then return c.list, c.quests end
	local list, seenN, quests = {}, {}, {}   -- (quests: a mob -> the quests of yours that need it, id -> the log's title)
	for _, e in ipairs(entries) do
		local Q = not e.complete and ns.Quest(e.id)
		if Q and Q.obj then
			local tg = ns.ObjectiveTargets and ns.ObjectiveTargets(Q, e.objectives) or {}
			local function done(key, word)   -- (the log's objective for it, or naming it, is finished)
				for i, o in ipairs(e.objectives or {}) do
					if o.done and ((tg[i] and tg[i].key == key) or (o.text and word and o.text:find(word, 1, true))) then return true end
				end
			end
			local function mob(nid, key, word)
				local n = ns.QNpc(nid)
				if n and n.spawns and n.spawns[area] and not done(key, word or n.name) then
					local qs = quests[nid] or {}
					quests[nid] = qs
					qs[e.id] = e.title or true
					if not seenN[nid] then
						seenN[nid] = true   -- (a mob two quests need: once, its place is the same)
						list[#list + 1], list[#list + 2] = nid, n
					end
				end
			end
			for _, nid in ipairs(Q.obj[1] or {}) do mob(nid, "n" .. nid) end
			for _, iid in ipairs(Q.obj[3] or {}) do
				local it = ns.QItem and ns.QItem(iid)
				for _, nid in ipairs(it and it.npcs or {}) do mob(nid, "i" .. iid, it.name ~= "" and it.name or nil) end
			end
		end
	end
	mobsKept = v and { v = v, area = area, qdb = ns.qdb, db = ns.db, list = list, quests = quests } or nil
	return list, quests
end
ns.GuideLogMobs = function(area) return (logMobs(area)) end   -- (tests: the list)

-- "as you go" (2026-11-23, the owner: "yes do all 4", from the review of how good guides route: kill objectives in an
-- area you're passing through are done as you meet the mobs, not as a stop of their own): quests in your log, other
-- than the step you're on, with mobs to kill (or to loot their item from) within AS_YOU_GO of you. { {q, text}, ... } or
-- nil, at most 2. The guide's own stop for them goes by itself once their objectives are done
-- (2026-11-24 in game, the owner: "there's no naga in this area why is it saying that": 5% took in the Spitelash on the
-- coast below the Dustwind cliffs; now 3%, about 130 yards in Durotar, and two of their spots that close, not one stray)
local AS_YOU_GO, AS_YOU_GO_SPOTS = 3, 2   -- map percent, spawns
local goKept   -- (GuideAsYouGo's quests on this map, below)
-- who the target button tries, in order (2026-11-27 in game, the owner: "can the target piece try to target anything
-- that we're currently questing for that exist in the area im in? ... if theres a scavenger or a skeleton it would target
-- either"): the step's NPC or mob first, then the mobs of your log's unfinished objectives that live on this map (a
-- kill's mob, a drop's mobs), an objective already done left out. At most TARGET_NAMES
local TARGET_NAMES = 5
local TARGET_NEAR = 300   -- yards: a mob further off isn't one to target from here
-- (2026-11-30, other languages: /targetexact goes by the name the game shows, so on a client not in English each NPC by
-- the name the game showed you for its id, ns.NpcTargetName, and one you haven't seen yet is left out; an NPC the
-- step has no id for, a trainer or a flight master, only on an English client)
function ns.GuideTargetNames(cur)
	local names, seen = {}, {}
	local function add(name)
		if name and name ~= "" and not seen[name] and #names < TARGET_NAMES then seen[name] = true; names[#names + 1] = name end
	end
	local english = ns.EnglishClient()
	if cur and cur.where and cur.where.npc then
		local w = cur.where
		add((w.whoId and ns.NpcTargetName(w.whoId)) or (english and w.who) or nil)
	end
	-- (the mobs your quests need, nearest first and within TARGET_NEAR yards, as the row under the Next box has them:
	-- 2026-12-02 in game, the owner at a Sprung Trap in the Barrens, the button "Target Southsea Brigand", the pirates
	-- by Ratchet, a quest higher in the log, with a Savannah Patriarch 23 yards off: "not the correct targets for the
	-- guide"; they were in the log's order, anywhere on the map, five at most, so the near ones could be left out)
	local area, px, py = myArea()
	if not area then return names end
	local me, near = { area = area, x = px, y = py }, {}
	local function add(name, p)
		if not name or name == "" or seen[name] or not (p and px) then return end
		local yd = ns.YardsBetween and ns.YardsBetween(me, p)
		if not yd or yd > TARGET_NEAR then return end
		seen[name] = true
		near[#near + 1] = { name = name, yards = yd }
	end
	local mobs = logMobs(area)
	for k = 1, #mobs, 2 do add(ns.NpcTargetName(mobs[k]), nearestWithin(mobs[k + 1], area, px, py, TARGET_NEAR)) end
	table.sort(near, function(a, b) return a.yards < b.yards end)
	for _, r in ipairs(near) do if #names < TARGET_NAMES then names[#names + 1] = r.name end end
	return names
end

-- the target row under the Next box (2026-12-01, the owner: "yes build the target buttons"): the step's NPC or mob, then
-- the mobs your quests need, each within ROW_NEAR yards of you, nearest first after the step's: a button each, a click
-- targets that one. { {name, kind = "npc" | "mob", yards}, ... }, at most ROW_MAX
-- (a mob's `quests`: the names of the quests that need it, the step's first, and `step` when it's one of those.
-- 2026-12-27 in game, the owner on Headhunting, whose heads only the Headhunters drop, with a Hunter, a Scout and a
-- Berserker of another quest listed under them and nothing to say so: "these mobs dont seem to drop it")
local ROW_NEAR, ROW_MAX = 120, 4
local function rowQuests(cur, r, quests)
	local st = cur and cur.st
	local mine, all, ids = {}, {}, {}
	for _, q in ipairs(cur and (cur.quests or (st and { st.q })) or {}) do mine[q] = true end
	for _, nid in ipairs(r.ids) do for q, title in pairs(quests[nid] or {}) do all[q] = title end end
	if not next(all) and st and st.q then all[st.q] = true end   -- (the step's own mob, one the quest data has no drop for)
	for q in pairs(all) do ids[#ids + 1] = q end
	table.sort(ids, function(a, b)
		if mine[a] ~= mine[b] then return mine[a] == true end
		return a < b
	end)
	r.quests, r.step = {}, mine[ids[1]]
	for i, q in ipairs(ids) do r.quests[i] = all[q] ~= true and all[q] or questShown(ns.Quest(q), q) end
end
function ns.GuideTargetRow(cur)
	local out, seen = {}, {}
	local area, px, py = myArea()
	if not (area and px) then return out end
	local me = { area = area, x = px, y = py }
	local function add(name, kind, p, nid)
		if not name or name == "" or not p then return end
		if seen[name] then seen[name][#seen[name] + 1] = nid; return end   -- (two of one name: one button, both's quests)
		local yd = ns.YardsBetween(me, p)
		if not yd or yd > ROW_NEAR then return end
		seen[name] = { nid }
		out[#out + 1] = { name = name, kind = kind, yards = yd, ids = seen[name] }
	end
	local english = ns.EnglishClient()
	local first = 0
	if cur and cur.where and cur.where.npc then
		local w = cur.where
		local k = cur.st and cur.st.k
		add((w.whoId and ns.NpcTargetName(w.whoId)) or (english and w.who) or nil, (k == "a" or k == "t") and "npc" or "mob", w, w.whoId)
		first = #out
	end
	local mobs, quests = logMobs(area)
	for k = 1, #mobs, 2 do add(ns.NpcTargetName(mobs[k]), "mob", nearestWithin(mobs[k + 1], area, px, py, ROW_NEAR), mobs[k]) end
	-- (the step's first, the rest nearest first, ROW_MAX in all)
	local rest = {}
	for i = first + 1, #out do rest[#rest + 1] = out[i] end
	table.sort(rest, function(a, b) return a.yards < b.yards end)
	local row = {}
	for i = 1, first do row[#row + 1] = out[i] end
	for _, r in ipairs(rest) do if #row < ROW_MAX then row[#row + 1] = r end end
	for _, r in ipairs(row) do if r.kind == "mob" then rowQuests(cur, r, quests) end end
	return row
end

function ns.GuideAsYouGo()
	if not (ns.GuideOn and ns.GuideOn()) then return nil end
	local area, px, py = myArea()
	if not (area and px) then return nil end
	local cur = ns.GuidePlan().steps[1]   -- (the plan as it is, never a pass of its own: 2026-12-18's Details > Speed, a whole pass in one frame)
	local skip, skipKey = {}, {}
	if cur and cur.st then for _, q in ipairs(cur.quests or { cur.st.q }) do skip[q] = true; skipKey[#skipKey + 1] = q end end
	skipKey = table.concat(skipKey, ",")
	-- (each quest's mobs' spawns on this map, and its words, kept while your log, the map and the step's quests are the
	-- same: only how near they are is looked at again. 2026-12-06, the owner's profiler at 23 in the Barrens, each redraw
	-- of the Next box decoded every quest's mobs and worded each)
	local entries = ns.QuestLogEntries and ns.QuestLogEntries() or {}
	local v = ns.QuestLogVersion and ns.QuestLogVersion()
	local c = goKept
	if not (c and v and c.v == v and c.area == area and c.skip == skipKey and c.qdb == ns.qdb and c.db == ns.db) then
		c = { v = v, area = area, skip = skipKey, qdb = ns.qdb, db = ns.db }
		for _, e in ipairs(entries) do
			local Q = not e.complete and not skip[e.id] and ns.Quest(e.id)
			if Q and Q.obj then
				-- (each mob once: one both killed and dropping an item was counted twice till 2026-12-08)
				local lists, onMap = {}, false
				for nid in pairs(ns.QuestMobSet(e.id)) do
					local n = ns.QNpc(nid)
					local pts = n and n.spawns and n.spawns[area]
					if pts and #pts > 0 then onMap = true end
					lists[#lists + 1] = pts or false
				end
				c[#c + 1] = { e = e, Q = Q, lists = lists, onMap = onMap }
			end
		end
		goKept = v and c or nil
	end
	local out = {}
	for _, x in ipairs(c) do
		local e, Q = x.e, x.Q
		local close = 0
		for _, pts in ipairs(x.lists) do
			if pts then close = close + GS.spawnsNear(pts, px, py, AS_YOU_GO, AS_YOU_GO_SPOTS - close) end
			if close >= AS_YOU_GO_SPOTS then break end
		end
		-- (one whose mobs are spread over the zone: anywhere on their map, Q.spread)
		local near = close >= AS_YOU_GO_SPOTS or (Q.spread and x.onMap)
		if near then
			if not x.text then
				local open
				for _, o in ipairs(e.objectives or {}) do if not o.done then open = o.text; break end end
				-- (as an instruction, "Loot Zhevra Hooves · 0/4": 2026-11-25 in game it was the log's "0/4 Zhevra Hooves")
				local tmap = ns.ObjectiveTargetMap and ns.ObjectiveTargetMap(Q, e) or {}
				local w, cnt = objectiveWords(Q, open, nil, nil, true, open and tmap[open])
				x.text = w and (w .. cnt) or open or questShown(Q, e.id)
			end
			-- (mobs right beside you before one spread over the map: 2026-11-26 review, two spread quests in your log
			-- hid the ones at hand)
			out[#out + 1] = { q = e.id, text = x.text, close = close >= AS_YOU_GO_SPOTS }
		end
	end
	table.sort(out, function(a, b) return (a.close and 1 or 0) > (b.close and 1 or 0) end)
	while #out > 2 do table.remove(out) end
	return #out > 0 and out or nil
end

-- (for the guide's other files: ns.GuideShared)
GS.talkGroup = talkGroup
