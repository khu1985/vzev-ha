"""Tarifvergleich dynamisch gegen HT/NT – Grundlage für die spätere Auswertung und Abrechnung (noch ohne Anzeige).

Pro Tag wird der tatsächliche Netzbezug (Tageszähler des Wechselrichters) einmal zum dynamischen Endpreis und einmal zum
HT/NT-Netztarif bewertet. Die Einspeisung zählt in beiden Fällen gleich (Rücklieferpreis) und fällt im Unterschied weg.
"""
from datetime import date, datetime, timedelta

import pandas as pd


def tag(db, cfg, d, muster=None):
    """dict(tag, kwh, dynamisch_chf, htnt_chf, differenz_chf, viertel, vollstaendig) oder None, wenn Daten fehlen.
    differenz > 0: dynamisch war günstiger. muster = HT/NT-Muster aus den Primeo-Lastgängen (vorschau.tarifmuster)."""
    import core
    import prognose as pg
    import vorschau
    e = ((cfg.get("homeassistant") or {}).get("solis") or {}).get("netz_bezug_heute")
    netz = (cfg.get("tarife") or {}).get("netz") or []
    if not e or not netz:
        return None
    preise = dict(pg.preise_tag(db, cfg, d))
    if len(preise) < 90:
        return None
    von = datetime.combine(d, datetime.min.time())
    s = pg._messreihe(db, e, von, von + timedelta(days=1), True)
    s = s[s.index.date == d] if len(s) else s
    s = s[[(t.hour * 60 + t.minute) in preise for t in s.index]] if len(s) else s
    if len(s) < 8:
        return None
    idx = pd.DatetimeIndex(s.index)
    tarif = vorschau._tarif(idx, muster)
    ht = core.tariff_series(idx, netz, "ht")
    nt = core.tariff_series(idx, netz, "nt")
    htnt = pd.Series(ht.where(tarif.to_numpy() == "HT", nt).to_numpy(), index=idx)
    kwh = s.clip(lower=0)
    dyn = sum(float(k) * preise[t.hour * 60 + t.minute] / 100 for t, k in kwh.items())
    fest = float((kwh * htnt).sum())
    return dict(tag=d, kwh=float(kwh.sum()), dynamisch_chf=dyn, htnt_chf=fest, differenz_chf=fest - dyn,
                viertel=len(kwh), vollstaendig=len(kwh) >= 95)


def tage(db, cfg, heute=None, n=14, muster=None):
    heute = heute or date.today()
    out = []
    for i in range(n + 1):
        try:
            t = tag(db, cfg, heute - timedelta(days=i), muster)
        except Exception:  # noqa: BLE001
            t = None
        if t:
            out.append(t)
    return out
