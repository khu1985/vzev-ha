"""PV-Prognose aus der Solcast-Integration in Home Assistant.

Die Solcast-Sensoren (Prognose heute, morgen, Tag 3 …) haben das Attribut «detailedForecast»: eine Liste mit
period_start (ISO mit Zeitzone) und pv_estimate / pv_estimate10 / pv_estimate90 in kW (Mittel über die Periode,
meist 30 Minuten). Die App findet diese Sensoren selbst (oder nimmt die unter Einstellungen → Zähler eingetragenen)
und speichert:
- prognose: die neueste Prognose pro Periode
- prognose_vortag: die letzte Prognose, die vor dem jeweiligen Tag erstellt wurde (für die Trefferquote)
Solcast überschreibt seine Prognosen; ohne eigenes Speichern liesse sich die Treffsicherheit nicht prüfen.
"""
import logging
from datetime import date, datetime, timedelta

import requests

log = logging.getLogger("vzev")


def init(db):
    with db() as c:
        for t in ("prognose", "prognose_vortag"):
            c.execute(f"""CREATE TABLE IF NOT EXISTS {t} (periode TEXT PRIMARY KEY, minuten INTEGER,
                kw REAL, kw10 REAL, kw90 REAL, stand TEXT)""")


def _lokal(ts):
    """Zeitstempel mit Zeitzone → lokale Wanduhrzeit ohne Zeitzone (Home Assistant liefert Ortszeit)."""
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).replace(tzinfo=None)


