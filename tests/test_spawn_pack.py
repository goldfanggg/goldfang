"""Spawn coordinates two characters each (2026-12-22, the memory pass; quests format 2): the addon reads the same
places from them as from the text of format 1."""
import re
from pathlib import Path

import pytest

from tests.test_addon_lua import load_addon
from wowgold import questdb as Q

DATA = "local _, ns = ...\nns.data = { generated = os.time(), names = {}, items = {} }"
READ = """function(ns, raw)
    ns.qdb = ns.qdb or {}
    ns.qdb.npcs = { [7] = 'Lira Ember\\t1\\t2\\t12\\t\\t' .. raw .. '\\t' .. raw }
    if ns.QClear then ns.QClear() end
    local n, o = ns.QNpc(7), {}
    for _, t in ipairs({ n.spawns or {}, n.path or {} }) do
      for z, pts in pairs(t) do o[#o + 1] = z .. ':' .. table.concat(pts, ',') end
      o[#o + 1] = '/' end
    return table.concat(o, '|') end"""


def read(raw):
    L, ns = load_addon(DATA)
    return L.eval(READ)(ns, raw)


@pytest.mark.parametrize("sp", [
    {12: [(23.4, 25), (0, 100), (0.1, 99.9), (3.2, 6.4), (102.3, 57)]},
    {12: [(23.4, 25)], 1537: [(61.5, 0.3), (12, 12)]},
    {12: [(23.45, 25)], 38: [(-1, 104), (5, 5)], 14: [(1, 2)]},      # (what doesn't fit goes as text)
])
def test_packed_places_read_as_the_text_does(sp):
    packed, text = Q._sppack(sp), Q._spraw(sp)
    assert read(packed) == read(text) != "/|/"
    assert not re.search(r'[\t\n"\\]', packed) and packed.count("|") == len(sp) - 1


def test_every_tenth_of_a_percent_is_the_same_number():
    pts = [(i / 10, (1000 - i) / 10) for i in range(1001)]
    assert read(Q._sppack({12: pts})) == read(Q._spraw({12: pts}))


def test_the_release_rows_get_a_third_smaller():
    f = Path(__file__).resolve().parent.parent / "release-data" / "Quests.lua"
    if not f.is_file():
        pytest.skip("no release data")
    rows = re.findall(r"\t((?:\d+:[\d.,]+)(?:\|\d+:[\d.,]+)*)", f.read_text(encoding="utf-8"))
    if len(rows) < 1000:
        pytest.skip("the release data is packed already")
    parse = lambda r: {int(z): list(zip(*[iter(map(float, p.split(",")))] * 2)) for z, p in (s.split(":") for s in r.split("|"))}
    rows = [r for r in rows if all(len(s.split(":")[1].split(",")) % 2 == 0 for s in r.split("|"))]
    assert sum(len(Q._sppack(parse(r))) for r in rows) < 0.66 * sum(map(len, rows))
