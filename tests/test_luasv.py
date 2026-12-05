from pathlib import Path

import pytest

from wowgold.apphelper import decode_line
from wowgold.luasv import parse_savedvariables, parse_value

FIXTURES = Path(__file__).parent / "fixtures"


def test_savedvariables_basic():
    sv = parse_savedvariables('A = {\n["k"] = "a\\"b\\\\c",\n[3] = 1.5,\n"x", -- [1]\n{},\n}\nB = -2\nC = nil\n')
    assert sv["A"]["k"] == 'a"b\\c'
    assert sv["A"][1] == "x"
    assert sv["B"] == -2 and sv["C"] is None


def test_arrays_become_lists():
    assert parse_value("{1, 2, 3}") == [1, 2, 3]
    assert parse_value("{[1]=1, [3]=3}") == {1: 1, 3: 3}


def test_decimal_escape():
    assert parse_savedvariables('X = "a\\002b"')["X"] == "a\x02b"


def test_apphelper_base32_not_split():
    # "18K" must stay one token: base32 18K = 1*1024 + 8*32 + 20 = 1300
    line = 'select(2, ...).LoadData("AUCTIONDB_REGION_SALE","Forever-US",[[return {downloadTime=1794386854,fields={"itemString","regionSale","regionSoldPerDay","regionSalePercent"},data={{148,AM,18K,KA},{"i:285282::i1",34,0,0}}}]]) --<AUCTIONDB_REGION_SALE,Forever-US,1794386854>'
    b = decode_line(line)
    assert b.rows["i:148"] == {"regionSale": 342, "regionSoldPerDay": 1300, "regionSalePercent": 650}
    assert b.rows["i:285282::i1"]["regionSale"] == 100


@pytest.mark.skipif(not (FIXTURES / "AppData.lua").exists(), reason="real AppData fixture not copied")
def test_real_appdata_fixture():
    from wowgold.apphelper import load_appdata, price_sources
    blocks = load_appdata(FIXTURES / "AppData.lua")
    srcs = price_sources(blocks, realm="Normal-Horde", region="Forever-US")
    assert srcs["DBMarket"] and srcs["DBRegionMarketAvg"]
    assert all(v >= 0 for v in srcs["DBMinBuyout"].values())


@pytest.mark.skipif(not (FIXTURES / "AuctionatorInsights.lua").exists(), reason="real fixture not copied")
def test_real_auctionator_insights_fixture():
    from wowgold.luasv import load_savedvariables
    db = load_savedvariables(FIXTURES / "AuctionatorInsights.lua")["AuctionInsightsDB"]
    for realm in db["sales"].values():
        for it in realm["items"].values():
            assert it["net"] <= it["gross"]
