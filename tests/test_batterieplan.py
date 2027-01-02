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
    """Strategie «knapp»: nur den berechneten Bedarf."""
    R = dict(globals()["R"], strategie="knapp")
    plan = B.planen(tag(winter, pv_kw=6.0), 20, R)
    geladen = sum(p["netz_kwh"] for p in plan)
    bewoelkt = sum(p["netz_kwh"] for p in B.planen(tag(winter), 20, R))  # noqa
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
    r = dict(R, ladeleistung_kw=13.5, strategie="knapp")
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
    assert sensoren.bis_zur_naechsten_viertelstunde(datetime(2027, 1, 2, 5, 52, 0)) == 7 * 60       # 1 min vor 06:00 (Backup-SOC)
    assert sensoren.bis_zur_naechsten_viertelstunde(datetime(2027, 1, 2, 6, 0, 30)) == 13 * 60 + 30   # 06:14
    assert sensoren.bis_zur_naechsten_viertelstunde(datetime(2027, 1, 2, 6, 14, 30)) == 30 + 40


def test_sicher_auffuellen_bis_die_sonne_voll_macht():
    """Sicher (Standard): nachts so weit laden, dass die Sonne die Batterie noch füllt – mehr Puffer als «knapp»,
    ohne Solarstrom zu verdrängen und ohne tagsüber teuer nachzuladen."""
    r = dict(R, ladeleistung_kw=13.5)
    sicher = B.planen(tag(winter, pv_kw=6.0), 20, dict(r, strategie="sicher"))
    knapp = B.planen(tag(winter, pv_kw=6.0), 20, dict(r, strategie="knapp"))
    so = lambda plan: sum(p["netz_kwh"] for p in plan if p["zeit"].day == 3)
    assert so(sicher) > so(knapp) + 3
    mittag = [p for p in sicher if p["zeit"].day == 3 and 10 <= p["zeit"].hour < 14]
    assert max(p["soc"] for p in mittag) > 99                 # die Sonne macht voll
    assert all(p["netz_kwh"] == 0 for p in sicher if p["preis"] > 16)   # nur in der günstigen Nacht


def test_ziel_soc_pro_abschnitt():
    r = dict(R, ladeleistung_kw=13.5)
    plan = B.planen(tag(winter), 40, r)
    ab = B.mit_ziel(B.abschnitte(plan), 40, r)
    for a in ab:
        assert 15 <= a["ziel"] <= 100
        if a["modus"] == "laden":
            assert a["ziel"] >= a["soc_bis"] - 0.01
        if a["modus"] in ("normal", "entladen"):
            assert a["ziel"] == 15
    assert ab[0]["ziel"] == B.backup_soc(plan, 40, r)[0]   # gleich wie der Sensor jetzt


def test_nach_mitternacht_nicht_billig_entladen():
    """Nur heutige Preise bekannt (vor 18 Uhr), Batterie voll geladen: die günstigen Morgenstunden halten,
    auch wenn am Plan-Ende Energie übrig bleibt – sie dient dem nächsten Tag."""
    from datetime import datetime, timedelta
    start = datetime(2027, 1, 2, 6, 0)
    v = []
    for q in range(72):   # 06:00 bis Mitternacht
        z = start + timedelta(minutes=15 * q)
        p = 9.6 if z.hour < 7 else 33 if z.hour < 16 else 45
        pv = 6.0 if 10 <= z.hour < 14 else 0
        netto = (1.4 - pv) / 4
        v.append((z, p, max(netto, 0), max(-netto, 0)))
    plan = B.planen(v, 77, dict(R, reserve_prozent=10))
    frueh = [p for p in plan if p["zeit"].hour < 7]
    assert all(p["modus"] == "halten" for p in frueh)
    assert plan[-1]["soc"] > 20    # Rest bleibt für morgen


