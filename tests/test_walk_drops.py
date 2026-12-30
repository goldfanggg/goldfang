"""Drops you can walk off but not climb (2026-12-15 in game, the owner in Thousand Needles: the arrow sent him 2,030 yards
the way around for a lip "the drop wasn't far"; "small damage should be acceptable for a quicker route too"): the
walking map's build finds them (tools/terrain.py drop_links) and the addon reads them as one way."""
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
lupa = pytest.importorskip("lupa.lua51")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import terrain as T  # noqa: E402

K = T.K


def _two_cells(top, low, band):
    """two cells side by side (A west, B east), each's ground flat at its height, a steep band of ground you can't stand
    on across their shared side (A's last two points and B's first), its heights `band`"""
    F = np.array([[1, 1]], dtype=np.uint8)           # (both there, the east side closed)
    M = np.ones((K, 2 * K), dtype=bool)
    M[:, K - 2:K + 1] = False
    I = np.empty((K, 2 * K), dtype=np.float32)
    I[:, :K] = top
    I[:, K:] = low
    I[:, K - 2], I[:, K - 1], I[:, K] = band
    B = np.zeros((K, 2 * K), dtype=bool)
    W = np.zeros((K, 2 * K), dtype=np.float32)
    return F, M, I, B, W


def test_a_short_drop_is_a_one_way_link_down():
    F, M, I, B, W = _two_cells(30.0, 18.0, (27.0, 23.0, 19.0))         # (12 yards down, east)
    assert T.drop_links(F, M, I, B, W, 2) == [(1, 2, 1.0)]
    F, M, I, B, W = _two_cells(18.0, 30.0, (19.0, 23.0, 27.0))         # (the other way: B is the top)
    assert T.drop_links(F, M, I, B, W, 2) == [(2, 1, 1.0)]


def test_a_drop_past_the_safe_fall_costs_a_little_more_and_one_too_far_is_none():
    F, M, I, B, W = _two_cells(40.0, 22.0, (35.0, 28.0, 23.0))         # (18 yards: some damage)
    assert T.drop_links(F, M, I, B, W, 2) == [(1, 2, 1.0 + T.DROP_HURT)]
    F, M, I, B, W = _two_cells(60.0, 22.0, (50.0, 35.0, 23.0))         # (38 yards: too far)
    assert T.drop_links(F, M, I, B, W, 2) == []


def test_a_ridge_between_or_water_or_an_open_side_is_no_drop():
    F, M, I, B, W = _two_cells(30.0, 20.0, (34.0, 36.0, 25.0))         # (a ridge higher than the top: climbed, not a drop)
    assert T.drop_links(F, M, I, B, W, 2) == []
    F, M, I, B, W = _two_cells(30.0, 20.0, (27.0, 23.0, 21.0))
    W[:, K - 1] = 5.0                                                  # (deep water across it)
    assert T.drop_links(F, M, I, B, W, 2) == []
    F, M, I, B, W = _two_cells(30.0, 20.0, (27.0, 23.0, 21.0))
    F[0, 0] |= 2                                                       # (the side's open already: walked)
    assert T.drop_links(F, M, I, B, W, 2) == []


def test_the_addon_reads_a_drop_as_one_way():
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    ns = L.eval("{}")
    links = T.encode_links([(1, 3, 3.0, False), (1, 2, 1.5, True)])
    L.execute(f"""local ns = ...
      ns.walkData = {{ [9] = {{ n = 100, w = 100, r = 1, c = 3, cell = 50, l = "{links}", d = "", o = "" }} }}""", ns)
    L.eval("function(code, ns) return loadstring(code)('Goldfang', ns) end")((ROOT / "addon" / "Goldfang" / "Walk.lua")
                                                                            .read_text(encoding="utf-8"), ns)
    g = ns.WalkGrid(9)
    # (a link is a number, its cell * 4096 + its cost in tenths; one alone isn't in a list. 2026-12-26: 400 KB less)
    assert sorted(divmod(int(v), 4096) for v in g.links[1].values()) == [(2, 15), (3, 30)]
    assert divmod(int(g.links[3]), 4096) == (1, 30)                    # (the lift: both ways)
    assert g.links[2] is None                                          # (the drop: not back up)
    # and the build's own reader
    p = ROOT / "work" / "walkdrops_test.lua"
    p.parent.mkdir(exist_ok=True)
    p.write_text(f'[9] = {{ n = 100.00, w = 100.00, r = 1, c = 3, cell = 50.0000, l = "{links}", d = "", o = "" }},',
                 encoding="utf-8")
    try:
        links = T.read_walkdata(p)[9][6]
    finally:
        p.unlink()
    assert sorted(links[0]) == [(1, 1.5), (2, 3.0)] and links[2] == [(0, 3.0)] and 1 not in links


def test_the_links_read_as_they_were_written():
    links = [(1, 40, 0.7, False), (1, 2, 1.5, True), (300000, 299000, 76.6, False), (311634, 1, 3.0, True), (5, 5000, 200.0, False)]
    assert T.decode_links(T.encode_links(links)) == sorted(links)
    assert T.decode_links(T.encode_links(links + links[:2])) == sorted(links)   # (one twice is one)
    assert T.decode_links("") == [] and T.encode_links([]) == ""
