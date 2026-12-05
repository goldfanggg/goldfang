"""The share server's trust (2026-12-01, the owner: "surely there's a better way to handle them being able to manipulate
the data in general?"): each install is weighed by the days it has shared on and by how well its quest money and prices
agree with everyone else's; medians are weighted, a far-out quest's money or price is left out, a published number moves
at most MAX_DAILY_MOVE a day, and the owner can block an install (and its family) with --block."""
import gzip
import json
import time

from server import app as A
from server.app import Store


def _bundle(**kw):
    b = {"v": 1, "region": "us", "house": 114, "to": 1, "scans": [], "sales": [], "quests": [], "kills": [], "drops": [],
         "nodes": [], "rates": []}
    b.update(kw)
    return gzip.compress(json.dumps(b).encode())


def _days(st, installs, n):
    """these installs made n days ago, with an upload on each of those days"""
    now = int(time.time())
    for i in installs:
        st.con.execute("UPDATE installs SET first = ? WHERE install=?", (now - n * 86400, i))
        for d in range(n):
            st.con.execute("INSERT INTO uploads (install, t, bytes, region) VALUES (?,?,0,'us')", (i, now - d * 86400))
    st.con.commit()


def _rate(gph):
    return [["The Barrens", 15, "field", 2.0, gph * 2, 30000]]


def test_the_weighted_median_is_the_plain_one_when_weights_are_equal():
    assert A.wmedian([(1, 1), (5, 1), (3, 1)]) == 3
    assert A.wmedian([(1, 1), (2, 1), (3, 1), (10, 1)]) == 2.5
    assert A.wmedian([(1, 1), (2, 1), (100, 5)]) == 100
    assert A.wmedian([(1, 0), (2, 0)]) == 0 and A.wmedian([]) == 0
    assert A.agrees(1200, 1000, "quest") and not A.agrees(2000, 1000, "quest")
    assert A.agrees(1, 3, "price")                                                # (a floor: copper against copper)
    assert A.agrees(3000, 1000, "price") and not A.agrees(9000, 1000, "price")


def test_installs_that_have_shared_for_a_week_outweigh_a_batch_of_new_ones(tmp_path):
    # (before: four new installs against three real ones set the median, being the most)
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"real{k}", "", _bundle(rates=_rate(10000)))
    for k in range(4):
        st.accept(f"fake{k}", "", _bundle(rates=_rate(90000)))
    _days(st, [f"real{k}" for k in range(3)], 7)
    _days(st, [f"fake{k}" for k in range(4)], 2)
    assert st.published("us")["rates"][0]["gph"] == 10000
    notes = st.trust_notes["us"]["installs"]
    assert notes["real0"]["weight"] == 1.0 and notes["fake0"]["weight"] == round(2 / 7, 3)


def test_three_installs_two_days_in_are_enough_at_launch(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"p{k}", "", _bundle(rates=_rate(10000)))
    _days(st, ["p0", "p1", "p2"], 2)
    assert st.published("us")["rates"][0]["gph"] == 10000                      # (3 x 2/7 = 0.86, over MIN_WEIGHT)
    st2 = Store(tmp_path / "t.sqlite")
    for k in range(3):
        st2.accept(f"p{k}", "", _bundle(rates=_rate(10000)))
    _days(st2, ["p0", "p1", "p2"], 1)                                             # (not established: one day)
    assert st2.published("us")["rates"] == []


