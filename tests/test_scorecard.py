"""The advice scorecard (wowgold.scorecard + Review): resale by kind, posts by how far over the market, and the
falling / steady price calls backtested against how often any item fell."""
from wowgold import scorecard as S
from tests.test_alts_raid_review import ALTS, boot, line, tab
from tests.test_analytics import con  # noqa: F401  (pytest fixture)

H = 3600
T0 = 1794000000


def _series(con, item, prices):   # one price an hour from T0
    for k, p in enumerate(prices):
        sid = 70000 + k
        con.execute("INSERT OR IGNORE INTO ah_snapshots VALUES (?,?,?,?,?,?,?,?)", (sid, 114, "commodities", T0 + k * H, T0 + k * H, 1, None, 1))
        con.execute("INSERT INTO ah_item_stats (snapshot_id, item_id, n_auctions, quantity, market_unit) VALUES (?,?,?,?,?)",
                    (sid, item, 1, 10, p))


def test_price_calls_are_scored_against_how_often_any_item_fell(con):  # noqa: F811
    # item 1 slides 20% over two days, then bounces: the falling call was wrong; item 2 is flat and stays flat
    slide = [1000] * 12 + [1000 - 200 * k / 36 for k in range(36)] + [800] * 6 + [950] * 30
    _series(con, 1, slide)
    _series(con, 2, [500] * len(slide))
    con.execute("DELETE FROM ah_item_stats WHERE item_id NOT IN (1, 2)")
    c = S.calls(con, liquid={1, 2})
    assert c["anchors"] >= 1 and c["items"] == 2
    assert c["falling"]["n"] >= 1 and c["falling"]["rate"] == 1.0           # it bounced: the "dipped: hold" call was right
    assert c["steady"]["rate"] == 1.0 and c["base"]["n"] >= 2


def test_posts_are_bucketed_by_how_far_over_the_market(con):  # noqa: F811
    _series(con, 5, [1000] * 3)
    con.execute("DELETE FROM ah_item_stats WHERE item_id != 5")
    con.executemany("INSERT INTO auctionator_posts VALUES (?,?,?,?)", [(5, T0 + H, 950, 1), (5, T0 + 2 * H, 1300, 1)])
    con.execute("INSERT INTO addon_outcomes (character, key, t, item_id, qty, result, money) VALUES ('Tarn Ember', 'a', ?, 5, 1, 'sold', 900)",
                (T0 + 3 * H,))
    b = {x["label"]: x for x in S.posts(con, now=T0 + 100 * H)["buckets"]}
    assert b["at or under the market"]["sold"] == 1 and b["10%+ over"]["sold"] == 1   # a sale after each post counts for both


SC = """
  scorecard = { minSample = 10,
    resale = { by = { snipe = { bought = 7, sold = 7, profit = -4498 }, flip = { bought = 10, sold = 9, profit = 507 } }, expect = { n = 0 } },
    posts = { n = 2, buckets = { { label = "at or under the market", n = 1, sold = 1, back = 0, pending = 0, rate = 1 } } },
    calls = { horizon = 24, lookback = 48, anchors = 5, days = 4.2, items = 2138,
              falling = { n = 3577, right = 2077, rate = 0.58 }, steady = { n = 6126, right = 3837, rate = 0.63 },
              base = { n = 10524, fellRate = 0.56, roseRate = 0.44, heldRate = 0.69 } } },
"""


def test_review_shows_the_scorecard():
    L, ns = boot(ALTS + SC)
    rows = tab(L, "review")
    text = "\n".join(line(d) for d in rows)
    assert "Advice scorecard" in text
    assert '"Dipped: hold, it bounces" calls | up or flat within 24 h: 58% of 3577 calls, vs 44% for any item | trust it' in text
    # (the verdict only since 2026-12-11; the numbers are Flips')
    assert "Snipes | Not enough sold yet to judge. | too few" in text
    assert "7 bought, 7 sold" not in text and "1 post: 1 sold" in text
