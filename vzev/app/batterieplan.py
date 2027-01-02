"""Batterieplan: wann aus dem Netz laden, wann die Batterie schonen, wann normal entladen.

Gesteuert wird der Wechselrichter über einen einzigen Wert, den Backup-SOC (Modus «Backup/Reserve»):
- laden:  Backup-SOC = Ladeziel  → der Wechselrichter lädt aus dem Netz bis dorthin
- halten: Backup-SOC = aktueller Ladestand → die Batterie entlädt nicht, das Haus nimmt Netzstrom
- normal: Backup-SOC = Reserve  → Eigenverbrauch wie gewohnt

Die App schreibt den empfohlenen Wert als Sensor; eine Automation in Home Assistant übernimmt ihn.

Rechnung (pro Viertelstunde, ab jetzt bis zum Ende der bekannten Preise):
- Fehlbedarf = üblicher Verbrauch − PV-Prognose (P50); Überschuss lädt die Batterie (mit Wirkungsgrad).
- Die Batterie wird den teuersten Viertelstunden mit Fehlbedarf zugeteilt, solange ihre Energie reicht.
  Reicht sie nicht, wird in einer früheren, günstigeren Viertelstunde aus dem Netz nachgeladen – aber nur, wenn
  Ladepreis ÷ Wirkungsgrad + Verschleiss unter dem Preis der Viertelstunde liegt, die damit gedeckt wird.
- Viertelstunden mit Fehlbedarf, denen keine Batterieenergie zugeteilt ist, sind «halten»: dort ist Netzstrom
  günstiger, als die Batterie später einzusetzen.
"""
from datetime import date, datetime, timedelta

STANDARD = {"kapazitaet_kwh": 25.0, "reserve_prozent": 15, "max_netz_prozent": 100, "verschleiss_rp": 5.0,
            "ladeleistung_kw": 5.0, "backup_soc_entity": "number.solis_backup_soc", "strategie": "sicher",
            "nachtruhe_von": "23:00", "nachtruhe_bis": "07:00"}
STRATEGIEN = {"sicher": "auffüllen, die Sonne macht voll (Puffer für Prognosefehler)",
              "knapp": "nur den berechneten Bedarf laden"}
EPS = 1e-6


def regeln(cfg):
    import core
    r = {**STANDARD, **((cfg.get("batterie") or {}).get("steuerung_regeln") or {})}
    r["wirkungsgrad"] = float(core.speicher_regeln(cfg).get("speicher_wirkungsgrad", 0.9))
    r["rueck_rp"] = rueckliefer_rp(cfg)
    return r


def rueckliefer_rp(cfg, tag=None):
    """Aktueller Rücklieferpreis in Rp./kWh (Wert von Solarstrom, der nicht mehr in die Batterie passt)."""
    tag = tag or date.today()
    best = None
    for e in ((cfg.get("tarife") or {}).get("ruecklieferung") or []):
        try:
            ab = e["ab"] if isinstance(e["ab"], date) else date.fromisoformat(str(e["ab"])[:10])
            if ab <= tag and (best is None or ab >= best[0]):
                best = (ab, float(e["chf"]) * 100)
        except (KeyError, TypeError, ValueError):
            continue
    return best[1] if best else 10.0


def _ueberlauf(e0, r, netz, ueberschuss, bedient):
    """Solarüberschuss, der nicht mehr in die Batterie passt (kWh) – geht ins Netz."""
    cap, eta, e_max_netz = r["kapazitaet_kwh"], r["wirkungsgrad"], r["kapazitaet_kwh"] * r["max_netz_prozent"] / 100
    e, weg = e0, 0.0
    for t in range(len(netz)):
        if netz[t] > EPS:
            e = min(e + netz[t] * eta, max(e, e_max_netz))
        rein = ueberschuss[t] * eta
        weg += max(0.0, e + rein - cap)
        e = min(e + rein, cap) - bedient[t]
    return weg


