"""Tagesbilanz der Batteriesteuerung in Franken (synthetische Daten)."""
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import batteriebilanz as BB
import prognose as pg

SOL = {k: "sensor.t_" + k for k in BB.SENSOREN}
SOL["batterie_soc"] = "sensor.t_soc"
CFG = {"homeassistant": {"solis": SOL}, "tarife": {"ruecklieferung": [{"ab": "2026-01-01", "chf": 0.10}]}}
R = dict(kapazitaet_kwh=25.0, wirkungsgrad=0.9, reserve_prozent=15, verschleiss_rp=5.0)
TAG = date(2027, 1, 2)


def _db(tmp_path):
    @contextmanager
    def db():
        c = sqlite3.connect(tmp_path / "t.db")
        try:
            yield c
            c.commit()
        finally:
            c.close()
    with db() as c:
        c.execute("CREATE TABLE messwerte (ts TEXT, entity TEXT, wert REAL, PRIMARY KEY (ts, entity))")
    return db


def _fuellen(db, viertel):
    """viertel: Liste (pv, bezug, einsp, geladen, entladen) pro Viertelstunde → Tageszähler; dazu SOC."""
    stand = {k: 0.0 for k in BB.SENSOREN}
    t0 = datetime.combine(TAG, datetime.min.time())
    with db() as c:
        for i in range(97):
            t = (t0 + timedelta(minutes=15 * i)).isoformat(timespec="minutes")
            for k in BB.SENSOREN:
                c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", (t, SOL[k], stand[k] if i < 96 else 0.0))
            if i < 96:
                for k, v in zip(BB.SENSOREN, viertel[i]):
                    stand[k] += v
        c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", (t0.isoformat(timespec="minutes"), "sensor.t_soc", 20.0))
        c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", ((t0 + timedelta(hours=23, minutes=45)).isoformat(timespec="minutes"), "sensor.t_soc", 20.0))


def test_nachts_laden_abends_entladen_spart(tmp_path, monkeypatch):
    db = _db(tmp_path)
    # Haus 0.5 kWh pro Viertelstunde, keine Sonne. Mit Steuerung: 02–04 Uhr 10 kWh aus dem Netz geladen (12 Rp.),
    # 18–22 Uhr 9 kWh entladen (50 Rp.). Batterie startet und endet bei 20 %.
    preis = lambda h: 12.0 if 2 <= h < 4 else 50.0 if 18 <= h < 22 else 30.0
    v = []
    for q in range(96):
        h = q // 4
        if 2 <= h < 4:
            v.append((0.0, 0.5 + 1.25, 0.0, 1.25, 0.0))         # laden 1.25 kWh/Viertelstunde
        elif 18 <= h < 22:
            v.append((0.0, 0.5 - 0.5625 if 0.5 > 0.5625 else 0.0, 0.0, 0.0, 0.5625 if q % 16 < 16 else 0.0))
        else:
            v.append((0.0, 0.5, 0.0, 0.0, 0.0))
    _fuellen(db, v)
    monkeypatch.setattr(pg, "preise_tag", lambda db, cfg, d: [(m, preis(m // 60)) for m in range(0, 1440, 15)])
    import batterieplan
    monkeypatch.setattr(batterieplan, "regeln", lambda cfg: R)
    b = BB.tag_bilanz(db, CFG, TAG, R)
    assert b and b["vollstaendig"]
    assert abs(b["netzladung"] - 10 * 0.12) < 0.01                       # 10 kWh × 12 Rp.
    # Summe der Schritte = Kosten mit Steuerung
    s = BB.schritte(b)
    assert abs(sum(v for _, v, a in s[:-1]) - s[-1][1]) < 1e-9
    assert b["ersparnis"] > 0