def test_vor_der_sonne_entladen_statt_halten():
    """Batterie fast voll, die Sonne füllt sie später sowieso: morgens entladen, auch wenn der Preis unter der Schwelle ist
    (Fall vom 2.1.2027: 09:00 «halten» bei 32.6 Rp. mit 99 %)."""
    def preis(h):
        return 31.4 if h < 9 else 32.6 if h < 10 else 40 if h < 16 else 55 if h < 23 else 31.4
    v = tag(preis, pv_kw=8.0, tage=1)
    r = dict(R, rueck_rp=10.0)
    plan = B.planen(v, 99, r)
    morgens = [p for p in plan if 9 <= p["zeit"].hour < 10]
    assert all(p["modus"] == "entladen" for p in morgens), [(p["zeit"], p["modus"]) for p in morgens]
    assert max(p["soc"] for p in plan if 10 <= p["zeit"].hour < 14) > 99.5   # die Sonne macht trotzdem voll
    # ohne späteren Solarüberlauf bleibt es beim Halten
    plan = B.planen(tag(preis, pv_kw=0.0, tage=1), 99, r)
    assert all(p["modus"] == "halten" for p in plan if 9 <= p["zeit"].hour < 10)


def test_backup_soc_1_minute_frueher():
    t0 = datetime(2027, 1, 2, 5, 45)
    plan = [dict(zeit=t0, preis=30, modus="laden", netz_kwh=1, soc=60), dict(zeit=t0 + timedelta(minutes=15), preis=45, modus="normal", netz_kwh=0, soc=60)]
    assert B.backup_soc(plan, 55, R, datetime(2027, 1, 2, 5, 58, 30))[1] == "laden"
    w, m, g = B.backup_soc(plan, 58, R, datetime(2027, 1, 2, 5, 59, 5))
    assert (w, m) == (15, "normal") and "06:00" in g


def test_solarueberlauf_auch_wenn_spaeter_die_reserve_erreicht_wird():
    """Heute sonnig, morgen trüb (Batterie wird morgen leer): heute vor der Sonne trotzdem entladen."""
    def preis(h):
        return 31.4 if h < 9 else 32.6 if h < 10 else 40 if h < 16 else 55 if h < 23 else 31.4
    v = tag(preis, pv_kw=8.0, tage=2)
    v = v[:96] + [(z, p, 0.4, 0.0) for z, p, _, _ in v[96:]]
    plan = B.planen(v[36:], 99, dict(R, rueck_rp=10.0))
    assert all(p["modus"] == "entladen" for p in plan if p["zeit"].day == 2 and 9 <= p["zeit"].hour < 10)


def test_morgen_mit_heutigen_preisen_annehmen(monkeypatch):
    import prognose as pg
    heute = datetime(2027, 1, 2, 9, 7)
    preise = {heute.date(): [(m, 30.0 + m / 100) for m in range(0, 1440, 15)]}
    monkeypatch.setattr(pg, "preise_tag", lambda db, cfg, d: preise.get(d, []))
    monkeypatch.setattr(pg, "verbrauch", lambda db, cfg, d, h=None: [(m, 1.0) for m in range(0, 1440, 15)])
    monkeypatch.setattr(pg, "tag", lambda db, d: [])
    annahme = []
    v = B.viertelstunden(None, {}, heute, annahme)
    assert annahme == [heute.date() + timedelta(days=1)]
    assert v[0][0] == datetime(2027, 1, 2, 9, 0) and v[-1][0] == datetime(2027, 1, 3, 23, 45)
    assert v[-1][1] == preise[heute.date()][-1][1]            # gleiche Uhrzeit, gleicher Preis
    preise[heute.date() + timedelta(days=1)] = [(m, 20.0) for m in range(0, 1440, 15)]   # ab 18 Uhr publiziert
    annahme = []
    v = B.viertelstunden(None, {}, heute, annahme)
    assert annahme == [] and v[-1][1] == 20.0


