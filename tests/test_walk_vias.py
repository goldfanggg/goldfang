"""The way up, found (2026-12-16 in game, the owner in Thousand Needles: a Document Chest on a mesa's top, the arrow "the
way around" to the cliff's foot: "I need to climb up somewhere and cross the bridges"). A lived-on region the cells
can't reach was joined to the ground beside it by a guess (gap_links); the build now looks for the way on the quads
and the models' floors first (tools/terrain.py fine_ways), and the addon draws that way's line (Walk.lua's vias)."""
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
lupa = pytest.importorskip("lupa.lua51")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import terrain as T  # noqa: E402

K = T.K
INST = 99   # (a map with no walls)


def _mesa(ramp=True, walks=(), live=50.0):
    """one row of five cells, the north-west corner at 0, 0: the main ground in the first two (joined), a gorge in the
    next two nobody can stand in, a mesa's top in the last (lived on, its sides closed), and with `ramp` a model's floor
    from the second cell's ground up to the mesa's top (a ramp, a rope bridge's way)"""
    F = np.array([[1 | 2, 1, 0, 0, 1]], dtype=np.uint8)
    hz = np.array([0.0, 0.0, -30.0, -30.0, 50.0])
    I = np.repeat(np.repeat(hz, K)[None, :], K, axis=0).astype(np.float32)
    O = np.empty((K + 1, 5 * K + 1), dtype=np.float32)
    O[:, :5 * K] = np.repeat(hz, K)[None, :]
    O[:, 5 * K] = 50.0
    P = np.repeat(np.repeat(np.array([True, True, False, False, True]), K)[None, :], K, axis=0)
    if ramp:   # (a strip six yards wide at x -25, y -90 (z 0) to -210 (z 50): two faces)
        a, b, c, d = (-22.0, -90.0, 0.0), (-28.0, -90.0, 0.0), (-22.0, -210.0, 50.0), (-28.0, -210.0, 50.0)
        faces = np.array([[a, b, c], [b, d, c]], dtype=np.float32)
    else:
        faces = np.zeros((0, 3, 3), dtype=np.float32)
    T.FINE_DATA[INST] = {"P": P, "M": P.copy(), "I": I, "O": O, "faces": faces, "walks": list(walks),
                         "spawns": [(-25.0, -225.0, live)]}   # (a creature on the top, at `live`)
    return F


def test_a_lived_on_mesa_is_joined_by_the_way_up_found_not_the_guess():
    F = _mesa()
    left, found, vias = T.fine_ways(F, [], [(5, 2)], 0.0, 0.0, INST)
    assert left == []
    assert len(found) == 1
    a, b, cost = found[0]
    assert (a, b) == (5, 2)                       # (from the mesa's cell to the ground's)
    assert 2.4 <= cost <= 3.5                     # (the ramp's 130 yards and the step on and off, in cells)
    line = vias[(5, 2)]
    assert line[0][1] < -200 and line[-1][1] > -100   # (from the top down the ramp to the ground)
    assert all(abs(x + 25) <= 4 for x, _ in line[1:-1])   # (along the ramp)
    assert len(line) <= 6                         # (only where it bends)


def test_with_no_way_on_the_quads_or_floors_the_guess_stays():
    F = _mesa(ramp=False)
    assert T.fine_ways(F, [], [(5, 2)], 0.0, 0.0, INST) == ([(5, 2)], [], {})
    T.FINE = False
    try:
        F = _mesa()
        assert T.fine_ways(F, [], [(5, 2)], 0.0, 0.0, INST) == ([(5, 2)], [], {})
    finally:
        T.FINE = True


