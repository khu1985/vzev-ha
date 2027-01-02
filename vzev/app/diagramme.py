"""Einfache SVG-Diagramme ohne externe Bibliotheken (die App läuft offline im Home Assistant).

Farben geprüft (Helligkeit, Farbsättigung, Farbsehschwäche): Rücklieferung #2E8B57, Solar #D4900A, Netz #2F6DB5.
Die Werte stehen zusätzlich in den Tabellen und im Tooltip.
"""
from html import escape

FARBEN = {"solar": "#D4900A", "rueck": "#2E8B57", "netz": "#2F6DB5", "uebrige": "#A0446E"}


def _ticks(maximum):
    if maximum <= 0:
        return [0, 1]
    roh = maximum / 4
    mag = 10 ** (len(str(int(roh))) - 1)
    schritt = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= roh)
    n = int(maximum // schritt) + 1
    return [round(i * schritt, 6) for i in range(n + 1)]


def _zahl(x, nachkomma=0):
    t = f"{x:,.{nachkomma}f}".replace(",", "'")
    return t


def saeulen(labels, reihen, einheit="kWh", vorlaeufig=(), hoehe=260, aktiv=None, links=None, summe=None):
    """Gestapelte Säulen. reihen = [(name, farbe, werte)], vorlaeufig = Indizes, die heller und mit * erscheinen."""
    n = len(labels)
    if not n:
        return '<p class="muted">Noch keine Daten.</p>'
    summen = [sum(max(0, (r[2][i] or 0)) for r in reihen) for i in range(n)]
    ticks = _ticks(max(summen) * 1.05)
    top = ticks[-1]
    links_rand, unten, oben = 52, 26, 10
    breite = max(1000, n * 56 + links_rand)
    band = (breite - links_rand) / n
    saeule = min(28, band * 0.6)
    ph = hoehe - unten - oben
    y = lambda v: oben + ph - v / top * ph
    teile = [f'<svg class="chart" viewBox="0 0 {breite} {hoehe}" role="img" aria-label="Diagramm" style="width:100%;min-width:{min(breite, 560)}px;height:auto">']
    for t in ticks:
        teile.append(f'<line x1="{links_rand}" x2="{breite}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="grid"/>'
                     f'<text x="{links_rand - 8}" y="{y(t) + 4:.1f}" text-anchor="end" class="ax">{_zahl(t)}</text>')
    for i, lab in enumerate(labels):
        x = links_rand + band * i + (band - saeule) / 2
        basis = 0.0
        tip = [f"{lab}{' (vorläufig)' if i in vorlaeufig else ''}"]
        sichtbar = [(name, farbe, w[i] or 0) for name, farbe, w in reihen if (w[i] or 0) > 0]
        for j, (name, farbe, v) in enumerate(sichtbar):
            y0, y1 = y(basis), y(basis + v)
            h = max(0.0, y0 - y1 - (2 if j < len(sichtbar) - 1 else 0))
            r = 4 if j == len(sichtbar) - 1 else 0
            op = ' opacity="0.55"' if i in vorlaeufig else ""
            if r and h > r:
                d = (f"M{x:.1f},{y0:.1f} V{y1 + r:.1f} Q{x:.1f},{y1:.1f} {x + r:.1f},{y1:.1f} H{x + saeule - r:.1f} "
                     f"Q{x + saeule:.1f},{y1:.1f} {x + saeule:.1f},{y1 + r:.1f} V{y0:.1f} Z")
                teile.append(f'<path d="{d}" fill="{farbe}"{op}/>')
            else:
                teile.append(f'<rect x="{x:.1f}" y="{y0 - h:.1f}" width="{saeule:.1f}" height="{h:.1f}" fill="{farbe}"{op}/>')
            basis += v
        if summe:  # z. B. «Verbrauch gesamt»
            tip.append(f"{summe}: {_zahl(sum((w[i] or 0) for _, _, w in reihen), 1)} {einheit}")
        for name, _, w in reihen:
            tip.append(f"{name}: {_zahl(w[i] or 0, 1)} {einheit}")
        cls = "hit on" if aktiv == i else "hit"
        hit = (f'<rect class="{cls}" x="{links_rand + band * i:.1f}" y="{oben}" width="{band:.1f}" height="{ph:.1f}" '
               f'data-tip="{escape(chr(10).join(tip))}"/>')
        teile.append(f'<a href="{escape(links[i])}">{hit}</a>' if links else hit)
        teile.append(f'<text x="{links_rand + band * i + band / 2:.1f}" y="{hoehe - 8}" text-anchor="middle" class="ax{" b" if aktiv == i else ""}">'
                     f'{escape(lab)}{"*" if i in vorlaeufig else ""}</text>')
    teile.append("</svg>")
    legende = "".join(f'<span class="lg"><i style="background:{f}"></i>{escape(nm)}</span>' for nm, f, _ in reihen)
    return f'<div class="legende">{legende}</div><div class="scroll">{"".join(teile)}</div>'


STIL = """<style>
.chart .grid{stroke:#E6E8E4;stroke-width:1}.chart .ax{font-size:11px;fill:#5B6660}.chart .ax.b{font-weight:700;fill:#16201C}
.chart .hit{fill:transparent;cursor:pointer}.chart .hit:hover,.chart .hit.on{fill:rgba(22,32,28,.05)}
.legende{display:flex;gap:16px;flex-wrap:wrap;margin:0 0 8px;font-size:12px;color:#3F4A44}.lg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
#tip{position:fixed;pointer-events:none;background:#16201C;color:#fff;font-size:12px;line-height:1.5;padding:8px 10px;border-radius:8px;white-space:pre;display:none;z-index:10}
</style><div id="tip"></div><script>
document.addEventListener('mousemove',function(e){var t=document.getElementById('tip');if(!t)return;var d=e.target.getAttribute&&e.target.getAttribute('data-tip');
if(d){t.textContent=d;t.style.display='block';var x=e.clientX+14,y=e.clientY+14;if(x+t.offsetWidth>innerWidth-8)x=e.clientX-t.offsetWidth-14;t.style.left=x+'px';t.style.top=y+'px'}else t.style.display='none'});
</script>"""


def _fokus(m, links, pw, breite):
    """Anteil der Diagrammbreite, den das Handy beim seitlichen Scrollen zeigen soll (sonst springt es ans Ende)."""
    return "" if m is None else f' data-fokus="{(links + m / 1440 * pw) / breite:.3f}"'


def tagesverlauf(reihen, einheit="Rp./kWh", hoehe=240, fokus=None):
    """Treppenlinien über einen Tag. reihen = [(name, farbe, [(minute_seit_mitternacht, wert), …])]."""
    werte = [w for _, _, pkt in reihen for _, w in pkt]
    if not werte:
        return '<p class="muted">Noch keine Preise.</p>'
    lo, hi = min(0, min(werte)), max(werte) * 1.08 or 1
    ticks = _ticks(hi)
    hi = ticks[-1]
    links, rechts, unten, oben, breite = 52, 12, 26, 10, 1000
    pw, ph = breite - links - rechts, hoehe - unten - oben
    x = lambda m: links + m / 1440 * pw
    y = lambda v: oben + ph - (v - lo) / (hi - lo) * ph
    t = [f'<svg class="chart"{_fokus(fokus, links, pw, breite)} viewBox="0 0 {breite} {hoehe}" role="img" aria-label="Preisverlauf" style="width:100%;min-width:560px;height:auto">']
    for v in ticks:
        t.append(f'<line x1="{links}" x2="{breite - rechts}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                 f'<text x="{links - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="ax">{_zahl(v, 0 if hi >= 10 else 1)}</text>')
    for h in range(0, 25, 3):
        t.append(f'<text x="{x(h * 60):.1f}" y="{hoehe - 8}" text-anchor="middle" class="ax">{h:02d}</text>')
    for name, farbe, pkt in reihen:
        if not pkt:
            continue
        d = ""
        for i, (m, v) in enumerate(pkt):
            m2 = pkt[i + 1][0] if i + 1 < len(pkt) else m + 15
            d += (f"M{x(m):.1f},{y(v):.1f}" if i == 0 else f" V{y(v):.1f}") + f" H{x(m2):.1f}"
        t.append(f'<path d="{d}" fill="none" stroke="{farbe}" stroke-width="2" stroke-linejoin="round"/>')
        for i, (m, v) in enumerate(pkt):
            m2 = pkt[i + 1][0] if i + 1 < len(pkt) else m + 15
            t.append(f'<rect class="hit" x="{x(m):.1f}" y="{oben}" width="{max(1, x(m2) - x(m)):.1f}" height="{ph}" '
                     f'data-tip="{escape(name)} {m // 60:02d}:{m % 60:02d}&#10;{_zahl(v, 2)} {einheit}"/>')
    t.append("</svg>")
    legende = "".join(f'<span class="lg"><i style="background:{f}"></i>{escape(n)}</span>' for n, f, p in reihen if p)
    return f'<div class="legende">{legende}</div><div class="scroll">{"".join(t)}</div>'


def linie(labels, werte, name, farbe, einheit="CHF", hoehe=220, vorlaeufig=()):
    """Einfache Linie mit Punkten über Kategorien (z. B. Monate), mit Tooltip pro Punkt."""
    n = len(labels)
    if not n:
        return '<p class="muted">Noch keine Daten.</p>'
    hi = max(max(werte), 0) * 1.08 or 1
    ticks = _ticks(hi)
    hi = ticks[-1]
    links, unten, oben = 64, 26, 12
    breite = max(1000, n * 56 + links)
    band = (breite - links) / n
    ph = hoehe - unten - oben
    x = lambda i: links + band * i + band / 2
    y = lambda v: oben + ph - v / hi * ph
    t = [f'<svg class="chart" viewBox="0 0 {breite} {hoehe}" role="img" aria-label="{escape(name)}" style="width:100%;min-width:{min(breite, 560)}px;height:auto">']
    for v in ticks:
        t.append(f'<line x1="{links}" x2="{breite}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                 f'<text x="{links - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="ax">{_zahl(v)}</text>')
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(werte))
    t.append(f'<polyline points="{pts}" fill="none" stroke="{farbe}" stroke-width="2" stroke-linejoin="round"/>')
    for i, (lab, v) in enumerate(zip(labels, werte)):
        blass = ' opacity="0.55"' if i in vorlaeufig else ""
        t.append(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="4" fill="{farbe}" stroke="#fff" stroke-width="2"{blass}/>')
        t.append(f'<rect class="hit" x="{links + band * i:.1f}" y="{oben}" width="{band:.1f}" height="{ph}" data-tip="{escape(lab)}&#10;{escape(name)}: {_zahl(v, 2)} {einheit}"/>')
        t.append(f'<text x="{x(i):.1f}" y="{hoehe - 8}" text-anchor="middle" class="ax">{escape(lab)}{"*" if i in vorlaeufig else ""}</text>')
    t.append(f'<text x="{x(n - 1):.1f}" y="{y(werte[-1]) - 10:.1f}" text-anchor="end" class="ax b">{_zahl(werte[-1])} {einheit}</text>')
    t.append("</svg>")
    return f'<div class="scroll">{"".join(t)}</div>'


def balken_h(zeilen, einheit):
    """Horizontale Balken mit Beschriftung: zeilen = [(label, wert, farbe, notiz)]."""
    hi = max((w for _, w, _, _ in zeilen if w), default=1) or 1
    out = ['<div class="hbalken">']
    for label, w, farbe, notiz in zeilen:
        breite = 0 if not w else max(2, w / hi * 100)
        out.append(f'<div class="hb"><div class="hb-l">{escape(label)}</div><div class="hb-s"><i style="width:{breite:.1f}%;background:{farbe}"></i></div>'
                   f'<div class="hb-w">{"–" if w is None else _zahl(w, 3 if w < 1 else 2)} {einheit}</div><div class="hb-n muted">{escape(notiz)}</div></div>')
    out.append('</div><style>.hbalken{display:grid;gap:10px}.hb{display:grid;grid-template-columns:150px 1fr 120px;gap:4px 12px;align-items:center}'
               '.hb-s{background:var(--line2,#F1F3EF);border-radius:6px;height:14px;overflow:hidden}.hb-s i{display:block;height:100%;border-radius:6px}'
               '.hb-w{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}.hb-n{grid-column:2 / 4}'
               '@media (max-width:759px){.hb{grid-template-columns:1fr auto}.hb-s{grid-column:1 / 3;grid-row:2}.hb-n{grid-column:1 / 3}}</style>')
    return "".join(out)


def prognose_tag(pv, gemessen=(), verbrauch=(), preis=(), fenster=(), hoehe=280, jetzt=None, verbrauch_ist=(), vorlaeufig=False,
                 pv_eigen=(), eigen_name="PV eigenes Modell"):
    """Ein Tag in kW (links) und Rp./kWh (rechts).
    pv = [(minute, minuten, kw50, kw10, kw90)] Prognose mit Bandbreite; gemessen/verbrauch = [(minute, kw)];
    verbrauch = Prognose (gestrichelt), verbrauch_ist = gemessen (durchgezogen);
    preis = [(minute, rp)] als Treppe (vorlaeufig: angenommen wie heute, gestrichelt); fenster = [(von_minute, bis_minute)] als grüne Fläche; jetzt = Minute."""
    if not pv and not gemessen:
        return '<p class="muted">Für diesen Tag gibt es noch keine Prognose.</p>'
    kw_max = max([p[4] for p in pv] + [w for _, w in gemessen] + [w for _, w in verbrauch] + [w for _, w in verbrauch_ist]
                 + [w for _, w in pv_eigen] + [0.5])
    ticks = _ticks(kw_max * 1.08)
    hi = ticks[-1]
    rp_max = max([w for _, w in preis] + [1])
    rticks = _ticks(rp_max * 1.08)
    rhi = rticks[-1]
    links, rechts, unten, oben, breite = 52, 52 if preis else 14, 26, 24, 1000
    pw, ph = breite - links - rechts, hoehe - unten - oben
    x = lambda m: links + m / 1440 * pw
    y = lambda v: oben + ph - v / hi * ph
    yr = lambda v: oben + ph - v / rhi * ph
    fokus = jetzt if jetzt is not None else (min(a for a, _ in fenster) if fenster else 0)   # jetzt, sonst das Ladefenster
    t = [f'<svg class="chart"{_fokus(fokus, links, pw, breite)} viewBox="0 0 {breite} {hoehe}" role="img" aria-label="PV-Prognose" style="width:100%;min-width:560px;height:auto">']
    for a, b in fenster:
        t.append(f'<rect x="{x(a):.1f}" y="{oben}" width="{x(b) - x(a):.1f}" height="{ph}" fill="{FARBEN["rueck"]}" opacity="0.12"/>')
    for v in ticks:
        t.append(f'<line x1="{links}" x2="{breite - rechts}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                 f'<text x="{links - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="ax">{_zahl(v, 1 if hi < 5 else 0)}</text>')
    if preis:
        for v in rticks:
            t.append(f'<text x="{breite - rechts + 8}" y="{yr(v) + 4:.1f}" class="ax">{_zahl(v)}</text>')
    t.append(f'<text x="{links - 8}" y="11" text-anchor="end" class="ax" style="font-size:10px">kW</text>')
    if preis:
        t.append(f'<text x="{breite - rechts + 8}" y="11" class="ax" style="font-size:10px">Rp./kWh</text>')
    for h in range(0, 25, 3):
        t.append(f'<text x="{x(h * 60):.1f}" y="{hoehe - 8}" text-anchor="middle" class="ax">{h:02d}</text>')
    if pv:  # Bandbreite P10–P90 und Mittel als gestrichelte Linie (Wert gilt für die Periode, Punkt in der Mitte)
        mitte = [(m + d / 2, k50, k10, k90) for m, d, k50, k10, k90 in pv]
        oben_ = " ".join(f"{x(m):.1f},{y(k90):.1f}" for m, _, _, k90 in mitte)
        unten_ = " ".join(f"{x(m):.1f},{y(k10):.1f}" for m, _, k10, _ in reversed(mitte))
        t.append(f'<polygon points="{oben_} {unten_}" fill="{FARBEN["solar"]}" opacity="0.18"/>')
        t.append(f'<polyline points="{" ".join(f"{x(m):.1f},{y(k):.1f}" for m, k, _, _ in mitte)}" fill="none" '
                 f'stroke="{FARBEN["solar"]}" stroke-width="2" stroke-dasharray="6 4"/>')
    if pv_eigen:   # eigenes Modell: gepunktet
        t.append(f'<polyline points="{" ".join(f"{x(m + 7.5):.1f},{y(k):.1f}" for m, k in pv_eigen)}" fill="none" '
                 f'stroke="{FARBEN["solar"]}" stroke-width="2" stroke-dasharray="1.5 3.5" stroke-linecap="round"/>')
    if verbrauch:
        t.append(f'<polyline points="{" ".join(f"{x(m + 7.5):.1f},{y(k):.1f}" for m, k in verbrauch)}" fill="none" '
                 f'stroke="{FARBEN["netz"]}" stroke-width="1.8" stroke-dasharray="6 4" opacity="0.9"/>')
    if verbrauch_ist:
        t.append(f'<polyline points="{" ".join(f"{x(m + 7.5):.1f},{y(k):.1f}" for m, k in verbrauch_ist)}" fill="none" '
                 f'stroke="{FARBEN["netz"]}" stroke-width="2.4" stroke-linejoin="round"/>')
    if gemessen:
        t.append(f'<polyline points="{" ".join(f"{x(m + 7.5):.1f},{y(k):.1f}" for m, k in gemessen)}" fill="none" '
                 f'stroke="{FARBEN["solar"]}" stroke-width="2.4" stroke-linejoin="round"/>')
    if preis:
        d = ""
        for i, (m, v) in enumerate(preis):
            m2 = preis[i + 1][0] if i + 1 < len(preis) else m + 15
            d += (f"M{x(m):.1f},{yr(v):.1f}" if i == 0 else f" V{yr(v):.1f}") + f" H{x(m2):.1f}"
        t.append(f'<path d="{d}" fill="none" stroke="{FARBEN["uebrige"]}" stroke-width="1.6" stroke-linejoin="round"'
                 + (' stroke-dasharray="6 4" opacity="0.8"' if vorlaeufig else "") + "/>")
    if jetzt is not None:
        t.append(f'<line x1="{x(jetzt):.1f}" x2="{x(jetzt):.1f}" y1="{oben}" y2="{oben + ph}" stroke="#16201C" stroke-width="1" stroke-dasharray="2 3"/>')
    # Tooltip pro Viertelstunde mit allen Werten
    pvq = {}
    for m, d, k50, k10, k90 in pv:
        for q in range(int(m), int(m + d), 15):
            pvq[q] = (k50, k10, k90)
    gq, vq, viq, pq, eq = dict(gemessen), dict(verbrauch), dict(verbrauch_ist), {}, dict(pv_eigen)
    for i, (m, v) in enumerate(preis):
        m2 = preis[i + 1][0] if i + 1 < len(preis) else m + 15
        for q in range(int(m), int(m2), 15):
            pq[q] = v
    for q in range(0, 1440, 15):
        zeilen = [f"{q // 60:02d}:{q % 60:02d}"]
        if q in pvq:
            k50, k10, k90 = pvq[q]
            zeilen.append(f"Prognose: {_zahl(k50, 2)} kW ({_zahl(k10, 2)}–{_zahl(k90, 2)})")
        if q in gq:
            zeilen.append(f"PV gemessen: {_zahl(gq[q], 2)} kW")
        if q in eq:
            zeilen.append(f"{eigen_name}: {_zahl(eq[q], 2)} kW")
        if q in vq:
            zeilen.append(f"Verbrauch Prognose: {_zahl(vq[q], 2)} kW")
        if q in viq:
            zeilen.append(f"Verbrauch gemessen: {_zahl(viq[q], 2)} kW")
        if q in pq:
            zeilen.append(f"Endpreis{' vorläufig (wie heute)' if vorlaeufig else ''}: {_zahl(pq[q], 1)} Rp./kWh")
        if len(zeilen) > 1:
            t.append(f'<rect class="hit" x="{x(q):.1f}" y="{oben}" width="{x(q + 15) - x(q):.1f}" height="{ph}" data-tip="{escape(chr(10).join(zeilen))}"/>')
    t.append("</svg>")
    lg = [(FARBEN["solar"], "PV-Prognose Solcast (Band 10–90 %)" if pv_eigen else "PV-Prognose (Band 10–90 %)", "dash")] if pv else []
    lg += [(FARBEN["solar"], eigen_name, "punkt")] if pv_eigen else []
    lg += [(FARBEN["solar"], "PV gemessen", "")] if gemessen else []
    lg += [(FARBEN["netz"], "Verbrauch Prognose (inkl. Wärmepumpen)", "dash")] if verbrauch else []
    lg += [(FARBEN["netz"], "Verbrauch gemessen", "")] if verbrauch_ist else []
    lg += [(FARBEN["uebrige"], "Endpreis vorläufig – wie heute, bis Primeo publiziert (rechts)" if vorlaeufig
            else "Endpreis dynamisch inkl. Konzession und MWST (rechts)", "dash" if vorlaeufig else "")] if preis else []
    lg += [(FARBEN["rueck"], "Günstig aus dem Netz laden", "flaeche")] if fenster else []
    legende = "".join(
        f'<span class="lg"><i style="background:{f};{"opacity:.35;" if art == "flaeche" else ""}'
        f'{"background:repeating-linear-gradient(90deg," + f + " 0 4px,transparent 4px 6px);" if art == "dash" else ""}'
        f'{"background:repeating-linear-gradient(90deg," + f + " 0 2px,transparent 2px 5px);" if art == "punkt" else ""}"></i>{escape(n)}</span>'
        for f, n, art in lg)
    return f'<div class="legende">{legende}</div><div class="scroll">{"".join(t)}</div>'


def batterie_tag(plan=(), soc_ist=(), ziel=(), kapazitaet=25.0, hoehe=240, jetzt=None, ist_kw=(), grenze_kw=5.0):
    """Batterie über einen Tag. Links kW: geplantes Laden (+) / Entladen (−) schraffiert, tatsächliches ausgefüllt.
    Rechts %: SOC geplant gestrichelt, tatsächlich durchgezogen, Ziel-SOC (Backup) als Treppe.
    plan = [(minute, soc_vorher, soc_nachher, netz_kwh)]; soc_ist = [(minute, %)]; ziel = [(von, bis, %)];
    ist_kw = [(minute, kW)] aus dem gemessenen Ladestand. Die kW-Achse geht bis ±grenze_kw, damit das Entladen sichtbar
    bleibt; grössere Balken (Netzladung nachts) werden abgeschnitten, mit zwei Strichen markiert und beschriftet."""
    if not plan and not soc_ist:
        return '<p class="muted">Für diesen Tag gibt es keinen Batterieplan und keine gemessenen Werte.</p>'
    kw = [(m, (b - a) / 100 * kapazitaet * 4, n * 4) for m, a, b, n in plan]
    top = float(grenze_kw)
    bot = -top
    ticks = [0.0, top / 2, top]
    links, rechts, unten, oben, breite = 52, 52, 40, 24, 1000
    pw, ph = breite - links - rechts, hoehe - unten - oben
    x = lambda m: links + m / 1440 * pw
    y = lambda v: oben + (top - v) / (top - bot) * ph
    yr = lambda v: oben + ph - v / 100 * ph
    fokus = jetzt if jetzt is not None else (plan[0][0] if plan else 0)
    t = [f'<svg class="chart"{_fokus(fokus, links, pw, breite)} viewBox="0 0 {breite} {hoehe}" role="img" aria-label="Batterie" style="width:100%;min-width:560px;height:auto">']
    t.append("<defs>" + "".join(
        f'<pattern id="bs-{n}" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="5" height="5" fill="{f}" opacity="0.12"/><line x1="0" y1="0" x2="0" y2="5" stroke="{f}" stroke-width="2"/></pattern>'
        for n, f in (("pv", FARBEN["rueck"]), ("netz", FARBEN["netz"]), ("ent", FARBEN["uebrige"]))) + "</defs>")
    werte = list(ticks) + ([-v for v in ticks[1:]] if bot < 0 else [])
    for v in sorted(werte):
        t.append(f'<line x1="{links}" x2="{breite - rechts}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                 f'<text x="{links - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="ax">{_zahl(v, 0 if float(v).is_integer() else 1)}</text>')
    for v in (0, 25, 50, 75, 100):
        t.append(f'<text x="{breite - rechts + 8}" y="{yr(v) + 4:.1f}" class="ax">{v}</text>')
    t.append(f'<text x="{links - 8}" y="11" text-anchor="end" class="ax" style="font-size:10px">kW</text>'
             f'<text x="{breite - rechts + 8}" y="11" class="ax" style="font-size:10px">SOC %</text>')
    for h in range(0, 25, 3):
        t.append(f'<text x="{x(h * 60):.1f}" y="{hoehe - 8}" text-anchor="middle" class="ax">{h:02d}</text>')
    w = x(15) - x(0)

    gekappt = []   # (minute, wert) abgeschnittener Balken – für Bruchstriche und Beschriftung

    def balken(m, v, fill, rand, breite_anteil=1.0, versatz=0.0):
        x0 = x(m) + w * versatz + 0.5
        if abs(v) > top:
            gekappt.append((m, v))
            v = top if v > 0 else -top
        y0, y1 = (y(v), y(0)) if v >= 0 else (y(0), y(v))
        t.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w * breite_anteil - 1:.1f}" height="{max(y1 - y0, 0):.1f}" fill="{fill}"'
                 + (f' stroke="{rand}" stroke-width="0.6"' if rand else "") + "/>")
    for m, k, n in kw:   # geplant: schraffiert (Laden aus PV grün, aus dem Netz blau, Entladen rot)
        if k >= 0:
            balken(m, k, "url(#bs-pv)", FARBEN["rueck"])
            if n > 0.01:
                balken(m, min(n, k) if k > 0 else n, "url(#bs-netz)", FARBEN["netz"])
        else:
            balken(m, k, "url(#bs-ent)", FARBEN["uebrige"])
    for m, k in ist_kw:  # tatsächlich: ausgefüllt, schmaler in der Mitte, damit die Planung sichtbar bleibt
        if abs(k) > 0.02:
            balken(m, k, FARBEN["rueck"] if k > 0 else FARBEN["uebrige"], "", 0.5, 0.25)
    t.append(f'<line x1="{links}" x2="{breite - rechts}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#8A948E" stroke-width="1"/>')
    if gekappt:   # Bruchstriche in jedem abgeschnittenen Balken, Zahl einmal pro zusammenhängender Gruppe (grösster Wert)
        for m in sorted({m for m, _ in gekappt}):
            for dy in (0, 5):
                yy = y(top * 0.82) + dy if any(v > 0 for mm, v in gekappt if mm == m) else y(-top * 0.82) - dy
                t.append(f'<line x1="{x(m) - 0.5:.1f}" x2="{x(m) + w + 0.5:.1f}" y1="{yy + 2:.1f}" y2="{yy - 2:.1f}" stroke="var(--card, #fff)" stroke-width="2.2"/>')
        gruppen, akt = [], []
        for m, v in sorted(gekappt):
            if akt and m - akt[-1][0] > 15:
                gruppen.append(akt)
                akt = []
            akt.append((m, v))
        gruppen.append(akt)
        for g in gruppen:
            gross = max(g, key=lambda p: abs(p[1]))
            mitte = (g[0][0] + g[-1][0] + 15) / 2
            ytxt = oben - 4 if gross[1] > 0 else oben + ph + 12
            t.append(f'<text x="{x(mitte):.1f}" y="{ytxt:.1f}" text-anchor="middle" class="ax" style="font-size:11px">'
                     f'{"bis " if len({round(abs(v), 1) for _, v in g}) > 1 else ""}{_zahl(abs(gross[1]), 1)} kW</text>')
    if ziel:
        d = ""
        for i, (a, b, v) in enumerate(ziel):
            d += (f"M{x(a):.1f},{yr(v):.1f}" if i == 0 or ziel[i - 1][1] != a else f" V{yr(v):.1f}") + f" H{x(b):.1f}"
        t.append(f'<path d="{d}" fill="none" stroke="#16201C" stroke-width="1.4" opacity="0.7"/>')
    if plan:   # SOC geplant gestrichelt (Lücken im Verlauf nicht verbinden)
        stuecke, akt = [], []
        for i, (m, a, b, _) in enumerate(plan):
            if not akt or plan[i - 1][0] + 15 != m:
                if akt:
                    stuecke.append(akt)
                akt = [(m, a)]
            akt.append((m + 15, b))
        stuecke.append(akt)
        for s in stuecke:
            t.append(f'<polyline points="{" ".join(f"{x(m):.1f},{yr(v):.1f}" for m, v in s)}" fill="none" '
                     f'stroke="{FARBEN["solar"]}" stroke-width="2" stroke-dasharray="6 4"/>')
    if soc_ist:
        t.append(f'<polyline points="{" ".join(f"{x(m):.1f},{yr(v):.1f}" for m, v in soc_ist)}" fill="none" '
                 f'stroke="{FARBEN["solar"]}" stroke-width="2.4" stroke-linejoin="round"/>')
    if jetzt is not None:
        t.append(f'<line x1="{x(jetzt):.1f}" x2="{x(jetzt):.1f}" y1="{oben}" y2="{oben + ph}" stroke="#16201C" stroke-width="1" stroke-dasharray="2 3"/>')
    zq = {}
    for a, b, v in ziel:
        for q in range(int(a) // 15 * 15, int(b), 15):
            zq[q] = v
    pq = {m: (a, b, k, n) for (m, a, b, _), (_, k, n) in zip(plan, kw)}
    iq, kq = {}, dict(ist_kw)
    for m, v in soc_ist:
        iq[int(m) // 15 * 15] = v
    for q in range(0, 1440, 15):
        zeilen = [f"{q // 60:02d}:{q % 60:02d}"]
        if q in pq:
            a, b, k, n = pq[q]
            zeilen.append(("Geplant laden" if k >= 0 else "Geplant entladen") + f": {_zahl(abs(k), 2)} kW" + (f" (davon Netz {_zahl(n, 2)} kW)" if n > 0.01 else ""))
        if q in kq:
            zeilen.append(("Tatsächlich geladen" if kq[q] >= 0 else "Tatsächlich entladen") + f": {_zahl(abs(kq[q]), 2)} kW")
        if q in pq:
            zeilen.append(f"SOC geplant: {_zahl(pq[q][1])} %")
        if q in iq:
            zeilen.append(f"SOC tatsächlich: {_zahl(iq[q])} %")
        if q in zq and zq[q] is not None:
            zeilen.append(f"Ziel-SOC (Backup): {zq[q]} %")
        if len(zeilen) > 1:
            t.append(f'<rect class="hit" x="{x(q):.1f}" y="{oben}" width="{x(q + 15) - x(q):.1f}" height="{ph}" data-tip="{escape(chr(10).join(zeilen))}"/>')
    t.append("</svg>")
    schraffur = "background:repeating-linear-gradient(45deg,{f} 0 2px,transparent 2px 4px);border:1px solid {f};"
    lg = [(FARBEN["rueck"], "Laden geplant", "schraffur")] if any(k > 0 for _, k, _ in kw) else []
    lg += [(FARBEN["netz"], "davon aus dem Netz", "schraffur")] if any(n > 0.01 for _, _, n in kw) else []
    lg += [(FARBEN["uebrige"], "Entladen geplant", "schraffur")] if any(k < 0 for _, k, _ in kw) else []
    lg += [(FARBEN["rueck"], "Geladen tatsächlich", "")] if any(k > 0.02 for _, k in ist_kw) else []
    lg += [(FARBEN["uebrige"], "Entladen tatsächlich", "")] if any(k < -0.02 for _, k in ist_kw) else []
    lg += [(FARBEN["solar"], "SOC geplant (rechts)", "dash")] if plan else []
    lg += [(FARBEN["solar"], "SOC tatsächlich (rechts)", "")] if soc_ist else []
    lg += [("#16201C", "Ziel-SOC Backup (rechts)", "")] if ziel else []
    legende = "".join(
        f'<span class="lg"><i style="background:{f};'
        + ("background:repeating-linear-gradient(90deg," + f + " 0 4px,transparent 4px 6px);" if art == "dash" else "")
        + (schraffur.format(f=f) if art == "schraffur" else "")
        + f'"></i>{escape(n)}</span>'
        for f, n, art in lg)
    return f'<div class="legende">{legende}</div><div class="scroll">{"".join(t)}</div>'


def streu_temperatur(punkte, kurve, hoehe=240, farbe=None):
    """Tagesverbrauch über Tagesmittel aussen: punkte = [(°C, kWh, tip)], kurve = [(°C, kWh)] (Modell als Linie)."""
    if not punkte:
        return ""
    farbe = farbe or FARBEN["netz"]
    ts = [p[0] for p in punkte] + [k[0] for k in kurve]
    t_lo, t_hi = min(ts) - 1, max(ts) + 1
    ticks = _ticks(max([p[1] for p in punkte] + [k[1] for k in kurve] + [1]) * 1.08)
    hi = ticks[-1]
    links, rechts, unten, oben, breite = 52, 16, 30, 16, 1000
    pw, ph = breite - links - rechts, hoehe - unten - oben
    x = lambda v: links + (v - t_lo) / (t_hi - t_lo) * pw
    y = lambda v: oben + ph - v / hi * ph
    t = [f'<svg class="chart" viewBox="0 0 {breite} {hoehe}" role="img" aria-label="Verbrauch nach Temperatur" style="width:100%;min-width:480px;height:auto">']
    for v in ticks:
        t.append(f'<line x1="{links}" x2="{breite - rechts}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                 f'<text x="{links - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="ax">{_zahl(v)}</text>')
    schritt = 5 if t_hi - t_lo > 12 else 2
    g = int(t_lo // schritt * schritt)
    while g <= t_hi:
        if g >= t_lo:
            t.append(f'<text x="{x(g):.1f}" y="{hoehe - 10}" text-anchor="middle" class="ax">{g} °C</text>')
        g += schritt
    t.append(f'<text x="{links - 8}" y="10" text-anchor="end" class="ax" style="font-size:10px">kWh/Tag</text>')
    for tc, k, tip in punkte:
        t.append(f'<circle cx="{x(tc):.1f}" cy="{y(k):.1f}" r="4" fill="{farbe}" opacity="0.6"><title>{escape(tip)}</title></circle>')
    if kurve:
        t.append(f'<polyline points="{" ".join(f"{x(a):.1f},{y(b):.1f}" for a, b in kurve)}" fill="none" stroke="#16201C" stroke-width="1.6"/>')
    t.append("</svg>")
    return (f'<div class="legende"><span class="lg"><i style="background:{farbe}"></i>gemessener Tag</span>'
            f'<span class="lg"><i style="background:#16201C"></i>Modell (Gerade)</span></div><div class="scroll">{"".join(t)}</div>')


def wasserfall(schritte, einheit="Fr.", hoehe=240):
    """Wasserfall: schritte = [(beschriftung, wert, art)] mit art «summe» (Balken ab 0) oder «delta» (schwebend).
    Zunahmen rot (kostet mehr), Abnahmen grün (spart), Summen grau."""
    if not schritte:
        return ""
    stand, balken = 0.0, []
    for name, v, art in schritte:
        if art == "summe":
            balken.append((name, 0.0, v, art, v))
            stand = v
        else:
            balken.append((name, stand, stand + v, art, v))
            stand += v
    lo = min([0.0] + [min(a, b) for _, a, b, _, _ in balken])
    hi = max([0.01] + [max(a, b) for _, a, b, _, _ in balken])
    ticks = _ticks(max(hi, -lo) * 1.1)
    top = ticks[-1]
    bot = -ticks[next(i for i, t in enumerate(ticks) if t >= -lo)] if lo < 0 else 0.0
    links, rechts, unten, oben, breite = 56, 16, 30, 22, 1000
    pw, ph = breite - links - rechts, hoehe - unten - oben
    y = lambda v: oben + (top - v) / (top - bot) * ph
    n = len(balken)
    w = pw / n
    t = [f'<svg class="chart" viewBox="0 0 {breite} {hoehe}" role="img" aria-label="Wasserfall in {einheit}" style="width:100%;min-width:480px;height:auto">']
    werte = sorted(set([v for v in ticks] + ([-v for v in ticks if v <= -bot] if bot < 0 else [])))
    for v in werte:
        t.append(f'<line x1="{links}" x2="{breite - rechts}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                 f'<text x="{links - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="ax">{_zahl(v, 2 if top < 2 else 1 if top < 20 else 0)}</text>')
    t.append(f'<text x="{links - 8}" y="12" text-anchor="end" class="ax" style="font-size:10px">{escape(einheit)}</text>')
    for i, (name, a, b, art, v) in enumerate(balken):
        x0 = links + i * w + w * 0.18
        farbe = "#8A948E" if art == "summe" else ("#C0504D" if v > 0 else FARBEN["rueck"])
        y0, y1 = min(y(a), y(b)), max(y(a), y(b))
        t.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w * 0.64:.1f}" height="{max(y1 - y0, 1):.1f}" fill="{farbe}" rx="3">'
                 f'<title>{escape(name)}: {"" if art == "summe" else ("+" if v > 0 else "−")}{_zahl(abs(v), 2)} {escape(einheit)}</title></rect>')
        lab = f'{"" if art == "summe" else ("+" if v > 0 else "−")}{_zahl(abs(v), 2)}'
        t.append(f'<text x="{x0 + w * 0.32:.1f}" y="{y0 - 5:.1f}" text-anchor="middle" class="ax" style="font-size:12px">{lab}</text>')
        t.append(f'<text x="{x0 + w * 0.32:.1f}" y="{hoehe - 10}" text-anchor="middle" class="ax">{escape(name)}</text>')
        if i + 1 < n:
            t.append(f'<line x1="{x0 + w * 0.64:.1f}" x2="{x0 + w:.1f}" y1="{y(b):.1f}" y2="{y(b):.1f}" stroke="#8A948E" stroke-dasharray="3 3"/>')
    t.append(f'<line x1="{links}" x2="{breite - rechts}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#8A948E" stroke-width="1"/>')
    t.append("</svg>")
    return f'<div class="scroll">{"".join(t)}</div>'
