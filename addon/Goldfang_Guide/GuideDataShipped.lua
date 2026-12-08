-- The leveling route this version came with: a release package fills this file (python -m wowgold.release; the
-- companion puts its release's in too). This is the source's placeholder: nothing of its own, so the companion's
-- GuideData.lua stays unless Goldfang's quest data isn't the companion's or this version can't read it (Formats.lua).
local _, ns = ...
if ns.qdb and ns.UseCompanionGuide and not ns.UseCompanionGuide() and (ns.qdbFrom ~= "companion" or ns.DataRejected("guide")) then
	for _, k in ipairs({ "camps", "dsteps", "drun", "dungeons", "esteps", "events", "notes", "rep", "steps", "train", "trainSpells", "trainerLists", "trig" }) do ns.qdb[k] = nil end
end
