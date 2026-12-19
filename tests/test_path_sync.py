"""Party sync of learned routes (2026-11-22, the owner approved "Party sync of learned routes"): in a group, your walked
routes and ways out on the map you're on go to the party's Goldfang over addon messages, and theirs are kept apart from
your own and used by the arrow and the map's line (PathSync.lua, Paths.lua)."""
from tests.test_learning import boot, walk

GROUP = """MOCK.sent = {}
  IsInGroup = function() return true end; IsInRaid = function() return false end
  UnitInParty = function() return true end
  C_ChatInfo = C_ChatInfo or {}
  C_ChatInfo.SendAddonMessage = function(prefix, msg, chan)
    table.insert(MOCK.sent, { prefix = prefix, msg = msg, chan = chan, at = MOCK.gametime }) end"""

L_ROUTE = [(40 + i * 0.5, 50.0) for i in range(41)] + [(60.0, 50 - i * 0.5) for i in range(1, 21)]
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def b36(n, w):
    out = ""
    for _ in range(w):
        out = DIGITS[n % 36] + out
        n //= 36
    return out


def edge(ax, ay, dx, dy, n=1):
    return b36((ax * 200 + ay) * 81 + (dx + 4) * 9 + dy + 4, 5) + b36(n, 1)


def client():
    L, ns = boot()
    L.execute(GROUP)
    return L, ns


def run(L, ns, start, secs):
    """the sync's clock: a tick every half second from start for secs; the messages sent meanwhile"""
    t = start
    while t <= start + secs:
        L.execute(f"MOCK.gametime = {t}")
        ns.PathSyncTick(t)
        t += 0.5
    sent = [dict(m.items()) for m in L.eval("MOCK.sent").values()]
    L.execute("MOCK.sent = {}")
    return [m for m in sent if m["msg"].startswith("P1|")]


def deliver(L, msgs, sender="Ayla-Realm", chan="PARTY"):
    for m in msgs:
        L.globals().MOCK.fire("CHAT_MSG_ADDON", "Goldfang", m, chan, sender)


def lua_strings(L, expr):
    """every string (keys and values) in a Lua table"""
    return list(L.eval("""function(t)
      local out, seen = {}, {}
      local function walk(x)
        if type(x) == 'string' then out[#out + 1] = x
        elseif type(x) == 'table' and not seen[x] then seen[x] = true; for k, v in pairs(x) do walk(k); walk(v) end end
      end
      walk(t); return out end""")(L.eval(expr)).values())


def test_your_routes_and_ways_out_reach_the_party_and_their_arrow_and_map_line_use_them():
    a_L, a = client()
    walk(a_L, a, L_ROUTE)
    walk(a_L, a, [(41.2, 68.1), (41.6, 68.4), (42.0, 68.8)], inside=True)      # in the Den
    walk(a_L, a, [(42.6, 69.2)])                                                # out of its mouth
    sent = run(a_L, a, 100, 60)
    assert sent and all(m["prefix"] == "Goldfang" and m["chan"] == "PARTY" and len(m["msg"]) <= 255 for m in sent)
    assert sent[0]["at"] >= 105                                                 # a few seconds on the map first
    gaps = [y["at"] - x["at"] for x, y in zip(sent, sent[1:])]
    assert all(g >= 2 for g in gaps)                                            # one every 2 seconds at most
    assert {m["msg"].split("|")[2] for m in sent} == {"e", "d"}

    b_L, b = client()
    assert b.PathRoute(1441, 40.0, 50.0, 60.0, 40.0) is None                     # nothing walked here yet
    deliver(b_L, [m["msg"] for m in sent])
    r = b.PathRoute(1441, 40.0, 50.0, 60.0, 40.0)
    assert r and abs(list(r.values())[-1].x - 60.25) < 0.5                       # round the corner they walked
    line, walked = b.PathLine(1441, 40.0, 50.0, 60.0, 40.0)
    assert walked and 3 <= len(list(line.values())) <= 6
    door = b.PathDoor(1441, 41.2, 68.1)
    assert door and abs(door.x - 42.75) < 0.3 and abs(door.y - 69.25) < 0.3
    b_L.execute("MOCK.inside = true; MOCK.px, MOCK.py = 0.412, 0.681")
    assert b.PathVia(b_L.table_from({"area": 400, "x": 41.0, "y": 62.0})).kind == "door"
    # kept apart from B's own walking, with no names
    assert b_L.eval("next(GoldfangDB.paths.maps[1441].e)") is None
    assert b_L.eval("next(GoldfangDB.paths.maps[1441].d)") is None
    assert b_L.eval("next(GoldfangDB.paths.maps[1441].pe)") is not None
    assert not any("Ayla" in s for s in lua_strings(b_L, "GoldfangDB.paths"))
    # what B was sent, B doesn't pass on: B has nothing of its own to send
    assert run(b_L, b, 100, 30) == []


