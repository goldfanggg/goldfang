-- Goldfang Guide's frames start here (Goldfang's Speed.lua: each addon's own event handlers and frame updates are timed,
-- and a moment over 5 ms is listed in Details > Settings > Help > Speed). Loaded right after Link.lua (which makes
-- no frames), before any of the guide's frames are made; SpeedEnd.lua, loaded last, marks where they end.
local core = GoldfangNS
if core and core.SpeedPart then core.SpeedPart("wrap").mark("Guide") end
