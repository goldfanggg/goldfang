-- Goldfang times itself (2026-12-06, the owner: "is there a way we can pre-emptively do something to detect that it will
-- stutter?" -> "yes do all three"; the speed check had missed a 13 ms spike that real play had: its characters carried
-- no quest items). Goldfang's own event handlers, its frames' OnUpdate work, its tickers and the guide's main passes are
-- each timed with the client's millisecond clock (debugprofilestop): one read either side, nothing made per call.
-- A call over SLOW_MS is noted in GoldfangDB.speed: its tag (the event, the pass, the frame), how many times, the worst,
-- when last, the version, and for its worst KEEP what you were doing (zone, level, in a fight, the guide step's kind,
-- quests in the log, quest items in the bags). At most MAX_TAGS tags (the mildest goes). The companion shows them, and
-- sends them with error reports when those are shared (wowgold.slowspots). Details > Settings > Help > Speed lists them,
-- worst first, with a reset; /gf speed prints the top few.
--
-- Loaded first, so it knows which frames are Goldfang's: the game hands out frames in the order they're made
-- (EnumerateFrames), so the frames after the last one there was when this file ran, up to the end of Goldfang's last
-- file (Replay.lua), are Goldfang's own; the guide's, the same from its first file to its last (Goldfang_Guide's
-- SpeedMark.lua and SpeedEnd.lua). Their OnEvent and OnUpdate scripts are wrapped then (never a protected or forbidden
-- frame, nor one another addon named), and so is one set on them later (each gets its own SetScript: the minimap
-- button's drag). The passes by name (ns.Timed) at login: the guide's, the Next box's, the map pins', the arrow's.
-- Frames made later (2026-12-06: the Next box, the arrow, a window opened, buttons made as they're needed): once a second
-- (Core.lua's look for new frames) the frames made since the last look are walked (none new: one call), and those that
-- are Goldfang's, named Goldfang... or made on one of its frames, are wrapped the same way. Another addon's (named
-- otherwise, or made on its own or on the screen with no name) are only looked at, never changed: so a frame Goldfang
-- makes after load on the screen itself needs a Goldfang name to be timed (the coin shower's GoldfangCoinShower).
--
-- Memory: only the timing and the counting stay compiled. The parts used now and then (wrapping the frames at load, a
-- new tag or a new worst with what you were doing, the Details page and /gf speed, Replay.lua's snapshot at logout) are
-- kept as text and compiled when they're needed, then let go (a weak cache): the fresh install had ~19 KB to spare under
-- its budget (OWN_KB, tests/test_dryrun.py) and these took ~45 KB compiled.
local _, ns = ...

-- Goldfang's shared table in two parts, the first NAMES in ns itself, the rest behind it: a table over 1,024 names is
-- given 2,048 slots, 40 KB more, and there were 1,192 (2026-12-23). Read and set as one, ns.X, wherever X is
do
	local NAMES, n, more = 1000, 0, {}
	setmetatable(ns, { __index = more, __newindex = function(t, k, v)
		if n < NAMES and v ~= nil and more[k] == nil then
			n = n + 1
			rawset(t, k, v)
		else
			more[k] = v
		end
	end })
end

-- (shared with the parts compiled later)
local P = { SLOW_MS = 5, KEEP = 3, MAX_TAGS = 40, wrapped = setmetatable({}, { __mode = "k" }), marks = {} }
local SLOW_MS = P.SLOW_MS
local src, kept = {}, setmetatable({}, { __mode = "v" })

-- a part's code, kept as text: without its indentation, comment lines and blank lines, nor the spaces round = , ( ) { }
-- < > ~ * / + (outside its "strings": a part's code has no other kind, nor a comment after code on a line)
function ns.SpeedLater(name, code)
	local lits = {}
	code = code:gsub("\n[\t ]+", "\n"):gsub("\n%-%-[^\n]*", "")
	code = code:gsub('%b""', function(s) lits[#lits + 1] = s; return "\1" .. #lits .. "\1" end)
	code = code:gsub("[ \t]*([=,%(%){}<>~%*/%+])[ \t]*", "%1"):gsub("\n\n+", "\n")
	src[name] = (code:gsub("\1(%d+)\1", function(i) return lits[tonumber(i)] end))
end
-- a part, compiled when asked (and kept while it's in use)
local function part(name)
	local m = kept[name]
	if not m then
		m = assert(loadstring(src[name], "=Goldfang Speed " .. name))(ns, P)
		kept[name] = m
	end
	return m
end
P.part, ns.SpeedPart = part, part
ns.SpeedParts = function() return P end   -- (tests)

-- The text of the files kept as text (ns.LaterFile, below), with its commonest words and signs each held as a byte or two
-- the code itself never uses, and put back as they were, to the byte, before it's compiled: 360 KB held as ~235
-- (2026-12-30, the memory budget: the auction, mailbox and merchant panels had to be compiled again). The first 24 words
-- and 12 signs get one byte, the rest two. Any list works, a new one only shrinks better: they're the commonest ones
-- (a word with the space after it, if it has one; the signs between tabs)
local WORDS = "local |and |or |end|then |string|format|return |if |items |function |ns|items|for |ipairs|then|the |function|not |" ..
	"title |in |your |item|Interface|elseif |table|Goldfang |pillStyle |onClick |header |SetPoint|PlainShort|sub |concat|" ..
	"from |true|label |item |PlayerName|settings|name|value |gold |what |math|Money|false|you |level |name |end |icon |" ..
	"floor|tip |vendor |to |toggleRow|tostring|profit |click |text |Icons|prof|true |note |where |companion |CreateFontString|" ..
	"panel|vendor|nil|companion|frame|hours |guide |pill |right |characters|crafts |on |money|GREY |price |Plain|GREY|" ..
	"this |MoneyShort|nil |sell |steps |rows |quest |WHITE|anyCopy|out |kind |list |Click|do |quests |pairs|GameFontHighlightSmall|" ..
	"prof |key |best|it |TOPLEFT|level|character|auction |ClearAllPoints|more |match|best |list|lines |msg |RefreshPlan|" ..
	"GameTooltip|bought |when |steps|after |Details |zone |money |false |plan|mats |have |Print|price|step|at |title|of |" ..
	"Goldfang|CreateFrame|each |skill |learn |INV_Misc_Coin_02|tonumber|route|SetJustifyH|add|with |qty |first |cost |" ..
	"SetText|rank |out|gold|statShort|here |Your |The |lines|quests|player|character |TOPRIGHT|RefreshTracker |RefreshDetails |" ..
	"LiveProfessions|INV_Misc_Map_01|crafts|prices |groups |that |its |training |total |questing |prices|TextButton|SetScript|" ..
	"keep |data|RefreshPlan |skill|max |about |RefreshTracker|RefreshDetails|week|showItem |expected |copyFrame|action |" ..
	"sells |profit|parts|next |last |buy |trainer|parts |before |GuideChanged|plain|characters |PlayerName |type|rows|" ..
	"adviceFor|LiveProfessions |usual |training|sold |part |over |now |break |OVERLAY|who |week |guide|max|UnitLevel|unavailable|" ..
	"them |nothing "
local SIGNS = " = \t, \t\", \t] = { \t= \"\t= \t] = \t) \t)\n\t), \t() \t[#\t == \t) .. \"\t \" .. \t_, \t = {}\n\t = { \t > \t" ..
	" = {},\t + \t== \"\t\" .. \t: \" ..\t, \", \"\t(\"%\t\" }\n\t.\", \t()\n\t{}) \t\", \"\t \" ..\n\t, \"\t == \"\t" ..
	"\") \t) == \"\t = \"\t\" ..\n\"\t= {}\n\t\")\n\t.\",\n\t ~= \t\",\n\t\"\") ..\t)) \t:\" .. \t .. \" \t) > \t))\n\t" ..
	" - \t.\" },\n\t\") .. \t)\", \t >= \t = ...\t * \t\"\", \t\" .. (\t) >= \t),\n"
local ONE, TWO = "[\1-\8\11\12\14-\25\127\192\193\245-\255]", "[\26-\31]%w"
local books = setmetatable({}, { __mode = "v" })   -- (made again when needed)
local function book(back)
	local t = books[back]
	if t then return t end
	t = {}
	local ones, twos = {}, {}
	for b = 1, 255 do if string.char(b):find(ONE) then ones[#ones + 1] = string.char(b) end end
	for b = 26, 31 do
		for c = 48, 122 do
			if string.char(c):find("%w") then twos[#twos + 1] = string.char(b, c) end
		end
	end
	local n1, n2 = 0, 0
	local function add(list, sep, singles)
		local i = 0
		for w in list:gmatch("[^" .. sep .. "]+") do
			i = i + 1
			local c
			if i <= singles then n1 = n1 + 1; c = ones[n1] else n2 = n2 + 1; c = twos[n2] end
			if back then t[c] = w else t[w] = c end
		end
	end
	add(WORDS, "|", 24)
	add(SIGNS, "\t", 12)
	books[back] = t
	return t
end
local SIGN = "[%p \n]"
local RUN = SIGN .. SIGN .. (SIGN .. "?"):rep(4)
local function pack(code)
	if code:find(ONE) or code:find("[\26-\31]") then return code, false end   -- (one that uses those bytes: as it is)
	local t = book(false)
	return code:gsub("[%a_][%w_]* ?", t):gsub(RUN, t), true
end
local function unpacked(code)
	local t = book(true)
	return (code:gsub(TWO, t):gsub(ONE, t))
end
P.pack, P.unpacked = pack, unpacked   -- (tests)

-- a whole file that's rarely needed (a page you open, /gf check, Report a problem), kept as text without its
-- indentation and comment lines till one of its functions (names, spaces between) is first called: text takes a third
-- of the memory the compiled file does, for everyone from the login. 2026-12-26: four files, ~130 KB. The file's code is
-- as any other's, between [==[ and ]==], its first line its own `local _, ns = ...`; nothing of it may be read at load
-- (2026-12-27: the comments after code go too, and the line ends' CRs: ~10 KB. One with a quote or a ] in it stays, since
-- what looks like a comment could be the rest of a string)
function ns.LaterFile(name, names, code)
	code = ("\n" .. code):gsub("\r", ""):gsub("\n[\t ]+", "\n"):gsub("\n%-%-[^\n]*", "")
		:gsub("[\t ]+%-%- [^\n\"'%]]*\n", "\n")
	local packed
	code, packed = pack(code)
	local stubs = {}
	local function load()
		if not code then return end
		local c, was = packed and unpacked(code) or code, {}
		code = nil
		for i, s in ipairs(stubs) do was[i] = s[1][s[2]] end
		assert(loadstring(c, "=Goldfang " .. name))("Goldfang", ns)
		-- (one that something put its own in place of meanwhile stays that)
		for i, s in ipairs(stubs) do if was[i] ~= s[3] then s[1][s[2]] = was[i] end end
		stubs = nil
	end
	for fn in names:gmatch("%S+") do
		-- ("P.weekItems": one of a table of ns the files share)
		local tbl, key = fn:match("^(%w+)%.(%w+)$")
		local at = tbl and ns[tbl] or ns
		key = key or fn
		local stub
		stub = function(...)
			load()
			if at[key] == stub then error("Goldfang " .. name .. ": no " .. fn, 0) end
			return at[key](...)
		end
		at[key] = stub
		stubs[#stubs + 1] = { at, key, stub }
	end
end

-- ------------------------------------------------------------------------- timing (compiled: it runs in play)
-- a slow one, d ms, noted by the "note" part (ev: an event's name, added to the tag only now)
local function slow(tag, ev, d)
	local ok, N = pcall(part, "note")
	if ok then pcall(N.note, ev and tag .. tostring(ev) or tag, d) end
end
P.slow = slow
ns.SpeedSlow = function(tag, d) slow(tag, nil, d) end   -- (a moment timed by its own code: the guide pass's stretches)
-- every timed call's running total, by tag and event: { ms, calls } (2026-12-11, the owner on stutters as fights end,
-- "maybe we can build something separate to monitor performance of addons that's useful to you??": the developer addon
-- dev/GoldfangPerf reads it before and after each fight's end, GoldfangSpeedTotals, to say which of Goldfang's parts ran)
-- (kept only once a tool has asked for them, the first call to GoldfangSpeedTotals: a player without one pays a test a
-- call, tests/test_speed.py's limits)
local totals, keeping = {}, false
local function add(tag, ev, d)
	local t = totals[tag]
	if not t then t = {}; totals[tag] = t end
	local r = t[ev or ""]
	if not r then r = { 0, 0 }; t[ev or ""] = r end
	r[1], r[2] = r[1] + d, r[2] + 1
end
GoldfangSpeedTotals = function() keeping = true; return totals end
local function done(tag, ev, t0, ...)
	local d = debugprofilestop() - t0
	if keeping then add(tag, ev, d) end
	if d > SLOW_MS then slow(tag, ev, d) end
	return ...
end
-- fn timed under tag (fn as it is where the client has no clock)
function ns.Timed(tag, fn)
	if type(fn) ~= "function" or not debugprofilestop then return fn end
	local w = function(...)
		local t0 = debugprofilestop()
		return done(tag, nil, t0, fn(...))
	end
	P.wrapped[w] = true
	return w
end
-- an OnEvent script timed under its event's name, after prefix
function P.timedEvent(prefix, h)
	local w = function(self, event, ...)
		local t0 = debugprofilestop()
		return done(prefix, event, t0, h(self, event, ...))
	end
	P.wrapped[w] = true
	return w
end
-- an OnUpdate script timed (two arguments, no answers: cheaper than ns.Timed's, as it runs every frame)
function P.update(tag, fn)
	local w = function(self, dt)
		local t0 = debugprofilestop()
		fn(self, dt)
		local d = debugprofilestop() - t0
		if keeping then add(tag, nil, d) end
		if d > SLOW_MS then slow(tag, nil, d) end
	end
	P.wrapped[w] = true
	return w
end

-- ------------------------------------------------------------------------- Goldfang's frames, and those made later
local ours = setmetatable({}, { __mode = "k" })   -- frame -> "Goldfang" or "Guide"
P.ours = ours
local function nameOf(f) return f:GetName() end
local function parentOf(f) return f:GetParent() end
P.nameOf = nameOf
-- a frame's tag for its updates: its name, else the nearest named frame it's on
function P.tagOf(f, who)
	local g = f
	for _ = 1, 8 do
		local okN, n = pcall(nameOf, g)
		if okN and type(n) == "string" then return g == f and n or ("Every frame: " .. n .. " (part)") end
		local okP, p = pcall(parentOf, g)
		if not okP or not p then break end
		g = p
	end
	return "Every frame: " .. (who or "Goldfang") .. " (made later)"
end
-- Goldfang's frames' own SetScript: an OnEvent or OnUpdate set later is timed too (each kind of frame's own SetScript,
-- found once, does the setting)
local setOf = setmetatable({}, { __mode = "k" })
function P.setScript(f, kind, fn)
	if fn and (kind == "OnUpdate" or kind == "OnEvent") and not P.wrapped[fn] and debugprofilestop then
		local who = ours[f]
		if kind == "OnUpdate" then fn = P.update(P.tagOf(f, who), fn) else fn = P.timedEvent(who == "Guide" and "Guide: " or "", fn) end
	end
	local mt = getmetatable(f)
	local set = type(mt) == "table" and setOf[mt]
	if not set then
		f.SetScript = nil
		set = f.SetScript
		f.SetScript = P.setScript
		if type(mt) == "table" then setOf[mt] = set end
	end
	return set(f, kind, fn)
end
-- the frames made since the last look (Core.lua's, once a second): Goldfang's wrapped ("wrap" part's claim). One call
-- when there are none; not in a fight (then the next look after it). At most LATE_MS a look, then on from there a
-- second later (2026-12-07 in game, the owner after handing in a quest: "Every frame: Goldfang #4" 92.9 ms, 6 times:
-- other addons made hundreds of frames at once, a fight's worth waiting too, and one look walked them all)
local LATE_MS, LATE_EACH = 1, 50   -- (the clock read every LATE_EACH frames)
P.LATE_MS = LATE_MS
function ns.SpeedLate()
	local f = P.lateFrom
	if not f or (InCombatLockdown and InCombatLockdown()) then return end
	f = EnumerateFrames(f)
	local found
	local t0, n = debugprofilestop and debugprofilestop(), 0
	while f do
		n = n + 1
		if n >= LATE_EACH then
			n = 0
			if t0 and debugprofilestop() - t0 > P.LATE_MS then break end
		end
		if not ours[f] then
			local okN, name = pcall(nameOf, f)
			local who
			if okN and type(name) == "string" then
				if name:find("^Goldfang") then who = "Goldfang" end
			else
				local okP, p = pcall(parentOf, f)
				who = okP and p and ours[p]
			end
			if who then
				ours[f] = who
				found = found or {}
				found[#found + 1] = f
			end
		end
		P.lateFrom = f
		f = EnumerateFrames(f)
	end
	if found then
		local ok, W = pcall(part, "wrap")
		if ok then for i = 1, #found do pcall(W.claim, found[i]) end end
	end
end

-- The parts, by ns.SpeedPart(name): "wrap" marks where each addon's frames start and end (this file and Replay.lua,
-- Goldfang_Guide's SpeedMark.lua and SpeedEnd.lua) and at login (Core.lua's) times the passes by name; "show" is
-- Details > Settings > Help > Speed (Details.lua) and /gf speed (Core.lua); "replay" is Replay.lua's snapshot, taken at
-- logout (Core.lua's); "note" notes a slow moment.

-- ========================================================================= the parts compiled when needed
-- (each is a chunk run with (ns, P) that returns its functions)

-- wrapping the frames as each addon's last file is loaded, and the passes by name at login
ns.SpeedLater("wrap", [==[
local ns, P = ...
local W = {}
-- the last frame there is now (from: one known before it, so only the newer ones are walked)
local function lastFrame(from)
	if not EnumerateFrames then return nil end
	local f = from and EnumerateFrames(from) or (not from and EnumerateFrames()) or nil
	local last = from
	while f do last = f; f = EnumerateFrames(f) end
	return last
end
-- "Goldfang" / "Guide": an addon's first file; "Goldfang end" / "Guide end": its last (its frames wrapped then)
function W.mark(who)
	local M = P.marks
	local addon = who:match("^(%S+) end$")
	if addon then
		-- (the frames made after it: looked at once a second, ns.SpeedLate)
		M.last = W.since(addon) or M.last
		P.lateFrom = M.last
	elseif not M[who] then
		M[who] = { from = lastFrame(M.last or (M.Goldfang and M.Goldfang.from)) }
	end
end
local function protected(f) return f:IsProtected() end
local function forbidden(f) return f:IsForbidden() end
local function shut(f)
	local okP, p = pcall(protected, f)
	local okF, fb = pcall(forbidden, f)
	return (okP and p) or (okF and fb)
end
-- one of the addon's frames as it loaded (n: its place among them, the tag of an unnamed one's updates)
function W.frame(f, who, n)
	local okN, name = pcall(P.nameOf, f)
	name = okN and type(name) == "string" and name or nil
	if name and not name:find("^Goldfang") then return end
	P.ours[f] = who
	if not shut(f) then W.take(f, who, name or ("Every frame: " .. who .. " #" .. n)) end
end
-- one made later (ns.SpeedLate found it Goldfang's)
function W.claim(f)
	if not shut(f) then W.take(f, P.ours[f] or "Goldfang") end
end
-- its scripts timed now, and any set on it later (its own SetScript)
function W.take(f, who, tag)
	if rawget(f, "SetScript") == nil then f.SetScript = P.setScript end
	local ev = f:GetScript("OnEvent")
	if ev and not P.wrapped[ev] then f:SetScript("OnEvent", P.timedEvent(who == "Guide" and "Guide: " or "", ev)) end
	local up = f:GetScript("OnUpdate")
	if up and not P.wrapped[up] then f:SetScript("OnUpdate", P.update(tag or P.tagOf(f, who), up)) end
end
W.update = P.update
function W.since(who)
	local m = P.marks[who]
	if not m or m.ended or not EnumerateFrames or not debugprofilestop then return nil end
	m.ended = true
	local f = m.from and EnumerateFrames(m.from) or (not m.from and EnumerateFrames()) or nil
	local last, n = m.from, 0
	while f do
		n, last = n + 1, f
		if not (InCombatLockdown and InCombatLockdown()) then pcall(W.frame, f, who, n) end
		f = EnumerateFrames(f)
	end
	return last
end
local PASSES = { GuidePassStep = "Guide: working out the steps", GuideChanged = "Guide: showing the step",
	RefreshTracker = "Guide box", RefreshPins = "Map pins", RefreshDetails = "Details window",
	UpdateGuideButtons = "Quest item button", ArrowUpdate = "Arrow", PartySend = "Party sync", OnBagsChanged = "Bags",
	WalkPump = "Walking routes", SampleCrowd = "Every 10 s: mobs and players near" }
function W.passes()
	for name, tag in pairs(PASSES) do
		local fn = ns[name]
		if type(fn) == "function" and not P.wrapped[fn] then ns[name] = ns.Timed(tag, fn) end
	end
end
-- at login (Core.lua's): the passes by name
W.login = W.passes
return W
]==])

-- a new tag, and a new worst with what you were doing then
ns.SpeedLater("note", [==[
local ns, P = ...
local N = {}
local secret = ns.Secret
function N.add(S, tag, ms)
	if type(S.n) ~= "number" then S.n = 0; for _ in pairs(S.tags) do S.n = S.n + 1 end end
	if S.n >= P.MAX_TAGS then
		local low, lowMs
		for k, x in pairs(S.tags) do
			local w = type(x) == "table" and x.worst or 0
			if not lowMs or w < lowMs then low, lowMs = k, w end
		end
		if not low or ms <= lowMs then return nil end
		S.tags[low], S.n = nil, S.n - 1
	end
	local r = { n = 0, worst = 0, total = 0, w = {} }
	S.tags[tag], S.n = r, S.n + 1
	return r
end
local function questItems()
	local t = GetTime and GetTime() or 0
	if P.bagAt and t - P.bagAt < 10 and t >= P.bagAt then return P.bagQ end
	P.bagAt = t
	local C = C_Container
	if not (C and C.GetContainerNumSlots and C.GetContainerItemQuestInfo and ns.BagQuestItems) then P.bagQ = nil; return nil end
	P.bagQ = #ns.BagQuestItems()
	return P.bagQ
end
function N.worst(r, ms, t)
	local e = { ms = ms, t = t }
	local ok, z = pcall(GetRealZoneText or function() end)
	if ok and type(z) == "string" and not secret(z) and z ~= "" then e.z = z end
	local lv = UnitLevel and UnitLevel("player")
	if type(lv) == "number" and not secret(lv) then e.lv = lv end
	if ns.InCombat() then e.c = 1 end
	local todo = ns.GuideTodo and ns.GuideOn and ns.GuideOn() and ns.GuideTodo()
	local s = type(todo) == "table" and todo[1]
	local st = type(s) == "table" and (s.st or s)
	if type(st) == "table" and type(st.k) == "string" then e.k = st.k end
	local Q = C_QuestLog
	local n = (Q and Q.GetNumQuestLogEntries and Q.GetNumQuestLogEntries())
	if type(n) == "number" and not secret(n) then e.l = n end
	e.q = questItems()
	r.w = type(r.w) == "table" and r.w or {}
	local w = r.w
	local at = #w + 1
	for i = 1, #w do if ms > (w[i].ms or 0) then at = i; break end end
	table.insert(w, at, e)
	while #w > P.KEEP do table.remove(w) end
end
function N.version()
	local meta = C_AddOns and C_AddOns.GetAddOnMetadata
	local ok, v = pcall(meta or function() end, "Goldfang", "Version")
	return ok and type(v) == "string" and v or nil
end
function N.note(tag, ms)
	local db = ns.db
	if not db then return end
	local S = db.speed
	if type(S) ~= "table" or type(S.tags) ~= "table" then
		S = { since = time(), tags = {}, n = 0 }
		db.speed = S
	end
	ms = math.floor(ms * 10 + 0.5) / 10
	local r = S.tags[tag]
	if type(r) ~= "table" then
		-- (room made when it's full: the mildest goes, if this one is worse)
		r = N.add(S, tag, ms)
		if not r then return end
	end
	-- (a tag's times are one version's: noted again under a newer one it starts over. The old one's worst went on under
	-- the new one's number, so a stutter fixed since read as still there. 2026-12-26)
	local v = N.version()
	if v and r.v ~= v then
		if r.v then r.n, r.total, r.worst, r.w = 0, 0, 0, {} end
		r.v = v
	end
	local t = time()
	r.n, r.total, r.last = (r.n or 0) + 1, (r.total or 0) + ms, t
	if ms > (r.worst or 0) then r.worst = ms end
	local w = r.w
	if type(w) ~= "table" or #w < P.KEEP or ms > (w[#w].ms or 0) then N.worst(r, ms, t) end
end
return N
]==])

-- Details > Settings > Help > Speed and /gf speed
ns.SpeedLater("show", [==[
local ns, P = ...
local V = {}
local KIND = { a = "picking up", t = "handing in", c = "questing", use = "using an item", fly = "flying", train = "training",
	grind = "grinding" }
local ago = ns.Ago
local function plural(n, one) return n .. " " .. one .. (n == 1 and "" or "s") end
function V.reset() if ns.db then ns.db.speed = { since = time(), tags = {}, n = 0 } end end
function V.doing(e)
	if type(e) ~= "table" then return "" end
	local p = {}
	if e.z then p[#p + 1] = e.z end
	if e.lv then p[#p + 1] = "level " .. e.lv end
	if e.c then p[#p + 1] = "in a fight" end
	if e.k then p[#p + 1] = KIND[e.k] or e.k end
	if e.l then p[#p + 1] = plural(e.l, "quest") end
	if e.q then p[#p + 1] = plural(e.q, "quest item") end
	return table.concat(p, ", ")
end
function V.spots()
	local S = ns.db and ns.db.speed
	local out = {}
	for tag, r in pairs(type(S) == "table" and type(S.tags) == "table" and S.tags or {}) do
		if type(r) == "table" and type(r.worst) == "number" then
			out[#out + 1] = { tag = tostring(tag), worst = r.worst, n = r.n or 1, last = r.last, v = r.v, w = r.w }
		end
	end
	table.sort(out, function(a, b) if a.worst ~= b.worst then return a.worst > b.worst end return a.tag < b.tag end)
	return out
end
function V.items()
	local spots = V.spots()
	local S = ns.db and ns.db.speed
	local since = type(S) == "table" and type(S.since) == "number" and date("%b %d", S.since)
	local items = { { header = "Slow moments", note = "Goldfang's own work over " .. P.SLOW_MS .. " ms at a time" } }
	if #spots == 0 then
		items[2] = { text = "None" .. (since and (" since " .. since) or "") .. ": anything that is will be listed here." }
	else
		items[2] = { text = plural(#spots, "spot") .. (since and (" since " .. since) or "") ..
			", worst first. Hover one for what you were doing then." }
	end
	for _, s in ipairs(spots) do
		local tip = {}
		for _, e in ipairs(type(s.w) == "table" and s.w or {}) do
			tip[#tip + 1] = string.format("%.1f ms %s: %s", e.ms or 0, ago(e.t), V.doing(e))
		end
		items[#items + 1] = { title = s.tag, sub = plural(s.n, "time") .. ", last " .. ago(s.last) .. (s.v and (" (" .. s.v .. ")") or ""),
			value = string.format("%.1f ms", s.worst), tip = table.concat(tip, "\n") }
	end
	items[#items + 1] = { title = "Reset the list", sub = "Clear the list (handy after an update)",
		click = "Click: clear it.", onClick = function()
			V.reset()
			if ns.RefreshDetails then ns.RefreshDetails() end
		end }
	return items
end
function V.command(arg)
	arg = strtrim and strtrim(arg or "") or (arg or "")
	local say = ns.Print or print
	if arg == "reset" then
		V.reset()
		return say("speed: the slow moments list is cleared.")
	end
	local spots = V.spots()
	if #spots == 0 then
		return say("speed: nothing over " .. P.SLOW_MS .. " ms on record.")
	end
	say("speed: " .. plural(#spots, "slow spot") .. " (over " .. P.SLOW_MS .. " ms), worst first (/gf speed reset clears):")
	for i = 1, math.min(5, #spots) do
		local s = spots[i]
		local doing = V.doing(type(s.w) == "table" and s.w[1])
		say("  " .. s.tag .. ": " .. string.format("%.1f", s.worst) .. " ms, " .. plural(s.n, "time") .. ", last " .. ago(s.last) ..
			(doing ~= "" and (" (" .. doing .. ")") or ""))
	end
end
return V
]==])

part("wrap").mark("Goldfang")   -- (Replay.lua, Goldfang's last file, marks the end)
