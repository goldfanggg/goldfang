-- The quest data this version came with: a release package fills this file (python -m wowgold.release; the companion
-- puts its release's in too). This is the source's placeholder: nothing of its own, so the companion's Quests.lua is
-- used whenever this version can read it (Formats.lua's ns.UseCompanionQuests), else an empty database.
local _, ns = ...
if ns.UseCompanionQuests and ns.UseCompanionQuests(nil) then return end
ns.qdb = ns.qdb or { quests = {}, npcs = {}, objects = {}, items = {}, zones = {} }
