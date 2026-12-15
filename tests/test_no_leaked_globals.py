"""No leaked globals (2026-12-13): r/wowaddons audits release posts with Ketho's WoW API extension, which flags global
variables an addon writes. Goldfang's files keep everything on their shared table (ns); the only globals are the ones
the game asks for (saved data, slash commands, key binding labels) and three Goldfang-named hooks:
GoldfangNS (Goldfang Guide's Link.lua reads it), GoldfangCurrentItems (the tests' look at the open window) and
GoldfangSpeedTotals (dev/GoldfangPerf). A new one fails here: make it a local or an ns field."""
from tests.test_addon_lua import load_addon

ALLOWED = {
    "GoldfangDB", "SLASH_GOLDFANG1", "SLASH_GOLDFANG2", "BINDING_HEADER_GOLDFANG",
    "BINDING_NAME_CLICK GoldfangItemButton:LeftButton", "BINDING_NAME_CLICK GoldfangTargetButton:LeftButton", "BINDING_NAME_CLICK GoldfangBoxButton:LeftButton",
    "GoldfangNS", "GoldfangCurrentItems", "GoldfangSpeedTotals",
}

# every new global after the mock world is set up, with the file and line that made it
LOG = """
GF_GLOBALS = {}
setmetatable(_G, {__newindex = function(t, k, v)
  local info = debug.getinfo(2, 'Sl')
  if info and not GF_GLOBALS[k] then GF_GLOBALS[k] = info.short_src .. ':' .. (info.currentline or 0) end
  rawset(t, k, v)
end})
"""


def test_the_addon_writes_no_globals_but_the_games():
    L, ns = load_addon(None, setup=LOG)
    fire = L.eval("MOCK.fire")
    fire("ADDON_LOADED", "Goldfang")
    fire("PLAYER_LOGIN")
    fire("PLAYER_ENTERING_WORLD")
    if ns.ShowDetails:
        ns.ShowDetails()
    made = {str(k): str(v) for k, v in L.eval("GF_GLOBALS").items()}
    # (named frames: CreateFrame's name, the game's own global, made by the mock here)
    leaked = {k: v for k, v in made.items() if k not in ALLOWED and not v.startswith("[string")}
    assert not leaked, f"new globals: {leaked}"


# the game's own globals are capitalized but for these; a lowercase name read as a global is a missing local or a typo
# (2026-12-13: Today.lua read `side`, never set, so the Alliance got the Horde's capitals for a trainer)
LOWER_OK = {"debugprofilestop", "issecretvalue", "seterrorhandler", "geterrorhandler", "hooksecurefunc", "securecall",
            "tostringall", "strsplit", "strjoin", "strtrim", "strlower", "strupper", "strfind", "strsub", "strlen",
            "strmatch", "gsub", "format", "tinsert", "tremove", "wipe", "date", "time", "max", "min", "floor", "ceil",
            "abs", "sort", "unpack", "select", "type", "pairs", "ipairs", "next", "print", "error", "pcall", "xpcall",
            "loadstring", "getmetatable", "setmetatable", "rawget", "rawset", "tonumber", "tostring", "bit", "math",
            "string", "table", "coroutine", "debug", "os", "assert", "collectgarbage", "gcinfo", "getfenv", "setfenv"}
READS = """
GF_LOWER = {}
setmetatable(_G, {__index = function(t, k)
  local info = debug.getinfo(2, 'Sl')
  if type(k) == 'string' and k:find('^%l') and info and not info.short_src:find('string', 1, true) and not GF_LOWER[k] then
    GF_LOWER[k] = info.short_src .. ':' .. (info.currentline or 0)
  end
end})
"""


TRAINERS = """local _, ns = ...
ns.data = { generated = 1794500000, trainers = { Skinning = {
  { map = 1457, x = 20, y = 20, side = "A" }, { map = 1454, x = 60, y = 60, side = "H" } } } }"""


def test_no_lowercase_name_is_read_as_a_global():
    for data in (None, TRAINERS):
        _lowercase_reads(data)


def _lowercase_reads(data):
    L, ns = load_addon(data, setup=READS)
    fire = L.eval("MOCK.fire")
    fire("ADDON_LOADED", "Goldfang")
    fire("PLAYER_LOGIN")
    fire("PLAYER_ENTERING_WORLD")
    if ns.ShowDetails:
        ns.ShowDetails()
    for kind in ("Skinning", "Mining", "Herbalism"):
        ns.TrainerWhere(kind)
    seen = {str(k): str(v) for k, v in L.eval("GF_LOWER").items() if str(k) not in LOWER_OK}
    assert not seen, f"read as globals, never set: {seen}"
