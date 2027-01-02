"""Tarifvergleich dynamisch gegen HT/NT (synthetische Daten)."""
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import prognose as pg
import tarifvergleich as TV

CFG = {"homeassistant": {"solis": {"netz_bezug_heute": "sensor.t_bezug"}},
       "tarife": {"netz": [{"ab": "2027-01-01", "ht": 0.34, "nt": 0.27}]}}


def test_dynamisch_gegen_htnt(tmp_path, monkeypatch):
    @contextmanager
    def db():
        c = sqlite3.connect(tmp_path / "t.db")
        try:
            yield c
            c.commit()
        finally:
            c.close()
    d = date(2027, 1, 4)   # Montag
    with db() as c:
        c.execute("CREATE TABLE messwerte (ts TEXT, entity TEXT, wert REAL, PRIMARY KEY (ts, entity))")
        t0 = datetime.combine(d, datetime.min.time())
        for i in range(97):   # 0.25 kWh pro Viertelstunde = 24 kWh
            c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", ((t0 + timedelta(minutes=15 * i)).isoformat(timespec="minutes"),
                                                                "sensor.t_bezug", 0.25 * i if i < 96 else 0.0))
    monkeypatch.setattr(pg, "preise_tag", lambda db, cfg, dd: [(m, 30.0) for m in range(0, 1440, 15)])
    r = TV.tag(db, CFG, d)
    assert r and abs(r["kwh"] - 24) <= 0.5          # Tageszähler: Randviertelstunden je nach Ablesung
    assert abs(r["dynamisch_chf"] - r["kwh"] * 0.30) < 0.01
    # HT Mo–Fr 07–20 Uhr (Rückfall ohne Lastgänge): 13 h × 1 kWh × 0.34 + Rest × 0.27
    assert abs(r["htnt_chf"] - (13 * 0.34 + (r["kwh"] - 13) * 0.27)) < 0.01
    assert abs(r["differenz_chf"] - (r["htnt_chf"] - r["dynamisch_chf"])) < 1e-9
