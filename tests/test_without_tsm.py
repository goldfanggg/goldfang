"""Release plan section 5: TSM optional. Goldfang's own sale estimates from your auction house's snapshots
(analytics.own_market) fill TSM's columns when the TSM app's data isn't in use."""
import pandas as pd

from wowgold import analytics as A
from wowgold import pipeline
from tests.test_analytics import T0, con  # noqa: F401  (pytest fixture)

H = 3600


def _snaps(con, item, rows):   # [(hour, market, bought early, gone in all)]
    for k, (h, m, early, gone) in enumerate(rows):
        sid = 80000 + k
        con.execute("INSERT OR IGNORE INTO ah_snapshots VALUES (?,114,'commodities',?,?,1,NULL,1)", (sid, T0 + h * H, T0 + h * H))
        con.execute("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity, market_unit, gone_quantity, "
                    "gone_not_short_quantity, gone_value) VALUES (?,?,1,10,?,?,?,?)", (sid, item, m, gone, early, early * 99999.0))


def test_own_estimates_scale_to_tsm_and_ignore_troll_listings(con):  # noqa: F811
    con.execute("DELETE FROM ah_item_stats")
    con.execute("DELETE FROM ah_snapshots")        # only this test's 24 hours
    # 24 h, 95 units bought early a day; a troll listing's "value" never counts: the sale price is the median market
    _snaps(con, 4242, [(h, 100 + (h % 3), 4 if h % 6 else 0, 4 if h % 6 else 1) for h in range(25)])
    own = A.own_market(con).set_index("item_id").loc[4242]
    assert abs(own["own_spd"] - 80 / 1 / A.OWN_SPD_SCALE) < 1e-6      # 20 hours with 4 = 80 units in 24 h
    assert own["own_sale"] in (100.0, 101.0)
    assert 0.05 <= own["own_rate"] <= 1.0


def test_without_tsm_the_prices_come_from_your_house(con, monkeypatch):  # noqa: F811
    _snaps(con, 4243, [(h, 500, 2, 3) for h in range(25)])
    monkeypatch.setattr(A, "USE_TSM", False)
    p = A.current_prices(con).set_index("item_id")
    assert p.at[4243, "sale_source"] == "goldfang" and p.at[4243, "DBRegionSaleAvg"] == 500
    assert p.at[4243, "DBRegionSoldPerDay"] > 0 and p.at[4243, "price"] == 500


def test_tsm_is_used_when_its_data_is_fresh(con):  # noqa: F811
    cfg = {"tsm": "auto"}
    con.execute("DELETE FROM apphelper_blocks")
    assert pipeline.resolve_tsm(cfg, con) is False
    import time
    con.execute("INSERT INTO apphelper_blocks VALUES (99, 'X', 'Forever-US', ?, 1, 1)", (int(time.time()) - 3600,))
    assert pipeline.resolve_tsm(cfg, con) is True
    assert pipeline.resolve_tsm({"tsm": False}, con) is False


def test_without_an_api_key_prices_come_from_your_scans(tmp_path, monkeypatch):
    import time
    from wowgold import db as D
    con = D.connect(tmp_path / "t.sqlite")
    now = int(time.time())
    con.executemany("INSERT INTO addon_scans (t, item_id, min, qty, mode) VALUES (?,?,?,?,?)", [(now - 3 * 86400, 2772, 280, 40, "browse"),
                                                                   (now - 86400, 2772, 300, 25, "browse"),
                                                                   (now - 600, 2772, 320, 12, "dump")])
    con.execute("INSERT INTO addon_live (item_id, t, price) VALUES (2589, ?, 25)", (now - 600,))     # a Snipe browse price only
    monkeypatch.setattr(A, "USE_TSM", False)
    p = A.current_prices(con).set_index("item_id")
    assert p.at[2772, "api_market"] == 300 and p.at[2772, "api_min"] == 320 and p.at[2772, "listed_qty"] == 12
    assert p.at[2772, "price_source"] == "scan" and p.at[2772, "price"] == 300 and p.at[2589, "price"] == 25
