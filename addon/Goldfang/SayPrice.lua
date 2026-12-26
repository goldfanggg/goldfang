-- An item's price for chat (2026-12-22, the owner's yes to "a button instead of automatic replies"): someone asks what an
-- item goes for, you click its link, and "Say price" under the game's item window puts the answer in your chat box. It's
-- sent when you press Enter, in the channel you're typing in: Goldfang never posts anything itself.
local _, ns = ...

local SCAN_FRESH = 86400   -- your own scan beats the region's price for a day

local function plain(v) return type(v) == "string" and not (issecretvalue and issecretvalue(v)) end

-- "[Copper Ore] goes for about 1s 54c at the auction house, 2,600 sold a day in the region"; nil without a price
function ns.SayPriceText(itemID, link)
	if type(itemID) ~= "number" or (issecretvalue and issecretvalue(itemID)) then return nil end
	if not (plain(link) and link:find("|Hitem:", 1, true)) then
		local get = C_Item and C_Item.GetItemInfo
		link = get and select(2, get(itemID)) or nil
		if not plain(link) then link = ns.ItemName(itemID) end
	end
	local region = ns.pricesSource == "snapshot"   -- (the prices this version came with: the region's, not your auction house's)
	local pi = ns.PriceInfo(itemID) or {}
	local version, others = ns.VariantPrice(itemID, link)
	local price = version or ns.Price(itemID)
	local seen, at = ns.Live(itemID)
	if seen and (not price or (region and not version and time() - at < SCAN_FRESH)) then
		return string.format("%s: the cheapest at the auction house was %s, seen %s", link, ns.MoneyApprox(seen), ns.Ago(at))
	end
	if not price or price <= 0 then return nil end
	local out = string.format("%s goes for about %s %s", link, ns.MoneyApprox(price), region and "in this region" or "at the auction house")
	if others then out = out .. " (all versions of it together)" end
	local it = ns.data and ns.data.items and ns.data.items[itemID]
	local sold = pi.spd or (it and it.s)
	if sold and sold >= 1 and not version then
		local n = tostring(math.floor(sold + 0.5)):reverse():gsub("(%d%d%d)", "%1,"):reverse():gsub("^,", "")
		out = out .. ", about " .. n .. " sold a day" .. (ns.pricesSource ~= "goldfang" and not region and " in the region" or "")
	end
	if ns.pricesAt and time() - ns.pricesAt > 86400 and ns.PricesAgeWords then out = out .. " (prices from " .. ns.PricesAgeWords() .. ")" end
	return out
end

-- put it in the chat box: after what you're typing when a box is open, else in a new one. true when it's there
function ns.SayPrice(itemID, link)
	local text = ns.SayPriceText(itemID, link)
	if not text then
		ns.Print("Goldfang has no price for that item yet.")
		return false
	end
	if InCombatLockdown and InCombatLockdown() then
		ns.Print("You're in combat: click it again after the fight.")
		return false
	end
	local U = ChatFrameUtil
	local active = (U and U.GetActiveWindow or ChatEdit_GetActiveWindow or function() end)()
	if active and active.Insert and active.GetText and (active:GetText() or "") ~= "" then
		active:Insert((active:GetText():find("%s$") and "" or " ") .. text)
		return true
	end
	local open = U and U.OpenChat or ChatFrame_OpenChat
	if not open then
		ns.Print(text)
		return false
	end
	open(text)
	return true
end

-- Details > Gold's "Say a price in chat": an item by name or shift-click
function ns.SayPriceAsk()
	if not ns.Prompt then return end
	ns.Prompt("Item to say the price of (type its name, or shift-click it in your bags):", "", function(t)
		local id = ns.ItemFromText(t)
		if id then return ns.SayPrice(id, t) end
		ns.Print("Goldfang doesn't know that item yet: shift-click it in your bags or a chat link.")
	end)
end

-- the button under the game's item window (a clicked link's): Tooltip.lua's call for each item shown. Its own small frame,
-- so nothing of the game's window is changed; it goes with the window, and when the window shows something else
local button
function ns.SayPriceButton(tooltip, itemID, link)
	if not tooltip or tooltip ~= ItemRefTooltip then return end
	if not ns.SayPriceText(itemID, link) then
		if button then button:Hide() end
		return
	end
	if not button then
		local UI = ns.UI
		button = CreateFrame("Button", nil, ItemRefTooltip, "BackdropTemplate")
		UI.Flat(button)
		local fs = button:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
		fs:SetPoint("CENTER")
		fs:SetText("Say price in chat")
		button:SetSize(UI.num(fs:GetStringWidth(), 100) + 20, 22)
		button:SetPoint("TOPRIGHT", ItemRefTooltip, "BOTTOMRIGHT", 0, -2)
		button:SetScript("OnClick", function(self) ns.SayPrice(self.item, self.link) end)
		button:SetScript("OnEnter", function(self)
			GameTooltip:SetOwner(self, "ANCHOR_BOTTOMRIGHT")
			GameTooltip:SetText("Say price in chat")
			GameTooltip:AddLine("Puts this item's price in your chat box. Press Enter to send it.", 1, 1, 1, true)
			GameTooltip:Show()
		end)
		button:SetScript("OnLeave", function() GameTooltip:Hide() end)
		ns.sayPriceButton = button
		pcall(ItemRefTooltip.HookScript, ItemRefTooltip, "OnTooltipCleared", function() button:Hide() end)
	end
	button.item, button.link = itemID, plain(link) and link or nil
	button:Show()
end