def test_the_same_routes_go_once_again_when_they_change_or_someone_joins_and_not_in_combat():
    L, ns = client()
    walk(L, ns, L_ROUTE)
    first = run(L, ns, 100, 60)
    assert first
    assert run(L, ns, 161, 400) == []                                           # nothing new: not sent again
    walk(L, ns, [(20.0, 20.0), (20.5, 20.0), (21.0, 20.0)])                      # more walking: sent at the next round
    again = run(L, ns, 562, 400)
    assert again and len("".join(m["msg"] for m in again)) > len("".join(m["msg"] for m in first))
    # someone joins: they get it, even unchanged
    L.execute("""UnitExists = function(u) return u == 'party1' end
      UnitName = function(u) if u == 'party1' then return 'Ayla' end return 'Tarn', 'Ember' end
      MOCK.fire('GROUP_ROSTER_UPDATE')""")
    assert run(L, ns, 1000, 60)
    # in combat: held, then sent
    L.execute("UnitName = function(u) if u == 'party1' then return 'Brann' end return 'Tarn', 'Ember' end; MOCK.fire('GROUP_ROSTER_UPDATE')")
    L.execute("MOCK.combat = true")
    assert run(L, ns, 2000, 60) == []
    L.execute("MOCK.combat = false")
    assert run(L, ns, 2061, 60)
    # a raid, or out of a group: nothing
    L.execute("IsInRaid = function() return true end; UnitName = function(u) if u == 'party1' then return 'Cara' end return 'Tarn', 'Ember' end")
    L.execute("MOCK.fire('GROUP_ROSTER_UPDATE')")
    assert run(L, ns, 3000, 60) == []


