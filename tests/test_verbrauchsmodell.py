"""Verbrauchsprognose: Wärmepumpen nach Aussentemperatur (Heizgradtage), Haushalt nach Tagesprofil."""
import random
from datetime import date

import verbrauchsmodell as V


def test_heizgradtage_lernen():
    random.seed(1)
    # Heizung: 3 kWh Grund + 2 kWh pro Grad unter 15 °C, etwas Rauschen
    tage = [(t, 3 + 2 * max(0, 15 - t) + random.uniform(-1, 1)) for t in [x / 2 for x in range(-10, 40)]]
    m = V.anpassen(tage)
    assert abs(m["anteil"] - 2) < 0.2 and abs(m["grenze"] - 15) <= 1 and abs(m["grund"] - 3) < 1.5 and m["r2"] > 0.9
    assert V.tagesmenge(m, -5) > V.tagesmenge(m, 10) > V.tagesmenge(m, 20) - 0.01


def test_zu_wenig_tage_und_ausreisser():
    assert V.anpassen([(5, 10)] * 5) is None
    tage = [(t, 4 + 0.5 * max(0, 14 - t)) for t in range(-5, 20)] + [(5, 900)]   # Zählertausch
    m = V.anpassen(tage)
    assert m and m["anteil"] < 1


def test_kalter_tag_braucht_mehr(monkeypatch):
    m = {"grund": 2.0, "anteil": 1.5, "grenze": 15, "n": 60, "r2": 0.9}
    monkeypatch.setattr(V, "modell", lambda cfg, heute=None: {"wps": [{"name": "Heizung", "entity": "sensor.hz", "modell": m}], "fehler": None})
    monkeypatch.setattr(V, "_profile", lambda db, cfg, heute: {"haushalt": {"werktag": {q: 0.5 for q in range(0, 1440, 15)},
                                                                              "wochenende": {q: 0.7 for q in range(0, 1440, 15)}},
                                                                 "anteile": {"sensor.hz": {q: 1 / 96 for q in range(0, 1440, 15)}}})
    temps = {date(2027, 1, 4): (-5.0, "Prognose"), date(2027, 1, 5): (10.0, "Prognose")}
    monkeypatch.setattr(V, "tagesmittel", lambda cfg, db, tag: temps[tag])
    kalt = V.verbrauch_tag(None, {}, date(2027, 1, 4), date(2027, 1, 4))
    mild = V.verbrauch_tag(None, {}, date(2027, 1, 5), date(2027, 1, 4))
    kwh = lambda v: sum(kw for _, kw in v) / 4
    assert abs(kwh(kalt) - (0.5 * 24 + 2 + 1.5 * 20)) < 0.01      # Haushalt 12 + Heizung 32 kWh
    assert abs(kwh(mild) - (0.5 * 24 + 2 + 1.5 * 5)) < 0.01       # Haushalt 12 + Heizung 9.5 kWh


def test_ohne_einstellungen_kein_modell():
    assert V.modell({"homeassistant": {}})["wps"] == []
    assert V.verbrauch_tag(None, {"homeassistant": {}}, date(2027, 1, 4)) is None


def test_warum_nicht(monkeypatch):
    cfg = {"homeassistant": {"aussentemperatur": "sensor.aussen", "wetterprognose": "sensor.meteoswiss",
                             "waermepumpen": [{"name": "Heizung", "entity": "sensor.hz"}]}}
    assert V.warum_nicht(None, {"homeassistant": {}}) == "Entität der Aussentemperatur fehlt"
    m = {"grund": 2.0, "anteil": 1.5, "grenze": 15, "n": 60, "r2": 0.9}
    monkeypatch.setattr(V, "modell", lambda cfg, heute=None: {"wps": [{"name": "Heizung", "entity": "sensor.hz", "modell": m}], "fehler": None})
    monkeypatch.setattr(V, "_profile", lambda db, cfg, heute: {"haushalt": {}, "anteile": {"sensor.hz": {}}})
    monkeypatch.setattr(V, "tagesmittel", lambda cfg, db, tag: (None, None))
    g = V.warum_nicht(None, cfg)
    assert "keine Temperatur für heute" in g and "weather." in g