def zerlegen(attr):
    """Attribute eines Solcast-Sensors → [(periode, minuten, kw, kw10, kw90)]."""
    liste = attr.get("detailedForecast") or attr.get("detailed_forecast") or []
    pkt = []
    for e in liste:
        try:
            pkt.append((_lokal(e["period_start"]), float(e["pv_estimate"]),
                        float(e.get("pv_estimate10", e["pv_estimate"])), float(e.get("pv_estimate90", e["pv_estimate"]))))
        except (KeyError, TypeError, ValueError):
            continue
    pkt.sort()
    out = []
    for i, (t, kw, k10, k90) in enumerate(pkt):
        dauer = int((pkt[i + 1][0] - t).total_seconds() // 60) if i + 1 < len(pkt) else (out[-1][1] if out else 30)
        out.append((t, dauer if 0 < dauer <= 60 else 30, kw, k10, k90))
    return out


def speichern(db, zeilen, jetzt=None):
    jetzt = jetzt or datetime.now()
    stand = jetzt.isoformat(timespec="minutes")
    werte = [(t.isoformat(timespec="minutes"), m, kw, k10, k90, stand) for t, m, kw, k10, k90 in zeilen]
    vortag = [w for w, (t, *_ ) in zip(werte, zeilen) if t.date() > jetzt.date()]
    with db() as c:
        c.executemany("INSERT OR REPLACE INTO prognose VALUES (?, ?, ?, ?, ?, ?)", werte)
        c.executemany("INSERT OR REPLACE INTO prognose_vortag VALUES (?, ?, ?, ?, ?, ?)", vortag)
    return len(werte)


def tag(db, d, tabelle="prognose"):
    """Prognose eines Tages: [(zeit, minuten, kw, kw10, kw90)]."""
    with db() as c:
        rows = c.execute(f"SELECT periode, minuten, kw, kw10, kw90 FROM {tabelle} WHERE periode >= ? AND periode < ? ORDER BY periode",
                         (d.isoformat(), (d + timedelta(days=1)).isoformat())).fetchall()
    return [(datetime.fromisoformat(p), m, kw, k10, k90) for p, m, kw, k10, k90 in rows]


def tagessummen(db, von, bis, tabelle="prognose"):
    """kWh pro Tag (P50, P10, P90)."""
    with db() as c:
        rows = c.execute(f"""SELECT substr(periode, 1, 10), SUM(kw * minuten / 60.0), SUM(kw10 * minuten / 60.0), SUM(kw90 * minuten / 60.0)
                             FROM {tabelle} WHERE periode >= ? AND periode < ? GROUP BY 1""",
                         (von.isoformat(), (bis + timedelta(days=1)).isoformat())).fetchall()
    return {date.fromisoformat(d): (p50, p10, p90) for d, p50, p10, p90 in rows}


class Prognose:
    def __init__(self, collector, get_config):
        self.collector = collector
        self.get_config = get_config
        self.status = "noch nicht abgerufen"
        self.fehler = None
        self.entitaeten = []
        init(collector._db)

    def eingestellt(self):
        s = (self.get_config().get("homeassistant") or {}).get("solcast")
        if isinstance(s, str):
            s = [x.strip() for x in s.split(",")]
        return [x for x in (s or []) if x]

    def finden(self, base, token):
        """Alle Sensoren mit Halbstunden-Prognose (Solcast: Prognose heute, morgen, Tag 3 …)."""
        r = requests.get(f"{base}/states", headers={"Authorization": f"Bearer {token}"}, timeout=20)
        r.raise_for_status()
        return sorted(s["entity_id"] for s in r.json()
                      if isinstance((s.get("attributes") or {}).get("detailedForecast"), list))

    def abrufen(self):
        """Solcast und – falls Dachflächen eingetragen sind – das eigene Modell (Open-Meteo)."""
        try:
            import pvmodell
            pvmodell.abrufen(self.collector, self.get_config())
        except Exception as e:  # noqa: BLE001 – Solcast soll am eigenen Modell nicht scheitern
            log.debug("Eigene PV-Prognose: %s", e)
        return self._solcast_abrufen()

    def _solcast_abrufen(self):
        base, token = self.collector._ha()
        if not token:
            self.status = "kein Zugang zu Home Assistant"
            return 0
        ids = self.eingestellt()
        if not ids or any(not x.startswith("sensor.") for x in ids):
            gefunden = self.finden(base, token)
            if ids:  # Kurznamen wie «prognose_heute» → passenden Solcast-Sensor nehmen
                ids = [x if x.startswith("sensor.") else next((g for g in gefunden if g.endswith(x)), None) for x in ids]
                ids = [x for x in ids if x]
            ids = ids or gefunden
        self.entitaeten = ids
        if not ids:
            self.status = "keine Solcast-Sensoren gefunden"
            return 0
        zeilen = []
        for eid in ids:
            r = requests.get(f"{base}/states/{eid}", headers={"Authorization": f"Bearer {token}"}, timeout=15)
            if r.status_code == 200:
                zeilen += zerlegen(r.json().get("attributes") or {})
        n = speichern(self.collector._db, zeilen)
        tage = sorted({t.date() for t, *_ in zeilen})
        neu = f"{n} Perioden aus {len(ids)} Sensor(en), bis {tage[-1]:%d.%m.%Y}" if tage else "Sensoren ohne Prognosedaten"
        if not self.status[:1].isdigit():  # erster Abruf oder nach einem Problem
            log.info("PV-Prognose: %s", neu)
        self.status = f"{neu} · {datetime.now():%H:%M}"
        self.fehler = None
        return n


# =============================================================================
# Seite «Prognose»
# =============================================================================
S = None

SEITE = """
<div style="display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap">{% for k, lab in tage %}<a class="btn {{ 'primary' if k == d_key }}" href="prognose?d={{ k }}">{{ lab }}</a>{% endfor %}</div>
<div class="grid">
{% for k in kpis %}<div class="kpi"><div class="t">{{ k.t }}</div><div class="v">{{ k.v }} <small>{{ k.e }}</small></div><div class="s">{{ k.s }}</div></div>{% endfor %}
</div>
{% if vkpis %}<div class="grid" style="margin-top:-4px">
{% for k in vkpis %}<div class="kpi"><div class="t">{{ k.t }}</div><div class="v">{{ k.v }} <small>{{ k.e }}</small></div><div class="s">{{ k.s }}</div></div>{% endfor %}
</div>{% endif %}
<div class="card"><h2>{{ titel }}</h2>{{ chart|safe }}
<p class="muted">Prognose von Solcast in Halbstunden, gestrichelt mit Bandbreite (10 % / 90 %). Gemessen: PV-Ertrag des Wechselrichters.
Verbrauch (1. OG, 2. OG, Allgemein inkl. Wärmepumpen, ohne Ladestation): gestrichelt die Prognose – {{ 'Haushalt nach Tagesprofil plus Wärmepumpen nach Aussentemperatur, siehe «Verbrauchsmodell»' if vm.aktiv else 'Mittel der letzten 4 Wochen zur gleichen Uhrzeit' }} –, durchgezogen der gemessene Wert.</p></div>
<div class="card"><h2>Batterie</h2>{{ chart_batt|safe }}
<p class="muted">Balken in kW pro Viertelstunde: schraffiert geplant laut <a href="batterie#steuerung">Batterieplan</a> (Laden grün, davon aus dem Netz blau, Entladen rot),
ausgefüllt was tatsächlich geladen oder entladen wurde (aus der Änderung des gemessenen Ladestands). Rechte Achse: Ladestand geplant (gestrichelt) und
tatsächlich (durchgezogen) sowie der Ziel-SOC, den der Sensor als Backup-SOC setzt (schwarze Treppe). Für vergangene Viertelstunden zeigt es den Plan, wie er zuletzt stand.</p></div>
{% if preis_info %}<div class="card"><h2>Günstig aus dem Netz laden</h2>
{% if fenster %}<table><tr><th class="l">Zeitfenster</th><th>Ø Preis Rp./kWh</th><th>{{ 'aus dem Netz kWh' if aus_plan else 'Fehlt aus PV kWh' }}</th></tr>
{% for f in fenster %}<tr><td class="l">{{ f.von }}–{{ f.bis }}</td><td>{{ '%.1f'|format(f.preis) }}</td><td>{{ '%.1f'|format(f.fehlt) }}</td></tr>{% endfor %}</table>
{% if aus_plan %}<p class="muted">Aus der <a href="batterie#steuerung">Batteriesteuerung</a>: nur so lange, wie die Batterie bei der eingestellten
Ladeleistung braucht, in den günstigsten Viertelstunden, und nur, wenn der Preis nach Wirkungsgrad und Verschleiss später eingespart wird.
Die App rechnet nach jeder Ablesung neu.</p>{% if vorlaeufig %}<p class="muted"><b>Vorläufig:</b> Die Preise für diesen Tag sind noch nicht publiziert; bis Primeo sie gegen 18 Uhr liefert, rechnet der Plan mit den heutigen Preisen zur gleichen Uhrzeit.</p>{% endif %}
{% else %}<p class="muted">Viertelstunden, deren Preis im untersten Viertel zwischen Tiefst- und Höchstpreis liegt und in denen die Solarprognose den üblichen Verbrauch nicht deckt (ohne Ladestand der Batterie keine genauere Planung).</p>{% endif %}
{% else %}<p>{{ preis_info }}</p>{% endif %}</div>{% endif %}
<div class="card klapp" id="verbrauchsmodell"><h2>Verbrauchsmodell</h2>
{% if vm.aktiv %}<div class="scroll"><table><tr><th class="l">Tag</th><th>Aussen Ø °C</th><th>Haushalt kWh</th>{% for w in vm.modell.wps %}<th>{{ w.name }} kWh</th>{% endfor %}</tr>
{% for t in vm.tage %}<tr><td class="l">{{ t.tag.strftime('%d.%m.') }}</td><td>{{ '%.1f'|format(t.temp) if t.temp is not none else '–' }}<div class="muted" style="font-size:11px">{{ t.quelle or '' }}</div></td>
<td>{{ '%.1f'|format(t.haushalt) if t.haushalt is not none else '–' }}</td>{% for w in t.wp %}<td>{{ '%.1f'|format(w.kwh) if w.kwh is not none else '–' }}</td>{% endfor %}</tr>{% endfor %}</table></div>
<table style="margin-top:12px"><tr><th class="l">Wärmepumpe</th><th class="l">gelernt</th><th>Tage</th><th>Güte R²</th></tr>
{% for w in vm.modell.wps %}<tr><td class="l">{{ w.name }}</td><td class="l">{% if w.modell %}{{ '%.1f'|format(w.modell.grund) }} kWh/Tag + {{ '%.2f'|format(w.modell.anteil) }} kWh pro Grad unter {{ w.modell.grenze }} °C{{ ', ab %g °C aus (Sommerbetrieb)'|format(w.modell.sommer_ab) if w.modell.sommer_ab is not none }}{% else %}zu wenig Daten{% endif %}</td>
<td>{{ w.modell.n if w.modell else '–' }}</td><td>{{ '%.2f'|format(w.modell.r2) if w.modell else '–' }}</td></tr>{% endfor %}</table>
<p class="muted">Gelernt aus der Langzeit-Statistik von Home Assistant (bis ein Jahr, Tagesmittel aussen und Tagesverbrauch jedes Zählers), einmal am Tag.
Verteilt über den Tag nach dem Profil der letzten 2 Wochen. Haushalt: Tagesprofil ({{ vm.zeitraum }}) ohne Ladestation und Wärmepumpen, Werktag und Wochenende getrennt.
R² nahe 1: Temperatur erklärt den Verbrauch gut.</p>
{% else %}<div class="msg warn">Noch nicht aktiv: {{ vm.grund or vm.modell.fehler or 'Grund unbekannt' }}. Bis dahin gilt der Durchschnitt der letzten 4 Wochen.</div>{% endif %}
{% if vm.wetter %}{% if vm.wetter.punkte %}<p class="muted">Wetterprognose: {{ vm.wetter.punkte }} Werte von {{ vm.wetter.entitaet }} bis {{ vm.wetter.bis.strftime('%d.%m. %H:%M') }}.</p>
{% elif vm.e.wetter %}<div class="msg warn">Wetterprognose von {{ vm.e.wetter }} nicht verfügbar: {{ vm.wetter.grund }}.{% if vm.wetter_liste %} Verfügbar sind: {{ vm.wetter_liste|map('first')|join(', ') }}.{% endif %}</div>
{% else %}<p class="muted">Keine Wetterprognose eingestellt – ohne sie rechnet das Modell für morgen mit der Temperatur von heute.</p>{% endif %}{% endif %}
<form method="post" action="prognose?teil=modell"><table class="form">
<tr><td class="l">Aussentemperatur</td><td class="l"><input aria-label="Aussentemperatur" name="aussentemperatur" value="{{ vm.e.aussen or '' }}" placeholder="sensor.…_aussentemperatur" style="width:320px"></td></tr>
<tr><td class="l">Wetterprognose</td><td class="l"><input aria-label="Wetterprognose" name="wetterprognose" list="wetter-liste" value="{{ vm.e.wetter or '' }}" placeholder="weather.…" style="width:320px">
<datalist id="wetter-liste">{% for e, n in vm.wetter_liste or [] %}<option value="{{ e }}">{{ n }}</option>{% endfor %}</datalist>
{% if vm.wetter_liste %}<span class="muted">zur Auswahl: {{ vm.wetter_liste|length }} Wetter-Entitäten</span>{% endif %}</td></tr>
<tr><td class="l">Wärmepumpen</td><td class="l">{{ vm.e.wps|map(attribute='name')|join(', ') or 'keine' }} <span class="muted">– unter Einstellungen → Zähler</span></td></tr>
<tr><td class="l">Haushaltsprofil aus</td><td class="l"><input type="date" aria-label="Haushaltsprofil von" name="haushalt_von" value="{{ vm.e.haushalt_von or '' }}"> bis
<input type="date" aria-label="Haushaltsprofil bis" name="haushalt_bis" value="{{ vm.e.haushalt_bis or '' }}">
<span class="muted">ein typischer Zeitraum ohne Ferien; leer = letzte 4 Wochen</span></td></tr>
{% for w in vm.e.wps if not w.warmwasser %}<tr><td class="l">{{ w.name }}: Sommerbetrieb ab</td><td class="l"><input aria-label="Sommerbetrieb {{ w.name }}" name="sommer_{{ w.entity }}" value="{{ '%g'|format(w.sommer_ab) if w.sommer_ab is not none else '' }}" style="width:70px"> °C Tagesmittel
<span class="muted">darüber schaltet sie ab (0 kWh); leer = läuft immer</span></td></tr>{% endfor %}
</table><p><button class="primary">Speichern</button></p></form></div>
<div class="card"><h2>Trefferquote (Prognose vom Vortag)</h2>
{% if treffer %}<div class="grid" style="margin-bottom:12px">
<div class="kpi"><div class="t">Abweichung Ø</div><div class="v">{{ '%+.0f'|format(tq.mittel) }} <small>%</small></div><div class="s">{{ 'Solcast schätzt eher zu hoch' if tq.mittel > 5 else 'Solcast schätzt eher zu tief' if tq.mittel < -5 else 'ohne deutliche Tendenz' }}</div></div>
<div class="kpi"><div class="t">Im Band 10–90 %</div><div class="v">{{ tq.im_band }} <small>von {{ tq.n }} Tagen</small></div><div class="s">ideal sind rund 80 %</div></div>
</div>
<div class="scroll"><table class="wide"><tr><th class="l">Tag</th><th>Solcast kWh</th><th>Band kWh</th><th>Gemessen kWh</th><th>Abweichung Solcast</th>{% if pva.e.flaechen %}<th>Eigenes Modell kWh</th><th>Abweichung eigen</th>{% endif %}</tr>
{% for r in treffer[:14] %}<tr><td class="l">{{ wt[r.tag.weekday()][:2] }} {{ r.tag.strftime('%d.%m.') }}</td><td>{{ '%.1f'|format(r.p50) }}</td><td>{{ '%.1f'|format(r.p10) }}–{{ '%.1f'|format(r.p90) }}</td>
<td>{{ '%.1f'|format(r.ist) }}</td><td>{{ '%+.0f %%'|format(r.abw) if r.abw is not none else '–' }}{{ ' ✓' if r.im_band }}</td>
{% if pva.e.flaechen %}<td>{{ '%.1f'|format(r.eigen) if r.eigen is not none else '–' }}</td><td>{{ '%+.0f %%'|format(r.abw_eigen) if r.abw_eigen is not none else '–' }}</td>{% endif %}</tr>{% endfor %}</table></div>
{% if pva.e.flaechen %}<p class="muted">Kalibrierfaktor (gemessen ÷ Prognose vom Vortag, letzte 30 Tage): Solcast {{ '%.2f'|format(pva.f.solcast) if pva.f.solcast else '– (zu wenig Tage: %d)'|format(pva.f.n_solcast or 0) }},
eigenes Modell {{ '%.2f'|format(pva.f.eigen) if pva.f.eigen else '– (zu wenig Tage: %d)'|format(pva.f.n_eigen or 0) }}. Die Abweichungen in der Tabelle sind vor der Kalibrierung.</p>{% endif %}
<p class="muted">{% if treffer|length > 14 %}Letzte 14 Tage; die Kennzahlen oben gelten für {{ treffer|length }} Tage. {% endif %}Abweichung = Prognose gegenüber gemessenem PV-Ertrag. Liegt sie dauerhaft daneben, in Solcast Ausrichtung, Neigung oder Leistung der Anlage prüfen.</p>
{% else %}<p class="muted">Erscheint, sobald die App für ganze Tage eine Prognose vom Vortag und gemessene Werte hat (frühestens übermorgen).</p>{% endif %}</div>
<div class="card klapp" id="treffer-haushalt"><h2>Trefferquote Haushalt (Prognose vom Vortag)</h2>
{% if htr.zeilen %}<div class="grid" style="margin-bottom:10px">
<div class="kpi"><div class="t">Abweichung Ø</div><div class="v">{{ '%+.0f'|format(htr.mittel) if htr.mittel is not none else '–' }} <small>%</small></div><div class="s">Prognose gegenüber gemessen</div></div>
<div class="kpi"><div class="t">Werktage / Wochenende</div><div class="v" style="font-size:20px">{{ '%+.0f %%'|format(htr.mittel_werktag) if htr.mittel_werktag is not none else '–' }} / {{ '%+.0f %%'|format(htr.mittel_wochenende) if htr.mittel_wochenende is not none else '–' }}</div><div class="s">Ø Abweichung je Profil</div></div>
</div>
<div class="scroll"><table class="wide"><tr><th class="l">Tag</th><th class="l">Profil</th><th>Prognose kWh</th><th>Gemessen kWh</th><th>Abweichung</th></tr>
{% for r in htr.zeilen[:14] %}<tr><td class="l">{{ wt[r.tag.weekday()][:2] }} {{ r.tag.strftime('%d.%m.') }}</td><td class="l">{{ 'Wochenende' if r.wochenende else 'Werktag' }}</td>
<td>{{ '%.1f'|format(r.prognose) }}</td><td>{{ '%.1f'|format(r.ist) }}</td><td>{{ '%+.0f %%'|format(r.abw) if r.abw is not none else '–' }}</td></tr>{% endfor %}</table></div>
{% else %}<p class="muted">Noch keine ganzen Tage mit Prognose vom Vortag und Messung – erscheint ab übermorgen.</p>{% endif %}
<p class="muted">Haushalt = 1. OG + 2. OG + Allgemein ohne Ladestation und Wärmepumpen. Prognose aus dem Tagesprofil ({{ vm.zeitraum }}), Werktag und Wochenende getrennt.
Liegt sie dauerhaft daneben, im Verbrauchsmodell einen anderen Zeitraum fürs Haushaltsprofil wählen. Feiertage rechnet das Profil wie Werktage.</p></div>
<div class="card klapp" id="treffer-wp"><h2>Trefferquote Wärmepumpen (Prognose vom Vortag)</h2>
{% for w in wtr %}<h3 style="margin:10px 0 6px">{{ w.name }}</h3>
{% if w.zeilen %}<div class="grid" style="margin-bottom:10px">
<div class="kpi"><div class="t">Abweichung Ø</div><div class="v">{{ '%+.0f'|format(w.mittel) if w.mittel is not none else '–' }} <small>%</small></div><div class="s">Prognose vom Vortag gegenüber gemessen</div></div>
<div class="kpi"><div class="t">Nur Modell</div><div class="v">{{ '%+.0f'|format(w.mittel_modell) if w.mittel_modell is not none else '–' }} <small>%</small></div><div class="s">mit der gemessenen statt der vorhergesagten Temperatur</div></div>
</div>
<div class="scroll"><table class="wide"><tr><th class="l">Tag</th><th>Aussen Ø °C Prognose</th><th>gemessen</th><th>Prognose kWh</th><th>Gemessen kWh</th><th>Abweichung</th><th>Modell mit gemessener Temp.</th></tr>
{% for r in w.zeilen[:14] %}<tr><td class="l">{{ wt[r.tag.weekday()][:2] }} {{ r.tag.strftime('%d.%m.') }}</td><td>{{ '%.1f'|format(r.temp) }}</td><td>{{ '%.1f'|format(r.temp_ist) if r.temp_ist is not none else '–' }}</td>
<td>{{ '%.1f'|format(r.prognose) }}</td><td>{{ '%.1f'|format(r.ist) }}</td><td>{{ '%+.0f %%'|format(r.abw) if r.abw is not none else '–' }}</td>
<td>{{ '%.1f'|format(r.modell_ist) if r.modell_ist is not none else '–' }}{{ (' (%+.0f %%)'|format(r.abw_modell)) if r.abw_modell is not none }}</td></tr>{% endfor %}</table></div>
{% else %}<p class="muted">Noch keine ganzen Tage mit Prognose vom Vortag und Messung – erscheint ab übermorgen.</p>{% endif %}
{% if w.bereiche %}<div class="scroll"><table style="margin-top:8px"><tr><th class="l">Aussen Ø (ganze Statistik)</th><th>Tage</th><th>Gemessen kWh/Tag</th><th>Modell kWh/Tag</th><th>Modell gegenüber gemessen</th></tr>
{% for b in w.bereiche %}<tr><td class="l">{{ b.bereich }}</td><td>{{ b.n }}</td><td>{{ '%.1f'|format(b.ist) }}</td><td>{{ '%.1f'|format(b.modell) }}</td><td>{{ '%+.0f %%'|format(b.abw) if b.abw is not none else '–' }}</td></tr>{% endfor %}</table></div>{% endif %}
{% if w.streu %}<details style="margin-top:8px"><summary>Alle {{ w.einzeln|length }} Tage einzeln (nach Temperatur)</summary>
{{ w.streu|safe }}
<div class="scroll"><table class="wide"><tr><th class="l">Tag</th><th>Aussen Ø °C</th><th>Gemessen kWh</th><th>Modell kWh</th><th>Differenz kWh</th></tr>
{% for r in w.einzeln %}<tr><td class="l">{{ wt[r.tag.weekday()][:2] }} {{ r.tag.strftime('%d.%m.%Y') }}</td><td>{{ '%.1f'|format(r.temp) }}</td><td>{{ '%.1f'|format(r.ist) }}</td>
<td>{{ '%.1f'|format(r.modell) if r.modell is not none else '–' }}</td><td>{{ '%+.1f'|format(r.modell - r.ist) if r.modell is not none else '–' }}</td></tr>{% endfor %}</table></div></details>{% endif %}
{% if w.kruemmung %}{% set k = w.kruemmung %}<p class="muted">Güte R²: Gerade {{ '%.2f'|format(k.r2_linear) }}, gekrümmte Kurve {{ '%.2f'|format(k.r2_gekruemmt) }} –
{% if k.deutlich and k.c > 0 %}<b>bei Kälte steigt der Verbrauch stärker als linear</b>; die Kurve erklärt {{ '%.0f'|format(k.besser * 100) }} % des verbleibenden Fehlers der Geraden.
{% elif not k.deutlich %}die Gerade passt praktisch gleich gut.{% else %}bei Kälte steigt der Verbrauch eher schwächer als linear.{% endif %}</p>{% endif %}
{% else %}<p class="muted">Keine Wärmepumpen-Zähler eingerichtet.</p>{% endfor %}
<p class="muted">«Abweichung» enthält den Fehler der Wetterprognose und des Modells; «Modell mit gemessener Temperatur» zeigt nur den Fehler des Modells.
Die Tabelle nach Temperatur zeigt, ob die Gerade passt: Liegt das Modell bei Kälte deutlich zu tief und in der Mitte zu hoch, verläuft der Verbrauch gekrümmt statt linear.</p></div>
<div class="card klapp" id="pvanlage"><h2>PV-Anlage und eigenes Modell</h2>
<form method="post" action="prognose?teil=pvanlage">
<p class="muted">Eigene Prognose aus der Einstrahlungsvorhersage von Open-Meteo, für jede Dachfläche. Ausrichtung wie auf sonnendach.ch: 0° = Süden, +90° = Westen, −90° = Osten, 180° = Norden.
Standort aus Home Assistant. {{ pva.st.status }}{% if pva.st.fehler %} · <b>Fehler:</b> {{ pva.st.fehler }}{% endif %}</p>
<div class="scroll"><table class="form"><tr><th class="l">Fläche</th><th>kWp</th><th>Neigung °</th><th>Ausrichtung °</th><th>in Solcast</th></tr>
{% for i in range(4) %}{% set f = pva.e.flaechen[i] if i < pva.e.flaechen|length else none %}
<tr><td class="l"><input aria-label="Name Fläche {{ i + 1 }}" name="name{{ i }}" value="{{ f.name if f else '' }}" placeholder="z. B. Dach Nordwest" style="width:170px"></td>
<td><input aria-label="kWp Fläche {{ i + 1 }}" name="kwp{{ i }}" value="{{ '%g'|format(f.kwp) if f else '' }}" style="width:70px"></td>
<td><input aria-label="Neigung Fläche {{ i + 1 }}" name="neigung{{ i }}" value="{{ '%g'|format(f.neigung) if f else '' }}" style="width:60px"></td>
<td><input aria-label="Ausrichtung Fläche {{ i + 1 }}" name="ausrichtung{{ i }}" value="{{ '%g'|format(f.ausrichtung) if f else '' }}" style="width:60px"></td>
<td><input type="checkbox" aria-label="Fläche {{ i + 1 }} in Solcast" name="solcast{{ i }}" value="1" {{ 'checked' if f and f.solcast }}></td></tr>{% endfor %}
</table></div>
<table class="form">
<tr><td class="l">Wechselrichter</td><td class="l"><input aria-label="Wechselrichter kW" name="wechselrichter_kw" value="{{ '%g'|format(pva.e.wechselrichter_kw) if pva.e.wechselrichter_kw else '' }}" style="width:70px"> kW AC <span class="muted">höchste Leistung, die die Prognose liefert</span></td></tr>
<tr><td class="l">Verluste</td><td class="l"><input aria-label="Verluste" name="verluste_prozent" value="{{ '%g'|format(pva.e.verluste_prozent) }}" style="width:70px"> % <span class="muted">Kabel, Wechselrichter, Verschmutzung (üblich 10–15 %)</span></td></tr>
<tr><td class="l">Prognose für Batterieplan und Kennzahlen</td><td class="l"><select aria-label="Quelle der PV-Prognose" name="quelle">{% for k, v in pva.quellen.items() %}<option value="{{ k }}"{{ ' selected' if pva.e.quelle == k }}>{{ v }}</option>{% endfor %}</select></td></tr>
<tr><td class="l">Mit Messwerten kalibrieren</td><td class="l"><label><input type="checkbox" name="kalibrieren" value="1" {{ 'checked' if pva.e.kalibrieren }}> Faktor aus den letzten 30 Tagen (ab 5 Tagen)</label></td></tr>
</table><p><button class="primary">Speichern</button> <span class="muted">Danach ruft die App die Prognose neu ab.</span></p></form></div>
<div class="card"><h2>Quelle</h2><p>{{ st.status }}{% if st.fehler %} · <b>Fehler:</b> {{ st.fehler }}{% endif %}</p>
<p class="muted">Sensoren: {{ st.entitaeten|join(', ') if st.entitaeten else 'automatisch (alle mit «detailedForecast»)' }} – ändern unter <a href="einstellungen?tab=zaehler">Einstellungen → Zähler</a>. Abruf stündlich.</p>
<form method="post" action="prognose_abrufen" data-busy="PV-Prognose wird abgerufen …"><button>Jetzt abrufen</button></form></div>
"""

WOCHENTAG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _messreihe(db, entity, von, bis, taeglich):
    """kWh pro Viertelstunde aus gespeicherten Zählerständen (Index = Beginn der Viertelstunde)."""
    import pandas as pd
    import core
    import vorschau
    if not entity:
        return pd.Series(dtype=float)
    with db() as c:
        roh = c.execute("SELECT ts, wert FROM messwerte WHERE entity=? AND ts >= ? AND ts <= ? ORDER BY ts",
                        (entity, von.isoformat(), bis.isoformat())).fetchall()
    if not roh:
        return pd.Series(dtype=float)
    s = pd.Series([w for _, w in roh], index=core.zeiten([t for t, _ in roh]))
    s = s[s.index.notna()]
    return vorschau._deltas(s[~s.index.duplicated(keep="last")], taeglich)


def verbrauchsmodell_einstellungen(cfg):
    import verbrauchsmodell
    return verbrauchsmodell.einstellungen(cfg)


def verbrauch(db, cfg, tag, heute=None):
    """Erwarteter Hausverbrauch ohne Ladestation [(minute, kW)] für einen Tag: mit Aussentemperatur (Wärmepumpen),
    sonst Durchschnitt der letzten 4 Wochen."""
    import verbrauchsmodell
    heute = heute or date.today()
    try:
        v = verbrauchsmodell.verbrauch_tag(db, cfg, tag, heute)
    except Exception as e:  # noqa: BLE001 – die Prognose darf am Modell nicht scheitern
        S.log.debug("Verbrauchsmodell: %s", e)
        v = None
    return v if v else ueblicher_verbrauch(db, cfg, heute)


def glaetten(s):
    """Für die Anzeige: gewichtetes Mittel über drei Viertelstunden (¼, ½, ¼). Gleicht Ablesezeitpunkte und die grobe
    Auflösung der Zähler (z. B. 0.1 kWh) aus, die sonst ein Zickzack ergeben; die Tagessumme bleibt gleich."""
    import pandas as pd
    if s is None or len(s) < 3:
        return s
    voll = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="15min"))
    g = voll.rolling(3, center=True, min_periods=1, win_type=None).apply(
        lambda w: (w[0] * .25 + w[1] * .5 + w[2] * .25) if len(w) == 3 and not pd.isna(w).any() else w[~pd.isna(w)].mean(), raw=True)
    return g[voll.notna()]


