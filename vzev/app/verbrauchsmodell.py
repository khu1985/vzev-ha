"""Verbrauchsprognose mit Aussentemperatur.

Der Hausverbrauch (ohne Ladestation) besteht aus zwei Teilen:
- Haushalt: Tagesprofil der letzten 4 Wochen, getrennt nach Werktag und Wochenende – schwankt kaum mit dem Wetter.
- Wärmepumpen (Heizung, Warmwasser; je ein Zähler): Tagesmenge nach Heizgradtagen
      kWh pro Tag = Grundwert + Anteil × max(0, Heizgrenze − Tagesmittel aussen)
  gelernt aus der Langzeit-Statistik von Home Assistant (bis ein Jahr zurück), verteilt nach dem Tagesprofil der
  Wärmepumpe der letzten 2 Wochen.
Tagesmittel für heute und morgen aus der Wetterprognose (stündlich, Home-Assistant-Wetter-Entität); für den laufenden
Tag zusammen mit den schon gemessenen Temperaturen.
"""
import threading
import time
from datetime import date, datetime, timedelta


HEIZGRENZEN = range(10, 21)


class _Server:
    """Server erst bei Bedarf laden (das Modul wird auch ohne laufende App importiert, z. B. in Tests)."""
    def __getattr__(self, name):
        import server
        return getattr(server, name)


S = _Server()
MIN_TAGE = 14
_PUFFER = {}
_SPERRE = threading.Lock()


