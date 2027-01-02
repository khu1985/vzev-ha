"""Datensammler: speichert alle 15 Minuten die Zählerstände aus Home Assistant und holt evcc-Ladevorgänge.

Home Assistant speichert Detaildaten nur rund 10 Tage; deshalb legt die App die Zählerstände selbst ab.
"""
import json
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta

import requests

SUPERVISOR = "http://supervisor/core/api"
log = logging.getLogger("vzev")


def _zahl(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _zeit(x):
    """evcc-Zeitstempel (ISO mit Zeitzone) in lokale Zeit ohne Zeitzone."""
    if not x or str(x).startswith("0001"):
        return None
    try:
        t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone().replace(tzinfo=None) if t.tzinfo else t


NEUSTART_HTTP = (502, 503, 504)


def geduld(eid, kia=()):
    """Wie viele Abrufe (je 15 Minuten) eine Entität fehlen darf, bevor es eine Warnung gibt.
    - Tageszähler von Wechselrichtern sind nachts «unknown», solange das Gerät schläft: 14 Stunden.
    - Fahrzeugsensoren (Kia-Cloud) sind oft stundenlang nicht abrufbar, wenn das Auto schläft oder unterwegs ist;
      sie dienen nur der Anzeige: 12 Stunden.
    - alle übrigen (Zähler, Wärme): 1 Stunde."""
    e = eid.lower()
    if any(w in e for w in ("today", "daily", "heute", "tages")):
        return 56
    if eid in kia:
        return 48
    return 4


def dauer_text(abrufe):
    stunden = abrufe / 4
    return "über einer Stunde" if stunden <= 1 else f"über {stunden:.0f} Stunden"


class Collector:
    def __init__(self, db_path, get_config):
        self.db_path = db_path
        self.get_config = get_config
        self.last_run = None
        self.last_error = None
        self.evcc_status = "noch nicht abgefragt"
        self.aktiv = None          # was gerade im Hintergrund läuft (für die Statusanzeige)
        self.naechster = None      # nächster Abruf der Zählerstände
        self.evcc_naechster = None
        self._init_db()

    # --- Speicher ------------------------------------------------------
    def _db(self):
        return sqlite3.connect(self.db_path, timeout=30)

    def _init_db(self):
        with self._db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS messwerte (ts TEXT, entity TEXT, wert REAL, PRIMARY KEY (ts, entity))")
            c.execute("CREATE TABLE IF NOT EXISTS entitaeten (entity TEXT PRIMARY KEY, name TEXT, einheit TEXT, zustand TEXT, geprueft TEXT)")
            c.execute("CREATE TABLE IF NOT EXISTS evcc_sessions (id TEXT PRIMARY KEY, daten TEXT, abgerufen TEXT)")
            # Abfragen je Zähler (Beginn der Messwerte, Wärmepumpen) ohne die ganze Tabelle zu lesen
            c.execute("CREATE INDEX IF NOT EXISTS messwerte_entity ON messwerte (entity, ts)")

    # --- Home Assistant ------------------------------------------------
    def _ha(self):
        cfg = self.get_config().get("homeassistant", {})
        token = os.environ.get("SUPERVISOR_TOKEN")
        if token:
            return SUPERVISOR, token
        return cfg.get("url", "").rstrip("/") + "/api", cfg.get("token")

    def _kia(self):
        return set(v for v in ((self.get_config().get("homeassistant", {}) or {}).get("kia") or {}).values() if v)

    def entities(self):
        ha = self.get_config().get("homeassistant", {})
        ids = list((ha.get("zaehler") or {}).values())
        ids += [v for k, v in (ha.get("solis") or {}).items() if v and v.startswith("sensor.")]
        ids += [v for v in (ha.get("kia") or {}).values() if v]
        ids += [w[k] for w in (ha.get("waermepumpen") or []) if isinstance(w, dict) for k in ("entity", "waerme") if w.get(k)]
        if ha.get("aussentemperatur"):   # für die Verbrauchsprognose (Wärmepumpen)
            ids.append(ha["aussentemperatur"])
        try:
            ids += list(getattr(self, "zusatz", lambda: [])())  # z. B. Wärmezähler der Nebenkosten
        except Exception as e:  # noqa: BLE001
            log.debug("Zusätzliche Sensoren: %s", e)
        return sorted(set(ids))

    def read_now(self):
        self.aktiv = "Zählerstände abrufen"
        try:
            return self._read_now()
        finally:
            self.aktiv = None

    def _read_now(self):
        base, token = self._ha()
        if not token:
            raise RuntimeError("Kein Zugang zu Home Assistant (läuft die App im HA?)")
        ts = datetime.now().replace(second=0, microsecond=0)
        ts = ts - timedelta(minutes=ts.minute % 15)
        rows, fehlt, meta = [], [], []
        jetzt = datetime.now().isoformat(timespec="seconds")
        ents = self.entities()
        neustart = False
        for eid in ents:
            r = None
            if neustart:   # Home Assistant startet neu: nicht jede Entität einzeln abwarten
                fehlt.append(f"{eid} (keine Antwort)")
                continue
            for versuch in (1, 2):  # Home Assistant ist kurz ausgelastet (Neustart, Backup): einmal mit mehr Geduld wiederholen
                try:
                    r = requests.get(f"{base}/states/{eid}", headers={"Authorization": f"Bearer {token}"}, timeout=10 * versuch)
                    if r.status_code in NEUSTART_HTTP:   # Supervisor-Proxy: Home Assistant startet gerade neu
                        fehler, r = ConnectionError(f"HTTP {r.status_code}"), None
                        time.sleep(2 * versuch)
                        continue
                    break
                except (requests.Timeout, requests.ConnectionError) as e:
                    fehler = e
            if r is None:
                neustart = str(fehler).startswith("HTTP ")
                fehlt.append(f"{eid} (keine Antwort)")
                continue
            if r.status_code != 200:
                fehlt.append(f"{eid} (HTTP {r.status_code})")
                continue
            j = r.json()
            attr = j.get("attributes") or {}
            meta.append((eid, attr.get("friendly_name"), attr.get("unit_of_measurement"), str(j.get("state")), jetzt))
            try:
                rows.append((ts.isoformat(timespec="minutes"), eid, float(j["state"])))
            except (ValueError, KeyError, TypeError):
                fehlt.append(f"{eid} ({j.get('state')})")  # unavailable/unknown
        if ents and not rows and all(f.endswith("(keine Antwort)") for f in fehlt):
            raise ConnectionError(f"Home Assistant antwortet nicht ({type(fehler).__name__})")
        # Einzelne Aussetzer (Gateway kurz offline, Neustart) sind normal: erst melden, wenn eine Entität länger fehlt.
        # Eine Meldung pro Entität (nicht alle in einer Zeile): sonst ergäbe jede neue Kombination eine eigene Meldung,
        # und die Vorschläge zählten dieselben Sensoren mehrfach.
        serie = getattr(self, "_serie", {})
        fehlend = {f.split(" (")[0]: f for f in fehlt}
        self._serie = serie = {e: serie.get(e, 0) + 1 for e in fehlend}
        gemeldet = getattr(self, "_gemeldet", set())
        for e in sorted(fehlend):
            if serie[e] >= geduld(e, self._kia()) and e not in gemeldet:
                grund = fehlend[e][len(e):].strip(" ()") or "kein Wert"
                log.warning("Datensammler: keine Werte für %s (%s) seit %s", e, grund, dauer_text(geduld(e, self._kia())))
                gemeldet.add(e)
        for e in sorted(gemeldet - set(fehlend)):
            log.info("Datensammler: %s liefert wieder Werte", e)
        self._gemeldet = gemeldet & set(fehlend)
        kurz = [f for f in fehlt if f.split(" (")[0] not in self._gemeldet]
        if kurz:
            log.debug("Datensammler: kurz keine Werte für %s", ", ".join(kurz))
        with self._db() as c:
            # Der Stand gilt für den Beginn der Viertelstunde. Eine spätere Ablesung in derselben Viertelstunde (Neustart,
            # Knopf «Jetzt ablesen») überschreibt ihn nicht – sonst bekäme die Viertelstunde davor zu viel und diese zu wenig.
            puenktlich = datetime.now() - ts <= timedelta(minutes=2)
            c.executemany(f"INSERT OR {'REPLACE' if puenktlich else 'IGNORE'} INTO messwerte VALUES (?, ?, ?)", rows)
            c.executemany("INSERT OR REPLACE INTO entitaeten VALUES (?, ?, ?, ?, ?)", meta)
        if self.last_run is None:
            log.info("Datensammler: erster Abruf, %d von %d Entitäten gespeichert", len(rows), len(self.entities()))
        self.last_run = ts
        return len(rows)

    def energie_sensoren(self):
        """Energie-Sensoren aus Home Assistant zur Auswahl (kWh/Wh), zwischengespeichert für 10 Minuten."""
        if getattr(self, "_es_zeit", None):
            if time.time() - self._es_zeit >= 600 and not getattr(self, "_es_laeuft", False):
                # veraltet: die Seite bekommt sofort die bisherige Liste, die neue kommt im Hintergrund
                self._es_laeuft = True
                threading.Thread(target=self._energie_sensoren_laden, daemon=True).start()
            return self._es
        return self._energie_sensoren_laden()

    def _energie_sensoren_laden(self):
        base, token = self._ha()
        out = []
        if token:
            try:
                r = requests.get(f"{base}/states", headers={"Authorization": f"Bearer {token}"}, timeout=15)
                r.raise_for_status()
                for s in r.json():
                    a = s.get("attributes") or {}
                    if s["entity_id"].startswith("sensor.") and (a.get("device_class") == "energy" or a.get("unit_of_measurement") in ("kWh", "Wh")):
                        out.append((s["entity_id"], a.get("friendly_name") or s["entity_id"], s.get("state"), a.get("unit_of_measurement") or ""))
            except Exception as e:
                # bisherige Liste behalten und in zwei Minuten erneut versuchen; melden erst, wenn es länger nicht geht
                self._es_fehler = getattr(self, "_es_fehler", 0) + 1
                (log.warning if self._es_fehler == 3 else log.debug)("Energie-Sensoren nicht abrufbar: %s", e)
                self._es_laeuft = False
                if getattr(self, "_es", None):
                    self._es_zeit = time.time() - 480
                    return self._es
        if out:
            self._es_fehler = 0
        self._es, self._es_zeit, self._es_laeuft = sorted(out), time.time(), False
        return self._es

    # --- evcc ----------------------------------------------------------
    def fetch_evcc(self):
        self.aktiv = "evcc-Ladevorgänge abrufen"
        try:
            return self._fetch_evcc()
        finally:
            self.aktiv = None

    def _fetch_evcc(self):
        ev = self.get_config().get("evcc") or {}
        if not ev.get("url"):
            self.evcc_status = "nicht konfiguriert"
            return
        s = requests.Session()
        pw = os.environ.get("EVCC_PASSWORD")
        if pw:
            s.post(ev["url"].rstrip("/") + "/api/auth/login", json={"password": pw}, timeout=10)
        r = s.get(ev["url"].rstrip("/") + ev.get("sessions", "/api/sessions"), timeout=15)
        if r.status_code in (401, 403):
            if not self.evcc_status.startswith("Anmeldung"):
                log.warning("evcc: Anmeldung nötig – evcc-Passwort in den App-Optionen eintragen")
            self.evcc_status = "Anmeldung nötig – evcc-Passwort in den App-Optionen eintragen"
            return
        r.raise_for_status()
        data = r.json()
        data = data.get("result", data) if isinstance(data, dict) else data
        now = datetime.now().isoformat(timespec="seconds")
        with self._db() as c:
            for sess in data or []:
                sid = str(sess.get("id") or f"{sess.get('created')}_{sess.get('loadpoint')}")
                c.execute("INSERT OR REPLACE INTO evcc_sessions VALUES (?, ?, ?)", (sid, json.dumps(sess), now))
        if not self.evcc_status[:1].isdigit():
            log.info("evcc: %d Ladevorgänge abgerufen", len(data or []))
        self.evcc_status = f"{len(data or [])} Ladevorgänge abgerufen ({now[:16].replace('T', ' ')})"

    def sessions(self):
        """evcc-Ladevorgänge aufbereitet, neueste zuerst."""
        with self._db() as c:
            roh = [json.loads(d) for (d,) in c.execute("SELECT daten FROM evcc_sessions")]
        out = []
        for s in roh:
            start = _zeit(s.get("created"))
            if start is None:
                continue
            dauer = s.get("chargeDuration")
            if isinstance(dauer, (int, float)) and dauer > 1e7:  # evcc liefert Nanosekunden
                dauer = dauer / 1e9
            kwh = _zahl(s.get("chargedEnergy"))
            if kwh is None and _zahl(s.get("meterStop")) is not None and _zahl(s.get("meterStart")) is not None:
                kwh = _zahl(s.get("meterStop")) - _zahl(s.get("meterStart"))
            out.append(dict(start=start, ende=_zeit(s.get("finished")), ladepunkt=s.get("loadpoint") or "",
                            fahrzeug=s.get("vehicle") or s.get("identifier") or "", kwh=kwh,
                            dauer_min=(dauer / 60) if isinstance(dauer, (int, float)) else None,
                            solar=_zahl(s.get("solarPercentage")), preis=_zahl(s.get("price")),
                            preis_kwh=_zahl(s.get("pricePerKWh")), km=_zahl(s.get("odometer"))))
        return sorted(out, key=lambda s: s["start"], reverse=True)

    # --- Status --------------------------------------------------------
    def status(self):
        with self._db() as c:
            n, first, last = c.execute("SELECT COUNT(*), MIN(ts), MAX(ts) FROM messwerte").fetchone()
            # SQLite liefert bei MAX() die übrigen Spalten aus derselben Zeile, also den letzten Wert
            per = {e: (n, ts, w) for e, n, ts, w in c.execute("SELECT entity, COUNT(*), MAX(ts), wert FROM messwerte GROUP BY entity")}
            meta = {r[0]: r[1:] for r in c.execute("SELECT * FROM entitaeten")}
            ns = c.execute("SELECT COUNT(*) FROM evcc_sessions").fetchone()[0]
        zweck = {}
        ha = self.get_config().get("homeassistant", {})
        for gruppe in ("zaehler", "solis", "kia"):
            for k, v in (ha.get(gruppe) or {}).items():
                if v:
                    zweck.setdefault(v, f"{gruppe} · {k}")
        for w in ha.get("waermepumpen") or []:
            if isinstance(w, dict) and w.get("entity"):
                zweck.setdefault(w["entity"], f"wärmepumpe · {w.get('name') or ''}")
                if w.get("waerme"):
                    zweck.setdefault(w["waerme"], f"wärmepumpe · {w.get('name') or ''} Wärme")
        zeilen = []
        for e in self.entities():
            anzahl, zeit, wert = per.get(e, (0, None, None))
            name, einheit, zustand, geprueft = meta.get(e, (None, None, None, None))
            zeilen.append(dict(entity=e, zweck=zweck.get(e, ""), name=name, einheit=einheit or "", anzahl=anzahl,
                               zeit=zeit, wert=wert, zustand=zustand, geprueft=geprueft,
                               ok=zustand is not None and wert is not None and zustand not in ("unavailable", "unknown")))
        reihenfolge = {"zaehler": 0, "wärmepumpe": 1, "solis": 2, "kia": 3}
        zeilen.sort(key=lambda z: (reihenfolge.get(z["zweck"].split(" · ")[0], 3), z["zweck"], z["entity"]))
        return {"anzahl": n, "erster": first, "letzter": last, "zeilen": zeilen, "evcc_sessions": ns,
                "evcc_status": self.evcc_status, "fehler": self.last_error}

    # --- Schleife ------------------------------------------------------
    def loop(self):
        tick = 0
        import leistung
        while True:
            try:
                with leistung.Stoppuhr("hintergrund", "Datensammler ablesen"):
                    self.read_now()
                self.last_error = None
            except Exception as e:  # weiterlaufen, Fehler anzeigen
                self.fehlversuche = getattr(self, "fehlversuche", 0) + 1
                # einzelne Aussetzer (Home Assistant startet neu) nur als Warnung, erst eine Stunde ohne Werte als Fehler
                if self.fehlversuche == 4:
                    log.error("Datensammler: seit einer Stunde keine Werte – %s", e)
                elif self.fehlversuche == 2:   # ein einzelner Aussetzer (Neustart von Home Assistant) ist normal
                    log.warning("Datensammler: %s (nächster Versuch in 15 Minuten)", e)
                else:
                    log.info("Datensammler: %s (nächster Versuch in 15 Minuten)", e)
                self.last_error = f"{datetime.now():%d.%m. %H:%M}: {e}"
            else:
                if getattr(self, "fehlversuche", 0) >= 4:
                    log.info("Datensammler: Home Assistant liefert wieder Werte")
                self.fehlversuche = 0
            if tick % 4 == 0:
                try:
                    self.fetch_evcc()
                except Exception as e:
                    if self.evcc_status != f"Fehler: {e}":
                        log.error("evcc: %s", e)
                    self.evcc_status = f"Fehler: {e}"
            preise = getattr(self, "preise", None)
            if preise is not None and (tick % 4 == 0 or 18 <= datetime.now().hour < 21):
                self.aktiv = "Strompreise abrufen"
                try:
                    preise.abrufen()
                except Exception as e:
                    log.error("Strompreise: %s", e)
                finally:
                    self.aktiv = None
            prognose = getattr(self, "prognose", None)
            if prognose is not None and tick % 4 == 0:
                self.aktiv = "PV-Prognose abrufen"
                try:
                    prognose.abrufen()
                except Exception as e:
                    # stündlicher Abruf: ein Aussetzer (Home Assistant startet neu) ist normal, erst nach drei Stunden melden
                    prognose.fehlversuche = getattr(prognose, "fehlversuche", 0) + 1
                    if prognose.fehlversuche == 3:
                        log.error("PV-Prognose: seit drei Stunden nicht abrufbar – %s", e)
                    else:
                        log.debug("PV-Prognose: %s", e)
                    prognose.fehler = str(e)
                else:
                    if getattr(prognose, "fehlversuche", 0) >= 3:
                        log.info("PV-Prognose: wieder abrufbar")
                    prognose.fehlversuche = 0
                finally:
                    self.aktiv = None
            nach = getattr(self, "nach_ablesen", None)
            if nach is not None:   # Seiten im Hintergrund vorrechnen, damit der nächste Aufruf nicht wartet
                self.aktiv = "Seiten vorbereiten"
                try:
                    nach()
                except Exception as e:  # noqa: BLE001
                    log.debug("Vorrechnen: %s", e)
                finally:
                    self.aktiv = None
            tick += 1
            now = datetime.now()
            nxt = (now.replace(second=5, microsecond=0) + timedelta(minutes=15 - now.minute % 15))
            if (nxt - now).total_seconds() < 30:
                nxt = now + timedelta(seconds=30)
            self.naechster = nxt
            self.evcc_naechster = nxt + timedelta(minutes=15 * ((4 - tick % 4) % 4))
            time.sleep((nxt - now).total_seconds())

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