def _simulieren(e0, r, netz, ueberschuss, bedient):
    """Energie in der Batterie (kWh) nach jeder Viertelstunde; None, wenn die Reserve unterschritten würde."""
    cap = r["kapazitaet_kwh"]
    e_min = cap * r["reserve_prozent"] / 100
    e_max_netz = cap * r["max_netz_prozent"] / 100
    eta = r["wirkungsgrad"]
    e, verlauf = e0, []
    for t in range(len(netz)):
        if netz[t] > EPS:
            e = min(e + netz[t] * eta, max(e, e_max_netz))
        e = min(e + ueberschuss[t] * eta, cap)
        e -= bedient[t]
        if e < e_min - EPS:
            return None
        verlauf.append(e)
    return verlauf


def planen(viertel, soc_prozent, r):
    """viertel = [(zeit, preis_rp, fehlbedarf_kwh, ueberschuss_kwh)] ab jetzt.
    Ergebnis: Liste von dict(zeit, preis, modus, netz_kwh, soc) – modus «laden», «halten», «entladen» oder «normal»."""
    n = len(viertel)
    if not n or soc_prozent is None:
        return []
    cap, eta, verschleiss = r["kapazitaet_kwh"], r["wirkungsgrad"], r["verschleiss_rp"]
    max_netz = r["ladeleistung_kw"] / 4
    preis = [v[1] for v in viertel]
    bedarf = [max(v[2], 0.0) for v in viertel]
    ueber = [max(v[3], 0.0) for v in viertel]
    netz, bedient = [0.0] * n, [0.0] * n
    e0 = cap * soc_prozent / 100
    e_min = cap * r["reserve_prozent"] / 100
    e_max_netz = cap * r["max_netz_prozent"] / 100
    verlauf = _simulieren(e0, r, netz, ueber, bedient)
    if verlauf is None:   # Ladestand schon unter der Reserve: nichts entladen, nur laden, wo es sich lohnt
        e0 = max(e0, e_min)
        verlauf = _simulieren(e0, r, netz, ueber, bedient) or [e0] * n
    # Schwelle: unter «günstigster Ladepreis ÷ Wirkungsgrad + Verschleiss» lohnt sich Entladen nicht – Netzstrom ist dann
    # günstiger, als die Batterie zu nutzen und später nachzuladen
    schwelle = min(preis) / eta + verschleiss
    # Beginn der Phase gleichen Preises (auf 0.1 Rp.), zu der jede Viertelstunde gehört
    phase = [0] * n
    for t in range(1, n):
        phase[t] = phase[t - 1] if round(preis[t], 1) == round(preis[t - 1], 1) else t
    for j in sorted((t for t in range(n) if bedarf[t] > EPS and preis[t] >= schwelle), key=lambda t: -preis[t]):
        rest = bedarf[j]
        # 1. in der günstigsten Viertelstunde davor aus dem Netz laden, wenn es sich lohnt. Bei gleichem Preis (auf 0.1 Rp.)
        #    die erste: bleibt dort etwas liegen (Ablesung verspätet, Wechselrichter lädt langsamer), folgen noch günstige
        #    Viertelstunden, in denen die App nachladen kann
        #    Bei mehreren gleich günstigen Phasen die letzte vor j (die Batterie wird jede Nacht neu gefüllt, statt Strom
        #    über einen Tag aufzusparen), darin die erste Viertelstunde.
        for c in sorted((t for t in range(j) if preis[t] / eta + verschleiss < preis[j]),
                        key=lambda t: (round(preis[t], 1), -phase[t], t)):
            if rest <= 0.005:
                break
            vorher = verlauf[c - 1] if c else e0
            platz = min(max_netz - netz[c], (e_max_netz - vorher) / eta, (min(cap - e for e in verlauf[c:j]) if j > c else cap) / eta)
            x = min(platz, rest / eta)
            for _ in range(6):   # selten nötig: Solarüberlauf durch die zusätzliche Ladung
                if x <= 0.005:
                    break
                netz[c] += x
                bedient[j] += x * eta
                neu = _simulieren(e0, r, netz, ueber, bedient)
                if neu is not None:
                    verlauf, rest = neu, rest - x * eta
                    break
                netz[c] -= x
                bedient[j] -= x * eta
                x /= 2
        # 2. Rest aus vorhandener Energie (Ladestand, Solarüberschuss): so viel, wie ab j über der Reserve liegt
        if rest <= 0.005:
            continue
        menge = min(rest, min(verlauf[j:]) - e_min)
        if menge > 0.005:
            bedient[j] += menge
            neu = _simulieren(e0, r, netz, ueber, bedient)
            if neu is None:
                bedient[j] -= menge
            else:
                verlauf, rest = neu, rest - menge
    # Bestand zuerst: bleibt nach einer Netzladung Energie bis zum Schluss ungenutzt, war die Ladung zu gross –
    # die teuersten Ladeviertelstunden zurücknehmen
    for c in sorted((t for t in range(n) if netz[t] > EPS), key=lambda t: (-preis[t], -t)):
        # nur bis zum nächsten Vollladen zählen: danach geht überschüssige Energie ohnehin verloren
        voll = next((t for t in range(c, n) if verlauf[t] >= cap - 0.01 and ueber[t] > EPS), n)
        frei = min(verlauf[c:voll] or verlauf[c:c + 1]) - e_min
        if frei <= 0.005:
            continue
        x = min(netz[c], frei / eta)
        netz[c] -= x
        neu = _simulieren(e0, r, netz, ueber, bedient)
        if neu is None:
            netz[c] += x
        else:
            verlauf = neu
    # Rest verwenden: was am Ende sonst übrig bliebe, doch noch einsetzen (teuerste zuerst) – aber nur über der Schwelle.
    # Der Plan endet mit den bekannten Preisen (vor 18 Uhr: heute Mitternacht); was dann in der Batterie ist, dient dem
    # nächsten Tag und ist mindestens so viel wert wie das Nachladen. Billig verbrauchen wäre ein Verlust.
    for j in sorted((t for t in range(n) if bedarf[t] - bedient[t] > EPS and preis[t] >= schwelle), key=lambda t: -preis[t]):
        menge = min(bedarf[j] - bedient[j], min(verlauf[j:]) - e_min)
        if menge <= 0.005:
            continue
        bedient[j] += menge
        neu = _simulieren(e0, r, netz, ueber, bedient)
        if neu is None:
            bedient[j] -= menge
        else:
            verlauf = neu
    # Solarüberlauf nutzen: würde die Sonne die Batterie später ohnehin über voll laden, kostet Entladen davor nichts
    # ausser der entgangenen Rücklieferung – die Sonne füllt die Lücke wieder. Auch unter der Schwelle, sobald der
    # Preis über «Rücklieferpreis ÷ Wirkungsgrad + Verschleiss» liegt; der spätere Ladestand bleibt gleich.
    weg = _ueberlauf(e0, r, netz, ueber, bedient)
    if weg > 0.005:
        grenze = float(r.get("rueck_rp", 10.0)) / eta + verschleiss
        for j in sorted((t for t in range(n) if bedarf[t] - bedient[t] > EPS and preis[t] > grenze), key=lambda t: -preis[t]):
            if weg <= 0.005:
                break
            # Platz nur bis zum nächsten Vollladen durch die Sonne zählen – danach ist der Ladestand wieder derselbe
            voll = next((t for t in range(j, n) if verlauf[t] >= cap - 0.01 and ueber[t] > EPS), None)
            if voll is None:
                continue
            x = min(bedarf[j] - bedient[j], min(verlauf[j:voll + 1]) - e_min, weg)
            for _ in range(8):
                if x <= 0.005:
                    break
                bedient[j] += x
                neu = _simulieren(e0, r, netz, ueber, bedient)
                w2 = _ueberlauf(e0, r, netz, ueber, bedient) if neu is not None else None
                if neu is not None and w2 <= weg - x + 0.01:
                    verlauf, weg = neu, w2
                    break
                bedient[j] -= x
                x /= 2
    # Sicher: in den günstigen Phasen zusätzlich so weit laden, dass die Sonne die Batterie gerade noch füllt – der Rest
    # bleibt als Puffer, falls mehr verbraucht wird oder weniger Sonne kommt als prognostiziert. Nur wo sich Laden lohnt
    # (Ladepreis ÷ Wirkungsgrad + Verschleiss unter einem späteren Preis mit Fehlbedarf) und ohne Solarstrom zu verdrängen.
    if r.get("strategie", "sicher") == "sicher":
        spaeter_max = [0.0] * n
        m = 0.0
        for t in range(n - 1, -1, -1):
            spaeter_max[t] = m
            if bedarf[t] > EPS:
                m = max(m, preis[t])
        weg0 = _ueberlauf(e0, r, netz, ueber, bedient)
        guenstig = min(preis) + 1.0   # Puffer nur in den günstigsten Phasen, nicht tagsüber
        for c in sorted((t for t in range(n) if preis[t] <= guenstig and preis[t] / eta + verschleiss < spaeter_max[t]),
                        key=lambda t: (round(preis[t], 1), -phase[t], t)):
            vorher = verlauf[c - 1] if c else e0
            x = min(max_netz - netz[c], (e_max_netz - vorher) / eta)
            for _ in range(8):
                if x <= 0.005:
                    break
                netz[c] += x
                neu = _simulieren(e0, r, netz, ueber, bedient)
                if neu is not None and _ueberlauf(e0, r, netz, ueber, bedient) <= weg0 + 0.01:
                    verlauf = neu
                    break
                netz[c] -= x
                x /= 2
    verlauf = _simulieren(e0, r, netz, ueber, bedient) or verlauf
    out = []
    for t, (zeit, p, _, _) in enumerate(viertel):
        if netz[t] > 0.01:
            modus = "laden"
        elif bedarf[t] > EPS and bedient[t] < bedarf[t] - 0.01:
            modus = "halten" if bedient[t] < 0.01 else "entladen"
        elif bedient[t] > 0.01:
            modus = "entladen"
        else:
            modus = "normal"
        out.append(dict(zeit=zeit, preis=p, modus=modus, netz_kwh=netz[t], soc=verlauf[t] / cap * 100))
    return out


