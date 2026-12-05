-- Goldfang Guide is the levelling guide, its own addon on top of Goldfang (2026-11-29, the owner: "Some users may not
-- want the leveling guide but want all the gold info"; "go with the two part split"). Its files share Goldfang's
-- namespace: this file's table reads and writes Goldfang's (GoldfangNS, Core.lua), so the guide's files are written as
-- Goldfang's own are (`local _, ns = ...`, `function ns.X`).
local _, ns = ...
local core = GoldfangNS
if core and core ~= ns then
	setmetatable(ns, { __index = core, __newindex = core })
end