def _zahl(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def einstellungen(cfg):
    ha = cfg.get("homeassistant") or {}
    import re
    sommer = ha.get("wp_sommer_ab") or {}
    wps = []
    for w in ha.get("waermepumpen") or []:
        if not (isinstance(w, dict) and w.get("entity")):
            continue
        name = w.get("name") or w["entity"]
        warmwasser = bool(re.search(r"warm|boiler|\bww\b", name, re.I))   # Warmwasser läuft auch im Sommer
        wps.append(dict(name=name, entity=w["entity"], warmwasser=warmwasser,
                        sommer_ab=None if warmwasser else _zahl(sommer.get(w["entity"]))))
    hp = ha.get("haushalt_profil") or {}
    return dict(aussen=ha.get("aussentemperatur"), wetter=ha.get("wetterprognose"), wps=wps,
                haushalt_von=_datum(hp.get("von")), haushalt_bis=_datum(hp.get("bis")))


def _datum(v):
    try:
        return v if isinstance(v, date) else date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def profil_zeitraum(cfg, heute):
    """Zeitraum für das Haushaltsprofil: eingestellter Zeitraum (z. B. ein repräsentativer Monat ohne Ferien),
    sonst die letzten 4 Wochen. (von, bis) als datetime, bis exklusiv; dazu ein Text für die Anzeige."""
    e = einstellungen(cfg)
    if e["haushalt_von"] and e["haushalt_bis"] and e["haushalt_von"] <= e["haushalt_bis"]:
        return (datetime.combine(e["haushalt_von"], datetime.min.time()),
                datetime.combine(e["haushalt_bis"] + timedelta(days=1), datetime.min.time()),
                f"{e['haushalt_von']:%d.%m.%Y}–{e['haushalt_bis']:%d.%m.%Y}")
    bis = datetime.combine(heute, datetime.min.time())
    return bis - timedelta(days=28), bis, "letzte 4 Wochen"


# ---------------------------------------------------------------- Modell (Heizgradtage)

def anpassen(tage, sommer_ab=None):
    """tage = [(tagesmittel_aussen, kwh)] → dict(grund, anteil, grenze, n, r2) oder None (zu wenig Daten).
    Kleinste Quadrate für jede Heizgrenze 10–20 °C, die beste gewinnt; Grundwert und Anteil nie negativ."""
    tage = [(t, e) for t, e in tage if t is not None and e is not None and e >= 0 and (sommer_ab is None or t < sommer_ab)]
    if len(tage) < MIN_TAGE:
        return None
    med = sorted(e for _, e in tage)[len(tage) // 2]
    tage = [(t, e) for t, e in tage if e <= max(5 * med, med + 20)]   # Ausreisser (Zählertausch, Nachholwerte)
    n = len(tage)
    mittel_e = sum(e for _, e in tage) / n
    best = None
    for g in HEIZGRENZEN:
        xs = [max(0.0, g - t) for t, _ in tage]
        mx = sum(xs) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        sxy = sum((x - mx) * (e - mittel_e) for x, (_, e) in zip(xs, tage))
        b = max(0.0, sxy / sxx) if sxx > 1e-9 else 0.0
        a = max(0.0, mittel_e - b * mx)
        sse = sum((e - a - b * x) ** 2 for x, (_, e) in zip(xs, tage))
        if best is None or sse < best[0]:
            best = (sse, a, b, g)
    sse, a, b, g = best
    sst = sum((e - mittel_e) ** 2 for _, e in tage)
    return dict(grund=a, anteil=b, grenze=g, n=n, r2=1 - sse / sst if sst > 1e-9 else 0.0, sommer_ab=sommer_ab)


def tagesmenge(m, temperatur):
    """kWh pro Tag; im Sommerbetrieb (Tagesmittel ab sommer_ab) schaltet die Wärmepumpe ab."""
    if m.get("sommer_ab") is not None and temperatur >= m["sommer_ab"]:
        return 0.0
    return m["grund"] + m["anteil"] * max(0.0, m["grenze"] - temperatur)


def modell(cfg, heute=None):
    """Gelerntes Modell pro Wärmepumpe, einmal am Tag aus der Langzeit-Statistik: dict(wps=[…], fehler)."""
    heute = heute or date.today()
    e = einstellungen(cfg)
    if not e["aussen"] or not e["wps"]:
        return dict(wps=[], fehler="Aussentemperatur oder Wärmepumpen-Zähler fehlen")
    key = ("modell", heute, e["aussen"], tuple((w["entity"], w.get("sommer_ab")) for w in e["wps"]))
    with _SPERRE:
        alt = _PUFFER.get("modell")
        if alt and alt[0] == key and (alt[1]["fehler"] is None or time.time() - alt[2] < 3600):
            return alt[1]   # einmal am Tag; nach einem Fehler frühestens nach einer Stunde neu versuchen
        try:
            import hastatistik
            base, token = S.collector._ha()
            if not token:
                raise RuntimeError("kein Zugriff auf Home Assistant")
            von = datetime.combine(heute - timedelta(days=365), datetime.min.time())
            werte = hastatistik.tageswerte(base, token, [e["aussen"]] + [w["entity"] for w in e["wps"]], von,
                                           datetime.combine(heute, datetime.min.time()))
            temp = {d: m for d, m, _ in werte.get(e["aussen"], []) if m is not None}
            wps = []
            for w in e["wps"]:
                summen = sorted((d, s) for d, _, s in werte.get(w["entity"], []) if s is not None)
                kwh = {d2: s2 - s1 for (d1, s1), (d2, s2) in zip(summen, summen[1:]) if (d2 - d1).days == 1}
                m = anpassen([(temp.get(d), k) for d, k in kwh.items() if d in temp], w.get("sommer_ab"))
                paare = [(d, temp[d], kwh[d]) for d in sorted(kwh) if d in temp]
                wps.append(dict(w, modell=m, tage=paare[-14:], paare=paare))
            letzte = max(temp) if temp else None
            ergebnis = dict(wps=wps, letzte_temp=(letzte, temp[letzte]) if letzte else None,
                            fehler=None if any(w["modell"] for w in wps) else
                            ("keine Langzeit-Statistik der Aussentemperatur" if not temp else
                             "zu wenig Tage mit Temperatur und Verbrauch (mindestens 14; hat der Zähler eine Langzeit-Statistik?)"))
        except Exception as ex:  # noqa: BLE001
            S.log.debug("Verbrauchsmodell: %s", ex)
            ergebnis = dict(wps=[], fehler=f"Statistik nicht abrufbar: {ex}")
        _PUFFER["modell"] = (key, ergebnis, time.time())
        return ergebnis


# ---------------------------------------------------------------- Temperaturen

def _prognose_roh(cfg):
    """Stündliche Vorhersage [(zeit_lokal, temperatur)] aus der Wetter-Entität, eine Stunde zwischengespeichert."""
    import requests
    ent = einstellungen(cfg)["wetter"]
    if not ent:
        return []
    alt = _PUFFER.get("wetter")
    if alt and alt[0] == ent and time.time() - alt[2] < 3600:
        return alt[1]
    out, grund = [], None
    try:
        base, token = S.collector._ha()
        kopf = {"Authorization": f"Bearer {token}"}
        liste = []
        if ent.startswith("weather."):
            for typ in ("hourly", "daily"):
                r = requests.post(f"{base}/services/weather/get_forecasts?return_response", json={"entity_id": ent, "type": typ},
                                  headers=kopf, timeout=15)
                if r.ok:
                    liste = ((r.json().get("service_response") or {}).get(ent) or {}).get("forecast") or []
                    if liste:
                        break
                else:
                    grund = f"weather.get_forecasts: HTTP {r.status_code}"
        if not liste:   # ältere Integrationen: Vorhersage als Attribut
            r = requests.get(f"{base}/states/{ent}", headers=kopf, timeout=10)
            if r.status_code == 404:
                raise LookupError(f"{ent} gibt es in Home Assistant nicht")
            r.raise_for_status()
            liste = (r.json().get("attributes") or {}).get("forecast") or []
            if not liste:
                grund = (grund or "") + ("; " if grund else "") + (
                    f"{ent} liefert keine Vorhersage" + ("" if ent.startswith("weather.") else " – es braucht eine Wetter-Entität weather.…"))
        import hastatistik
        for f in liste:
            t = f.get("temperature")
            if t is None or not f.get("datetime"):
                continue
            if f.get("templow") is not None:   # Tagesprognose: Mittel aus Höchst- und Tiefstwert
                t = (float(t) + float(f["templow"])) / 2
            out.append((hastatistik.lokal(hastatistik._zeit(f["datetime"])), float(t)))
    except Exception as ex:  # noqa: BLE001
        S.log.debug("Wetterprognose: %s", ex)
        grund = str(ex)
    _PUFFER["wetter"] = (ent, out, time.time())
    _PUFFER["wetter_status"] = dict(entitaet=ent, punkte=len(out), grund=None if out else (grund or "keine Vorhersage erhalten"),
                                    bis=max(z for z, _ in out) if out else None)
    return out


def wetter_status(cfg):
    """dict(entitaet, punkte, grund, bis) des letzten Abrufs (ruft bei Bedarf ab)."""
    _prognose_roh(cfg)
    return _PUFFER.get("wetter_status") or dict(entitaet=einstellungen(cfg)["wetter"], punkte=0, grund="nicht eingestellt", bis=None)


def wetter_entitaeten():
    """Alle weather.…-Entitäten in Home Assistant (für die Auswahl), eine Stunde zwischengespeichert."""
    import requests
    alt = _PUFFER.get("wetter_liste")
    if alt and time.time() - alt[1] < 3600:
        return alt[0]
    out = []
    try:
        base, token = S.collector._ha()
        if token:
            r = requests.get(f"{base}/states", headers={"Authorization": f"Bearer {token}"}, timeout=15)
            r.raise_for_status()
            out = sorted((s["entity_id"], (s.get("attributes") or {}).get("friendly_name") or s["entity_id"])
                         for s in r.json() if str(s.get("entity_id", "")).startswith("weather."))
    except Exception as ex:  # noqa: BLE001
        S.log.debug("Wetter-Entitäten: %s", ex)
    _PUFFER["wetter_liste"] = (out, time.time())
    return out


def tagesmittel(cfg, db, tag):
    """Erwartetes Tagesmittel aussen: gemessene Werte des Tages plus Vorhersage für den Rest; sonst letzter Messtag."""
    e = einstellungen(cfg)["aussen"]
    gemessen = []
    if e:
        with db() as c:
            gemessen = [w for (w,) in c.execute("SELECT wert FROM messwerte WHERE entity=? AND ts >= ? AND ts < ?",
                                                (e, tag.isoformat(), (tag + timedelta(days=1)).isoformat()))]
    jetzt = datetime.now()
    prog = [t for z, t in _prognose_roh(cfg) if z.date() == tag and z >= jetzt - timedelta(minutes=30)]
    werte = gemessen + prog
    if werte:
        return sum(werte) / len(werte), ("Prognose" if prog and not gemessen else "gemessen und Prognose" if prog else "gemessen")
    # weder Messung noch Vorhersage: letztes Tagesmittel aus der Statistik (besser als gar keine Temperatur)
    lt = (_PUFFER.get("modell") or (None, {}))[1].get("letzte_temp") if _PUFFER.get("modell") else None
    if lt and (tag - lt[0]).days <= 3:
        return lt[1], f"wie am {lt[0]:%d.%m.} (keine Prognose)"
    return None, None


def warum_nicht(db, cfg, heute=None):
    """Grund, warum das Modell nicht rechnet (für die Anzeige); None, wenn es rechnet."""
    heute = heute or date.today()
    e = einstellungen(cfg)
    if not e["aussen"]:
        return "Entität der Aussentemperatur fehlt"
    if not e["wps"]:
        return "keine Wärmepumpen-Zähler unter Einstellungen → Zähler"
    m = modell(cfg, heute)
    if m.get("fehler"):
        return m["fehler"]
    pr = _profile(db, cfg, heute)
    if not pr:
        return "Tagesprofil fehlt: zu wenig Messwerte der Zähler (1. OG, 2. OG, Allgemein) im Zeitraum des Haushaltsprofils (" + profil_zeitraum(cfg, heute)[2] + ")"
    if not any(w["entity"] in pr["anteile"] for w in m["wps"] if w.get("modell")):
        return "Tagesprofil der Wärmepumpen fehlt: zu wenig Messwerte ihrer Zähler in den letzten 2 Wochen"
    if tagesmittel(cfg, db, heute)[0] is None:
        return ("keine Temperatur für heute: Wetterprognose nicht abrufbar" + (f" ({e['wetter']} – eine Wetter-Entität weather.… eintragen)"
                if e["wetter"] and not e["wetter"].startswith("weather.") else "") + ", und der Datensammler hat noch keine Messung")
    return None


# ---------------------------------------------------------------- Profile

def _profile(db, cfg, heute):
    """Haushalt ohne Ladestation und Wärmepumpen (kW nach Minute, je Werktag/Wochenende) und Anteil jeder Viertelstunde
    an der Tagesmenge der Wärmepumpen. Einmal am Tag."""
    import pandas as pd
    import prognose as pg
    von, bis, _ = profil_zeitraum(cfg, heute)
    key = ("profile", heute, von, bis, tuple(w["entity"] for w in einstellungen(cfg)["wps"]))
    alt = _PUFFER.get("profile")
    if alt and alt[0] == key:
        return alt[1]
    z = (cfg.get("homeassistant") or {}).get("zaehler") or {}
    teile = [pg._messreihe(db, z.get(k), von, bis, False) for k in ("1OG", "2OG", "Allg")]
    ergebnis = None
    if not any(t.empty for t in teile):
        haus = sum(teile[1:], teile[0]).dropna()
        ev = pg._messreihe(db, z.get("ladestation"), von, bis, False)
        if not ev.empty:
            haus = haus - ev.reindex(haus.index).fillna(0)
        anteile = {}
        for w in einstellungen(cfg)["wps"]:
            s = pg._messreihe(db, w["entity"], von, bis, False)
            if s.empty:
                continue
            haus = haus - s.reindex(haus.index).fillna(0)
            # Tagesverlauf der Wärmepumpe immer aus den letzten 2 Wochen (unabhängig vom Zeitraum des Haushaltsprofils)
            jetzt0 = datetime.combine(heute, datetime.min.time())
            letzte = pg._messreihe(db, w["entity"], jetzt0 - timedelta(days=14), jetzt0, False)
            tag = letzte.groupby(letzte.index.date).transform("sum")
            anteil = (letzte / tag.where(tag > 0.05)).dropna()
            if len(anteil) >= 96:
                a = anteil.groupby(anteil.index.hour * 60 + anteil.index.minute).mean()
                anteile[w["entity"]] = (a / a.sum()).to_dict()
        haus = haus.clip(lower=0)
        if len(haus) >= 96:
            we = haus.index.dayofweek >= 5
            profil = {}
            for name, maske in (("werktag", ~we), ("wochenende", we)):
                teil = haus[maske]
                if len(set(teil.index.date)) < 2:
                    teil = haus
                profil[name] = (teil.groupby(teil.index.hour * 60 + teil.index.minute).mean() * 4).to_dict()
            ergebnis = dict(haushalt=profil, anteile=anteile)
    _PUFFER["profile"] = (key, ergebnis)
    return ergebnis


# ---------------------------------------------------------------- Prognose

def verbrauch_tag(db, cfg, tag, heute=None):
    """Erwarteter Hausverbrauch ohne Ladestation [(minute, kW)] für einen Tag; ohne Modell None (dann der Durchschnitt)."""
    heute = heute or date.today()
    m = modell(cfg, heute)
    pr = _profile(db, cfg, heute)
    if not pr or not any(w.get("modell") for w in m["wps"]):
        return None
    temp, _ = tagesmittel(cfg, db, tag)
    if temp is None:
        return None
    haushalt = pr["haushalt"]["wochenende" if tag.weekday() >= 5 else "werktag"]
    out = []
    for q in range(0, 1440, 15):
        kw = haushalt.get(q, 0.0)
        for w in m["wps"]:
            if w.get("modell") and w["entity"] in pr["anteile"]:
                kw += tagesmenge(w["modell"], temp) * pr["anteile"][w["entity"]].get(q, 0.0) * 4
        out.append((q, kw))
    return out


def uebersicht(db, cfg, heute=None):
    """Für die Anzeige: Modell je Wärmepumpe, erwartete Temperaturen und Tagesmengen für heute und morgen."""
    heute = heute or date.today()
    m = modell(cfg, heute)
    pr = _profile(db, cfg, heute)
    tage = []
    for d in (heute, heute + timedelta(days=1)):
        t, quelle = tagesmittel(cfg, db, d)
        wp = [dict(name=w["name"], kwh=tagesmenge(w["modell"], t) if (w.get("modell") and t is not None) else None) for w in m["wps"]]
        haushalt = None
        if pr:
            prof = pr["haushalt"]["wochenende" if d.weekday() >= 5 else "werktag"]
            haushalt = sum(prof.values()) / 4
        tage.append(dict(tag=d, temp=t, quelle=quelle, wp=wp, haushalt=haushalt))
    aktiv = verbrauch_tag(db, cfg, heute, heute) is not None
    return dict(modell=m, tage=tage, aktiv=aktiv, grund=None if aktiv else warum_nicht(db, cfg, heute), e=einstellungen(cfg),
                zeitraum=profil_zeitraum(cfg, heute)[2], wetter=wetter_status(cfg), wetter_liste=wetter_entitaeten(),
                wetter_ok=bool(_prognose_roh(cfg)))


# ---------------------------------------------------------------- Trefferquote

BEREICHE = [(None, -5), (-5, 0), (0, 5), (5, 10), (10, 15), (15, None)]


def nach_temperatur(w):
    """Passt die Gerade? Gemessener und vom Modell berechneter Tagesverbrauch, gemittelt je Temperaturbereich
    (ganze Langzeit-Statistik). Liegt das Modell bei Kälte systematisch zu tief, ist der Verlauf eher gekrümmt."""
    m = w.get("modell")
    if not m:
        return []
    out = []
    for lo, hi in BEREICHE:
        tage = [(t, k) for _, t, k in w.get("paare") or [] if (lo is None or t >= lo) and (hi is None or t < hi)]
        if not tage:
            continue
        ist = sum(k for _, k in tage) / len(tage)
        mod = sum(tagesmenge(m, t) for t, _ in tage) / len(tage)
        name = f"unter {hi} °C" if lo is None else f"ab {lo} °C" if hi is None else f"{lo} bis {hi} °C"
        out.append(dict(bereich=name, n=len(tage), temp=sum(t for t, _ in tage) / len(tage), ist=ist, modell=mod,
                        abw=(mod - ist) / ist * 100 if ist > 0.1 else None))
    return out


def _init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS wp_prognose (tag TEXT, entity TEXT, temp REAL, kwh REAL, stand TEXT,
        PRIMARY KEY (tag, entity))""")


HAUSHALT = "_haushalt"


def merken(db, cfg, jetzt=None):
    """Prognose für morgen je Wärmepumpe speichern (laufend überschrieben bis Mitternacht = Prognose vom Vortag)."""
    jetzt = jetzt or datetime.now()
    morgen = jetzt.date() + timedelta(days=1)
    m = modell(cfg, jetzt.date())
    t, _ = tagesmittel(cfg, db, morgen)
    rows = [(morgen.isoformat(), w["entity"], t, tagesmenge(w["modell"], t), jetzt.isoformat(timespec="seconds"))
            for w in m["wps"] if w.get("modell")] if t is not None else []
    pr = _profile(db, cfg, jetzt.date())
    if pr:   # Haushalt (ohne Ladestation und Wärmepumpen) nach Tagesprofil
        prof = pr["haushalt"]["wochenende" if morgen.weekday() >= 5 else "werktag"]
        rows.append((morgen.isoformat(), HAUSHALT, t, sum(prof.values()) / 4, jetzt.isoformat(timespec="seconds")))
    if rows:
        with db() as c:
            _init(c)
            c.executemany("INSERT OR REPLACE INTO wp_prognose VALUES (?, ?, ?, ?, ?)", rows)


def treffer(db, cfg, heute=None, tage=30):
    """Prognose vom Vortag gegen gemessen, je Wärmepumpe: [dict(name, zeilen=[…], mittel, mittel_modell)]."""
    import prognose as pg
    heute = heute or date.today()
    e = einstellungen(cfg)
    m = modell(cfg, heute)
    mod = {w["entity"]: w.get("modell") for w in m["wps"]}
    with db() as c:
        _init(c)
        rows = c.execute("SELECT tag, entity, temp, kwh FROM wp_prognose WHERE tag >= ? AND tag < ? ORDER BY tag DESC",
                         ((heute - timedelta(days=tage)).isoformat(), heute.isoformat())).fetchall()
        temps = {}
        if e["aussen"]:
            for ts, w in c.execute("SELECT ts, wert FROM messwerte WHERE entity=? AND ts >= ? AND ts < ?",
                                   (e["aussen"], (heute - timedelta(days=tage)).isoformat(), heute.isoformat())):
                try:
                    temps.setdefault(str(ts)[:10], []).append(float(w))
                except (TypeError, ValueError):
                    pass
    out = []
    for w in e["wps"]:
        zeilen = []
        for tag_s, ent, tp, kwh in rows:
            if ent != w["entity"]:
                continue
            d = date.fromisoformat(tag_s)
            s = pg._messreihe(db, ent, datetime.combine(d, datetime.min.time()), datetime.combine(d + timedelta(days=1), datetime.min.time()), False)
            s = s[s.index.date == d] if len(s) else s
            if len(s) < 90:   # Tag nicht vollständig gemessen
                continue
            ist = float(s.sum())
            ti = temps.get(tag_s)
            t_ist = sum(ti) / len(ti) if ti and len(ti) >= 48 else None
            k_mod = tagesmenge(mod[ent], t_ist) if mod.get(ent) and t_ist is not None else None
            zeilen.append(dict(tag=d, temp=tp, temp_ist=t_ist, prognose=kwh, ist=ist, modell_ist=k_mod,
                               abw=(kwh - ist) / ist * 100 if ist > 0.1 else None,
                               abw_modell=(k_mod - ist) / ist * 100 if k_mod is not None and ist > 0.1 else None))
        g = [z["abw"] for z in zeilen if z["abw"] is not None]
        gm = [z["abw_modell"] for z in zeilen if z["abw_modell"] is not None]
        wm = next((x for x in m["wps"] if x["entity"] == w["entity"]), {})
        try:
            kr = kruemmung(wm)
        except Exception:  # noqa: BLE001
            kr = None
        out.append(dict(name=w["name"], zeilen=zeilen, mittel=sum(g) / len(g) if g else None,
                        mittel_modell=sum(gm) / len(gm) if gm else None, bereiche=nach_temperatur(wm), kruemmung=kr,
                        **einzeltage(wm)))
    return out


def kruemmung(w):
    """Vergleich mit einer gekrümmten Kurve a + b·x + c·x² (x = Grad unter der Heizgrenze): dict(r2_linear, r2_gekruemmt, c)
    oder None. Deutlich besseres R² mit c > 0 heisst: bei Kälte steigt der Verbrauch stärker als linear."""
    import numpy as np
    m = w.get("modell")
    paare = [(tp, k) for _, tp, k in w.get("paare") or [] if tp is not None and k is not None and k >= 0
             and (not m or m.get("sommer_ab") is None or tp < m["sommer_ab"])]
    if not m or len(paare) < MIN_TAGE:
        return None
    med = sorted(k for _, k in paare)[len(paare) // 2]
    paare = [(tp, k) for tp, k in paare if k <= max(5 * med, med + 20)]
    x = np.array([max(0.0, m["grenze"] - tp) for tp, _ in paare])
    y = np.array([k for _, k in paare])
    if len(set(np.round(x, 1))) < 4:
        return None
    c2, b2, a2 = np.polyfit(x, y, 2)
    sst = float(((y - y.mean()) ** 2).sum())
    sse = float(((y - (a2 + b2 * x + c2 * x * x)) ** 2).sum())
    r2q = 1 - sse / sst if sst > 1e-9 else 0.0
    besser = (r2q - m["r2"]) / (1 - m["r2"]) if m["r2"] < 1 - 1e-9 else 0.0   # Anteil des Restfehlers, den die Kurve erklärt
    return dict(r2_linear=m["r2"], r2_gekruemmt=r2q, c=float(c2), besser=besser,
                deutlich=besser >= 0.25 and r2q - m["r2"] >= 0.005)


def einzeltage(w):
    """Alle Tage der Langzeit-Statistik einzeln: Liste nach Temperatur und Streudiagramm mit der Modellkurve."""
    import diagramme
    m = w.get("modell")
    paare = [(d, tp, k) for d, tp, k in w.get("paare") or [] if tp is not None and k is not None]
    tage = [dict(tag=d, temp=tp, ist=k, modell=tagesmenge(m, tp) if m else None) for d, tp, k in sorted(paare, key=lambda p: (p[1], p[0]))]
    kurve = []
    if m and paare:
        lo, hi = min(p[1] for p in paare), max(p[1] for p in paare)
        v = lo
        while v <= hi + 1e-9:
            kurve.append((v, tagesmenge(m, v)))
            v += 0.25
    punkte = [(tp, k, f"{d:%d.%m.%Y}: {tp:.1f} °C, {k:.1f} kWh") for d, tp, k in paare]
    return dict(einzeln=tage, streu=diagramme.streu_temperatur(punkte, kurve))


def treffer_haushalt(db, cfg, heute=None, tage=30):
    """Haushalt: Prognose vom Vortag gegen gemessen (1. OG + 2. OG + Allgemein − Ladestation − Wärmepumpen)."""
    import prognose as pg
    heute = heute or date.today()
    with db() as c:
        _init(c)
        rows = c.execute("SELECT tag, kwh FROM wp_prognose WHERE entity=? AND tag >= ? AND tag < ? ORDER BY tag DESC",
                         (HAUSHALT, (heute - timedelta(days=tage)).isoformat(), heute.isoformat())).fetchall()
    wps = einstellungen(cfg)["wps"]
    zeilen = []
    for tag_s, kwh in rows:
        d = date.fromisoformat(tag_s)
        haus = pg.verbrauch_gemessen(db, cfg, d)          # ohne Ladestation, kW pro Viertelstunde
        if len(haus) < 90:
            continue
        ist = sum(k for _, k in haus) / 4
        von = datetime.combine(d, datetime.min.time())
        for w in wps:
            s = pg._messreihe(db, w["entity"], von, von + timedelta(days=1), False)
            s = s[s.index.date == d] if len(s) else s
            ist -= float(s.sum()) if len(s) else 0.0
        ist = max(ist, 0.0)
        zeilen.append(dict(tag=d, wochenende=d.weekday() >= 5, prognose=kwh, ist=ist,
                           abw=(kwh - ist) / ist * 100 if ist > 0.1 else None))
    g = [z["abw"] for z in zeilen if z["abw"] is not None]
    return dict(zeilen=zeilen, mittel=sum(g) / len(g) if g else None,
                mittel_werktag=_mittel([z["abw"] for z in zeilen if not z["wochenende"]]),
                mittel_wochenende=_mittel([z["abw"] for z in zeilen if z["wochenende"]]))


def _mittel(werte):
    w = [x for x in werte if x is not None]
    return sum(w) / len(w) if w else None