def verbrauch_gemessen(db, cfg, d, glatt=False):
    """Gemessener Hausverbrauch ohne Ladestation [(minute, kW)] eines Tages – vergleichbar mit der Prognose."""
    z = (cfg.get("homeassistant") or {}).get("zaehler") or {}
    von, bis = datetime.combine(d, datetime.min.time()), datetime.combine(d + timedelta(days=1), datetime.min.time())
    teile = [_messreihe(db, z.get(k), von, bis, False) for k in ("1OG", "2OG", "Allg")]
    if any(t.empty for t in teile):
        return []
    haus = sum(teile[1:], teile[0]).dropna()
    ev = _messreihe(db, z.get("ladestation"), von, bis, False)
    if not ev.empty:
        haus = (haus - ev.reindex(haus.index).fillna(0)).clip(lower=0)
    haus = haus[haus.index.date == d]
    if glatt:
        haus = glaetten(haus)
    return [(t.hour * 60 + t.minute, float(v) * 4) for t, v in haus.items()]


def batterie_diagramm(db, cfg, bp, d, jetzt_m):
    """Zweites Diagramm für den Tag d: geplant (gemerkter Plan für Vergangenes, aktueller Plan ab jetzt) und tatsächlich
    (aus dem gemessenen Ladestand)."""
    import batterieplan
    import diagramme
    r = bp["regeln"]
    cap = float(r["kapazitaet_kwh"])
    geplant = {}
    try:
        for z, (a, b, n, zi) in batterieplan.verlauf_tag(db, d).items():
            geplant[z] = (a, b, n, zi)
    except Exception as e:  # noqa: BLE001
        S.log.debug("Batterieplan-Verlauf: %s", e)
    ziel_jetzt = {}
    for a in batterieplan.mit_ziel(batterieplan.abschnitte(bp["plan"]), bp["soc"], r):
        z = a["von"]
        while z < a["bis"]:
            ziel_jetzt[z] = a["ziel"]
            z += timedelta(minutes=15)
    vorher = bp["soc"]
    for p in bp["plan"]:   # der aktuelle Plan ersetzt Gemerktes ab der laufenden Viertelstunde
        if vorher is not None:
            geplant[p["zeit"]] = (vorher, p["soc"], p["netz_kwh"], ziel_jetzt.get(p["zeit"]))
        vorher = p["soc"]
    tag = sorted((z, w) for z, w in geplant.items() if z.date() == d)
    plan = [(z.hour * 60 + z.minute, a, b, n) for z, (a, b, n, _) in tag]
    ziel = []
    for z, (_, _, _, zi) in tag:
        m = z.hour * 60 + z.minute
        if zi is None:
            continue
        if ziel and ziel[-1][1] == m and ziel[-1][2] == zi:
            ziel[-1] = (ziel[-1][0], m + 15, zi)
        else:
            ziel.append((m, m + 15, zi))
    soc_ist = []
    e = ((cfg.get("homeassistant") or {}).get("solis") or {}).get("batterie_soc")
    if e and d <= date.today():
        with db() as c:
            rows = c.execute("SELECT ts, wert FROM messwerte WHERE entity=? AND ts >= ? AND ts < ? ORDER BY ts",
                             (e, (d - timedelta(minutes=20)).isoformat(), (d + timedelta(days=1, minutes=20)).isoformat())).fetchall()
        import core
        for ts, w in zip(core.zeiten([t for t, _ in rows]), [w for _, w in rows]):
            try:
                soc_ist.append((ts.to_pydatetime(), float(w)))
            except (TypeError, ValueError, AttributeError):
                pass
    # tatsächlich geladen/entladen pro Viertelstunde: Änderung des Ladestands zwischen den Ablesungen an den Grenzen
    an_grenze = {}
    for ts, w in soc_ist:
        q = ts.replace(second=0, microsecond=0) - timedelta(minutes=ts.minute % 15)
        if ts - q <= timedelta(minutes=5):
            an_grenze.setdefault(q, w)
    ist_kw = []
    for q, w in sorted(an_grenze.items()):
        n = an_grenze.get(q + timedelta(minutes=15))
        if n is not None and q.date() == d:
            ist_kw.append((q.hour * 60 + q.minute, (n - w) / 100 * cap * 4))
    punkte = [(ts.hour * 60 + ts.minute, w) for ts, w in soc_ist if ts.date() == d]
    return diagramme.batterie_tag(plan, punkte, ziel, cap, jetzt=jetzt_m, ist_kw=ist_kw)


