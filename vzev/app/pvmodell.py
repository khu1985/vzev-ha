"""Eigene PV-Prognose aus der Einstrahlungsvorhersage von Open-Meteo, je Dachfläche – als zweite Quelle neben Solcast.

Pro Fläche (kWp, Neigung, Ausrichtung) liefert Open-Meteo die Einstrahlung auf die geneigte Fläche (global tilted
irradiance, W/m²) in Viertelstunden. Leistung = kWp × Einstrahlung / 1000 × (1 − Verluste) × Temperaturfaktor, alle Flächen
zusammen, höchstens die Leistung des Wechselrichters. Ausrichtung wie auf sonnendach.ch: 0° = Süden, + Westen, − Osten.

Kalibrierung: Verhältnis gemessener zu prognostiziertem Tagesertrag (Prognose vom Vortag) der letzten 30 Tage – für das
eigene Modell und für Solcast. Damit lassen sich systematische Fehler (Verschattung, Verschmutzung, Schnee, zu hoch oder
zu tief eingestellte Leistung) ausgleichen.

Standort (Breite/Länge) kommt aus der Home-Assistant-Konfiguration, nicht aus der App.
"""
import logging
from datetime import date, datetime, timedelta

log = logging.getLogger("vzev")

API = "https://api.open-meteo.com/v1/forecast"
GAMMA = -0.004          # Leistungsänderung pro Kelvin Zelltemperatur über 25 °C
ZELL_ANSTIEG = 0.03     # Zelltemperatur ≈ Luft + 0.03 K pro W/m²
QUELLEN = {"solcast": "Solcast", "eigen": "eigenes Modell", "kombiniert": "Solcast + eigenes Modell für Flächen, die nicht in Solcast sind",
           "mittel": "Mittel aus Solcast und eigenem Modell"}
_STATUS = {"status": "noch nicht abgerufen", "fehler": None}


def einstellungen(cfg):
    a = cfg.get("pv_anlage") or {}
    fl = []
    for f in a.get("flaechen") or []:
        try:
            fl.append(dict(name=str(f.get("name") or f"Fläche {len(fl) + 1}"), kwp=float(f["kwp"]), neigung=float(f["neigung"]),
                           ausrichtung=float(f["ausrichtung"]), solcast=bool(f.get("solcast"))))
        except (KeyError, TypeError, ValueError):
            continue
    return dict(flaechen=fl, wechselrichter_kw=float(a.get("wechselrichter_kw") or 0) or None,
                verluste_prozent=float(a.get("verluste_prozent") if a.get("verluste_prozent") is not None else 14),
                quelle=a.get("quelle") if a.get("quelle") in QUELLEN else "solcast",
                kalibrieren=bool(a.get("kalibrieren", True)))


def init(db):
    with db() as c:
        for t in ("pvmodell", "pvmodell_vortag", "pvmodell_rest"):
            c.execute(f"""CREATE TABLE IF NOT EXISTS {t} (periode TEXT PRIMARY KEY, minuten INTEGER,
                kw REAL, kw10 REAL, kw90 REAL, stand TEXT)""")


def leistung(flaechen, werte, wechselrichter_kw=None, verluste_prozent=14.0):
    """werte = {flaechen_index: [(zeit, gti_w_m2, temp_c)]} → [(zeit, kW)] summiert, begrenzt auf den Wechselrichter."""
    summe = {}
    for i, f in enumerate(flaechen):
        for t, gti, temp in werte.get(i, []):
            if gti is None:
                continue
            gti = max(0.0, float(gti))
            zelle = (temp if temp is not None else 10.0) + ZELL_ANSTIEG * gti
            kw = f["kwp"] * gti / 1000 * (1 - verluste_prozent / 100) * max(0.5, 1 + GAMMA * (zelle - 25))
            summe[t] = summe.get(t, 0.0) + kw
    out = sorted(summe.items())
    if wechselrichter_kw:
        out = [(t, min(kw, wechselrichter_kw)) for t, kw in out]
    return out


