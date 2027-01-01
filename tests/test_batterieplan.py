"""Batteriesteuerung: laden, halten, entladen – mit Wirkungsgrad und Verschleiss."""
from datetime import datetime, timedelta

import batterieplan as B

R = dict(B.STANDARD, kapazitaet_kwh=25.0, reserve_prozent=15, max_netz_prozent=100, verschleiss_rp=5.0, ladeleistung_kw=5.0,
         wirkungsgrad=0.9)


def tag(preis, pv_kw=0.0, verbrauch_kw=1.6, tage=2):
    start = datetime(2027, 1, 2)
    out = []
    for q in range(96 * tage):
        z = start + timedelta(minutes=15 * q)
        netto = (verbrauch_kw - (pv_kw if 10 <= z.hour < 14 else 0)) / 4
        out.append((z, preis(z.hour), max(netto, 0), max(-netto, 0)))
    return out


def winter(h):
    return 15 if h < 6 else 35 if h < 11 else 25 if h < 16 else 50 if h < 21 else 30


def test_bewoelkt_nachts_voll_laden():
    plan = B.planen(tag(winter), 20, R)
    nacht = [p for p in plan[:24]]
    assert sum(p["netz_kwh"] for p in nacht) > 20 and max(p["soc"] for p in nacht) > 99
    abends = [p for p in plan if p["zeit"].day == 2 and 16 <= p["zeit"].hour < 21]
    assert all(p["modus"] == "entladen" for p in abends)
    assert min(p["soc"] for p in plan) >= 15 - 0.01


def test_sonnig_nur_nachladen_was_fehlt_und_nachts_halten():
    plan = B.planen(tag(winter, pv_kw=6.0), 20, R)
    geladen = sum(p["netz_kwh"] for p in plan)
    bewoelkt = sum(p["netz_kwh"] for p in B.planen(tag(winter), 20, R))
    assert 0 < geladen < 15 and geladen < bewoelkt / 3
    assert sum(p["netz_kwh"] for p in plan if p["zeit"].day == 3) < 3   # Sonntag: Solarstrom vom Samstag reicht fast
    nacht2 = [p for p in plan if p["zeit"].day == 3 and p["zeit"].hour < 4]
    assert all(p["modus"] in ("halten", "laden") for p in nacht2)   # Solarstrom nicht für 15 Rp. verbrauchen


def test_laden_lohnt_nur_mit_abstand():
    """15 Rp. ÷ 90 % + 5 Rp. = 21.7 Rp.: bei höchstens 20 Rp. nie aus dem Netz laden."""
    plan = B.planen(tag(lambda h: 15 if h < 6 else 20), 20, R)
    assert sum(p["netz_kwh"] for p in plan) == 0


def test_backup_soc():
    plan = B.planen(tag(winter), 20, R)
    wert, modus, grund = B.backup_soc(plan, 20, R)
    assert modus in ("laden", "halten") and 15 <= wert <= 100
    laden = next(i for i, p in enumerate(plan) if p["modus"] == "laden")
    wert, modus, _ = B.backup_soc(plan[laden:], 20, R)
    assert modus == "laden" and wert == 100
    assert B.backup_soc([], None, R) == (15, "normal", "kein Plan (Preise, Prognose oder Ladestand fehlen)")
    halten = [dict(plan[0], modus="halten")]
    assert B.backup_soc(halten, 60, R)[:2] == (59, "halten")
    assert B.backup_soc(halten, 15.5, R)[:2] == (15, "normal")    # auf Reserve: nichts zu halten


def test_schnell_genug():
    import time
    t = time.time()
    B.planen(tag(winter, tage=2), 50, R)
    assert time.time() - t < 1.0


def test_eingestellt_live(monkeypatch):
    import requests

    class A:
        def raise_for_status(self): pass
        def json(self): return {"state": "42.0"}

    class Sammler:
        def _ha(self): return "http://ha/api", "x"
    monkeypatch.setattr(requests, "get", lambda url, **k: A() if url.endswith("/number.solis_backup_soc") else None)
    assert B.eingestellt(dict(R, backup_soc_entity="number.solis_backup_soc"), Sammler()) == 42.0
    monkeypatch.setattr(requests, "get", lambda url, **k: (_ for _ in ()).throw(requests.ConnectionError()))
    assert B.eingestellt(dict(R, backup_soc_entity="number.solis_backup_soc"), Sammler()) is None


def test_ladefenster_aus_plan_schmal():
    """Mit 13.5 kW reicht eine gute Stunde in den günstigsten Viertelstunden, nicht die ganze Nacht."""
    r = dict(R, ladeleistung_kw=13.5)
    preis = lambda h: [16, 15, 14, 15, 17, 18][h] if h < 6 else winter(h)
    plan = B.planen(tag(preis, tage=1), 20, r)
    f = B.ladefenster(plan)
    dauer = sum(x["bis_m"] - x["von_m"] for x in f)
    assert f and dauer <= 120 and all(x["preis"] < 16 for x in f)
    assert abs(sum(x["fehlt"] for x in f) - sum(p["netz_kwh"] for p in plan)) < 0.01


def test_bei_gleichem_preis_frueh_laden():
    """Gleich tiefer Preis 04:00–07:00: zuerst laden, damit danach noch günstige Viertelstunden als Puffer bleiben."""
    r = dict(R, ladeleistung_kw=13.5)
    preis = lambda h: 15 if h < 4 else 9.6 if h < 7 else 35
    plan = B.planen(tag(preis, tage=1), 20, r)
    f = B.ladefenster(plan)
    assert f[0]["von"] == "04:00"


def test_sensoren_zur_viertelstunde():
    from datetime import datetime
    import sensoren
    assert sensoren.bis_zur_naechsten_viertelstunde(datetime(2027, 1, 2, 5, 52, 0)) == 8 * 60 + 40
    assert sensoren.bis_zur_naechsten_viertelstunde(datetime(2027, 1, 2, 6, 0, 30)) == 14 * 60 + 30 + 40
