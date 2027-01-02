"""Eigene PV-Prognose: Leistung aus der Einstrahlung je Fläche, Kalibrierung, Wahl der Quelle."""
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import prognose as pg
import pvmodell as P

FL = [dict(name="NW", kwp=23.28, neigung=16, ausrichtung=128, solcast=True),
      dict(name="SO", kwp=6.79, neigung=69, ausrichtung=-52, solcast=False)]


def test_leistung():
    t = datetime(2027, 6, 1, 12, 0)
    # 1000 W/m² bei 25 °C Zelltemperatur (Luft 25 − 30 = −5 °C): kWp × (1 − Verluste)
    r = P.leistung(FL[:1], {0: [(t, 1000, -5)]}, None, 14)
    assert abs(r[0][1] - 23.28 * 0.86) < 0.01
    # heiss: weniger; Wechselrichter begrenzt
    heiss = P.leistung(FL[:1], {0: [(t, 1000, 35)]}, None, 14)[0][1]
    assert heiss < r[0][1]
    assert P.leistung(FL, {0: [(t, 1000, 10)], 1: [(t, 1000, 10)]}, 20, 14)[0][1] == 20


def _db(tmp_path):
    @contextmanager
    def db():
        c = sqlite3.connect(tmp_path / "t.db")
        try:
            yield c
            c.commit()
        finally:
            c.close()
    pg.init(db)
    P.init(db)
    with db() as c:
        c.execute("CREATE TABLE messwerte (ts TEXT, entity TEXT, wert REAL, PRIMARY KEY (ts, entity))")
    return db


def test_kalibrierung_und_quellen(tmp_path):
    db = _db(tmp_path)
    cfg = {"homeassistant": {"solis": {"pv_heute": "sensor.pv"}},
           "pv_anlage": {"flaechen": FL, "wechselrichter_kw": 30, "quelle": "eigen", "kalibrieren": True}}
    heute = date.today()
    with db() as c:
        for i in range(1, 11):   # 10 Tage: gemessen 20 kWh, Solcast 25 kWh, eigenes Modell 16 kWh (4 h × 4 kW)
            d = heute - timedelta(days=i)
            c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", (f"{d}T00:00", "sensor.pv", 0))
            c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", (f"{d}T18:00", "sensor.pv", 20))
            for h in range(10, 14):
                c.execute("INSERT INTO prognose_vortag VALUES (?, 60, 6.25, 5, 7, 'x')", (f"{d}T{h:02d}:00",))
                c.execute("INSERT INTO pvmodell_vortag VALUES (?, 60, 4, 4, 4, 'x')", (f"{d}T{h:02d}:00",))
        for h in range(10, 14):   # heute
            c.execute("INSERT INTO prognose VALUES (?, 60, 6.25, 5, 7, 'x')", (f"{heute}T{h:02d}:00",))
            c.execute("INSERT INTO pvmodell VALUES (?, 60, 4, 4, 4, 'x')", (f"{heute}T{h:02d}:00",))
            c.execute("INSERT INTO pvmodell_rest VALUES (?, 60, 1, 1, 1, 'x')", (f"{heute}T{h:02d}:00",))
    f = P.faktoren(db, cfg, heute)
    assert abs(f["solcast"] - 0.8) < 1e-6 and abs(f["eigen"] - 1.25) < 1e-6
    kwh = lambda z: sum(k * m / 60 for _, m, k, _, _ in z)
    assert abs(kwh(P.tag(db, cfg, heute, "eigen")) - 20) < 0.01          # 16 × 1.25
    assert abs(kwh(P.tag(db, cfg, heute, "solcast")) - 20) < 0.01        # 25 × 0.8
    assert abs(kwh(P.tag(db, cfg, heute, "mittel")) - 20) < 0.01
    assert abs(kwh(P.tag(db, cfg, heute, "kombiniert")) - (25 + 4 * 1.25)) < 0.01   # Solcast roh + Rest geeicht
    ohne = dict(cfg, pv_anlage={})
    assert abs(kwh(P.tag(db, ohne, heute)) - 25) < 0.01                  # ohne Flächen: Solcast wie bisher
