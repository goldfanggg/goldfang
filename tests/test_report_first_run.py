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