def _standort(collector):
    import requests
    base, token = collector._ha()
    r = requests.get(f"{base}/config", headers={"Authorization": f"Bearer {token}"}, timeout=10)
    r.raise_for_status()
    j = r.json()
    return float(j["latitude"]), float(j["longitude"])


def _abfragen(lat, lon, f):
    """Open-Meteo für eine Fläche: [(periodenbeginn_lokal, gti, temp)] in Viertelstunden (Rückfall: Stunden)."""
    import requests
    p = dict(latitude=round(lat, 3), longitude=round(lon, 3), tilt=f["neigung"], azimuth=f["ausrichtung"],
             timezone="Europe/Zurich", forecast_days=3, past_days=1)
    for feld, dauer in (("minutely_15", 15), ("hourly", 60)):
        r = requests.get(API, params=dict(p, **{feld: "global_tilted_irradiance,temperature_2m"}), timeout=20)
        r.raise_for_status()
        d = r.json().get(feld) or {}
        zeiten, gti, temp = d.get("time") or [], d.get("global_tilted_irradiance") or [], d.get("temperature_2m") or []
        if zeiten and any(v for v in gti if v):
            # Einstrahlung ist das Mittel der vorangehenden Periode: Periodenbeginn = Zeitstempel − Dauer
            return [(datetime.fromisoformat(z) - timedelta(minutes=dauer), g, temp[i] if i < len(temp) else None)
                    for i, (z, g) in enumerate(zip(zeiten, gti))], dauer
    return [], 15


def abrufen(collector, cfg, jetzt=None):
    """Prognose holen und speichern (wie Solcast: neueste Prognose und Prognose vom Vortag)."""
    e = einstellungen(cfg)
    if not e["flaechen"]:
        _STATUS.update(status="keine Dachflächen eingetragen", fehler=None)
        return 0
    jetzt = jetzt or datetime.now()
    try:
        lat, lon = _standort(collector)
        werte, dauer = {}, 15
        for i, f in enumerate(e["flaechen"]):
            werte[i], dauer = _abfragen(lat, lon, f)
        reihe = leistung(e["flaechen"], werte, e["wechselrichter_kw"], e["verluste_prozent"])
        rest_idx = [i for i, f in enumerate(e["flaechen"]) if not f["solcast"]]
        rest = leistung([e["flaechen"][i] for i in rest_idx], {k: werte[i] for k, i in enumerate(rest_idx)}, None, e["verluste_prozent"])
    except Exception as ex:  # noqa: BLE001
        _STATUS.update(fehler=str(ex))
        log.debug("Eigene PV-Prognose: %s", ex)
        return 0
    stand = jetzt.isoformat(timespec="minutes")
    zeilen = [(t.isoformat(timespec="minutes"), dauer, kw, kw, kw, stand) for t, kw in reihe if t.date() >= jetzt.date()]
    vortag = [z for z in zeilen if z[0][:10] > jetzt.date().isoformat()]
    init(collector._db)
    with collector._db() as c:
        c.executemany("INSERT OR REPLACE INTO pvmodell VALUES (?, ?, ?, ?, ?, ?)", zeilen)
        c.executemany("INSERT OR REPLACE INTO pvmodell_vortag VALUES (?, ?, ?, ?, ?, ?)", vortag)
        c.executemany("INSERT OR REPLACE INTO pvmodell_rest VALUES (?, ?, ?, ?, ?, ?)",
                      [(t.isoformat(timespec="minutes"), dauer, kw, kw, kw, stand) for t, kw in rest if t.date() >= jetzt.date()])
    tage = sorted({z[0][:10] for z in zeilen})
    _STATUS.update(status=f"{len(zeilen)} Perioden für {len(e['flaechen'])} Fläche(n), bis {date.fromisoformat(tage[-1]):%d.%m.%Y} · {jetzt:%H:%M}"
                   if tage else "Open-Meteo ohne Werte", fehler=None)
    return len(zeilen)


def status():
    return dict(_STATUS)