VORLAUF_MIN = 1   # Backup-SOC so viele Minuten vor einem neuen Abschnitt umstellen (Trägheit des Wechselrichters)


def backup_soc(plan, soc_prozent, r, jetzt=None):
    """Empfohlener Backup-SOC und Grund. In den letzten VORLAUF_MIN Minuten einer Viertelstunde, nach der ein anderer
    Abschnitt beginnt, schon der Wert des nächsten Abschnitts – der Wechselrichter braucht Zeit, bis er umstellt, und soll
    nicht im teuren Fenster noch laden oder aus dem Netz ziehen."""
    jetzt = jetzt or datetime.now()
    if (plan and len(plan) > 1 and soc_prozent is not None and plan[1]["modus"] != plan[0]["modus"]
            and jetzt >= plan[1]["zeit"] - timedelta(minutes=VORLAUF_MIN)):
        wert, modus, grund = _backup_soc(plan[1:], soc_prozent, r)
        return wert, modus, f"ab {plan[1]['zeit']:%H:%M} ({VORLAUF_MIN} min früher gesetzt): {grund}"
    return _backup_soc(plan, soc_prozent, r)


def _backup_soc(plan, soc_prozent, r):
    """Empfohlener Backup-SOC für die erste Viertelstunde des Plans und der Grund."""
    reserve = int(r["reserve_prozent"])
    if not plan or soc_prozent is None:
        return reserve, "normal", "kein Plan (Preise, Prognose oder Ladestand fehlen)"
    jetzt = plan[0]
    if jetzt["modus"] == "laden":
        block = []
        for p in plan:
            if p["modus"] != "laden":
                break
            block.append(p)
        ziel = min(int(r["max_netz_prozent"]), int(-(-max(p["soc"] for p in block) // 1)))
        return max(ziel, reserve), "laden", f"günstig laden bis {block[-1]['zeit'] + timedelta(minutes=15):%H:%M}"
    if jetzt["modus"] == "halten" and soc_prozent > reserve + 1:
        return max(reserve, int(soc_prozent) - 1), "halten", f"Netzstrom jetzt günstiger ({jetzt['preis']:.1f} Rp.) – Batterie für teurere Zeiten aufsparen"
    return reserve, "normal", "Eigenverbrauch"


def viertelstunden(db, cfg, jetzt=None, annahme=None):
    """Viertelstunden ab jetzt bis Ende morgen. Sind die Preise für morgen noch nicht publiziert (Primeo gegen 18 Uhr),
    gelten bis dahin die heutigen Preise zur gleichen Uhrzeit – so plant die App den Übergang in den nächsten Tag
    mit, statt um Mitternacht abzubrechen. Der angenommene Tag kommt in die Liste annahme."""
    import prognose as pg
    jetzt = jetzt or datetime.now()
    heute = jetzt.date()
    start = jetzt.replace(minute=jetzt.minute // 15 * 15, second=0, microsecond=0)
    out = []
    preise_heute = None
    for tag in (heute, heute + timedelta(days=1)):
        preise = pg.preise_tag(db, cfg, tag)
        if tag == heute:
            preise_heute = preise
        elif not preise and preise_heute and len(preise_heute) >= 90:
            preise = preise_heute
            if annahme is not None:
                annahme.append(tag)
        if not preise:
            break
        verbrauch = dict(pg.verbrauch(db, cfg, tag, heute))   # pro Tag: kalte Tage brauchen mehr (Wärmepumpen)
        if not verbrauch:
            return []
        pvq = {}
        import pvmodell
        for t, mi, k50, _, _ in pvmodell.tag(db, cfg, tag):   # Quelle nach Einstellung (Solcast, eigenes Modell …)
            m = t.hour * 60 + t.minute
            for q in range(m, m + int(mi), 15):
                pvq[q] = k50
        for m, p in preise:
            zeit = datetime.combine(tag, datetime.min.time()) + timedelta(minutes=m)
            if zeit < start:
                continue
            netto = (verbrauch.get(m, 0.0) - pvq.get(m, 0.0)) / 4   # kW → kWh pro Viertelstunde
            out.append((zeit, p, max(netto, 0.0), max(-netto, 0.0)))
    return out


def aktueller_soc(db, cfg):
    e = ((cfg.get("homeassistant") or {}).get("solis") or {}).get("batterie_soc")
    if not e:
        return None
    with db() as c:
        row = c.execute("SELECT wert, ts FROM messwerte WHERE entity=? ORDER BY ts DESC LIMIT 1", (e,)).fetchone()
    if not row:
        return None
    try:
        if datetime.now() - datetime.fromisoformat(str(row[1])[:19].replace(" ", "T")) > timedelta(hours=1):
            return None   # zu alt: lieber keine Empfehlung als eine falsche
        return float(row[0])
    except (TypeError, ValueError):
        return None


def eingestellt(r, collector):
    """Backup-SOC, der im Wechselrichter eingestellt ist (live aus Home Assistant); None, wenn nicht abrufbar."""
    import requests
    e = r.get("backup_soc_entity")
    if not e:
        return None
    try:
        base, token = collector._ha()
        if not token:
            return None
        a = requests.get(f"{base}/states/{e}", headers={"Authorization": f"Bearer {token}"}, timeout=5)
        a.raise_for_status()
        return float(a.json().get("state"))
    except Exception:  # noqa: BLE001 – nur Anzeige
        return None


def nachtruhe(r, jetzt=None):
    """Beginn der laufenden Nachtruhe (Plan eingefroren), sonst None. «23:00»–«07:00» geht über Mitternacht."""
    jetzt = jetzt or datetime.now()
    try:
        von = datetime.strptime(str(r.get("nachtruhe_von") or ""), "%H:%M").time()
        bis = datetime.strptime(str(r.get("nachtruhe_bis") or ""), "%H:%M").time()
    except ValueError:
        return None
    if von == bis:
        return None
    t = jetzt.time()
    if von > bis:   # über Mitternacht
        if t >= von:
            return datetime.combine(jetzt.date(), von)
        if t < bis:
            return datetime.combine(jetzt.date() - timedelta(days=1), von)
        return None
    return datetime.combine(jetzt.date(), von) if von <= t < bis else None


def _schluessel(r, soc_da):
    import json
    return json.dumps({k: r[k] for k in sorted(r) if k != "nachtruhe_bis"}, sort_keys=True, default=str) + ("|soc" if soc_da else "")


def _fix(db, beginn, schluessel, plan=None):
    """Eingefrorenen Plan der Nachtruhe lesen (plan=None) oder speichern."""
    import json
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS batterieplan_fix (id INTEGER PRIMARY KEY, beginn TEXT, schluessel TEXT, daten TEXT)")
        if plan is not None:
            daten = [dict(p, zeit=p["zeit"].isoformat(timespec="minutes")) for p in plan]
            c.execute("INSERT OR REPLACE INTO batterieplan_fix VALUES (1, ?, ?, ?)", (beginn.isoformat(timespec="minutes"), schluessel, json.dumps(daten)))
            return plan
        row = c.execute("SELECT beginn, schluessel, daten FROM batterieplan_fix WHERE id=1").fetchone()
    if not row or row[0] != beginn.isoformat(timespec="minutes") or row[1] != schluessel:
        return None
    return [dict(p, zeit=datetime.fromisoformat(p["zeit"])) for p in json.loads(row[2])]


def berechnen(db, cfg, jetzt=None):
    """Plan und Empfehlung: dict(plan, soc, backup_soc, modus, grund, regeln). In der Nachtruhe (Standard 23–7 Uhr) gilt der
    Plan, wie er zu Beginn berechnet wurde – keine Überraschungen in der Nacht; neu nur, wenn die Einstellungen ändern."""
    r = regeln(cfg)
    soc = aktueller_soc(db, cfg)
    annahme = []
    viertel = viertelstunden(db, cfg, jetzt, annahme) if soc is not None else []
    jetzt_ = jetzt or datetime.now()
    q0 = jetzt_.replace(minute=jetzt_.minute // 15 * 15, second=0, microsecond=0)
    beginn = nachtruhe(r, jetzt_) if soc is not None else None
    plan, fixiert = None, None
    if beginn:
        try:
            alt = _fix(db, beginn, _schluessel(r, True))
            if alt:
                plan = [p for p in alt if p["zeit"] >= q0] or None
                fixiert = beginn if plan else None
        except Exception:  # noqa: BLE001 – im Zweifel neu rechnen
            plan = None
    if plan is None:
        plan = planen(viertel, soc, r) if soc is not None else []
        for p in plan:
            p["annahme"] = p["zeit"].date() in annahme
        if beginn and plan:
            try:
                _fix(db, beginn, _schluessel(r, True), plan)
                fixiert = beginn
            except Exception:  # noqa: BLE001
                pass
    wert, modus, grund = backup_soc(plan, soc, r, jetzt)
    return dict(plan=plan, soc=soc, backup_soc=wert, modus=modus, grund=grund, regeln=r, bilanz=bilanz(viertel, plan, soc, r),
                annahme=annahme[0] if annahme else None, fixiert=fixiert)


def bilanz(viertel, plan, soc, r):
    """Zusammenfassung bis zum Ende des Plans – damit nachvollziehbar ist, warum wie viel geladen wird."""
    if not viertel or soc is None:
        return None
    preise = [v[1] for v in viertel]
    schwelle = min(preise) / r["wirkungsgrad"] + r["verschleiss_rp"]
    tage = sorted({v[0].date() for v in viertel})
    return dict(bis=viertel[-1][0] + timedelta(minutes=15), viertel=len(viertel), tage=tage,
                fehlbedarf=sum(v[2] for v in viertel), ueberschuss=sum(v[3] for v in viertel),
                teuer=sum(v[2] for v in viertel if v[1] >= schwelle), schwelle=schwelle,
                preis_min=min(preise), preis_max=max(preise),
                batterie=max(0.0, r["kapazitaet_kwh"] * (soc - r["reserve_prozent"]) / 100),
                netz=sum(p["netz_kwh"] for p in plan))


def ladefenster(plan, tag=None):
    """Geplante Netzladung als Zeitfenster (wie prognose.ladefenster): [dict(von_m, bis_m, von, bis, preis, fehlt, start, ende)].
    fehlt = kWh aus dem Netz. Mit tag nur die Fenster, die an diesem Tag beginnen."""
    out = []
    for a in abschnitte(plan):
        if a["modus"] != "laden" or (tag is not None and a["von"].date() != tag):
            continue
        teile = [p for p in plan if a["von"] <= p["zeit"] < a["bis"]]
        kwh = sum(p["netz_kwh"] for p in teile)
        preis = sum(p["preis"] * p["netz_kwh"] for p in teile) / kwh if kwh > 0 else a["preis_min"]
        vm = a["von"].hour * 60 + a["von"].minute
        bm = vm + int((a["bis"] - a["von"]).total_seconds() // 60)
        out.append(dict(von_m=vm, bis_m=bm, von=f"{a['von']:%H:%M}", bis=f"{a['bis']:%H:%M}", preis=preis, fehlt=kwh,
                        start=a["von"], ende=a["bis"]))
    return out


def mit_ziel(ab, soc_jetzt, r):
    """Jedem Abschnitt den Backup-SOC geben, den der Sensor dann setzt (wie backup_soc für die aktuelle Viertelstunde)."""
    reserve = int(r["reserve_prozent"])
    vorher = soc_jetzt if soc_jetzt is not None else reserve
    for a in ab:
        if a["modus"] == "laden":
            a["ziel"] = max(reserve, min(int(r["max_netz_prozent"]), int(-(-a["soc_bis"] // 1))))
        elif a["modus"] == "halten" and vorher > reserve + 1:
            a["ziel"] = max(reserve, int(vorher) - 1)
        else:
            a["ziel"] = reserve
        vorher = a["soc_bis"]
    return ab


def abschnitte(plan):
    """Plan zu zusammenhängenden Abschnitten gleichen Modus: [dict(von, bis, modus, preis_min, preis_max, netz_kwh, soc_bis)]."""
    out = []
    for p in plan:
        if out and out[-1]["modus"] == p["modus"] and out[-1]["bis"] == p["zeit"] and out[-1]["annahme"] == p.get("annahme", False):
            a = out[-1]
            a.update(bis=p["zeit"] + timedelta(minutes=15), preis_min=min(a["preis_min"], p["preis"]),
                     preis_max=max(a["preis_max"], p["preis"]), netz_kwh=a["netz_kwh"] + p["netz_kwh"], soc_bis=p["soc"])
        else:
            out.append(dict(von=p["zeit"], bis=p["zeit"] + timedelta(minutes=15), modus=p["modus"], preis_min=p["preis"],
                            preis_max=p["preis"], netz_kwh=p["netz_kwh"], soc_bis=p["soc"], annahme=p.get("annahme", False)))
    return out


def _init_verlauf(c):
    c.execute("""CREATE TABLE IF NOT EXISTS batterieplan_verlauf (zeit TEXT PRIMARY KEY, soc_vorher REAL, soc REAL,
        netz_kwh REAL, ziel INTEGER, stand TEXT)""")


def speichern(db, bp, jetzt=None):
    """Plan ab der laufenden Viertelstunde merken: vergangene Viertelstunden behalten so den zuletzt geplanten Wert –
    für den Vergleich «geplant» und «tatsächlich» im Diagramm."""
    plan = bp.get("plan") or []
    if not plan or bp.get("soc") is None:
        return
    jetzt = jetzt or datetime.now()
    ziel = {}
    for a in mit_ziel(abschnitte(plan), bp["soc"], bp["regeln"]):
        z = a["von"]
        while z < a["bis"]:
            ziel[z] = a["ziel"]
            z += timedelta(minutes=15)
    vorher, rows = bp["soc"], []
    for p in plan:
        rows.append((p["zeit"].isoformat(timespec="minutes"), vorher, p["soc"], p["netz_kwh"], ziel.get(p["zeit"]), jetzt.isoformat(timespec="seconds")))
        vorher = p["soc"]
    with db() as c:
        _init_verlauf(c)
        c.executemany("INSERT OR REPLACE INTO batterieplan_verlauf VALUES (?, ?, ?, ?, ?, ?)", rows)
        c.execute("DELETE FROM batterieplan_verlauf WHERE zeit < ?", ((jetzt - timedelta(days=14)).isoformat(timespec="minutes"),))


def verlauf_tag(db, tag):
    """Gemerkter Plan eines Tages: {zeit: (soc_vorher, soc, netz_kwh, ziel)}."""
    with db() as c:
        _init_verlauf(c)
        rows = c.execute("SELECT zeit, soc_vorher, soc, netz_kwh, ziel FROM batterieplan_verlauf WHERE zeit >= ? AND zeit < ?",
                         (tag.isoformat(), (tag + timedelta(days=1)).isoformat())).fetchall()
    return {datetime.fromisoformat(z): (a, b, n, zi) for z, a, b, n, zi in rows}
