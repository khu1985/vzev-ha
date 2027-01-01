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


def einstellungen(cfg):
    ha = cfg.get("homeassistant") or {}
    wps = [dict(name=w.get("name") or w["entity"], entity=w["entity"]) for w in ha.get("waermepumpen") or []
           if isinstance(w, dict) and w.get("entity")]
    return dict(aussen=ha.get("aussentemperatur"), wetter=ha.get("wetterprognose"), wps=wps)


# ---------------------------------------------------------------- Modell (Heizgradtage)

def anpassen(tage):
    """tage = [(tagesmittel_aussen, kwh)] → dict(grund, anteil, grenze, n, r2) oder None (zu wenig Daten).
    Kleinste Quadrate für jede Heizgrenze 10–20 °C, die beste gewinnt; Grundwert und Anteil nie negativ."""
    tage = [(t, e) for t, e in tage if t is not None and e is not None and e >= 0]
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
    return dict(grund=a, anteil=b, grenze=g, n=n, r2=1 - sse / sst if sst > 1e-9 else 0.0)


def tagesmenge(m, temperatur):
    return m["grund"] + m["anteil"] * max(0.0, m["grenze"] - temperatur)


def modell(cfg, heute=None):
    """Gelerntes Modell pro Wärmepumpe, einmal am Tag aus der Langzeit-Statistik: dict(wps=[…], fehler)."""
    heute = heute or date.today()
    e = einstellungen(cfg)
    if not e["aussen"] or not e["wps"]:
        return dict(wps=[], fehler="Aussentemperatur oder Wärmepumpen-Zähler fehlen")
    key = ("modell", heute, e["aussen"], tuple(w["entity"] for w in e["wps"]))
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
                m = anpassen([(temp.get(d), k) for d, k in kwh.items() if d in temp])
                wps.append(dict(w, modell=m, tage=[(d, temp[d], kwh[d]) for d in sorted(kwh) if d in temp][-14:]))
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
    out = []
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
        if not liste:   # ältere Integrationen: Vorhersage als Attribut
            r = requests.get(f"{base}/states/{ent}", headers=kopf, timeout=10)
            r.raise_for_status()
            liste = (r.json().get("attributes") or {}).get("forecast") or []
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
    _PUFFER["wetter"] = (ent, out, time.time())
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
        return "Tagesprofil fehlt: zu wenig Messwerte der Zähler (1. OG, 2. OG, Allgemein) in den letzten 4 Wochen"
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
    key = ("profile", heute, tuple(w["entity"] for w in einstellungen(cfg)["wps"]))
    alt = _PUFFER.get("profile")
    if alt and alt[0] == key:
        return alt[1]
    z = (cfg.get("homeassistant") or {}).get("zaehler") or {}
    bis = datetime.combine(heute, datetime.min.time())
    von = bis - timedelta(days=28)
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
            letzte = s[s.index >= bis - timedelta(days=14)]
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
                wetter_ok=bool(_prognose_roh(cfg)))