def test_an_install_whose_quest_money_keeps_disagreeing_counts_for_nothing(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    quests = [[q, 1000 + q, 500, 20] for q in range(100, 106)]
    for k in range(3):
        st.accept(f"real{k}", "", _bundle(quests=quests, rates=_rate(10000)))
    liar = [[q, 99999, 500, 20] for q in range(100, 106)]
    st.accept("liar", "", _bundle(quests=liar, rates=_rate(500000)))
    _days(st, ["real0", "real1", "real2", "liar"], 7)
    out = st.published("us")
    notes = st.trust_notes["us"]
    assert notes["installs"]["liar"]["weight"] == 0 and notes["installs"]["liar"]["agreed"] == 0
    assert notes["installs"]["real0"]["weight"] == 1.0
    assert out["quests"]["100"] == [1100, 500, 3] and notes["left_out"] == 0    # (the liar isn't counted at all)
    assert out["rates"][0]["gph"] == 10000 and out["rates"][0]["installs"] == 3
    # with fewer than TRUST_MIN_CHECKS numbers in common, a disagreeing one only loses that number
    st2 = Store(tmp_path / "t.sqlite")
    for k in range(3):
        st2.accept(f"real{k}", "", _bundle(quests=[[100, 1100, 500, 20]]))
    st2.accept("odd", "", _bundle(quests=[[100, 99999, 500, 20]]))
    _days(st2, ["real0", "real1", "real2", "odd"], 7)
    out = st2.published("us")
    assert out["quests"]["100"] == [1100, 500, 3] and st2.trust_notes["us"]["left_out"] == 1
    assert st2.trust_notes["us"]["installs"]["odd"]["weight"] == 1.0


def test_a_far_out_price_is_left_out_and_a_split_with_no_majority_isnt_published(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    now = int(time.time())
    for k, price in enumerate((10000, 11000, 12000, 900000)):
        st.accept(f"p{k}", "", _bundle(scans=[[now - 600, 2589, price, 5]]))
    _days(st, ["p0", "p1", "p2", "p3"], 7)
    assert st.published("us")["prices"]["114"]["2589"][0] == 11000
    st2 = Store(tmp_path / "t.sqlite")
    for k, price in enumerate((10000, 10000, 900000, 900000)):
        st2.accept(f"p{k}", "", _bundle(scans=[[now - 600, 2589, price, 5]]))
    _days(st2, ["p0", "p1", "p2", "p3"], 7)
    assert "2589" not in st2.published("us")["prices"].get("114", {})


def test_a_published_number_moves_at_most_the_daily_limit(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    now = int(time.time())
    for k in range(3):
        st.accept(f"p{k}", "", _bundle(rates=_rate(50000), quests=[[100, 5000, 500, 20]],
                                       scans=[[now - 600, 2589, 50000, 5]]))
    _days(st, ["p0", "p1", "p2"], 7)
    prev = {"at": now - 3600, "rates": [{"zone": "The Barrens", "band": 15, "kind": "field", "gph": 10000, "xph": 15000}],
            "quests": {"100": [1000, 500, 3]}, "prices": {"114": {"2589": [10000, 5]}}}
    out = st.published("us", now=now, prev=prev)
    step = A.MAX_DAILY_MOVE ** (1 / 24)
    assert out["rates"][0]["gph"] == round(10000 * step) and out["quests"]["100"][0] == round(1000 * step)
    assert out["rates"][0]["xph"] == 15000                                        # (within the limit: as it is)
    assert out["prices"]["114"]["2589"][0] == 50000                               # (prices aren't held)
    assert "quest 100 money" in st.trust_notes["us"]["pinned"]
    # a day on, it may have moved MAX_DAILY_MOVE
    out = st.published("us", now=now, prev=dict(prev, at=now - 86400))
    assert out["rates"][0]["gph"] == round(10000 * A.MAX_DAILY_MOVE)
    # no earlier file: as it is
    assert st.published("us", now=now)["rates"][0]["gph"] == 50000


def test_publish_holds_against_the_last_file_and_writes_the_notes_outside_the_served_folder(tmp_path):
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"p{k}", "", _bundle(rates=_rate(10000)))
    _days(st, ["p0", "p1", "p2"], 7)
    pub = tmp_path / "published"
    st.publish(pub)
    st.con.execute("UPDATE rates SET gold = gold * 10")
    st.con.commit()
    st.publish(pub)
    got = json.loads(gzip.decompress((pub / "us.json.gz").read_bytes()))
    assert got["rates"][0]["gph"] < 11000                                         # (minutes later: hardly moved)
    assert not list(pub.glob("trust-*")) and (tmp_path / "trust-us.json").is_file()
    text = A.trust_report(st, tmp_path)
    assert "p0" in text and "weight 1.00" in text and "held back by the daily limit: 1" in text


def test_a_blocked_install_and_its_family_count_nowhere_until_let_back_in(tmp_path):
    secret = "test-only-address-key-not-a-real-one-0123"
    st = Store(tmp_path / "s.sqlite", ip_secret=secret)
    st.accept("aaaaaa111", "", _bundle(rates=_rate(90000)), ip="203.0.113.5")
    st.accept("aaaaaa222", "", _bundle(rates=_rate(90000)), ip="203.0.113.6")   # (its family)
    for k, ip in enumerate(("198.51.100.4", "192.0.2.8", "198.18.0.9")):
        st.accept(f"real{k}xx", "", _bundle(rates=_rate(10000)), ip=ip)
    _days(st, ["aaaaaa111", "aaaaaa222", "real0xx", "real1xx", "real2xx"], 7)
    st.published("us")
    assert "aaaaaa11" in st.trust_notes["us"]["installs"]
    assert st.block(["aaaaa"]) == []                                              # (6 characters at least)
    assert st.block(["aaaaaa"]) == []                                             # (two match: none)
    assert st.block(["aaaaaa111"], why="made-up rates") == ["aaaaaa111"]
    out = st.published("us")
    assert "aaaaaa11" not in st.trust_notes["us"]["installs"] and "aaaaaa22" not in st.trust_notes["us"]["installs"]
    assert out["rates"][0]["installs"] == 3
    assert "aaaaaa111" not in A.counted(st.con, int(time.time()))
    assert "made-up rates" in A.trust_report(st, tmp_path)
    assert st.block(["aaaaaa111"], on=False) == ["aaaaaa111"]
    st.published("us")
    assert "aaaaaa11" in st.trust_notes["us"]["installs"]


def test_the_owner_commands_need_no_address_key(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GOLDFANG_IP_SECRET", raising=False)
    db = str(tmp_path / "s.sqlite")
    st = Store(tmp_path / "s.sqlite")
    st.accept("bbbbbb123", "", _bundle())
    st.con.close()
    assert A.main(["--db", db, "--block", "bbbbbb", "--why", "test"]) == 0
    assert "blocked: bbbbbb12" in capsys.readouterr().out
    assert A.main(["--db", db, "--trust"]) == 0
    assert "bbbbbb12" in capsys.readouterr().out
    assert A.main(["--db", db, "--unblock", "bbbbbb"]) == 0
    assert "let back in" in capsys.readouterr().out


def test_quest_money_handed_in_at_60_isnt_a_disagreement(tmp_path):
    # (at the level cap a quest pays gold in place of its XP: a level-60 player's money is higher, honestly)
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"real{k}", "", _bundle(quests=[[q, 1000 + q, 500, 20] for q in range(100, 106)]))
    st.accept("capped", "", _bundle(quests=[[q, 9000 + q, 0, 60] for q in range(100, 106)]))
    _days(st, ["real0", "real1", "real2", "capped"], 7)
    out = st.published("us")
    assert st.trust_notes["us"]["installs"]["capped"]["weight"] == 1.0
    assert st.trust_notes["us"]["installs"]["capped"]["checked"] == 0
    assert out["quests"]["100"] == [1100, 500, 3]                                 # (its money still isn't the median's)


def test_the_quests_players_get_stuck_on_are_listed_for_notes(tmp_path):
    # (2026-12-01: a quest whose step stays first a long while, for two or more players, wants a quest note)
    st = Store(tmp_path / "s.sqlite")
    for k in range(3):
        st.accept(f"p{k}", "", _bundle(rates=_rate(10000)))
    _days(st, ["p0", "p1", "p2"], 7)
    cols = [r[1] for r in st.con.execute("PRAGMA table_info(learn_quests)")]
    def row(install, quest, stuck, skips=0):
        vals = {"install": install, "region": "us", "quest": quest, "minutes": "10", "skips": skips, "stuck": stuck}
        st.con.execute(f"INSERT INTO learn_quests ({','.join(vals)}) VALUES ({','.join('?' * len(vals))})", tuple(vals.values()))
    row("p0", 851, 40); row("p1", 851, 30); row("p2", 851, 5)
    row("p0", 900, 0, skips=3); row("p1", 900, 25)
    row("p0", 950, 60)                                                            # (one player: not yet)
    st.con.commit()
    st.published("us")
    assert st.trust_notes["us"]["stuck"] == [[851, 2, 35], [900, 2, 12]]
    st.publish(tmp_path / "published")
    assert "quests players get stuck on: 851 (2 players, 35 min), 900 (2 players, 12 min)" in A.trust_report(st, tmp_path)
