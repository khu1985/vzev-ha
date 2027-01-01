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