def test_gekruemmter_verbrauch_erkannt():
    random.seed(2)
    # Verbrauch steigt bei Kälte stärker als linear
    paare = [(date(2026, 1, 1), t, 3 + 0.08 * max(0, 16 - t) ** 2 + random.uniform(-0.5, 0.5)) for t in [x / 2 for x in range(-20, 40)]]
    m = V.anpassen([(t, k) for _, t, k in paare])
    w = dict(modell=m, paare=paare)
    k = V.kruemmung(w)
    assert k["c"] > 0 and k["deutlich"]
    b = V.nach_temperatur(w)
    kalt = next(x for x in b if x["bereich"] == "unter -5 °C")
    assert kalt["abw"] < 0          # Gerade liegt bei grosser Kälte zu tief
    # lineare Daten: keine Krümmung
    lin = [(date(2026, 1, 1), t, 3 + 2 * max(0, 15 - t)) for t in [x / 2 for x in range(-20, 40)]]
    k = V.kruemmung(dict(modell=V.anpassen([(t, e) for _, t, e in lin]), paare=lin))
    assert not k["deutlich"]


def test_trefferquote_wp(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    from datetime import datetime, timedelta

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
    m = {"grund": 2.0, "anteil": 1.0, "grenze": 15, "n": 60, "r2": 0.9}
    cfg = {"homeassistant": {"aussentemperatur": "sensor.aussen", "waermepumpen": [{"name": "Heizung", "entity": "sensor.hz"}]}}
    monkeypatch.setattr(V, "modell", lambda cfg, heute=None: {"wps": [{"name": "Heizung", "entity": "sensor.hz", "modell": m, "paare": []}], "fehler": None})
    monkeypatch.setattr(V, "tagesmittel", lambda cfg, db, tag: (5.0, "Prognose"))
    V.merken(db, cfg, datetime(2027, 1, 1, 20, 0))                       # Prognose für den 2.1.: 2 + 10 = 12 kWh
    with db() as c:   # gemessen am 2.1.: 0.15 kWh pro Viertelstunde = 14.4 kWh, aussen 3 °C
        t0 = datetime(2027, 1, 2)
        for i in range(97):
            t = (t0 + timedelta(minutes=15 * i)).isoformat(timespec="minutes")
            c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", (t, "sensor.hz", 100 + 0.15 * i))
            if i < 96:
                c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", (t, "sensor.aussen", 3.0))
    tr = V.treffer(db, cfg, date(2027, 1, 3))
    z = tr[0]["zeilen"][0]
    assert abs(z["prognose"] - 12) < 0.01 and abs(z["ist"] - 14.4) < 0.2 and abs(z["modell_ist"] - 14) < 0.01
    assert z["abw"] < 0 and tr[0]["mittel"] is not None


def test_sommerbetrieb():
    # Heizung: 1 kWh Grund + 1.5 kWh/Grad unter 16 °C, ab 18 °C aus (0 kWh)
    tage = [(t, 0.0 if t >= 18 else 1 + 1.5 * max(0, 16 - t)) for t in [x / 2 for x in range(-10, 50)]]
    ohne = V.anpassen(tage)
    mit = V.anpassen(tage, 18)
    assert V.tagesmenge(mit, 20) == 0 and V.tagesmenge(mit, 17.9) > 0.5
    assert abs(mit["grund"] - 1) < 0.2 and mit["r2"] > ohne["r2"]
    cfg = {"homeassistant": {"waermepumpen": [{"name": "Heizung", "entity": "sensor.hz"}], "wp_sommer_ab": {"sensor.hz": 18}}}
    assert V.einstellungen(cfg)["wps"][0]["sommer_ab"] == 18.0


def test_einzeltage():
    paare = [(date(2026, 11, d), 10 - d / 2, 5 + d) for d in range(1, 21)]
    w = dict(modell=V.anpassen([(t, k) for _, t, k in paare]), paare=paare)
    e = V.einzeltage(w)
    assert len(e["einzeln"]) == 20 and e["einzeln"][0]["temp"] <= e["einzeln"][-1]["temp"]
    assert "<circle" in e["streu"] and "20.11.2026" in e["streu"]


def test_profil_zeitraum():
    from datetime import datetime
    heute = date(2027, 1, 2)
    v, b, txt = V.profil_zeitraum({"homeassistant": {}}, heute)
    assert (b - v).days == 28 and txt == "letzte 4 Wochen"
    cfg = {"homeassistant": {"haushalt_profil": {"von": "2026-11-01", "bis": "2026-11-30"}}}
    v, b, txt = V.profil_zeitraum(cfg, heute)
    assert v == datetime(2026, 11, 1) and b == datetime(2026, 12, 1) and txt == "01.11.2026–30.11.2026"


def test_trefferquote_haushalt(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    from datetime import datetime, timedelta
    import prognose as pg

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
    cfg = {"homeassistant": {"waermepumpen": [{"name": "Heizung", "entity": "sensor.hz"}]}}
    monkeypatch.setattr(V, "modell", lambda cfg, heute=None: {"wps": [], "fehler": None})
    monkeypatch.setattr(V, "tagesmittel", lambda cfg, db, tag: (None, None))
    monkeypatch.setattr(V, "_profile", lambda db, cfg, heute: {"haushalt": {"werktag": {q: 0.5 for q in range(0, 1440, 15)},
                                                                              "wochenende": {q: 0.75 for q in range(0, 1440, 15)}}, "anteile": {}})
    V.merken(db, cfg, datetime(2027, 1, 1, 20, 0))            # Samstag 2.1.: Wochenende 0.75 kW × 24 h = 18 kWh
    monkeypatch.setattr(pg, "verbrauch_gemessen", lambda db, cfg, d: [(m, 1.0) for m in range(0, 1440, 15)])   # 24 kWh
    with db() as c:   # Heizung 0.05 kWh pro Viertelstunde
        t0 = datetime(2027, 1, 2)
        for i in range(97):
            c.execute("INSERT INTO messwerte VALUES (?, ?, ?)", ((t0 + timedelta(minutes=15 * i)).isoformat(timespec="minutes"), "sensor.hz", 0.05 * i))
    tr = V.treffer_haushalt(db, cfg, date(2027, 1, 3))
    z = tr["zeilen"][0]
    assert z["wochenende"] and abs(z["prognose"] - 18) < 0.01
    assert 24 - 4.85 <= z["ist"] <= 24 - 4.7                 # 24 kWh Haus − ~4.8 kWh Heizung
    assert tr["mittel_wochenende"] is not None and tr["mittel_werktag"] is None


def test_sommerbetrieb_nicht_fuer_warmwasser():
    cfg = {"homeassistant": {"waermepumpen": [{"name": "Heizung", "entity": "sensor.hz"}, {"name": "Warmwasser", "entity": "sensor.ww"}],
                             "wp_sommer_ab": {"sensor.hz": 18, "sensor.ww": 18}}}
    wps = {w["name"]: w for w in V.einstellungen(cfg)["wps"]}
    assert wps["Heizung"]["sommer_ab"] == 18.0 and not wps["Heizung"]["warmwasser"]
    assert wps["Warmwasser"]["warmwasser"] and wps["Warmwasser"]["sommer_ab"] is None


def test_wetter_status_sensor_statt_weather(monkeypatch):
    import types
    import requests

    class Antwort:
        status_code, ok = 200, True

        def raise_for_status(self):
            pass

        def json(self):
            return {"entity_id": "sensor.meteoswiss", "state": "4", "attributes": {}}
    monkeypatch.setattr(V, "S", types.SimpleNamespace(collector=types.SimpleNamespace(_ha=lambda: ("http://x/api", "t")),
                                                      log=types.SimpleNamespace(debug=lambda *a: None)))
    monkeypatch.setattr(requests, "get", lambda *a, **k: Antwort())
    V._PUFFER.pop("wetter", None)
    st = V.wetter_status({"homeassistant": {"wetterprognose": "sensor.meteoswiss"}})
    assert st["punkte"] == 0 and "weather." in st["grund"]