def test_most_walked_first_bounded_per_map_and_only_your_own():
    L, ns = boot()
    for y in (30.25, 60.25, 80.25):                       # three rows of ~180 squares: ~540 edges
        walk(L, ns, [(10.25 + i * 0.5, y) for i in range(180)])
    walk(L, ns, [(10.25 + i * 0.5, 30.25) for i in range(10)])                 # the first few walked again
    msgs = list(ns.PathSyncMessages(1441).values())
    toks = [m.split("|")[3] for m in msgs if m.split("|")[2] == "e"]
    assert sum(len(t) // 6 for t in toks) == 300 and all(len(m) <= 255 for m in msgs)
    assert toks[0][:6] == edge(20, 60, 1, 0, 2)                                  # the most walked first
    L.execute("GoldfangDB.paths.maps[1441].pe = { [123] = 9 }")              # received: never sent on
    assert list(ns.PathSyncMessages(1441).values()) == msgs


def test_a_malformed_message_never_errors_and_stores_nothing():
    L, ns = client()
    ok = edge(100, 100, 1, 0)
    bad = [
        "P1|1441|e|" + ok[:-1],                   # not whole tokens
        "P1|1441|e|ABCDEF",                       # not base 36 lower case
        "P1|1441|e|" + "zzzzz1",                  # square off the map
        "P1|1441|e|" + edge(100, 100, 0, 0),      # to itself
        "P1|1441|e|" + edge(199, 100, 1, 0),      # off the east edge
        "P1|1441|e|" + edge(0, 0, -1, 0),         # off the west edge
        "P1|1441|e|" + edge(100, 100, 1, 0, 0),   # walked 0 times
        "P1|1441|d|zzz1",                         # exit off the map
        "P1|0|e|" + ok, "P1|abc|e|" + ok, "P1|1234567|e|" + ok, "P1|1441|x|" + ok, "P1|1441|e|", "P1|1441|e",
        "P1|1441|e|" + ok * 41,                   # more than a message holds
        "P1|1441|e|" + ok + "|extra", "P1", "P1|", "", "G1|garbage", "P1|1441|e|" + ok + "\n",
    ]
    deliver(L, bad)
    L.globals().MOCK.fire("CHAT_MSG_ADDON", "Goldfang", 12345, "PARTY", "Ayla-Realm")
    L.globals().MOCK.fire("CHAT_MSG_ADDON", "Goldfang", "P1|1441|e|" + ok, "PARTY", None)
    deliver(L, ["P1|1441|e|" + ok], chan="WHISPER")                            # not from your party
    deliver(L, ["P1|1441|e|" + ok], sender="Tarn-Realm")                       # yourself
    deliver(L, ["P1|1441|e|" + ok], chan="GUILD")
    assert L.eval("GoldfangDB.paths == nil or GoldfangDB.paths.maps[1441] == nil")
    assert list(L.eval("MOCK.reported").values()) == []
    # a map the game doesn't have
    L.execute("C_Map.GetMapInfo = function(m) if m == 1441 then return { name = 'Thousand Needles' } end end")
    deliver(L, ["P1|99999|e|" + ok])
    assert L.eval("GoldfangDB.paths == nil or GoldfangDB.paths.maps[99999] == nil")
    # the good one does land, and a mixed message keeps only its good parts
    deliver(L, ["P1|1441|e|" + ok + "zzzzz1" + edge(101, 100, 1, 1, 3)])
    assert L.eval("(function() local n = 0; for _ in pairs(GoldfangDB.paths.maps[1441].pe) do n = n + 1 end return n end)()") == 2


def test_what_the_party_sends_is_capped_and_never_changes_your_own():
    L, ns = client()
    walk(L, ns, [(50.25, 50.25), (50.75, 50.25)])                               # one edge of your own
    own = L.eval("(function() local k, n = next(GoldfangDB.paths.maps[1441].e); return k end)()")
    own_n = L.eval(f"GoldfangDB.paths.maps[1441].e[{own}]")
    # the same edge from the party: yours is kept, it isn't stored again
    deliver(L, ["P1|1441|e|" + edge(100, 100, 1, 0, 30)])
    assert L.eval(f"GoldfangDB.paths.maps[1441].e[{own}]") == own_n
    assert L.eval("GoldfangDB.paths.maps[1441].pe == nil")
    # sent twice: the most anyone walked it, not added up
    deliver(L, ["P1|1441|e|" + edge(10, 10, 1, 0, 3)] * 2 + ["P1|1441|e|" + edge(10, 10, 1, 0, 2)])
    assert L.eval("(function() local _, n = next(GoldfangDB.paths.maps[1441].pe); return n end)()") == 3

    def flood(map, count, start=0, per=280):
        # (spread over party members: one adds at most what Goldfang sends, MAX_EDGES a map; 2026-11-30)
        toks = [edge(i // 199, i % 199, 0, 1, 1 + (i % 5)) for i in range(start, start + count)]
        for j in range(0, len(toks), per):
            part = toks[j:j + per]
            deliver(L, ["P1|%d|e|%s" % (map, "".join(part[i:i + 40])) for i in range(0, len(part), 40)],
                    sender=f"Peer{map}x{j}-Realm")

    def n_peer(map):
        return L.eval(f"(function() local m = GoldfangDB.paths.maps[{map}]; local n = 0; "
                      f"for _ in pairs(m and m.pe or {{}}) do n = n + 1 end return n end)()")
    flood(1441, 4400)
    assert n_peer(1441) == 4000                                                  # per map
    for map in (1411, 1412, 1413, 1414):
        flood(map, 4000)
    flood(1415, 2000)                                                            # past 20000 across maps
    total = sum(n_peer(m) for m in (1441, 1411, 1412, 1413, 1414, 1415))
    assert total <= 20000 and n_peer(1415) == 2000                               # the map it came for kept
    assert L.eval(f"GoldfangDB.paths.maps[1441].e[{own}]") == own_n              # yours untouched
    # exits: per map
    toks = [b36(c, 3) + "1" for c in range(300)]
    for i in range(0, 300, 60):
        deliver(L, ["P1|1441|d|" + "".join(toks[i:i + 60])], sender=f"Door{i}-Realm")
    assert L.eval("(function() local n = 0; for _ in pairs(GoldfangDB.paths.maps[1441].pd) do n = n + 1 end return n end)()") == 200
    assert list(L.eval("MOCK.reported").values()) == []


def test_learning_or_party_sync_off_nothing_is_sent_or_kept():
    for setting in ("learn", "partySync"):
        L, ns = client()
        walk(L, ns, L_ROUTE)
        L.execute(f"GoldfangDB.settings.{setting} = false")
        assert run(L, ns, 100, 60) == []
        deliver(L, ["P1|1441|e|" + edge(10, 10, 1, 0, 3)])
        assert L.eval("GoldfangDB.paths.maps[1441].pe == nil")
        L.execute(f"GoldfangDB.settings.{setting} = true")
        assert run(L, ns, 200, 60)                                               # on again: sent


def test_a_party_step_is_taken_only_from_your_party_on_its_channel():
    # 2026-11-22, checking the route sync: Party.lua took a whisper from anyone as a party member's step
    L, ns = boot()
    # (the party's channel is only your party: UnitInParty(sender) isn't asked as well, test_paths_fixes.py)
    L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|c|100|24|100|Pacify', 'WHISPER', 'Ayla-Realm')")
    L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|c|100|24|100|Pacify', 'GUILD', 'Ayla-Realm')")
    assert not list(ns.party.keys())
    L.execute("MOCK.fire('CHAT_MSG_ADDON', 'Goldfang', 'G1|c|100|24|100|Pacify', 'PARTY', 'Ayla-Realm')")
    assert list(ns.party.keys()) == ["Ayla"]


def test_walked_graphs_are_kept_for_the_two_maps_used_last():
    # 2026-11-22, measuring the learned data's cost: a long session held every map's graph (7 MB over 20 maps)
    L, ns = boot()
    for m in (1441, 1411, 1413):
        L.execute(f"MOCK.map = {m}")                                    # (you stand on each in turn)
        for x in range(40):
            ns.PathSample(m, 0.40 + x * 0.005, 0.50, False)
        assert ns.PathRoute(m, 40.0, 50.0, 59.0, 50.0) is not None
    assert list(ns.PathGraphsKept().values()) == [1411, 1413]            # the first map's graph and routes went
    L.execute("MOCK.map = 1441")
    assert ns.PathRoute(1441, 40.0, 50.0, 59.0, 50.0) is not None        # dropped and built again when asked for


def test_a_map_you_are_not_on_builds_no_walked_graph():
    # 2026-12-16, the speed check's stress session: the world map open on where a flight lands built that map's graph
    # for the legs after it (~0.9 MB for a well-walked map) while you were elsewhere; one already built is still used
    L, ns = boot()
    for x in range(40):
        ns.PathSample(1441, 0.40 + x * 0.005, 0.50, False)
    L.execute("MOCK.map = 1413")
    assert ns.PathRoute(1441, 40.0, 50.0, 59.0, 50.0) is None
    assert list(ns.PathGraphsKept().values()) == []
    L.execute("MOCK.map = 1441")
    assert ns.PathRoute(1441, 40.0, 50.0, 59.0, 50.0) is not None
    L.execute("MOCK.map = 1413")
    assert ns.PathRoute(1441, 40.0, 50.0, 59.0, 50.0) is not None        # (built while you were there: kept and used)


def test_one_party_member_adds_no_more_than_goldfang_sends():
    # (2026-11-30, the second security pass: an edited copy in your party could plant 20,000 made-up routes)
    L, ns = client()
    toks = [edge(i // 199, i % 199, 0, 1, 2) for i in range(1000)]
    deliver(L, ["P1|1441|e|" + "".join(toks[i:i + 40]) for i in range(0, 1000, 40)], sender="Mallory-Realm")
    n = L.eval("(function() local n = 0; for _ in pairs(GoldfangDB.paths.maps[1441].pe) do n = n + 1 end return n end)()")
    assert n == 300                                                              # MAX_EDGES, what Goldfang sends a map
    # across maps: ten maps' worth in all
    for map in range(1411, 1426):
        deliver(L, ["P1|%d|e|%s" % (map, "".join(toks[i:i + 40])) for i in range(0, 320, 40)], sender="Mallory-Realm")
    total = L.eval("(function() local n = 0; for _, m in pairs(GoldfangDB.paths.maps) do for _ in pairs(m.pe or {}) do "
                   "n = n + 1 end end return n end)()")
    assert total == 3000
    # someone else in the party still gets theirs in
    deliver(L, ["P1|1426|e|" + "".join(toks[:40])], sender="Ayla-Realm")
    assert L.eval("(function() local n = 0; for _ in pairs(GoldfangDB.paths.maps[1426].pe) do n = n + 1 end return n end)()") == 40


def test_a_sender_past_their_cap_makes_no_room_on_a_full_map():
    # (2026-12-01, the review: the least-used door was evicted before the sender's cap was checked)
    L, ns = client()
    doors = lambda lo, hi: [b36(c, 3) + "1" for c in range(lo, hi)]
    for j, lo in enumerate(range(0, 240, 60)):                                    # 200 doors from four members
        deliver(L, ["P1|1441|d|" + "".join(doors(lo, lo + 60))], sender=f"Peer{j}-Realm")
    count = "(function() local n = 0; for _ in pairs(GoldfangDB.paths.maps[1441].pd) do n = n + 1 end return n end)()"
    assert L.eval(count) == 200
    before = L.eval("(function() local t = {}; for k in pairs(GoldfangDB.paths.maps[1441].pd) do t[#t + 1] = k end "
                    "table.sort(t); return table.concat(t, ',') end)()")
    deliver(L, ["P1|1441|d|" + "".join(doors(1000, 1060))], sender="Peer0-Realm")    # Peer0 is at its 60
    after = L.eval("(function() local t = {}; for k in pairs(GoldfangDB.paths.maps[1441].pd) do t[#t + 1] = k end "
                   "table.sort(t); return table.concat(t, ',') end)()")
    assert after == before


def test_what_the_party_sent_goes_after_two_weeks_unsent():
    # 2026-12-02, the security review: a party member's made-up routes stayed in your saved file for good
    L, ns = client()
    L.eval("""function(ns)
      ns.db.paths = ns.db.paths or {}; ns.db.paths.maps = ns.db.paths.maps or {}
      ns.db.paths.maps[1411] = { e = { [5] = 3 }, pe = { [7] = 2 }, pd = { [9] = 1 }, pt = 20000 }
      ns.db.paths.maps[1412] = { pe = { [8] = 1 }, pt = 20010 }
      ns.db.paths.maps[1413] = { pe = { [6] = 1 } }
    end""")(ns)
    assert ns.PathSyncExpire(20020) == 1
    maps = ns.db.paths.maps
    assert maps[1411].pe is None and maps[1411].pd is None and maps[1411].e[5] == 3      # (yours kept)
    assert maps[1412].pe[8] == 1 and maps[1413].pt == 20020                               # (recent kept; undated: dated now)