def ueblicher_verbrauch(db, cfg, heute):
    """kW nach Uhrzeit (Minute → kW), Mittel der letzten 28 Tage, ohne Ladestation."""
    import pandas as pd
    z = (cfg.get("homeassistant") or {}).get("zaehler") or {}
    von, bis = datetime.combine(heute - timedelta(days=28), datetime.min.time()), datetime.combine(heute, datetime.min.time())
    teile = [_messreihe(db, z.get(k), von, bis, False) for k in ("1OG", "2OG", "Allg")]
    if any(t.empty for t in teile):
        return []
    haus = sum(teile[1:], teile[0]).dropna()
    ev = _messreihe(db, z.get("ladestation"), von, bis, False)
    if not ev.empty:
        haus = (haus - ev.reindex(haus.index).fillna(0)).clip(lower=0)
    if len(haus) < 96:
        return []
    m = haus.groupby(haus.index.hour * 60 + haus.index.minute).mean() * 4
    return [(int(k), float(v)) for k, v in m.items()]


def preise_tag(db, cfg, d):
    """Dynamischer Preis inkl. Konzessionsabgabe und MWST in Rp./kWh: [(minute, rp)]."""
    import core
    r = core.dyn_regeln(cfg)
    with db() as c:
        rows = c.execute("SELECT start_lokal, typ, chf_kwh FROM preise WHERE start_lokal >= ? AND start_lokal < ?",
                         (d.isoformat(), (d + timedelta(days=1)).isoformat())).fetchall()
    w = {}
    for t, typ, chf in rows:
        w.setdefault(t[:16], {})[typ] = chf
    out = []
    for t in sorted(w):
        if "integrated" in w[t]:
            p = (w[t]["integrated"] + float(r["konzession_prozent"]) / 100 * w[t].get("grid_usage", 0)) * (1 + float(r["mwst_prozent"]) / 100)
            zt = datetime.fromisoformat(t)
            out.append((zt.hour * 60 + zt.minute, p * 100))
    return out


