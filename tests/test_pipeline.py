import os
import time
from pathlib import Path

import pytest

from wowgold import bnet, ingest
from wowgold.db import connect

FIXTURES = Path(__file__).parent / "fixtures"

TSM_SV = '''TradeSkillMasterDB = {
["r@Normal@internalData@csvSales"] = "itemString,stackSize,quantity,price,otherPlayer,player,time,source\\ni:2589,10,10,25,Bob,Tarn Ember,100,Auction\\ni:2589,10,10,25,Bob,Tarn Ember,100,Auction\\ni:5136,1,1,177,Merchant,Tarn Ember,200,Vendor",
["r@Normal@internalData@csvExpired"] = "itemString,stackSize,quantity,player,time\\ni:2592,5,5,Bank Ember,300",
["r@Normal@internalData@csvCancelled"] = "itemString,stackSize,quantity,player,time",
["r@Normal@internalData@csvExpense"] = "type,amount,otherPlayer,player,time\\nPostage,30,Merchant,Tarn Ember,400",
["s@Tarn Ember - Horde - Normal@internalData@goldLog"] = "minute,copper\\n29906950,0\\n29906960,2478",
["s@Tarn Ember - Horde - Normal@internalData@money"] = 2478,
["s@Tarn Ember - Horde - Normal@internalData@goldLogLastUpdate"] = 1794417721,
}
'''


