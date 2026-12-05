"""The walked-edge cap (Paths.lua's MAX_EDGES, 2026-11-22, measuring the learned data's cost for "I would like to use
GF to gather data to make itself better"): a store full of edges walked twice or more still learns new ground."""
from tests.test_learning import boot


def test_a_full_store_of_busy_edges_ages_and_keeps_learning():
    L, ns = boot()
    # 60000 edges on two maps, every one walked twice or more: the old prune could free none of them
    L.execute("""GoldfangDB.paths = { v = 1, maps = { [1441] = { e = {}, d = {} }, [1442] = { e = {}, d = {} } } }
      local n = 0
      for a = 0, 29999 do
        GoldfangDB.paths.maps[1441].e[a * 40000 + a + 1] = 2 + a % 7
        GoldfangDB.paths.maps[1442].e[a * 40000 + a + 1] = 2
      end""")
    count = L.eval("function() local n = 0 for _, m in pairs(GoldfangDB.paths.maps) do for _ in pairs(m.e) do n = n + 1 end end return n end")
    assert count() == 60000
    # a new stretch along the bottom of 1441: past the cap, the store ages and the next new squares stay
    for i in range(12):
        ns.PathSample(1441, 0.30 + i * 0.006, 0.995, False)
    n = count()
    assert 50000 <= n <= 54000 + 12
    kept = L.execute("local e = GoldfangDB.paths.maps[1441].e; local n = 0"
                     " for k in pairs(e) do local a, b = math.floor(k / 40000), k % 40000; if a % 200 == 199 and b % 200 == 199 then n = n + 1 end end"
                     " return n")
    assert kept >= 9          # the new squares (the first may go in the prune it set off)
    # the busy map kept its busiest edges, halved (aged), not wiped
    top = L.execute("local m = 0 for _, c in pairs(GoldfangDB.paths.maps[1441].e) do m = math.max(m, c) end return m")
    assert top >= 2