def ladefenster(pv, verbrauch, preis, anteil=0.25):
    """Zusammenhängende Viertelstunden, deren Preis im untersten Viertel der Tagesspanne liegt und in denen
    PV (P50) den üblichen Verbrauch nicht deckt."""
    if not preis or not verbrauch:
        return []
    pvq = {}
    for m, d, k50, _, _ in pv:
        for q in range(int(m), int(m + d), 15):
            pvq[q] = k50
    vq = dict(verbrauch)
    lo, hi = min(v for _, v in preis), max(v for _, v in preis)
    if hi - lo < 0.5:  # praktisch gleicher Preis den ganzen Tag: kein Zeitfenster ist günstiger
        return []
    grenze = lo + anteil * (hi - lo)
    gut = [(m, v, vq.get(m, 0) - pvq.get(m, 0)) for m, v in preis if v <= grenze and vq.get(m, 0) - pvq.get(m, 0) > 0.1]
    out = []
    for m, v, fehlt in gut:
        if out and out[-1]["bis_m"] == m:
            f = out[-1]
            f["bis_m"], f["summe"], f["n"], f["fehlt"] = m + 15, f["summe"] + v, f["n"] + 1, f["fehlt"] + fehlt / 4
        else:
            out.append(dict(von_m=m, bis_m=m + 15, summe=v, n=1, fehlt=fehlt / 4))
    for f in out:
        f.update(von=f"{f['von_m'] // 60:02d}:{f['von_m'] % 60:02d}", bis=f"{f['bis_m'] // 60:02d}:{f['bis_m'] % 60:02d}", preis=f["summe"] / f["n"])
    return out


