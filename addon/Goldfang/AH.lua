-- The auction house's door: AHPanel.lua, Goldfang's panel there, is most of a page's code and none of it is needed till you
-- talk to an auctioneer. Here: that it's open, the events it goes by, and what other files ask at any time.
local _, ns = ...

local ahOpen = false   -- the auctioneer window is open (the main window's steps open AH tabs only then)
function ns.AHIsOpen() return ahOpen end

-- (AHPanel.lua puts its own in their place: until then there's no panel to redraw and no scan of its own)
function ns.SnipeAutoOn() return false end
function ns.AHInvalidate() end
function ns.OnScanProgress() end
function ns.RefreshAH() end

local f = CreateFrame("Frame")
for _, e in ipairs({ "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", "COMMODITY_SEARCH_RESULTS_UPDATED",
	"ITEM_SEARCH_RESULTS_UPDATED", "AUCTION_HOUSE_AUCTION_CREATED", "AUCTION_HOUSE_POST_ERROR", "OWNED_AUCTIONS_UPDATED",
	"AUCTION_CANCELED", "COMMODITY_PRICE_UPDATED", "COMMODITY_PRICE_UNAVAILABLE", "COMMODITY_PURCHASE_SUCCEEDED",
	"COMMODITY_PURCHASE_FAILED", "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED", "AUCTION_HOUSE_BROWSE_RESULTS_ADDED", "UI_ERROR_MESSAGE",
	"AUCTION_HOUSE_THROTTLED_MESSAGE_RESPONSE_RECEIVED" }) do
	pcall(f.RegisterEvent, f, e)
end
f:SetScript("OnEvent", function(_, event, ...)
	if not ns.db or not C_AuctionHouse then return end
	if event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW" or event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then
		local kind = ...
		local T = Enum and Enum.PlayerInteractionType
		if T and kind == T.MailInfo and event == "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" then ns.MailOpened() end
		if not T or kind ~= T.Auctioneer then return end
		ahOpen = event == "PLAYER_INTERACTION_MANAGER_FRAME_SHOW"
		if ahOpen then ns.AHOpened() elseif ns.AHClosed then ns.AHClosed() end
		return
	end
	if ns.AHEvent then ns.AHEvent(event, ...) end
end)