def test_a_patrols_steps_up_a_rock_face_are_a_way_at_their_own_heights():
    # (a path up the face the terrain can't show: the mobs' points on the gorge's side, 40 yards apart and climbing)
    up = [(-25.0, -95.0, 0.0), (-25.0, -130.0, 15.0), (-25.0, -165.0, 32.0), (-25.0, -205.0, 50.0)]
    F = _mesa(ramp=False, walks=[up])
    T.FINE_DATA[INST]["P"][:, 2 * K:4 * K] = False
    # (the face's points stand on the terrain at their heights: the gorge's quads there that high)
    I = T.FINE_DATA[INST]["I"]
    I[:, int(130 / T.UNIT)] = 15.0
    I[:, int(165 / T.UNIT)] = 32.0
    left, found, vias = T.fine_ways(F, [], [(5, 2)], 0.0, 0.0, INST)
    assert left == [] and [(a, b) for a, b, _ in found] == [(5, 2)]
    # (over a bridge a patrol's point is on the bridge, not the canyon floor under it: no way down from the middle)
    F = _mesa(ramp=False, walks=[[(-25.0, -95.0, 0.0), (-25.0, -150.0, -30.0)], [(-25.0, -150.0, 25.0),
                                                                                (-25.0, -205.0, 50.0)]])
    assert T.fine_ways(F, [], [(5, 2)], 0.0, 0.0, INST)[1] == []


def test_a_region_lived_on_only_beneath_its_ground_keeps_the_guess():
    # (Roguefeather Den: the harpies in a cave inside the mesa, the top no one's; the guess to the cliff's foot stays)
    F = _mesa(live=-10.0)
    assert T.fine_ways(F, [], [(5, 2)], 0.0, 0.0, INST) == ([(5, 2)], [], {})


def test_a_way_over_a_wall_is_no_way():
    F = _mesa()
    T.WALLS.append(("test", INST, [(0.0, -150.0), (-50.0, -150.0)]))
    try:
        assert T.fine_ways(F, [], [(5, 2)], 0.0, 0.0, INST)[1] == []
    finally:
        T.WALLS.pop()


def test_the_line_is_kept_at_its_bends_and_written_as_it_was_read():
    pts = [(0.0, 0.0), (0.0, -10.0), (0.2, -20.0), (0.0, -30.0), (20.0, -30.0)]
    assert T._simplify(pts, 3.0) == [(0.0, 0.0), (0.0, -30.0), (20.0, -30.0)]
    vias = {(5, 2): [(-25.5, -210.0), (-25.0, -150.5), (-20.0, -90.0)]}
    back = T.decode_vias(T.encode_vias(vias, 100.0, 200.0), 100.0, 200.0)
    assert back.keys() == vias.keys()
    assert all(abs(p - q) < 0.01 for u, v in zip(back[(5, 2)], vias[(5, 2)]) for p, q in zip(u, v))


def _lua(walk):
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    ns = L.eval("{}")
    L.execute("local ns, w = ...; ns.walkData = { [9] = w }", ns, L.table_from(walk))
    L.eval("function(code, ns) return loadstring(code)('Goldfang', ns) end")((ROOT / "addon" / "Goldfang" / "Walk.lua")
                                                                            .read_text(encoding="utf-8"), ns)
    return ns


def test_the_addon_draws_the_way_up_and_keeps_its_points():
    F = _mesa()
    line = [(-25.0, -212.0), (-25.0, -150.0), (-25.0, -88.0)]
    walk = {"n": 0, "w": 0, "r": 1, "c": 5, "cell": 50, "l": T.encode_links([(5, 2, 3.0, False)]), "d": T.encode(F), "o": "",
            "v": T.encode_vias({(5, 2): line}, 0.0, 0.0)}
    ns = _lua(walk)
    for smooth in (False, True):
        path, length = ns.WalkPath(9, -25, -10, -25, -240, smooth)
        pts = [(float(path[k][1]), float(path[k][2])) for k in range(1, len(path) + 1)]
        assert pts[0] == (-25.0, -10.0) and pts[-1] == (-25.0, -240.0)
        inner = [p for p in pts if p in line]
        assert inner == line[::-1]                # (up the ramp, from its foot, every point of it)
        assert length == pytest.approx((1 + 3.0) * 50)
    path = ns.WalkPath(9, -25, -240, -25, -10, True)[0]   # (and down it, the other way)
    pts = [(float(path[k][1]), float(path[k][2])) for k in range(1, len(path) + 1)]
    assert [p for p in pts if p in line] == line
    # (a map without ways up reads as before)
    walk.pop("v")
    ns = _lua(walk)
    path = ns.WalkPath(9, -25, -10, -25, -240, True)[0]
    assert len(path) >= 2