def pv_ist_tage(db, cfg, von, bis):
    """Gemessener PV-Ertrag pro Tag (Höchstwert des Solis-Tageszählers)."""
    e = ((cfg.get("homeassistant") or {}).get("solis") or {}).get("pv_heute")
    if not e:
        return {}
    with db() as c:
        rows = c.execute("SELECT substr(ts, 1, 10), MAX(wert), MIN(ts) FROM messwerte WHERE entity=? AND ts >= ? AND ts < ? GROUP BY 1",
                         (e, von.isoformat(), (bis + timedelta(days=1)).isoformat())).fetchall()
    # nur Tage, an denen ab Mitternacht gesammelt wurde (sonst fehlt der Morgen nicht, aber der Tag ist unsicher)
    return {date.fromisoformat(d): w for d, w, erst in rows if erst[11:16] <= "06:00"}


def treffer(db, cfg, heute, tage=30):
    vortag = tagessummen(db, heute - timedelta(days=tage), heute - timedelta(days=1), "prognose_vortag")
    ist = pv_ist_tage(db, cfg, heute - timedelta(days=tage), heute - timedelta(days=1))
    out = []
    for d in sorted(set(vortag) & set(ist), reverse=True):
        p50, p10, p90 = vortag[d]
        i = ist[d]
        out.append(dict(tag=d, p50=p50, p10=p10, p90=p90, ist=i, abw=(p50 - i) / i * 100 if i > 0.5 else None,
                        im_band=p10 - 0.05 <= i <= p90 + 0.05))
    return out