# ---------------------------------------------------------------- Kalibrierung

def faktoren(db, cfg, heute=None, tage=30, min_tage=5):
    """Gemessen ÷ Prognose vom Vortag über die letzten Tage: dict(solcast, eigen, n_solcast, n_eigen), Faktor 0.5–1.5 oder None."""
    import prognose as pg
    heute = heute or date.today()
    von, bis = heute - timedelta(days=tage), heute - timedelta(days=1)
    ist = pg.pv_ist_tage(db, cfg, von, bis)
    init(db)
    out = {}
    for name, tabelle in (("solcast", "prognose_vortag"), ("eigen", "pvmodell_vortag")):
        prog = pg.tagessummen(db, von, bis, tabelle)
        paare = [(ist[d], prog[d][0]) for d in set(ist) & set(prog) if prog[d][0] > 0.5]
        out["n_" + name] = len(paare)
        if len(paare) >= min_tage and sum(p for _, p in paare) > 0:
            out[name] = max(0.5, min(1.5, sum(i for i, _ in paare) / sum(p for _, p in paare)))
        else:
            out[name] = None
    return out


# ---------------------------------------------------------------- Prognose für Plan und Anzeige

def _skaliert(zeilen, f):
    return [(t, m, kw * f, k10 * f, k90 * f) for t, m, kw, k10, k90 in zeilen] if f else zeilen


def _viertel(zeilen):
    """[(zeit, minuten, kw, kw10, kw90)] → {viertelstunde: (kw, kw10, kw90)}."""
    q = {}
    for t, m, kw, k10, k90 in zeilen:
        for i in range(0, int(m), 15):
            q[t + timedelta(minutes=i)] = (kw, k10, k90)
    return q


def _deckeln(zeilen, grenze):
    if not grenze:
        return zeilen
    return [(t, m, min(kw, grenze), min(k10, grenze), min(k90, grenze)) for t, m, kw, k10, k90 in zeilen]


def tag(db, cfg, d, quelle=None):
    """PV-Prognose eines Tages nach gewählter Quelle: [(zeit, minuten, kw, kw10, kw90)] – für Batterieplan und Diagramm."""
    import prognose as pg
    e = einstellungen(cfg)
    quelle = quelle or e["quelle"]
    if not e["flaechen"]:   # ohne eigene Dachflächen: Solcast wie bisher
        return pg.tag(db, d)
    init(db)
    f = faktoren(db, cfg) if e["kalibrieren"] else {}
    roh = pg.tag(db, d)
    if quelle == "solcast":
        return _skaliert(roh, f.get("solcast"))
    eigen = _skaliert(pg.tag(db, d, "pvmodell"), f.get("eigen"))
    if quelle == "eigen" or not roh:
        return eigen or roh
    if quelle == "kombiniert":
        # Solcast (ungeeicht, deckt nur seine Flächen) + eigenes Modell nur für die Flächen, die nicht in Solcast sind
        rest = _skaliert(pg.tag(db, d, "pvmodell_rest"), f.get("eigen"))
        sq, rq = _viertel(roh), _viertel(rest)
        null = (0.0, 0.0, 0.0)
        out = [(t, 15, sq.get(t, null)[0] + rq.get(t, null)[0], sq.get(t, null)[1] + rq.get(t, null)[0],
                sq.get(t, null)[2] + rq.get(t, null)[0]) for t in sorted(set(sq) | set(rq))]
        return _deckeln(out, e["wechselrichter_kw"])
    # Mittel
    sq, eq = _viertel(_skaliert(roh, f.get("solcast"))), _viertel(eigen)
    out = []
    for t in sorted(set(sq) | set(eq)):
        a, b = sq.get(t), eq.get(t)
        if a and b:
            out.append((t, 15, (a[0] + b[0]) / 2, (a[1] + b[0]) / 2, (a[2] + b[0]) / 2))
        else:
            v = a or (b[0], b[0], b[0])
            out.append((t, 15, *v))
    return out
