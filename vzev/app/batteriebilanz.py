"""Tagesbilanz der Batteriesteuerung in Franken: was hat die Steuerung gegenüber dem normalen Eigenverbrauch gebracht?

Vergleich pro Tag und Viertelstunde:
- mit Steuerung: tatsächlicher Netzbezug und tatsächliche Einspeisung (Tageszähler des Wechselrichters) zum dynamischen Endpreis
  bzw. Rücklieferpreis;
- ohne Steuerung: simulierter Eigenverbrauch mit demselben Hausverbrauch, derselben PV und demselben Ladestand um Mitternacht –
  Batterie lädt nur aus PV-Überschuss und entlädt, sobald das Haus Strom braucht (bis zur Reserve).

Der Hausverbrauch ergibt sich aus der Energiebilanz: PV + Bezug − Einspeisung + entladen − geladen.
Was am Tagesende mehr (oder weniger) in der Batterie ist als ohne Steuerung, zählt mit dem günstigsten Preis des Tages ÷
Wirkungsgrad (so viel kostet es, die Energie zu ersetzen).
"""
from datetime import date, datetime, timedelta

SENSOREN = ("pv_heute", "netz_bezug_heute", "netz_einspeisung_heute", "batterie_geladen_heute", "batterie_entladen_heute")


def _reihen(db, cfg, tag):
    import prognose as pg
    sol = (cfg.get("homeassistant") or {}).get("solis") or {}
    von = datetime.combine(tag, datetime.min.time())
    bis = von + timedelta(days=1)
    out = {}
    for k in SENSOREN:
        s = pg._messreihe(db, sol.get(k), von, bis, True)
        out[k] = s[s.index.date == tag] if len(s) else s
    return out


def _soc_mitternacht(db, cfg, tag):
    e = ((cfg.get("homeassistant") or {}).get("solis") or {}).get("batterie_soc")
    if not e:
        return None
    t0 = datetime.combine(tag, datetime.min.time())
    with db() as c:
        row = c.execute("SELECT wert FROM messwerte WHERE entity=? AND ts >= ? AND ts <= ? ORDER BY ts LIMIT 1",
                        (e, (t0 - timedelta(minutes=10)).isoformat(), (t0 + timedelta(minutes=20)).isoformat())).fetchone()
        ende = c.execute("SELECT wert FROM messwerte WHERE entity=? AND ts >= ? AND ts < ? ORDER BY ts DESC LIMIT 1",
                         (e, t0.isoformat(), (t0 + timedelta(days=1, minutes=10)).isoformat())).fetchone()
    try:
        return (float(row[0]) if row else None), (float(ende[0]) if ende else None)
    except (TypeError, ValueError):
        return None


def fehlende_sensoren(cfg):
    sol = (cfg.get("homeassistant") or {}).get("solis") or {}
    return [k for k in SENSOREN + ("batterie_soc",) if not sol.get(k)]


def tag_bilanz(db, cfg, tag, r=None):
    """dict mit Kosten mit/ohne Steuerung und den Schritten des Wasserfalls; None, wenn Daten fehlen."""
    import batterieplan
    import prognose as pg
    if fehlende_sensoren(cfg):
        return None
    r = r or batterieplan.regeln(cfg)
    preise = dict(pg.preise_tag(db, cfg, tag))
    if len(preise) < 90:
        return None
    socs = _soc_mitternacht(db, cfg, tag)
    if not socs or socs[0] is None:
        return None
    soc0, soc_ende = socs
    reihen = _reihen(db, cfg, tag)
    quarters = sorted(set().union(*[set(s.index) for s in reihen.values()]))
    quarters = [q for q in quarters if all(q in reihen[k].index for k in SENSOREN)]
    if len(quarters) < 8:
        return None
    cap, eta, reserve = float(r["kapazitaet_kwh"]), float(r["wirkungsgrad"]), float(r["reserve_prozent"])
    rueck = batterieplan.rueckliefer_rp(cfg, tag)
    verschleiss = float(r["verschleiss_rp"])
    e_min = cap * reserve / 100
    e = cap * soc0 / 100
    kosten_mit = kosten_ohne = netzladung = 0.0
    ent_mit = ent_ohne = 0.0
    for q in quarters:
        p = preise.get(q.hour * 60 + q.minute)
        if p is None:
            continue
        pv, bez, ein = (max(0.0, float(reihen[k][q])) for k in ("pv_heute", "netz_bezug_heute", "netz_einspeisung_heute"))
        gel, ent = (max(0.0, float(reihen[k][q])) for k in ("batterie_geladen_heute", "batterie_entladen_heute"))
        last = max(0.0, pv + bez - ein + ent - gel)
        # mit Steuerung (gemessen); Netzladung = was nicht aus PV-Überschuss kommen konnte
        ueberschuss = max(0.0, pv - last)
        g = max(0.0, gel - ueberschuss)
        netzladung += g * p / 100
        kosten_mit += (bez * p - ein * rueck) / 100
        ent_mit += ent
        # ohne Steuerung: Eigenverbrauch
        netto = last - pv
        if netto < 0:
            rein = min(-netto * eta, cap - e)
            e += rein
            imp, exp = 0.0, -netto - rein / eta
        else:
            raus = min(netto, max(0.0, e - e_min))
            e -= raus
            ent_ohne += raus
            imp, exp = netto - raus, 0.0
        kosten_ohne += (imp * p - exp * rueck) / 100
    ende_mit = cap * (soc_ende if soc_ende is not None else soc0) / 100
    wert_kwh = min(preise.values()) / eta / 100
    restwert = (ende_mit - e) * wert_kwh                      # positiv: mit Steuerung mehr in der Batterie
    vers = (ent_mit - ent_ohne) * verschleiss / 100
    haus = kosten_mit - netzladung - kosten_ohne              # Netzbezug fürs Haus gegenüber ohne Steuerung (meist negativ)
    wirksam = kosten_mit + vers - restwert
    letzte = quarters[-1] + timedelta(minutes=15)
    return dict(tag=tag, viertel=len(quarters), bis=letzte, vollstaendig=len(quarters) >= 95,
                kosten_ohne=kosten_ohne, netzladung=netzladung, haus=haus, verschleiss=vers, restwert=-restwert,
                kosten_mit=wirksam, ersparnis=kosten_ohne - wirksam, ent_mit=ent_mit, ent_ohne=ent_ohne,
                soc0=soc0, soc_ende=soc_ende, ende_ohne_prozent=e / cap * 100)


def schritte(b):
    """Wasserfall: [(beschriftung, wert, art)] mit art «summe» oder «delta»."""
    return [("Ohne Steuerung", b["kosten_ohne"], "summe"),
            ("Netzladung", b["netzladung"], "delta"),
            ("Netzbezug Haus", b["haus"], "delta"),
            ("Verschleiss", b["verschleiss"], "delta"),
            ("Restwert Batterie", b["restwert"], "delta"),
            ("Mit Steuerung", b["kosten_mit"], "summe")]


def tage(db, cfg, heute=None, n=14):
    heute = heute or date.today()
    out = []
    for i in range(n + 1):
        d = heute - timedelta(days=i)
        try:
            b = tag_bilanz(db, cfg, d)
        except Exception:  # noqa: BLE001 – ein schlechter Tag soll die Seite nicht verhindern
            b = None
        if b:
            out.append(b)
    return out
