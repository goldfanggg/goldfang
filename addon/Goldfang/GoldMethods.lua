-- Gold methods by WoW Forever's rules (wowgold/goldmethods.py; reports/WoW Forever gold methods update.md).
-- Generated: python -m wowgold.goldmethods. Don't edit.
local _, ns = ...
ns.goldMethods = {
	-- a vendor sells these at a fixed price (copper): advice values them at no more than that
	caps = { [12363] = 500000, [13468] = 500000 },
	-- classes whose class quests give the riding and mount at these levels (the .py's CLASS_QUEST_RIDING)
	classRiding = { PALADIN = { [40] = true, [60] = true }, WARLOCK = { [40] = true, [60] = true } },
	-- the level 60 class mount's quest chain: gold its quests and vendors ask (copper), and the materials it takes
	classMount = { PALADIN = { name = "Charger", money = 3620000, mats = { [8836] = 10, [12360] = 6, [12800] = 1, [14047] = 40, [18335] = 1 } }, WARLOCK = { name = "Dreadsteed", money = 4060000, mats = { [9264] = 10, [11370] = 25, [12360] = 3, [14344] = 6, [15416] = 35 } } },
	-- class farms players report (not measured): "cls|level|low|high|zone|title|where|needs|nerf|risk|more"
	farms = {
		"ROGUE|58|45|55|blackrock depths|Pickpocket Blackrock Depths|Blackrock Depths, a stealth lap of its pockets|Rogue 58+, Master of Deception 3/3; Lockpicking 250 for the boxes|Nov 25: poisons and Blinding Powder bind on pickup, for now|Low; a death costs most of the hour|70-100g/h with Loregrain and Plugger killed too (a boss farm); about 80% of it is coin",
		"HUNTER|60|55|90|dire maul|Dire Maul North Tribute|Dire Maul North, the Tribute run|Hunter 60, and a second player outside to reset it|Dec 7: the Tribute chest's bind-on-pickup loot only goes to players there for the kill|Nerfed twice (hunter damage cut Dec 4); shares the hourly cap with Dire Maul East|Selling Tribute runs to others is a gray area: keep to your own loot",
		"DRUID|60|50|60|blackrock depths|Blackrock Depths bosses|Blackrock Depths, five bosses|Feral Druid 60|Nov 20: 5 dungeon entries an hour (was 10)|Low|",
		"WARLOCK|60|45|45|maraudon|Maraudon last bosses|Maraudon, the last bosses|Warlock 60|Nov 20: 5 dungeon entries an hour (was 10)|Resetting from the water reportedly ports you to Orgrimmar|",
		"PRIEST|60|45|45|maraudon|Maraudon last bosses|Maraudon, the last bosses|Shadow Priest 60, the Scepter of Celebras|Nov 20: 5 dungeon entries an hour (was 10)|Resetting from the water reportedly ports you to Orgrimmar|",
		"WARRIOR|60|45|55|krol'dok stronghold|Krol'dok Stronghold full clear|Krol'dok Stronghold, the whole dungeon|Warrior 60|Nov 20: 5 dungeon entries an hour (was 10)|An hour-long run|Part of it is bind-on-equip Warplate",
		"PALADIN|60|45|100|scarlet monastery|Scarlet Monastery Armory and Cathedral|Scarlet Monastery, Armory and Cathedral|Protection Paladin 60, damage-on-block gear|Nov 20: 5 dungeon entries an hour (was 10)|The Monastery's chest farm was already hotfixed|Consecration hits only 4 targets at full damage, so Stratholme pays ~6-12g/h now (vendor value)",
		"MAGE|60|35|50|dire maul|Dire Maul North hyenas|Dire Maul North, hyena pulls|Frost Mage 60|Nov 20: 5 dungeon entries an hour (was 10)|Frost Nova breaks on Blizzard damage; shares the hourly cap with Dire Maul East|",
	},
}
