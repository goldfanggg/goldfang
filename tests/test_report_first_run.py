"""The weekly report on a first-run install: no TSM, no API data, only what Goldfang logged."""
import datetime as dt

from wowgold import analytics as A
from wowgold import report
from wowgold.db import connect


def test_report_without_tsm_names_the_real_place_and_source(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "USE_TSM", False)
    con = connect(tmp_path / "w.db")
    week = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    t = int(dt.datetime.combine(week, dt.time(12)).timestamp())
    con.execute("INSERT INTO addon_characters (character, faction, realm, region) VALUES ('Tarn Ember', 'Alliance', 'Doomhowl', 'eu')")
    con.execute("INSERT INTO addon_outcomes (key, character, t, item_id, qty, result, money) VALUES ('k1', 'Tarn Ember', ?, 2589, 5, 'sold', 12345)", (t,))
    con.commit()
    html = report.build(con, str(tmp_path), {}, week)
    assert "EU · Doomhowl · Alliance" in html and "Normal / Horde" not in html
    assert "your own AH scans" in html and "Source: Goldfang's sales log" in html
    assert "Goldfang weekly" in html and "phase0" not in html
    # a week with none yet says since when: Sunday's sales were in "last 7 days" beside "No daily sales yet"
    con.execute("UPDATE addon_outcomes SET t = t - 5 * 86400")
    con.commit()
    html = report.build(con, str(tmp_path), {}, week)
    assert f"No auction sales since the week began on {week:%A, %B} {week.day}." in html and "No daily sales yet" not in html


def test_the_weekly_report_reads_as_a_players_page(tmp_path, monkeypatch):
    """2026-12-19 companion review, the owner: "yes do the weekly review cleanup": no snake_case column names, no raid
    countdown once the raids are open, no route data for the author, no raw exception text"""
    monkeypatch.setattr(A, "USE_TSM", False)
    monkeypatch.setattr(A, "RAID_UNLOCK", dt.date.today() - dt.timedelta(days=10))
    con = connect(tmp_path / "w.db")
    week = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    t = int(dt.datetime.combine(week, dt.time(12)).timestamp())
    con.execute("INSERT INTO addon_outcomes (key, character, t, item_id, qty, result, money) VALUES ('k1', 'Tarn Ember', ?, 2589, 5, 'sold', 12345)", (t,))
    con.commit()
    page = report.build(con, str(tmp_path), {}, week)
    assert "Days to raid unlock" not in page and "Guide trouble spots" not in page
    import re
    heads = re.findall(r"<th>([^<]*)</th>", page)
    assert heads and not [h for h in heads if "_" in h]
    assert "Unavailable:" not in page and "Error" not in page
    assert report._col("revenue_net") == "After the AH cut" and report._col("units") == "Units"