def test_plan_merken_fuer_geplant_und_tatsaechlich(tmp_path):
    import sqlite3
    from contextlib import contextmanager

    @contextmanager
    def db():
        c = sqlite3.connect(tmp_path / "t.db")
        try:
            yield c
            c.commit()
        finally:
            c.close()
    t0 = datetime(2027, 1, 2, 9, 0)
    plan = [dict(zeit=t0 + timedelta(minutes=15 * i), preis=30, modus="entladen", netz_kwh=0.0, soc=90 - i) for i in range(4)]
    B.speichern(db, dict(plan=plan, soc=91, regeln=R), jetzt=t0)
    # eine Viertelstunde später: neuer Plan ab 09:15, 09:00 bleibt wie geplant
    B.speichern(db, dict(plan=[dict(p, soc=p["soc"] - 5) for p in plan[1:]], soc=88, regeln=R), jetzt=t0 + timedelta(minutes=15))
    v = B.verlauf_tag(db, t0.date())
    assert v[t0][:2] == (91, 90) and v[t0 + timedelta(minutes=15)][:2] == (88, 84) and v[t0][3] == 15


def test_nachtruhe():
    r = dict(R, nachtruhe_von="23:00", nachtruhe_bis="07:00")
    assert B.nachtruhe(r, datetime(2027, 1, 2, 23, 5)) == datetime(2027, 1, 2, 23, 0)
    assert B.nachtruhe(r, datetime(2027, 1, 3, 6, 59)) == datetime(2027, 1, 2, 23, 0)
    assert B.nachtruhe(r, datetime(2027, 1, 3, 7, 0)) is None and B.nachtruhe(r, datetime(2027, 1, 2, 22, 59)) is None
    assert B.nachtruhe(dict(R, nachtruhe_von="", nachtruhe_bis=""), datetime(2027, 1, 3, 2, 0)) is None


def test_nachtruhe_plan_eingefroren(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import contextmanager

    @contextmanager
    def db():
        c = sqlite3.connect(tmp_path / "t.db")
        try:
            yield c
            c.commit()
        finally:
            c.close()
    v = tag(winter, tage=2)
    soc = {"w": 50.0}
    monkeypatch.setattr(B, "aktueller_soc", lambda db, cfg: soc["w"])
    monkeypatch.setattr(B, "viertelstunden", lambda db, cfg, jetzt=None, annahme=None: [x for x in v if x[0] >= jetzt.replace(minute=jetzt.minute // 15 * 15)])
    monkeypatch.setattr(B, "regeln", lambda cfg: dict(R, nachtruhe_von="23:00", nachtruhe_bis="07:00", rueck_rp=10.0))
    a = B.berechnen(db, {}, datetime(2027, 1, 2, 23, 1))
    assert a["fixiert"] == datetime(2027, 1, 2, 23, 0)
    soc["w"] = 20.0                                           # anderer Ladestand: Plan bleibt trotzdem
    b = B.berechnen(db, {}, datetime(2027, 1, 3, 1, 14))
    assert b["fixiert"] == datetime(2027, 1, 2, 23, 0)
    assert [p["soc"] for p in b["plan"]] == [p["soc"] for p in a["plan"] if p["zeit"] >= datetime(2027, 1, 3, 1, 0)]
    c = B.berechnen(db, {}, datetime(2027, 1, 3, 7, 5))      # nach 7 Uhr wieder laufend
    assert c["fixiert"] is None


def test_batteriediagramm_bis_10_kw():
    import diagramme
    plan = [(q * 15, 20.0, 20.0, 0.0) for q in range(96)]
    h = diagramme.batterie_tag(plan, [], [], 25.0, ist_kw=[(240, 13.0), (255, 13.5), (600, -1.0)])
    assert "bis 13,5 kW" in h or "bis 13.5 kW" in h                 # eine Beschriftung für die Gruppe
    assert 'stroke="var(--card, #fff)"' in h                          # Bruchstriche
    assert ">-10<" in h or ">−10<" in h                              # Achse ±10 kW
