-- Details > Characters: what your characters own together, and who has an item (2026-12-26). From Holdings.lua's notes of
-- each character's bags, bank and gold, so it works without the companion. Compiled when it's first opened (ns.LaterFile)
local _, core = ...
core.LaterFile("Owned", "OwnedItems", [==[
local _, ns = ...
local UI = ns.UI
local GREY = "|cff8d8b85"
local FOUND = 12
local search

local function redo() if ns.RefreshDetails then ns.RefreshDetails() end end
local function ask()
	ns.Prompt("Find an item (type part of its name, or shift-click it):", "", function(t)
		search = strtrim(t or ""):gsub("^.*|h%[(.-)%]|h.*$", "%1"):lower()
		if search == "" then search = nil end
		redo()
	end)
end

function ns.OwnedItems()
	local have, gold, chars, unseen = ns.HeldAll()
	if chars == 0 then return {} end
	local out, goods, per, found = {}, 0, {}, {}
	for id, list in pairs(have) do
		local each, n, words = ns.LootValue(id), 0, {}
		for _, p in ipairs(list) do
			local q = p.bags + p.bank
			n = n + q
			goods = goods + each * math.max(0, q - p.bound)
			words[#words + 1] = string.format("%s %d%s", p.char, q, p.bags == 0 and " (bank)" or "")
		end
		if search then
			local name = ns.ItemName(id)
			if name and name:lower():find(search, 1, true) then found[#found + 1] = { id = id, name = name, n = n, words = table.concat(words, ", "), v = each * n } end
		end
	end
	local gtip = "Each character's gold, as it was when you last played it."
	if #unseen > 0 then gtip = gtip .. " Not known yet, till you log in on them: " .. table.concat(unseen, ", ") .. "." end
	out[1] = { lead = "What your characters own together, as each was last seen.", tiles = {
		{ label = "Everything", value = UI.Coin(math.floor(gold + goods), true), tip = "The gold and the goods together." },
		{ label = "Gold", value = UI.Coin(gold, true), tip = gtip },
		{ label = "Goods", value = UI.Coin(math.floor(goods), true), tip = "What's in the bags and banks at what it sells for, soulbound items left out. A bank counts once you've opened it." },
	} }
	out[2] = { title = search and "Looking for \"" .. search .. "\"" or "Find an item", icon = "Interface\\Icons\\INV_Misc_Spyglass_02",
		sub = search and "Click to look for something else, or right-click to close the list." or "It shows which of your characters has it, in bags or bank.",
		onClick = ask, onRightClick = search and function() search = nil; redo() end or nil }
	if search then
		table.sort(found, function(a, b) if a.name ~= b.name then return a.name < b.name end return a.id < b.id end)
		for i = 1, math.min(FOUND, #found) do
			local x = found[i]
			out[#out + 1] = { title = x.name .. (x.n > 1 and " x" .. x.n or ""), sub = x.words, item = x.id, value = x.v > 0 and UI.Coin(math.floor(x.v), true) or nil }
		end
		if #found == 0 then out[#out + 1] = { text = GREY .. "None of your characters has one, as far as Goldfang has seen.|r" } end
		if #found > FOUND then out[#out + 1] = { text = GREY .. (#found - FOUND) .. " more: type more of the name to narrow it down.|r" } end
	end
	return out
end
]==])