def seite():
    from flask import redirect, render_template_string, request
    if request.method == "POST" and request.args.get("teil") == "pvanlage":
        import pvmodell
        import seiten
        fl = []
        zahl = lambda k: float((request.form.get(k) or "").replace(",", ".").strip())
        try:
            for i in range(4):
                if not (request.form.get(f"kwp{i}") or "").strip():
                    continue
                f = dict(name=(request.form.get(f"name{i}") or "").strip() or f"Fläche {i + 1}", kwp=zahl(f"kwp{i}"),
                         neigung=zahl(f"neigung{i}"), ausrichtung=zahl(f"ausrichtung{i}"), solcast=bool(request.form.get(f"solcast{i}")))
                if not (0 < f["kwp"] <= 1000 and 0 <= f["neigung"] <= 90 and -180 <= f["ausrichtung"] <= 180):
                    raise ValueError
                fl.append(f)
            wr = (request.form.get("wechselrichter_kw") or "").strip()
            verl = zahl("verluste_prozent") if (request.form.get("verluste_prozent") or "").strip() else 14.0
            if not 0 <= verl <= 50:
                raise ValueError
        except ValueError:
            return redirect("prognose?c=warn&msg=PV-Anlage: kWp über 0, Neigung 0–90°, Ausrichtung −180 bis 180°, Verluste 0–50 %#pvanlage")
        a = {"flaechen": fl, "wechselrichter_kw": float(wr.replace(",", ".")) if wr else None, "verluste_prozent": verl,
             "quelle": request.form.get("quelle") if request.form.get("quelle") in pvmodell.QUELLEN else "solcast",
             "kalibrieren": bool(request.form.get("kalibrieren"))}
        seiten.abschnitt_speichern("pv_anlage", a)
        try:
            pvmodell.abrufen(S.collector, S.config())
        except Exception as e:  # noqa: BLE001
            S.log.debug("Eigene PV-Prognose: %s", e)
        S.log.info("PV-Anlage geändert")
        return redirect("prognose?msg=Gespeichert#pvanlage")
    if request.method == "POST" and request.args.get("teil") == "modell":
        import seiten
        cfg = S.config()
        ha = dict(cfg.get("homeassistant") or {})
        for k in ("aussentemperatur", "wetterprognose"):
            v = (request.form.get(k) or "").strip()
            if v and "." not in v:
                return redirect("prognose?c=warn&msg=Entität als domain.name angeben, z. B. sensor.… oder weather.…#verbrauchsmodell")
            ha[k] = v or None
        sommer = {}
        for w in verbrauchsmodell_einstellungen(cfg)["wps"]:
            if w["warmwasser"]:
                continue
            v = (request.form.get("sommer_" + w["entity"]) or "").strip().replace(",", ".")
            if v:
                try:
                    sommer[w["entity"]] = float(v)
                except ValueError:
                    return redirect("prognose?c=warn&msg=Sommerbetrieb als Temperatur in °C angeben, z. B. 18#verbrauchsmodell")
        ha["wp_sommer_ab"] = sommer or None
        hv, hb = (request.form.get("haushalt_von") or "").strip(), (request.form.get("haushalt_bis") or "").strip()
        if hv or hb:
            try:
                dv, db_ = date.fromisoformat(hv), date.fromisoformat(hb)
                if dv > db_ or (db_ - dv).days < 6:
                    raise ValueError
            except ValueError:
                return redirect("prognose?c=warn&msg=Zeitraum fürs Haushaltsprofil: Von und Bis als Datum, mindestens 7 Tage#verbrauchsmodell")
            ha["haushalt_profil"] = {"von": dv.isoformat(), "bis": db_.isoformat()}
        else:
            ha["haushalt_profil"] = None
        seiten.abschnitt_speichern("homeassistant", ha)
        import verbrauchsmodell
        for k in ("wetter", "wetter_status", "wetter_liste"):
            verbrauchsmodell._PUFFER.pop(k, None)
        S.log.info("Verbrauchsmodell: Entitäten geändert")
        return redirect("prognose?msg=Gespeichert#verbrauchsmodell")
    import diagramme
    cfg = S.config()
    db = S.collector._db
    heute = date.today()
    verfuegbar = sorted(tagessummen(db, heute, heute + timedelta(days=6)))
    tage = [("heute", "Heute"), ("morgen", "Morgen")] + [
        (d.isoformat(), WOCHENTAG[d.weekday()]) for d in verfuegbar if d > heute + timedelta(days=1)]
    d_key = request.args.get("d") or "heute"
    d = heute if d_key == "heute" else heute + timedelta(days=1) if d_key == "morgen" else date.fromisoformat(d_key)
    pv = [((t.hour * 60 + t.minute), m, k50, k10, k90) for t, m, k50, k10, k90 in tag(db, d)]
    sol = ((cfg.get("homeassistant") or {}).get("solis") or {}).get("pv_heute")
    gem = _messreihe(db, sol, datetime.combine(d, datetime.min.time()), datetime.combine(d + timedelta(days=1), datetime.min.time()), True)
    gem = gem[gem.index.date == d] if len(gem) else gem
    gemessen = [(t.hour * 60 + t.minute, float(v) * 4) for t, v in glaetten(gem).items()]
    verbrauch = globals()["verbrauch"](db, cfg, d, heute)
    preis = preise_tag(db, cfg, d)
    vorlaeufig = False
    if not preis and d == heute + timedelta(days=1):   # wie der Batterieplan: bis ~18 Uhr die heutigen Preise annehmen
        preis = preise_tag(db, cfg, heute)
        vorlaeufig = bool(preis)
    # Ladefenster aus dem Batterieplan (nur so lange, wie die Batterie wirklich aus dem Netz lädt); ohne Plan die grobe Regel
    import batterieplan
    bp = batterieplan.berechnen(db, cfg)
    aus_plan = bool(bp["plan"])
    fenster = batterieplan.ladefenster(bp["plan"], d) if aus_plan else ladefenster(pv, verbrauch, preis)
    jetzt = datetime.now()
    jetzt_m = (jetzt.hour * 60 + jetzt.minute) if d == heute else None
    verbrauch_ist = verbrauch_gemessen(db, cfg, d, glatt=True) if d <= heute else []
    import pvmodell
    pe = pvmodell.einstellungen(cfg)
    pvf = pvmodell.faktoren(db, cfg, heute) if pe["flaechen"] else {}
    pv_eigen = []
    if pe["flaechen"]:
        fe = pvf.get("eigen") if pe["kalibrieren"] else None
        for t0, m0, k0, _, _ in pvmodell.tag(db, cfg, d, "eigen"):
            for i in range(0, int(m0), 15):
                pv_eigen.append((t0.hour * 60 + t0.minute + i, k0))
    chart = diagramme.prognose_tag(pv, gemessen, verbrauch, preis, [(f["von_m"], f["bis_m"]) for f in fenster],
                                   jetzt=jetzt_m, verbrauch_ist=verbrauch_ist, vorlaeufig=vorlaeufig, pv_eigen=pv_eigen,
                                   eigen_name="PV eigenes Modell" + (" (kalibriert)" if pe["kalibrieren"] and pvf.get("eigen") else ""))
    chart_batt = batterie_diagramm(db, cfg, bp, d, jetzt_m)
    summen = tagessummen(db, heute, heute + timedelta(days=2))
    kpis = []
    for dd, lab in [(heute, "Prognose heute"), (heute + timedelta(days=1), "Prognose morgen"), (heute + timedelta(days=2), "Übermorgen")]:
        if pe["flaechen"] and pe["quelle"] != "solcast":
            z = pvmodell.tag(db, cfg, dd)
            if z:
                p50 = sum(k * m / 60 for _, m, k, _, _ in z)
                p10 = sum(k * m / 60 for _, m, _, k, _ in z)
                p90 = sum(k * m / 60 for _, m, _, _, k in z)
                kpis.append(dict(t=lab, v=f"{p50:.1f}", e="kWh", s=f"{pvmodell.QUELLEN[pe['quelle']].split(' für')[0]}"
                                 + (f" · Band {p10:.1f}–{p90:.1f} kWh" if p90 - p10 > 0.05 else "")))
        elif dd in summen:
            p50, p10, p90 = summen[dd]
            f_s = pvf.get("solcast") if pe["flaechen"] and pe["kalibrieren"] else None
            if f_s:
                p50, p10, p90 = p50 * f_s, p10 * f_s, p90 * f_s
            kpis.append(dict(t=lab, v=f"{p50:.1f}", e="kWh", s=f"Band {p10:.1f}–{p90:.1f} kWh" + (" · kalibriert" if f_s else "")))
    ist_heute = pv_ist_tage(db, cfg, heute, heute).get(heute)
    if d == heute and len(gem):
        kpis.insert(1, dict(t="Gemessen heute", v=f"{float(gem.sum()):.1f}", e="kWh", s=f"bis {gem.index.max() + timedelta(minutes=15):%H:%M}"))
    elif ist_heute is not None:
        kpis.insert(1, dict(t="Gemessen heute", v=f"{ist_heute:.1f}", e="kWh", s="Tageszähler Wechselrichter"))
    if not preis:
        preis_info = ("Strompreise für diesen Tag sind noch nicht publiziert (Primeo ab 18 Uhr für den nächsten Tag)."
                      if d > heute else "Für diesen Tag sind keine dynamischen Strompreise gespeichert (Abruf ab dem unter «Tarife» eingestellten Datum).")
    else:
        preis_info = ("Strompreise noch nicht publiziert (Primeo gegen 18 Uhr); vorläufig gelten die heutigen Preise – danach rechnet der Plan neu. "
                      if vorlaeufig else "") + ("An diesem Tag ist kein Laden aus dem Netz geplant: Sonne und Ladestand reichen, oder der Preisunterschied deckt Wirkungsgrad und Verschleiss nicht."
                      if not fenster else "ok")
    import verbrauchsmodell
    try:
        vm = verbrauchsmodell.uebersicht(db, cfg, heute)
    except Exception as e:  # noqa: BLE001
        S.log.debug("Verbrauchsmodell: %s", e)
        vm = dict(aktiv=False, modell=dict(wps=[], fehler=str(e)), tage=[], e=verbrauchsmodell.einstellungen(cfg), grund=str(e), wetter_ok=False)
    vkpis = []
    for t in vm.get("tage") or []:
        lab = "Verbrauch heute" if t["tag"] == heute else "Verbrauch morgen"
        teile = [("Haus", t.get("haushalt"))] + [(w["name"], w["kwh"]) for w in t.get("wp") or []]
        if vm.get("aktiv") and all(v is not None for _, v in teile):
            s = " · ".join(f"{n} {v:.1f}" for n, v in teile) + " kWh" + (f" · aussen {t['temp']:.1f} °C" if t.get("temp") is not None else "")
            vkpis.append(dict(t=lab, v=f"{sum(v for _, v in teile):.1f}", e="kWh", s=s))
    if not vkpis:   # ohne Modell: Durchschnitt der letzten 4 Wochen
        v = ueblicher_verbrauch(db, cfg, heute)
        if v:
            for lab in ("Verbrauch heute", "Verbrauch morgen"):
                vkpis.append(dict(t=lab, v=f"{sum(k for _, k in v) / 4:.1f}", e="kWh", s="Ø letzte 4 Wochen, ohne Ladestation"))
    try:
        htr = verbrauchsmodell.treffer_haushalt(db, cfg, heute)
    except Exception as e:  # noqa: BLE001
        S.log.debug("Trefferquote Haushalt: %s", e)
        htr = dict(zeilen=[])
    try:
        wtr = verbrauchsmodell.treffer(db, cfg, heute)
    except Exception as e:  # noqa: BLE001
        S.log.debug("Trefferquote Wärmepumpen: %s", e)
        wtr = []
    tr = treffer(db, cfg, heute)
    if pe["flaechen"]:   # eigenes Modell in die Trefferquote
        pvmodell.init(db)
        ev = tagessummen(db, heute - timedelta(days=30), heute - timedelta(days=1), "pvmodell_vortag")
        for r in tr:
            e0 = ev.get(r["tag"])
            r["eigen"] = e0[0] if e0 else None
            r["abw_eigen"] = (e0[0] - r["ist"]) / r["ist"] * 100 if e0 and r["ist"] > 0.5 else None
    pva = dict(e=pe, f=pvf, st=pvmodell.status(), quellen=pvmodell.QUELLEN)
    gueltig = [r["abw"] for r in tr if r["abw"] is not None]
    tq = dict(mittel=sum(gueltig) / len(gueltig) if gueltig else 0, im_band=sum(r["im_band"] for r in tr), n=len(tr))
    titel = {"heute": "Heute", "morgen": "Morgen"}.get(d_key, WOCHENTAG[d.weekday()]) + f", {d:%d.%m.%Y}"
    st = S.pvprognose
    return S.page("Prognose", diagramme.STIL + render_template_string(
        SEITE, tage=tage, d_key=d_key, kpis=kpis, vkpis=vkpis, pva=pva, wtr=wtr, htr=htr, chart=chart, chart_batt=chart_batt, titel=titel, fenster=fenster, preis_info=preis_info, vorlaeufig=vorlaeufig, aus_plan=aus_plan, vm=vm,
        treffer=tr, tq=tq, wt=WOCHENTAG, st=dict(status=st.status, fehler=st.fehler, entitaeten=st.entitaeten or st.eingestellt())))


def abrufen_seite():
    from flask import redirect
    try:
        n = S.pvprognose.abrufen()
        return redirect(f"prognose?msg={S.pvprognose.status if n else 'Keine Prognose: ' + S.pvprognose.status}" + ("" if n else "&c=warn"))
    except Exception as e:
        S.pvprognose.fehler = str(e)
        return redirect(f"prognose?c=warn&msg=Abruf fehlgeschlagen: {e}")


def kurz(db):
    """Für die Übersicht: (heute, morgen) in kWh oder None."""
    heute = date.today()
    s = tagessummen(db, heute, heute + timedelta(days=1))
    return (s.get(heute, (None,))[0], s.get(heute + timedelta(days=1), (None,))[0])


def register(app, server):
    global S
    S = server
    app.add_url_rule("/prognose", "prognose", seite, methods=["GET", "POST"])
    app.add_url_rule("/prognose_abrufen", "prognose_abrufen", abrufen_seite, methods=["POST"])