def write(tmp_path, text, name="TradeSkillMaster.lua"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_tsm_ingest_is_idempotent_and_keeps_duplicates(tmp_path):
    con = connect(tmp_path / "db.sqlite")
    p = write(tmp_path, TSM_SV)
    s1 = ingest.ingest_tsm(con, 1, p)
    assert s1["tsm_sales_new"] == 3  # two identical auction sales are both kept
    assert s1["tsm_expired_new"] == 1 and s1["tsm_expense_new"] == 1 and s1["gold_log_new"] == 2
    s2 = ingest.ingest_tsm(con, 2, p)
    assert s2.get("tsm_sales_new", 0) == 0 and s2.get("gold_log_new", 0) == 0
    # a later file where TSM trimmed one old row and added a new one
    p2 = write(tmp_path, TSM_SV.replace("i:5136,1,1,177,Merchant,Tarn Ember,200,Vendor", "i:3820,1,1,195,Alice,Tarn Ember,500,Auction"))
    s3 = ingest.ingest_tsm(con, 3, p2)
    assert s3["tsm_sales_new"] == 1
    assert con.execute("SELECT COUNT(*) FROM tsm_sales").fetchone()[0] == 4
    assert con.execute("SELECT character, realm FROM gold_log LIMIT 1").fetchone() == ("Tarn Ember", "Normal")
    assert con.execute("SELECT copper FROM gold_observations WHERE source='tsm'").fetchone()[0] == 2478


def test_bad_csv_header_raises():
    with pytest.raises(ValueError):
        ingest.parse_tsm_csv("a,b\n1,2", ["itemString", "stackSize"])


def test_item_stats_and_vanished():
    listings = [(1, 100, 1, 50.0, "LONG"), (2, 100, 3, 10.0, "SHORT"), (3, 100, 6, 20.0, "LONG"), (4, 200, 1, None, "LONG")]
    st = bnet.item_stats(listings)
    assert st[100]["min_unit"] == 10 and st[100]["quantity"] == 10 and st[100]["n_auctions"] == 3
    assert st[100]["market_unit"] == pytest.approx(10.0)   # cheapest 15% of 10 units = 2 units at 10c
    assert st[200]["min_unit"] is None and st[200]["n_auctions"] == 1
    prev = {1: (100, 1, 50.0, "LONG"), 2: (100, 3, 10.0, "SHORT"), 3: (100, 6, 20.0, "LONG")}
    gone = bnet.vanished(prev, {3: 4})  # 1 sold/cancelled, 2 expired (SHORT), 3 partially bought (2 units)
    g = gone[100]
    assert g["gone_auctions"] == 2 and g["gone_quantity"] == 1 + 3 + 2
    assert g["gone_not_short_quantity"] == 1 + 2 and g["gone_value"] == pytest.approx(50 + 40)


@pytest.mark.skipif(not (FIXTURES / "AuctionatorInsights.lua").exists(), reason="real fixture not copied")
def test_auctionator_insights_real_fixture_idempotent(tmp_path):
    con = connect(tmp_path / "db.sqlite")
    s1 = ingest.ingest_auctionator_insights(con, FIXTURES / "AuctionatorInsights.lua", 1000)
    assert s1["item_rows"] > 0
    s2 = ingest.ingest_auctionator_insights(con, FIXTURES / "AuctionatorInsights.lua", 2000)
    assert s2.get("item_rows", 0) == 0
    net = con.execute("SELECT SUM(net) FROM auctionator_daily").fetchone()[0]
    assert net > 0


@pytest.mark.skipif(not (FIXTURES / "AppData.lua").exists(), reason="real fixture not copied")
def test_apphelper_ingest_real_fixture(tmp_path):
    con = connect(tmp_path / "db.sqlite")
    r1 = ingest.ingest_apphelper(con, 1, FIXTURES / "AppData.lua")
    r2 = ingest.ingest_apphelper(con, 2, FIXTURES / "AppData.lua")
    assert r1["blocks_added"] >= 6 and r2["blocks_added"] == 0
    v = con.execute("SELECT value FROM apphelper_values v JOIN apphelper_blocks b USING(block_id) "
                    "WHERE b.realm='Normal-Horde' AND v.source='DBMinBuyout' AND v.item='i:2589'").fetchone()
    assert v and v[0] > 0


def test_a_lock_left_by_a_stopped_run_does_not_turn_the_next_run_away(tmp_path):
    # 2026-11-26: the scheduled task stopped a run at 30 minutes; its lock counted as stale only after 3 hours,
    # so the next two hourly runs exited
    import subprocess
    import sys

    from wowgold.pipeline import Lock
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    lock = tmp_path / "pipeline.lock"
    lock.write_text(str(p.pid))                    # that run has gone
    with Lock(lock):
        assert lock.read_text() == str(os.getpid())
    assert not lock.exists()
    lock.write_text(str(os.getpid()))              # a live run holds it
    with pytest.raises(SystemExit):
        with Lock(lock):
            pass
    lock.write_text("")                            # a run that is just starting
    with pytest.raises(SystemExit):
        with Lock(lock):
            pass


def test_a_saved_file_unchanged_for_weeks_keeps_its_copy(tmp_path):
    # 2026-12-22, the product review: after a week off, the only copy of the unchanged saved files was pruned, and the
    # in-game goal, gold and recipes with it
    from wowgold import pipeline
    con, raw = connect(tmp_path / "db.sqlite"), tmp_path / "raw"
    con.executemany("INSERT INTO runs(run_id, started_at, status) VALUES (?, 0, 'ok')", [(1,), (2,), (3,)])
    for run, (stamp, names) in enumerate({"20260101-120000": ("Goldfang.lua", "DataStore.lua"),
                                          "20260102-120000": ("Goldfang.lua",)}.items(), 1):
        for n in names:
            p = raw / stamp / "forever" / n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(stamp)
            con.execute("INSERT INTO source_files VALUES (?,?,?,?,?,?,?)", (run, n, "x", str(p), 0, 1, stamp))
    (raw / "20260103-120000").mkdir()
    pipeline.prune_snapshots(raw, 7, pipeline.newest_copies(con))
    assert pipeline.latest_copy(con, "Goldfang.lua").read_text() == "20260102-120000"
    assert pipeline.latest_copy(con, "DataStore.lua").read_text() == "20260101-120000"
    assert not (raw / "20260101-120000" / "forever" / "Goldfang.lua").exists()   # (an older copy of it goes)
    assert not (raw / "20260103-120000").exists()


def test_a_copy_already_pruned_is_made_again(tmp_path):
    from types import SimpleNamespace
    from wowgold import pipeline
    con, game = connect(tmp_path / "db.sqlite"), tmp_path / "game"
    con.executemany("INSERT INTO runs(run_id, started_at, status) VALUES (?, 0, 'ok')", [(1,), (2,), (3,)])
    game.mkdir()
    (game / "TradeSkillMaster.lua").write_text(TSM_SV, encoding="utf-8")
    paths = SimpleNamespace(appdata=game / "none.lua", sv=lambda n: game / n)
    log = []
    pipeline.step_files(con, 1, paths, tmp_path / "raw" / "a", log.append)
    pipeline.latest_copy(con, "TradeSkillMaster.lua").unlink()
    pipeline.step_files(con, 2, paths, tmp_path / "raw" / "b", log.append)
    assert pipeline.latest_copy(con, "TradeSkillMaster.lua").read_text(encoding="utf-8") == TSM_SV
    pipeline.step_files(con, 3, paths, tmp_path / "raw" / "c", log.append)
    assert not (tmp_path / "raw" / "c").exists()                                 # (unchanged, its copy there)


@pytest.mark.skipif(os.name != "nt", reason="Windows' process start times")
def test_a_lock_from_before_a_power_cut_isnt_held_by_another_program_with_its_number(tmp_path):
    """after a restart Windows hands out the same low numbers: this very process has the lock's number, but started
    later than the lock was written (2026-12-22)"""
    from wowgold.pipeline import Lock
    p = tmp_path / "pipeline.lock"
    p.write_text(str(os.getpid()))
    with pytest.raises(SystemExit):   # (written by this process: a live run's)
        Lock(p).__enter__()
    before = time.time() - 2 * 3600
    os.utime(p, (before, before))
    with Lock(p):
        assert p.read_text() == str(os.getpid())
