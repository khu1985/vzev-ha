# Changelog

## 0.28.1

- PV-Anlage: Nach dem Speichern ruft die App die eigene Prognose sicher mit den neuen Werten ab; Hinweis «noch keine Dachflächen gespeichert» statt «keine Dachflächen eingetragen».

## 0.28.0

- Eigene PV-Prognose: Dachflächen mit kWp, Neigung und Ausrichtung eintragen (Karte «PV-Anlage und eigenes Modell» auf der Seite «Prognose»). Die App holt stündlich die Einstrahlungsvorhersage von Open-Meteo für jede Fläche (Viertelstunden, Standort aus Home Assistant) und rechnet daraus die Leistung – mit Verlusten, Temperatur und Grenze des Wechselrichters. Im Diagramm gepunktet neben Solcast.
- Kalibrierung: Faktor gemessen ÷ Prognose vom Vortag der letzten 30 Tage (ab 5 Tagen), für Solcast und das eigene Modell getrennt, abschaltbar.
- Wahl der Quelle für Batterieplan und Kennzahlen: Solcast, eigenes Modell (alle Flächen) oder Mittel aus beiden. Das eigene Modell rechnet immer mit allen Flächen und wird in der Trefferquote gegen Solcast verglichen.
- Trefferquote PV mit dem eigenen Modell als zusätzliche Spalte und den Kalibrierfaktoren.

## 0.27.6

- Verbrauchsmodell: Die Karte zeigt, ob die Wetterprognose ankommt (Anzahl Werte und bis wann) oder warum nicht (z. B. «liefert keine Vorhersage – es braucht eine Wetter-Entität weather.…», Entität gibt es nicht, HTTP-Fehler), und nennt die vorhandenen weather.…-Entitäten. Das Feld «Wetterprognose» schlägt sie zur Auswahl vor. Nach dem Speichern wird sofort neu abgerufen.

## 0.27.5

- Prognose: Gemessene PV und gemessener Verbrauch ohne Zickzack – eine spätere Ablesung in derselben Viertelstunde (z. B. nach einem Neustart der App beim Update) überschreibt den Stand vom Beginn der Viertelstunde nicht mehr; sonst bekam eine Viertelstunde fast nichts und die davor das Doppelte (Einbruch um 12 Uhr). Für die Anzeige werden die gemessenen Linien zudem über drei Viertelstunden geglättet (gleicht auch die grobe Zählerauflösung aus); Tagessummen bleiben gleich.
- Prognose für morgen: Solange Primeo die Preise noch nicht publiziert hat, erscheint der vorläufige Preis (wie heute) gestrichelt – genau der, mit dem der Batterieplan rechnet.

## 0.27.4

- Verbrauchsmodell: Feld «Sommerbetrieb ab» nur noch für die Heizung; Warmwasser (Name mit «Warm», «Boiler» oder «WW») läuft immer, ein früher gespeicherter Wert wird ignoriert.

## 0.27.3

- Diagramm «Batterie»: kW-Achse bis ±5 kW; grössere Balken mit Doppelstrich unterbrochen und mit dem tatsächlichen Wert beschriftet.
- Verbrauchsmodell: Zeitraum fürs Haushaltsprofil einstellbar («Haushaltsprofil aus … bis …»), z. B. ein typischer Monat ohne Ferien; leer = letzte 4 Wochen. Der Tagesverlauf der Wärmepumpen kommt weiterhin aus den letzten 2 Wochen.
- Neue Karte «Trefferquote Haushalt» analog zu den Wärmepumpen: Prognose vom Vortag gegenüber gemessen (1. OG + 2. OG + Allgemein ohne Ladestation und Wärmepumpen), mit Abweichung getrennt nach Werktag und Wochenende.

## 0.27.2

- Die Auswertung «mit gegen ohne Steuerung» ist ganz entfernt. Neu liegt eine Grundlage für den Tarifvergleich «dynamisch gegen HT/NT» bereit (tatsächlicher Netzbezug zu beiden Tarifen bewertet), vorerst ohne Anzeige – für die spätere Auswertung und Abrechnung.
- Prognose, Diagramm «Batterie»: kW-Achse fest bis ±10 kW, damit das Entladen gut sichtbar ist. Grössere Balken (Netzladung nachts) werden bei 10 kW abgeschnitten, mit zwei Strichen markiert und mit dem tatsächlichen Wert beschriftet.

## 0.27.1

- Batterie: Karte «Was bringt die Steuerung?» wieder entfernt – die Auswertung der Steuerung kommt später in Auswertung und Abrechnung. Die Berechnung (batteriebilanz.py) bleibt dafür erhalten.

## 0.27.0

- Batterie: Neue Karte «Was bringt die Steuerung?» – Wasserfall in Franken für gestern und heute (ohne Steuerung → Netzladung → Netzbezug Haus → Verschleiss → Restwert Batterie → mit Steuerung) und eine Tabelle mit der Ersparnis der letzten 14 Tage. Verglichen wird mit normalem Eigenverbrauch bei gleichem Verbrauch, gleicher PV und gleichem Ladestand um Mitternacht, aus den Tageszählern des Wechselrichters und den dynamischen Endpreisen.

## 0.26.1

- Verbrauchsmodell: Sommerbetrieb je Wärmepumpe einstellbar («… Sommerbetrieb ab … °C»). Liegt das Tagesmittel darüber, rechnet das Modell mit 0 kWh, und diese Tage zählen beim Lernen der Geraden nicht mit. Leer = läuft immer (z. B. Warmwasser).
- Trefferquote Wärmepumpen: Alle Tage der Langzeit-Statistik einzeln – Streudiagramm Tagesverbrauch über Aussentemperatur mit der Modellkurve und Liste mit Datum, Temperatur, gemessen, Modell und Differenz (nach Temperatur sortiert, aufklappbar).

## 0.26.0

- Prognose: Oben zusätzlich der prognostizierte Verbrauch für heute und morgen – Haus, jede Wärmepumpe (z. B. Heizung, Warmwasser) und gesamt, mit der erwarteten Aussentemperatur.
- Prognose: Neue Karte «Trefferquote Wärmepumpen» analog zur PV – Prognose vom Vortag gegenüber gemessen, je Wärmepumpe, mit vorhergesagter und gemessener Aussentemperatur. «Modell mit gemessener Temperatur» trennt den Fehler der Wetterprognose vom Fehler des Modells.
- Dazu je Wärmepumpe eine Auswertung der ganzen Langzeit-Statistik nach Temperaturbereich (gemessen gegenüber Modell) und ein Vergleich der Geraden mit einer gekrümmten Kurve – zeigt, ob der Verbrauch bei Kälte stärker als linear steigt.

## 0.25.5

- Batteriesteuerung: Nachtruhe von 23:00 bis 07:00 – der Plan wird zu Beginn einmal berechnet und gilt dann unverändert (auch nach einem Neustart der App). Neu gerechnet wird in der Nacht nur, wenn die Einstellungen geändert werden. Zeiten unter «Einstellungen Batteriesteuerung» änderbar, leer = aus.

## 0.25.4

- Prognose, Diagramm «Batterie»: Geplantes Laden und Entladen ist schraffiert, was tatsächlich geladen oder entladen wurde (aus dem gemessenen Ladestand) ausgefüllt. Der Ladestand ist geplant gestrichelt und tatsächlich durchgezogen – jetzt über den ganzen Tag: Die App merkt sich den Plan jeder Viertelstunde, so bleibt auch für Vergangenes sichtbar, was geplant war.

## 0.25.3

- Batteriesteuerung: Der Ziel-SOC (Backup) wechselt neu 1 Minute statt 5 Minuten vor einem neuen Abschnitt; der Sensor wird dafür um :14, :29, :44 und :59 geschrieben.

## 0.25.2

- Batteriesteuerung: Sind die Preise für morgen noch nicht publiziert, plant die App bis Ende morgen mit den heutigen Preisen zur gleichen Uhrzeit und aktualisiert den Plan, sobald Primeo die echten Preise gegen 18 Uhr liefert. So bricht der Plan nicht mehr um Mitternacht ab und bewertet den Rest in der Batterie richtig. Angenommene Abschnitte sind in der Tabelle mit * markiert.
- Der Solarüberlauf wird nur bis zum nächsten Vollladen durch die Sonne geprüft – so greift «vor der Sonne entladen» auch, wenn die Batterie an einem trüben Folgetag leer wird.

## 0.25.1

- Batteriesteuerung: Der Ziel-SOC (Backup) wechselt 5 Minuten vor jedem neuen Abschnitt; der Sensor wird dafür zusätzlich um :10, :25, :40 und :55 geschrieben. So stellt der träge Wechselrichter rechtzeitig um und bezieht im teuren Fenster keinen Netzstrom mehr.
- Batteriesteuerung: Würde die Sonne die Batterie später ohnehin über voll laden, entlädt der Plan davor, auch bei Preisen unter der Schwelle – das kostet nur die entgangene Rücklieferung (Rücklieferpreis ÷ Wirkungsgrad + Verschleiss). Bisher hielt er z. B. morgens bei 99 % und bezog Netzstrom zu 32.6 Rp.

## 0.25.0

- Prognose: Der vorhergesagte Gesamtverbrauch (inkl. Wärmepumpen, ohne Ladestation) ist gestrichelt, der gemessene Verbrauch durchgezogen – so sieht man im Lauf des Tages, wie gut die Prognose trifft.
- Prognose: Neues zweites Diagramm «Batterie» darunter – geplantes Laden (aus PV und aus dem Netz) und Entladen in kW pro Viertelstunde, Ladestand geplant und gemessen sowie der Ziel-SOC, den der Sensor als Backup-SOC setzt.

## 0.24.3

- Primeo-Tarife 2027 korrigiert: Die Konzessionsabgabe Region Basel (4.1 %) gilt laut Preisblatt nur auf die Netznutzung (ohne SDL) und die Messung, nicht auf Energie und Bundesabgaben. Richtig sind Netzstrom HT 0.338546 und NT 0.272706 CHF/kWh (bisher 0.346036 / 0.279642); der Grundpreis pro Zähler bleibt 8.25. Die Seite «Tarife» bietet die Korrektur mit einem Knopf an, wenn noch die alten Werte eingetragen sind. Die dynamischen Preise rechnete die App schon richtig.

## 0.24.2

- Batteriesteuerung: nach Mitternacht nicht mehr billig entladen. Bis 18 Uhr kennt die App nur die Preise bis Mitternacht; was dann in der Batterie wäre, hat sie als «übrig» auf die günstigen Morgenstunden verteilt (z. B. ab 06:15 zu 9.6 Rp.). Energie am Ende des Plans dient jetzt dem nächsten Tag – entladen wird auch mit ihr nur, wo der Preis über Ladepreis ÷ Wirkungsgrad + Verschleiss liegt.

## 0.24.1

- Batteriesteuerung: Jeder Abschnitt im Plan zeigt den Ziel-SOC (Backup-SOC), den der Sensor dann setzt – auch als Attribut `plan` am Sensor.

## 0.24.0

- Batteriesteuerung, neues Ladeziel «sicher» (Standard): In der günstigsten Nachtphase lädt die App so weit auf, dass die Sonne die Batterie tagsüber gerade noch ganz füllt – kein Solarstrom wird verdrängt, und der Rest bleibt als Puffer, falls mehr verbraucht wird oder weniger Sonne kommt als prognostiziert. Aufgefüllt wird nur in den günstigsten Viertelstunden (höchstens 1 Rp. über dem Tiefstpreis). «knapp» lädt wie bisher nur den berechneten Bedarf; einstellbar unter «Einstellungen Batteriesteuerung».

## 0.23.4

- Batteriesteuerung lädt am Anfang der günstigen Phase statt an ihrem Ende: Bei gleichem Preis die erste Viertelstunde der letzten günstigen Phase vor dem Bedarf. Bleibt etwas liegen (Ablesung verspätet, Wechselrichter lädt langsamer), folgen noch günstige Viertelstunden zum Nachladen.
- Die Sensoren (Backup-SOC, Ladefenster) werden kurz nach jeder Viertelstunde geschrieben, nicht mehr im 15-Minuten-Takt ab dem Start der App – der Ladebefehl kam bisher bis zu 15 Minuten zu spät.

## 0.23.3

- Batteriesteuerung: Bilanz bis zum Ende des Plans – Fehlbedarf (Verbrauch, den die Sonne nicht deckt), davon über der Lohn-Schwelle, Solarüberschuss, Energie in der Batterie, geplante Netzladung, Preisspanne. So ist nachvollziehbar, warum die App wie viel lädt.

## 0.23.2

- Dynamische Strompreise: neues Antwortformat der Primeo-Schnittstelle ab 2027 (Merkblatt «Primeo Dynamisch», api/v2). Pro Tariftyp kommt jetzt ein Objekt mit Grundpreis («base», CHF/Monat) und Preis pro kWh («energy») statt einer Liste – die App las dadurch ab dem 2. Januar 0 Viertelstunden. Das alte Format wird weiterhin gelesen.

## 0.23.1

- Verbrauchsmodell: «Noch nicht aktiv» nennt jetzt immer den Grund (Entität fehlt, Statistik nicht abrufbar, zu wenig Tage, Tagesprofil fehlt, keine Temperatur für heute) und meldet, wenn die Wetterprognose nicht abrufbar ist oder keine Wetter-Entität (weather.…) eingetragen ist.
- Ohne Messung und Vorhersage nimmt das Modell das letzte Tagesmittel aus der Statistik (höchstens 3 Tage alt), statt gar nicht zu rechnen – direkt nach dem Update hat der Datensammler noch keine Aussentemperatur gespeichert.

## 0.23.0

- Verbrauchsprognose mit Aussentemperatur: Statt des Durchschnitts der letzten 4 Wochen rechnet die App den Haushalt nach Tagesprofil (Werktag/Wochenende) und jede Wärmepumpe nach Heizgradtagen – gelernt aus der Langzeit-Statistik von Home Assistant, mit der Temperaturprognose für heute und morgen. Kalte Tage bekommen mehr Verbrauch, die Batteriesteuerung plant dann mehr Netzladung.
- Seite «Prognose», neuer Abschnitt «Verbrauchsmodell»: Entitäten für Aussentemperatur und Wetterprognose, gelerntes Modell je Wärmepumpe (z. B. «3.0 kWh/Tag + 1.8 kWh pro Grad unter 15 °C») mit Güte, erwartete Temperatur und Mengen für heute und morgen.
- Der Datensammler speichert die Aussentemperatur alle 15 Minuten mit.

## 0.22.3

- Ladefenster aus der Batteriesteuerung: Die Prognose (grüne Fläche und Karte «Günstig aus dem Netz laden») und die Sensoren `guenstig_laden` und `naechstes_ladefenster` zeigen nur noch die geplante Netzladung – so lange, wie die Batterie bei der eingestellten Ladeleistung braucht, in den günstigsten Viertelstunden, mit der Menge aus dem Netz. Bisher zählte jede Viertelstunde im untersten Viertel der Tagesspanne, was oft die halbe Nacht ergab. Ohne Ladestand der Batterie gilt weiterhin die grobe Regel.

## 0.22.2

- Batterie: zeigt neben der Empfehlung den Backup-SOC, der im Wechselrichter wirklich eingestellt ist (live aus Home Assistant), und meldet, wenn beide abweichen («läuft die Automation?»). Die Entität (Standard `number.solis_backup_soc`) ist in den Einstellungen der Batteriesteuerung änderbar.

## 0.22.1

- Strompreise überall als Endpreis: Die Preiskarte unter «Tarife» zeigt – wie Prognose und Batteriesteuerung – den Preis inkl. Konzessionsabgabe und MWST, wie er auf der Stromrechnung steht (bisher den Rohpreis der Schnittstelle). Legende und Tooltip im Prognose-Diagramm heissen «Endpreis».

## 0.22.0

- Batteriesteuerung für den dynamischen Tarif: Die App plant pro Viertelstunde «laden», «halten» oder «normal» und schreibt den passenden Backup-SOC als `sensor.vzev_batterie_backup_soc` nach Home Assistant. Eine einfache Automation übernimmt ihn in den Wechselrichter (Modus «Backup/Reserve»).
  - Geladen wird nur, wenn Ladepreis ÷ Wirkungsgrad + Verschleiss unter dem Preis liegt, den die Ladung später ersetzt; entladen nur, wenn Netzstrom teurer ist als die Batterie («halten» sonst).
  - Bewölkt: nachts bis zu 100 % laden, die Batterie für die teuersten Stunden aufsparen. Sonnig: nur nachladen, was die Sonne nicht liefert; Solarstrom vom Vortag über die Nacht halten statt ihn billig zu verbrauchen.
  - Seite «Batterie»: aktueller Backup-SOC mit Grund, Plan der nächsten Stunden, Einstellungen (Kapazität 25 kWh, Reserve 15 %, Ladeziel 100 %, Ladeleistung 5 kW, Verschleiss 5 Rp./kWh).
  - Ohne Plan (keine Preise oder Prognose, Ladestand älter als eine Stunde) steht der Sensor auf der Reserve – nie bleibt ein alter Ladebefehl stehen.

## 0.21.1

- Tagesdiagramme auf dem Handy (Prognose, dynamische Preise): zeigen beim Öffnen die aktuelle Uhrzeit – bei «Morgen» das erste Ladefenster – statt ans Ende des Tages zu springen. Bisher sah man morgens nur den Nachmittag, nicht das laufende Ladefenster.

## 0.21.0

- Primeo-Tarife 2027: Die Seite «Tarife» zeigt die Werte aus dem Preisblatt 2027 (Kundengruppe Basis, Primeo Standard, Region Basel, inkl. Konzessionsabgabe und MWST) und trägt sie mit «Übernehmen» ab 01.01.2027 ein: Netzstrom HT 0.346036, NT 0.279642 CHF/kWh, Grundpreis pro Zähler 8.25 CHF/Monat. Der Solarpreis wird unverändert fürs neue Jahr weitergeführt.
- Die Aufgabe «Tarife fürs neue Jahr eintragen» bleibt bis Ende Februar stehen, falls die Tarife über den Jahreswechsel noch fehlen (bisher verschwand sie am 1. Januar).

## 0.20.9

- Datensammler: eine Meldung pro Sensor, der länger keine Werte liefert («… seit über einer Stunde»), und eine, wenn er wieder Werte liefert. Bisher standen alle fehlenden Sensoren in einer Zeile – jede neue Kombination ergab eine eigene Meldung, und die Vorschläge zählten dieselben Sensoren mehrfach.
- Fahrzeugsensoren (Kia) werden erst nach 12 Stunden ohne Wert gemeldet: Sie kommen über die Cloud des Herstellers und sind oft stundenlang nicht abrufbar, wenn das Auto schläft; sie dienen nur der Anzeige.
- Übersicht rund dreimal schneller: Die Einstellungen werden nur noch neu gelesen, wenn sich die Datei geändert hat (bisher bis zu fünfmal pro Seite), und der Stand der Eingaben wird pro Seitenaufruf nur einmal bestimmt.

## 0.20.8

- UX-Check umgesetzt:
  - Kurzbefragung auf dem Handy: Die Skala −3 bis +3 steht in einer Reihe (bisher standen +2 und +3 allein auf der nächsten Zeile), die Gegensätze darüber links und rechts.
  - Lange Seiten auf dem Handy deutlich kürzer: Abschnitte wie «Verbraucher», «Zähler pro Monat», «Mieter», «Wertschöpfung», «Wärmezähler», «UX», «Usability» und «Leistung» sind auf dem Handy zugeklappt und öffnen sich per Tipp auf die Überschrift; am Computer bleibt alles offen. Übersicht, Jahresabrechnung und Vorschläge sind damit nur noch rund halb so lang.
  - Vorschläge: Die Erklärung oben ist ein eigener Abschnitt «So funktioniert es»; die Leistungskarte zeigt Last, Arbeitsspeicher und Datenmengen als kleine Unterzeile statt in Kennzahl-Schrift.
  - Hinweis «Neu in v…»: erscheint einmal pro Version, hält unten Platz frei (verdeckt keine Knöpfe mehr) und blendet sich nach 12 Sekunden aus.

## 0.20.7

- UX-Durchsicht aller Seiten (Handy und Computer):
  - Energiefluss: Oben stehen nur noch die Bereiche, die etwas brauchen (rot, gelb); was in Ordnung ist, ist aufklappbar. Auf dem Handy füllten zehn Kacheln sonst den ganzen ersten Bildschirm, bevor der Energiefluss kam.
  - «Nächste Aufgabe» ohne doppelten Monat («März 2026 abschliessen» statt «März 2026: März 2026 abschliessen»).
  - Nebenkosten: Fehlen Flächen, Personen oder Akonto, stehen die Grundlagen zuoberst und die Hinweise springen dorthin. Die Auswahl der Wohnung erscheint nur beim Verteiler «direkt einer Wohnung»; kürzere Beschriftung der Verteiler (auf dem Handy nicht mehr abgeschnitten). Name und Wohnung in der Verteilung getrennt; alle Felder der Grundlagen beschriftet.
  - Jahresabrechnung: offene Monate lesbar («März bis Dezember 2026» statt «2026-03, 2026-04, …»).

## 0.20.6

- Nebenkosten: Vorschläge für die Bezeichnung um die übrigen Positionen des HEV-Mietvertrags ergänzt – Abrechnungskosten Heizung und Warmwasser, Wasserenthärtung, Zählermiete, Glühbirnen und Sicherungen, Service Lift und Lüftung, Feuerlöscher, Maschinen. Wählt man eine Bezeichnung, stellt die Seite den üblichen Verteiler ein (z. B. Wasserenthärtung nach Personen, Einstellplatz direkt einer Wohnung); ändern lässt er sich weiterhin.

## 0.20.5

- Leistung: Die ersten 30 Minuten nach einem Start (Update, Neustart) werden getrennt erfasst. Dann sind alle Zwischenspeicher leer und die erste Berechnung läuft – diese Zeiten erscheinen im Bericht als «Startphase», zählen aber nicht für die Vorschläge und den Vergleich mit der Vorversion. Bisher verglich ein Bericht kurz nach einem Update zwei Kaltstarts.
- Die tägliche Usability-Prüfung läuft erst nach der Startphase.
- Keine doppelte Arbeit mehr: Ruft man Übersicht oder Jahresabrechnung auf, während die App dieselben Werte im Hintergrund vorbereitet, wartet die Seite auf dieses Ergebnis, statt gleichzeitig noch einmal zu rechnen.
- Jahresabrechnung des laufenden Jahres: Wärmepumpenwerte höchstens stündlich neu statt nach jeder Ablesung.

## 0.20.4

- Vorschläge werden als erledigt abgehakt, wie in der Finanz-App:
  - Die App merkt sich jeden offenen Vorschlag. Kommt einer nicht mehr vor, steht er unter «Erledigt» – «durch Update auf …», wenn die Version gewechselt hat, sonst «durch Änderung an Daten oder Einstellungen».
  - Nach einem Update erst, wenn die neue Version einen Tag gelaufen ist (Protokoll und Leistung zählen pro Version und wären direkt nach dem Start leer).
  - Kennzahl «mit 0.x.y erledigt» und Abschnitt «Mit 0.x.y erledigt» im Text zum Weitergeben.
  - Taucht ein erledigter Vorschlag wieder auf, ist er wieder offen.
- Vorschläge: eine unvollständige Zustandsdatei bringt die Seite nicht mehr zum Absturz.

## 0.20.3

- Jahresabrechnung wirklich zwischengespeichert: Der Speicher hing an allen Dateien im Datenordner, auch an Leistung, Vorschlägen und Aufgaben, die die App laufend selbst schreibt – er war darum fast nie gültig. Jetzt zählen nur Einstellungen, Abschluss, Rechnungsregister und die Messwerte bis Ende des gewählten Jahres; vergangene Jahre bleiben gültig, wenn neue Messwerte kommen.
- Die tägliche Usability-Prüfung bereitet die Seiten zuerst vor, wie es die App nach jedem Ablesen tut – ein Aufruf kurz nach dem Ablesen zählt nicht mehr als langsame Seite.
- Neustart von Home Assistant erzeugt keine Fehlermeldungen mehr:
  - Datensammler: «Bad Gateway» gilt wie «keine Antwort»; die übrigen Sensoren werden dann nicht mehr einzeln abgewartet. Erst ab dem zweiten Aussetzer in Folge eine Warnung.
  - Einzelne Sensoren ohne Wert («unavailable», «unknown») werden erst gemeldet, wenn sie eine Stunde fehlen. Tageszähler von Wechselrichtern (nachts «unknown») erst nach 14 Stunden.
  - Energie-Sensoren: bisherige Liste bleibt, neuer Versuch nach zwei Minuten; Warnung erst nach drei Fehlversuchen.
  - PV-Prognose: Fehler erst, wenn sie drei Stunden lang nicht abrufbar ist.
- Datensammler: Monatsauswahl der Ladevorgänge beschriftet; weitere Felder beschriftet, die nur mit echten Daten erscheinen (Nebenkosten, Einstellungsdatei, Vorschläge).

## 0.20.2

- Usability-Befunde aus 0.20.1 behoben:
  - Alle Eingabefelder sind beschriftet (Einstellungen, Regeln, Zähler, Nebenkosten, Jahres- und Periodenauswahl, Protokoll-Filter, Batterie).
  - Monatstabellen (Verlauf, Batterie, Wertschöpfung, Jahresabrechnung) erscheinen auf dem Handy als Karten statt seitlich zu scrollen.
  - Protokoll zeigt die neuesten 40 Einträge, ältere mit «Ältere anzeigen».
  - Primeo: jeder Abschnitt hat seinen eigenen «Speichern»-Knopf.
- Schnellere Seiten:
  - Jahresabrechnung: Werte werden zwischengespeichert, bis sich Berechnung, Messwerte, Rechnungen oder Einstellungen ändern.
  - Nebenkosten: Stromkosten der Wärmepumpen und des Allgemeinstroms werden pro Berechnung nur einmal gerechnet; die Sensorliste aus Home Assistant wird im Hintergrund aufgefrischt, statt die Seite warten zu lassen.
  - Übersicht und Jahresabrechnung werden nach jedem Ablesen des Datensammlers im Hintergrund vorbereitet.

## 0.20.1

- Schnellere Installation und Updates: matplotlib wird nicht mehr gebraucht. Die Ringdiagramme in den Rechnungen werden direkt ins PDF gezeichnet (gestochen scharf, gleiches Aussehen) – das App-Image ist dadurch deutlich kleiner und wird auf dem Home Assistant schneller gebaut.
- Tests laufen in rund einer Minute statt zwölf: der Test-Helfer wartete bei neun Tests jeweils 60 Sekunden auf eine Berechnung, die niemand auslöste.

## 0.20.0

- Usability- und UX-Score auf der Seite «Vorschläge» (wie in der Finanz-App):
  - **Usability:** einmal am Tag (oder mit «Jetzt prüfen») werden alle Seiten mit den eigenen Daten automatisch geprüft – Länge, Tabellen auf dem Handy, Formulare, Beschriftungen, Kennzahlen, Diagramme, Ladezeit, Farbkontrast in Hell und Dunkel. Score pro Seite und gesamt, mit Vergleich zur Vorversion.
  - **UX:** Kurzbefragung (UEQ-S, alle 90 Tage), Nutzungsverhalten der letzten 90 Tage und Usability ergeben den UX-Score; Hinweise daraus erscheinen als Vorschläge.
- Eingabefelder der Tabellen (Mieter, Tarife, Primeo, Zähler) und der Nebenkosten sind für Screenreader beschriftet.
- Seite «Batterie»: Fehler behoben, wenn der Wechselrichter keinen Entlade-Zähler liefert (von der Usability-Prüfung gefunden).

## 0.19.3

- Batterie im Verlauf und Seite «Batterie»: **Ältere Werte holen** – die Tageszähler des Wechselrichters (Batterie geladen/entladen, PV, Netz) rückwirkend aus der Langzeit-Statistik von Home Assistant, ab einem wählbaren Datum. Eigene Ablesungen bleiben unverändert; der Wert der letzten Stunde vor Mitternacht zählt zum richtigen Tag.

## 0.19.2

- Verlauf: neuer Reiter **Batterie** – pro Monat geladen (aus Solarstrom und aus dem Netz) und entladen mit Wirkungsgrad (Wechselrichter), dazu aus der Abrechnung Netzladung, Netzstrom aus dem Speicher, Ladekosten und Ergebnis (ab dem Start des Speichermodells).

## 0.19.1

- Startseite schneller: Nach jedem Speichern wartete sie, bis alle Ampeln neu bewertet waren (bis 5 s). Jetzt werden die Ampeln nur noch im Hintergrund bewertet – vorab alle 5 Minuten und nach Änderungen; die Startseite zeigt den letzten Stand.
- Vorschläge werden für die Ampel zwischengespeichert (5 Minuten); die Seite «Vorschläge» rechnet beim Öffnen weiterhin neu.

## 0.19.0

- Ampeln für alle Bereiche: grün, gelb, rot oder grau für Primeo-Lastgänge, Monatsabschluss, Kontrollen, Zahlungen, Tarife, Nebenkosten, Datensammler, PV-Prognose, Sensoren, Protokoll und Vorschläge – als Kacheln auf der Startseite und als Punkte in der Navigation (wie in der Finanz-App). Bewertet im Hintergrund, keine Seite wartet darauf.
- Navigation neu gegliedert wie in der Finanz-App: Überblick (Energiefluss, Übersicht, Aufgaben) immer offen; Auswertung, Abrechnung, Daten, Stammdaten und App klappen auf, wenn sie die aktuelle Seite enthalten. Zugeklappt zeigt die Gruppe ihre schlechteste Ampel.
- Protokoll und Änderungen sind Reiter der Einstellungen (mit Anzahl Fehler).

## 0.18.0

- **Nebenkostenabrechnung** (Abrechnung → Nebenkosten), Periode 1.7.–30.6.:
  - Kosten aus der App (Strom der Wärmepumpen für Heizung und Warmwasser, Allgemeinstrom) und von Hand erfasste Kosten mit Beleg.
  - Verteilung nach Mietvertrag: Heizung mit Grundanteil nach m² (Standard 30 %) und Rest nach Wärmezählern, Warmwasser und Wasser nach Personen, übrige Kosten nach m², «direkt» für eine Wohnung; jedes Mietverhältnis nach Tagen, Leerstand und selbst bewohnte Wohnungen trägt der Vermieter.
  - Honorar einstellbar (Standard 3 % der Nebenkosten oder fester Betrag), Akonto pro Mietverhältnis.
  - PDF je Mietverhältnis mit Saldo; Nachzahlung mit QR-Einzahlungsschein im Zahlungsregister, inkl. Zahlungserinnerung.
  - Wärmezählerstände von Hand oder aus Home Assistant (der Datensammler liest die Sensoren mit).

## 0.17.3

- Sensoren für Home Assistant: Gesendet wird nur, was sich geändert hat, und gleichzeitig statt nacheinander. Alle Sensoren gehen weiterhin bei «Jetzt schreiben», nach einem Fehler und spätestens stündlich (Home Assistant vergisst so gesetzte Werte beim Neustart). «Zuletzt geschrieben» zeigt, wie viele davon geändert waren.
- Vorschläge: Die Sensoren laufen im Hintergrund und erscheinen nicht mehr als «langsam»; ihre Zeiten stehen weiter in der Karte «Leistung».

## 0.17.2

- Wärmepumpen und Ladestation: Die Ladevorgänge sind nur als Summe bekannt und wurden auf den ganzen Allgemeinstrom verteilt – auch auf den Verbrauch der Wärmepumpe, die zur gleichen Zeit lief. Für die gemessene Wärmepumpe blieb dann kein Platz, ein Teil blieb im Allgemeinstrom. Jetzt hat die gemessene Wärmepumpe Vorrang; die Ladevorgänge werden auf den übrigen Allgemeinstrom verteilt (kWh pro Ladevorgang unverändert).
- Kontrolle «Wärmepumpen herausgerechnet» schlüsselt einen Rest auf (wie viel davon während Ladevorgängen) und meldet klar, wenn mehr gemessen wird als der ganze Allgemeinstrom (wahrscheinlich ein Wärme- statt Stromsensor).
- Einstellungen → Zähler → Wärmepumpen: Jeder Name und jeder Energie-Sensor nur einmal; ein Sensor für erzeugte Wärme (z. B. Buderus «erzeugte_warme») als Energie-Sensor wird abgelehnt, mit Hinweis aufs Feld «Wärme-Sensor».

## 0.17.1

Schneller, nach den ersten Messwerten der Leistung:

- Übersicht, Startseite, Aufgaben und Sensoren: Der Vergleich Home Assistant / Primeo (eine ganze zweite Vorschau über alle Zählerstände) wurde bei jeder neuen Ablesung, also alle 15 Minuten, neu gerechnet. Er hängt nur an den Lastgängen und wird jetzt erst nach einer neuen Berechnung erneuert.
- Vorschau aus Home Assistant etwa dreimal schneller: HT/NT-Muster aus den Lastgängen ohne Python-Schleife je Zeitpunkt (und zwischengespeichert), Zählerstände ohne Schleife auf Viertelstunden verteilt.
- Kontrolle «Netzladung» liest die Wechselrichterwerte pro Monat nur einmal; die JAZ wird zwischengespeichert, bis neue Zählerstände der Wärmepumpen kommen.
- Vorschläge: Im Bereich «Leistung» bleiben die gemessenen Zeiten stehen (bisher als ‹Zahl› anonymisiert).
- Vorschläge: «Kopieren» funktioniert jetzt auch im Fenster von Home Assistant; geht es nicht, wird der Text markiert.

## 0.17.0

- **Leistung messen** (Anlage → Vorschläge): Ladezeit jeder Seite und Aktion, Rechenzeit der grossen Berechnungen (Laden und Rechnen aller Zähler, Übersicht und Kontrollen, Rechnungen, Jahresabrechnung, Wärmepumpen, Prognose, Sensoren) und des Datensammlers, dazu System (Kerne, Last, Arbeitsspeicher) und Datenmengen – pro Version, mit dem Vergleich zur Vorversion. Langsame Stellen werden zu Vorschlägen im Bereich «Leistung», die Messwerte stehen im Text zum Weitergeben. Gespeichert in `leistung.json` (nur Zeiten und Mengen).

## 0.16.5

- Mieter: Namensänderungen wurden abgelehnt, sobald das Mietverhältnis einen abgeschlossenen Monat berührte («Nicht gespeichert: … abgeschlossenen Monat»). Eine Korrektur von Vor- oder Nachname ändert keinen Betrag und ist jetzt immer erlaubt; Einheit, Daten und Adresse bleiben in abgeschlossenen Monaten gesperrt.
- Bestehende Rechnungen im Zahlungsregister werden auf den neuen Namen nachgeführt, damit Zahlungen und Erinnerungen weiter zugeordnet werden. Bereits erstellte PDF bleiben unverändert (bei Bedarf das Quartal unter «Abschluss» korrigieren).

## 0.16.4

- Mieternamen einheitlich: Die Seite «Mieter» hat getrennte Felder für Vorname und Nachname (beide nötig). In der App – Übersicht, Rechnungen und Zahlungen, Aufgaben, Jahresübersicht, Sensoren für Home Assistant – steht nur der Vorname. Rechnungen, Zahlungserinnerungen, Jahresabrechnung (PDF) und Excel verwenden Vor- und Nachname.
- Bestehende Einträge bleiben gültig: Der letzte Teil des Namens gilt als Nachname. Einen mehrteiligen Nachnamen (z. B. «van …») einmal auf der Seite «Mieter» korrigieren.

## 0.16.3

Behebt, was die «Vorschläge» der eigenen Anlage gemeldet haben:

- Berechnung: Messwerte und Preise mit gemischten Zeitstempeln (mit und ohne Sekunden) brachen die Berechnung ab («unconverted data remains»). Zeitstempel werden jetzt einheitlich auf die Minute gelesen. Scheitert die Berechnung trotzdem, nennt das Protokoll die Stelle im Code.
- Wärmepumpen: Der Unterzähler aus Home Assistant und der Allgemeinzähler von Primeo liegen um einige Minuten versetzt. Was in einer Viertelstunde keinen Platz hat, wird bis eine Stunde davor oder danach eingepasst, statt im Allgemeinstrom zu bleiben. Monate vor der ersten Messung gelten nicht mehr als Fehler, sondern zeigen, ab wann gemessen wird und wie ältere Werte nachgeholt werden.
- Datensammler: Antwortet Home Assistant nicht rechtzeitig (Neustart, Backup), wird einmal mit mehr Geduld wiederholt; einzelne Aussetzer sind eine Warnung, erst eine Stunde ohne Werte ein Fehler.
- Sensoren für Home Assistant: Ein kurzer Ausfall (502 Bad Gateway beim Neustart) wird erst gemeldet, wenn das Schreiben länger als 10 Minuten scheitert.
- Korrekturen nach dem Abschluss stehen als Info im Protokoll, ohne den frei eingegebenen Grund (der bleibt im Abschluss).

## 0.16.2

- Vorschläge: Fehler und Warnungen zählen nur seit dem Start der installierten Version – was ein Update behoben hat, verschwindet sofort statt erst nach 30 Tagen.

## 0.16.1

- Weniger Last auf dem Home Assistant: Die Statusanzeige offener Browser-Tabs las alle 15 Sekunden die ganze Messwert- und Preistabelle. Jetzt: Index auf Messwerte und Preise, Rechenstand nur alle 20 Sekunden geprüft (nach Änderungen sofort), Abfrage nur noch jede Minute und gar nicht in Hintergrund-Tabs.

## 0.16.0

- Vorschläge (Anlage → Vorschläge), wie in der Finanz-App: Die App leitet aus den eigenen Daten ab, wo sie besser werden kann – Fehler und Warnungen im Protokoll, Kontrollen, die nicht stimmen, Dateien, die nicht eingelesen werden konnten, Korrekturen nach dem Abschluss, Sensoren ohne Werte, Treffsicherheit der Prognose – plus eigene Ideen. Alles anonymisiert (Namen, Adressen, Messpunkte, Seriennummern, Beträge, Daten); nichts wird automatisch gesendet: kopieren, als Datei herunterladen oder als GitHub-Issue öffnen.

## 0.15.0

- Sicherheit: Die App beantwortet im Home Assistant nur noch Anfragen über Ingress – andere Apps im internen Netz können sie nicht mehr direkt aufrufen (403).
- Repository: Tests nur mit Leserechten, Dependabot für GitHub Actions, lokale Werkzeug-Einstellungen und Zugangsdaten (`.claude/settings.local.json`, `.mcp.json`, `.env`, Schlüssel) in `.gitignore`.

## 0.14.0

- Kontrolle «Netzladung passt zum Wechselrichter»: Netzbezug der PV-Anlage über der Standby-Grenze (× Wirkungsgrad) gegen «Batterie geladen» des Wechselrichters in den Viertelstunden ohne Sonne – zeigt eine falsche Standby-Grenze oder einen falschen Wirkungsgrad.
- Wärmepumpen rückwirkend: «Aus Langzeit-Statistik übernehmen» liest die stündlichen Zählerstände aus Home Assistant und füllt die Zeit vor der ersten eigenen Ablesung (eigene Werte bleiben unverändert).
- Jahresarbeitszahl: optionaler Wärme-Sensor je Wärmepumpe; Arbeitszahl pro Monat im Verlauf, für das Jahr in der Jahresabrechnung und als Sensor `sensor.vzev_jaz_<name>`.

## 0.13.0

- Sensoren für Home Assistant (wie in der Finanz-App): Produktion, Autarkie, Rücklieferung und Wertschöpfung (Monat, Jahr), offene und überfällige Rechnungen, nächste Aufgabe, PV-Prognose, dynamischer Strompreis, `binary_sensor.vzev_guenstig_laden` und nächstes Ladefenster – für Dashboards und Automationen. Einstellungen und Stand unter Einstellungen → Zähler.
- Zahlungserinnerung: Bei überfälligen Rechnungen ein PDF mit offenem Betrag, neuer Frist und Einzahlungsschein; im Register vermerkt.
- Datensicherung: Backup im laufenden Betrieb (`backup: hot`, ohne Zwischenspeicher) und «Sicherung herunterladen» als ZIP.

## 0.12.0

- Aufgaben-Assistent (Abrechnung → Aufgaben): führt Monat für Monat durch die regelmässigen Arbeiten – Lastgänge und Wallbox-Export importieren, Primeo-Rechnung erfassen, Kontrollen prüfen, Monat abschliessen; am Quartalsende Rechnungen erstellen, versenden und Zahlungen erfassen; am Jahresende die Jahresabrechnung. Erledigte Schritte erkennt die App selbst, «versendet» wird von Hand bestätigt.
- Ausserdem: Tarife fürs neue Jahr (ab November) und überfällige Rechnungen.
- Jeder Schritt öffnet die passende Seite; «Zurück zu den Aufgaben» führt wieder zum Assistenten. Die Startseite zeigt die nächste Aufgabe.

## 0.11.0

- Dark Mode: dunkle Darstellung für alle Seiten und Diagramme. Umschalter oben neben der Versionsnummer: Auto (wie das Gerät), Hell oder Dunkel; die Wahl wird im Browser gespeichert.

## 0.10.2

- Wärmepumpen einzeln: Im Verlauf eigene Reiter (z. B. Heizung, Warmwasser) neben der Summe, im Energiefluss eigene Kreise; Aufteilung pro Viertelstunde nach den gemessenen Anteilen.
- Verlauf Wärmepumpen: Hinweis, ab wann gemessen wird bzw. dass die ersten Werte nach der zweiten Ablesung erscheinen.
- PV-Prognose: Kurznamen wie «prognose_heute» werden dem passenden Solcast-Sensor zugeordnet.

## 0.10.1

- Übersicht: Jahr auswählbar; oben Produktion, Autarkie, Rücklieferung und Wertschöpfung des gewählten Jahres (bisher). Das Diagramm zeigt die Monate dieses Jahres; ein Klick auf einen Monat zeigt darunter seine Kennzahlen, Kontrollen und Verbraucher. Die Monatsauswahl entfällt.

## 0.10.0

- Energiefluss: neue Startseite unter «Auswertung» mit animiertem Diagramm – PV-Anlage, Netz, Speicher und Haus (Ring = Herkunft des Stroms), darunter die Verbraucher (1. OG, 2. OG, Allgemein, Ladestation, Wärmepumpen). Punkte laufen umso schneller, je mehr Energie fliesst; Werte per Maus oder Tippen. Zeitraum: heute, gestern, Monat oder Jahr.
- Die bisherige Übersicht ist unter «Übersicht» erreichbar.

## 0.9.0

- Wärmepumpen: Heizung und Warmwasser als Unterzähler am Allgemeinzähler (Energie-Sensoren aus Home Assistant, Auswahlliste unter Einstellungen → Zähler, Korrekturfaktor für geschätzte Werte). Ihr Verbrauch wird pro Viertelstunde aus dem Allgemeinstrom herausgerechnet, mit eigenem Solaranteil.
- Quartal: zusätzliche Gesamtrechnung «Heizung und Warmwasser» für die Heiz- und Nebenkostenabrechnung, sobald Werte vorliegen.
- Jahresabrechnung: Abschnitt und PDF «Heizung und Warmwasser» mit kWh je Wärmepumpe, Excel-Blatt.
- Übersicht und Verlauf: Wärmepumpen als eigener Verbraucher; Kontrolle, ob ihre Werte vollständig ankommen.
- Korrektur: Rechnungen werden jetzt aus derselben Berechnung wie in der App erstellt (inkl. Bonus aus dem dynamischen Tarif ab 2027 – bisher hätte er im PDF gefehlt).
- Korrektur: Netzstrom aus dem Speicher zählt in Übersicht und Jahresabrechnung zum Netzbezug.

## 0.8.0

- PV-Prognose: neue Seite «Prognose» unter «Anlage» mit der Solcast-Prognose für heute, morgen und die folgenden Tage (Bandbreite 10–90 %), gemessenem PV-Ertrag, üblichem Verbrauch des Hauses und – sobald vorhanden – dem dynamischen Strompreis im gleichen Diagramm.
- Günstig aus dem Netz laden: Zeitfenster, in denen der Strom günstig ist und die Sonne den Verbrauch nicht deckt (nur Anzeige, keine Steuerung).
- Trefferquote: Die App speichert die Prognose vom Vortag und vergleicht sie mit dem gemessenen PV-Ertrag (Abweichung, Tage im Band).
- Solcast-Sensoren werden automatisch gefunden; feste Auswahl unter Einstellungen → Zähler. Abruf stündlich, auch «Jetzt abrufen».
- Übersicht: Link mit der PV-Prognose für heute und morgen.

## 0.7.0

- Speicher ab 2027: Lädt die Batterie aus dem Netz (Netzbezug am Zähler der PV-Anlage über dem Standby), bezahlt das der Betreiber; im Allgemeinstrom bleibt nur der Standby. Wird dieser Netzstrom später im Haus verbraucht, steht er auf der Rechnung als eigene Spalte «Speicher NT» zum vZEV-Preis und nicht als Solarstrom.
- Bonus dynamischer Tarif ab 2027: Die Rechnung bleibt bei HT/NT; der Vorteil des dynamischen Primeo-Tarifs (pro Viertelstunde Standardtarif minus dynamischer Preis inkl. Konzessionsabgabe und MWST) wird als eigene Zeile gutgeschrieben, pro Monat nie negativ.
- Übersicht: neue Kontrollen «Solarpreis höchstens 80 % des Standardprodukts», «Dynamische Preise vollständig» und Netzladung des Speichers.
- Einstellungen → Regeln: Speicher (gilt ab, Standby-Grenze, Wirkungsgrad) und Bonus (ab, Konzessionsabgabe, MWST).
- Jahresabrechnung und Excel-Export mit Speicher und Bonus; Wertschöpfung rechnet Speicherverkauf minus Kosten der Netzladung.
- Rechnungs-PDF: Diagramme passen sich an, wenn mehr Fussnoten nötig sind.

## 0.6.0

- Jahresabrechnung: neue Seite unter «Abrechnung» mit Allgemeinstrom fürs ganze Jahr (Monatstabelle und Total), Mietern (berechnet, in Rechnung gestellt, bezahlt), Zählern pro Monat und Wertschöpfung. Hinweis «vorläufig», solange nicht alle Monate abgeschlossen sind.
- Wertschöpfung: eigene Seite unter «Auswertung» mit Kennzahlen (Total, pro kWh Produktion, Anteil im Haus genutzt, Anteil Rücklieferung) und Diagrammen: Wertschöpfung pro Monat nach Quelle, kumuliert, wohin der Solarstrom geht und was eine kWh je Verwendung wert ist; filterbar nach Jahr.
- PDF Allgemeinstrom: Jahresaufstellung für die Nebenkostenabrechnung, gespeichert unter rechnungen/jahr.
- Excel-Export: alle Tabellen des Jahres als Excel-Datei, auf Wunsch mit allen Viertelstunden.
- Was ist neu: Ein Klick auf die Versionsnummer oben zeigt alle Änderungen; nach einem Update erscheint einmalig ein Hinweis.
- Dynamische Strompreise: jetzt auf der Seite «Tarife» statt «Primeo».
- Rechnungen: Die Tarife in der Fussnote kommen jetzt aus den Einstellungen statt fest aus dem Text (wichtig für neue Tarife 2027).

## 0.5.1

- Dynamische Strompreise jetzt auf der Seite «Primeo» (Verlauf, Jetzt abrufen, Schnittstelle einstellen).
- Regeln für Batterie und dynamischen Tarif jetzt unter «Einstellungen → Regeln». Die Seite «Batterie» zeigt nur noch die Speicherwerte.
- Statusanzeige: «Berechnung startet» blieb nach dem Speichern von Einstellungen stehen, bis eine Seite mit Berechnung geöffnet wurde. Die Berechnung startet jetzt sofort im Hintergrund.

## 0.5.0

- Dynamische Strompreise (Primeo Dynamisch / NetzDynamisch): Die App holt die Viertelstundenpreise über die Primeo-Schnittstelle, stündlich und zwischen 18 und 21 Uhr alle 15 Minuten (Veröffentlichung für den nächsten Tag bis 18 Uhr). Fehlende Tage werden nachgeladen, ab einem einstellbaren Datum (Standard 01.01.2027).
- Seite «Batterie»: Preisverlauf heute und morgen, Durchschnitt, Spanne und günstigste Stunde; «Jetzt abrufen»; Schnittstelle einstellbar (Adresse, Tarifname, Tariftyp, ab Datum, automatisch an/aus).
- Die Preise werden noch nicht für die Abrechnung verwendet; das folgt, wenn die offenen Fragen (Mieterpreis, Abgaben 2027, Batterie-Netzladung) geklärt sind.

## 0.4.1

- Rechnungen: «Datum ändern» pro Rechnung – Rechnungsdatum und Fälligkeit im Register anpassen (z. B. wenn die Rechnung früher verschickt wurde). Fällig leer = Datum + Zahlungsfrist. Jede Änderung wird festgehalten und ins Protokoll geschrieben; das PDF bleibt unverändert.

## 0.4.0

- Zahlungseingang: Jede erstellte Rechnung kommt ins Register (Betrag, Rechnungsdatum, Fälligkeit). Zahlungen lassen sich unter «Rechnungen» mit Datum und Betrag erfassen und wieder entfernen; Status offen, teilweise, überfällig, bezahlt oder überzahlt. Oben: offener und überfälliger Betrag.
- Bei einer Korrektur übernimmt die neue Rechnung die bereits erfassten Zahlungen; die alte Fassung bleibt als «ersetzt» sichtbar.
- Allgemeinstrom-Rechnungen gelten als «intern» (für die Nebenkostenabrechnung) und brauchen keine Zahlung.
- Rechnungen von vor diesem Update werden automatisch nachgetragen (Betrag aus der aktuellen Berechnung, Datum der Datei).
- Übersicht: neue Kontrolle «Rechnungen bezahlt», sobald etwas überfällig ist.

## 0.3.12

- Automatische Tests (44 Fälle) für Rechenkern, Rechnungen, Vorschau und Web-App; GitHub prüft jede Änderung im gleichen Debian-Image wie Home Assistant.
- Korrektur (von den Tests gefunden): Formulare konnten vzev.yaml beschädigen, wenn Listen in der Datei ganz links ohne Einrückung stehen. Ausserdem bricht das Speichern jetzt mit einer Meldung ab, statt eine unlesbare Datei zu schreiben.

## 0.3.11

- Handy, Lesbarkeit: Kennzahlen zweispaltig, grössere Abstände zwischen den Einträgen der Karten, erste Zeile jeder Karte hervorgehoben, Hinweistexte etwas grösser, mehr Zeilenabstand.
- Handy: Rechnungsformular mit Beschriftung über den Feldern und Knopf in voller Breite; Upload-Feld und Knopf mit Abstand.
- Handy: «entfernen» in den Eingabekarten bricht nicht mehr Buchstabe für Buchstabe um; Status im Abschluss nicht mehr eingeklemmt.

## 0.3.10

- Statusanzeige «Seite wird geladen …» mit Ladebalken oben bei jedem Seitenwechsel: Monat wählen, Klick ins Diagramm, Reiter im Verlauf und in den Einstellungen, Navigation, Filter im Protokoll und Datensammler. Der Inhalt wird bis zum Laden abgeblendet.
- Monats- und Reiterwechsel schneller: Monatswerte, Wertschöpfung und Abgleich werden zwischengespeichert, bis sich Daten oder Einstellungen ändern.

## 0.3.9

- Handy: Versionsnummer wieder in der Kopfzeile neben dem Namen. Der Name wird bei sehr schmalen Bildschirmen gekürzt, damit «Menü» in derselben Zeile bleibt; die Statusanzeige erscheint darunter.

## 0.3.8

- Statusanzeige oben neben der Version: «Berechnung läuft (12 s)», «Zählerstände abrufen», «evcc-Ladevorgänge abrufen» oder «bereit · gerechnet 13:03». Aktualisiert sich von selbst.
- Seiten mit Berechnung warten nicht mehr blind: Läuft die Berechnung länger als 1.5 s, erscheint eine Warteseite mit Fortschritt, die automatisch lädt, sobald alles fertig ist.
- Knöpfe zeigen beim Absenden, dass etwas läuft (z. B. «Rechnungen werden erstellt …», «Zählerstände und evcc werden abgerufen …») und lassen sich nicht doppelt drücken.
- Datensammler zeigt, wann der nächste Abruf der Zählerstände und von evcc kommt.

## 0.3.7

- Handy: Werte in den Karten bleiben zusammen und rechtsbündig (z. B. «2'813.600 kWh», Name und Entität im Datensammler).
- Handy: Feld «Begründung der Korrektur» bei Rechnungen ragt nicht mehr über den Rand.

## 0.3.6

- Eigenes AppArmor-Profil: Die App darf nur noch in ihren Datenordner (/config), /data, /tmp und /run schreiben. Hebt die Sicherheitsbewertung in Home Assistant von 7 auf 8.

## 0.3.5

- Handy: Tabellen werden zu Karten mit Beschriftung pro Wert (Import, Abschluss, Verbraucher, Abgleich, Datensammler, Rechnungen, Protokoll).
- Handy: Eingabetabellen (Mieter, Tarife, Primeo, Zähler) als Karten pro Zeile mit vollbreiten Feldern; Formulare (Betreiber, Regeln, Batterie) mit Beschriftung über dem Feld. Nichts ragt mehr über den Bildschirmrand.
- Handy: Monatstabellen (Verlauf, Alle Monate, Wertschöpfung) scrollen seitlich mit fester Monatsspalte; Diagramme mit grösserer Beschriftung, beginnend bei den neuesten Monaten.
- Handy: Mieter-Historie untereinander statt nebeneinander.

## 0.3.4

- Verlauf: neue Spalte «Verbrauch kWh» (Solar + Netz HT + Netz NT) pro Monat und in der Summe, für alle Zähler. Im Diagramm zeigt der Tooltip zuerst den Verbrauch gesamt, dann Solar und Netz.

## 0.3.3

- Korrektur: Der Wallbox-Export mit Sekunden («11.05.2026 08:26:31») wurde in Home Assistant nicht gelesen. Die Ladestation war deshalb 0 und blieb im Allgemeinstrom. Das Datum wird jetzt unabhängig von der pandas-Version gelesen.
- Liest die App keinen einzigen Ladevorgang, bricht die Berechnung mit einer klaren Meldung ab, statt mit 0 weiterzurechnen.
- Kontrolle «Ladestation = Summe der Ladevorgänge» zeigt Anzahl Ladevorgänge und verteilte kWh und schlägt an, wenn nichts verteilt wurde.
- Abschluss: Hat sich ein abgeschlossener Monat verändert, lassen sich die neuen Werte mit Begründung übernehmen, ohne den Monat wieder zu öffnen. Steht unter «Korrekturen».

## 0.3.2

- Lastgänge robuster einlesen: Datum als Datum oder Text (TT.MM.JJJJ), Uhrzeit als Zeit oder Text, Summen- und Leerzeilen am Ende werden übersprungen. Wallbox-Export mit oder ohne Sekunden.
- Klare Fehlermeldung, wenn die Lastgänge nicht berechnet werden können: welche Datei nicht lesbar ist, welcher Messpunkt keinem Zähler zugeordnet ist oder ob zwei Dateien zum selben Zähler gehören. Die Meldung steht in der Übersicht, unter «Daten importieren» und im Protokoll.
- «Daten importieren» zeigt oben, von wann bis wann die Berechnung aus den Lastgängen reicht.

## 0.3.1

- Abschluss: Beim Abschliessen lässt sich das Abschlussdatum wählen (Standard heute); bei abgeschlossenen Monaten kann es nachträglich geändert werden, z. B. für Monate, die schon früher abgeschlossen wurden. Jede Änderung steht mit altem und neuem Datum unter «Korrekturen und Abschlüsse».
- Navigation nach Grösse des Bildschirms: Ab 1200 px Seitenleiste mit Gruppen (Auswertung, Abrechnung, Stammdaten, Anlage), auf Tablets eine Zeile zum Wischen, auf dem Handy ein Menü-Knopf mit allen Seiten in zwei Spalten.

## 0.3.0

- Version der App oben neben dem Namen.
- Übersicht neu: Monat wählen, Kennzahlen (Produktion, Autarkie, Rücklieferung, Wertschöpfung), Diagramm «Energiefluss pro Monat», Kontrollen und Verbraucher des Monats inkl. Grundpreis. Die bisherigen Tabellen sind aufklappbar darunter.
- Neue Seite «Verlauf»: pro Zähler Kennzahlen, Diagramm Solar/Netz pro Monat und Monatstabelle, beim 1. OG nach Mietverhältnis gruppiert.
- Vorschau aus Home Assistant: Für die Zeit nach dem letzten Primeo-Lastgang rechnet die App mit den gesammelten Zählerständen (whatwatt, go-e, Solis) und zeigt diese Monate als vorläufig. Wo Primeo-Lastgänge und Zählerstände beide vorliegen, zeigt die Übersicht den Vergleich.

## 0.2.1

- Schneller: Die eingelesenen Primeo-Lastgänge werden zwischengespeichert. Nach einem Neustart oder einer Änderung an Tarifen, Mietern oder Regeln wird nur noch neu gerechnet, nicht neu eingelesen (im Test 0.2 statt 3.4 Sekunden, auf dem Raspberry Pi entsprechend mehr).
- Nach dem Start und nach jedem Upload rechnet die App im Hintergrund, damit die nächste Seite nicht warten muss.
- Gleichzeitige Seitenaufrufe lösen nur noch eine Berechnung aus.

## 0.2.0

- Neue Seite «Mieter»: Mietverhältnisse als Tabelle bearbeiten, mit Historie pro Einheit inkl. Leerstand. Prüft Überschneidungen.
- Neue Seite «Tarife»: Solarstrom, Netzstrom HT/NT, Rücklieferung und Grundpreis mit Gültig-ab-Datum, plus die heute gültigen Werte.
- Neue Seite «Primeo»: Primeo-Rechnungen für den Abgleich, Einspeisevergütung vor dem vZEV-Start und übrige Erträge bearbeiten.
- Neue Seite «Abschluss»: Monate der Reihe nach abschliessen. Die Werte werden festgehalten; Änderungen an Tarifen, Mietern und Erträgen, die einen abgeschlossenen Monat betreffen, werden abgelehnt. Wieder öffnen nur mit Begründung. Verändern sich abgeschlossene Monate trotzdem (z. B. durch eine ersetzte Datei), warnen Übersicht und Abschluss.
- Rechnungen: Ein Quartal mit abgeschlossenen Monaten lässt sich nur mit Begründung neu erstellen; die alte Fassung bleibt unter rechnungen/_alt. Alles erscheint unter «Korrekturen».
- Neue Seite «Batterie»: geladen, entladen, Wirkungsgrad, PV-Ertrag, Netzbezug und Einspeisung pro Monat aus den Solis-Daten; Regeln für die Netzladung ab dem dynamischen Tarif.
- Einstellungen in Formularen: Betreiber und Rechnungen, Zähler (Messpunkte und Home-Assistant-Sensoren), Regeln. Die Datei vzev.yaml lässt sich weiterhin direkt bearbeiten.
- Formulare ändern nur ihren Abschnitt in vzev.yaml; die vorherige Fassung bleibt als vzev.yaml.bak.

## 0.1.4

- Datensammler: Ladevorgänge aus evcc im Detail – Start, Ende, Dauer, Ladepunkt, Fahrzeug, kWh, Solaranteil, Kosten, Preis pro kWh und km-Stand, filterbar nach Monat.
- Monatsübersicht der Ladevorgänge mit Vergleich zur Ladestation laut Abrechnung (Primeo-Lastgänge und Wallbox-Export).

## 0.1.3

- Datensammler: Die Tabelle zeigt jetzt den letzten Zählerstand mit Einheit, den Zeitpunkt, den Namen aus Home Assistant, den Zweck (z. B. «zaehler · 1og») und ob der Sensor Werte liefert oder «unavailable» ist. Zähler stehen zuoberst, dann Solis und Kia.

## 0.1.2

- Neue Seite «Protokoll»: zeigt Uploads, erstellte Rechnungen, Warnungen und Fehler direkt in der App, filterbar nach Art. Fehler seit dem Start erscheinen als Zahl in der Menüleiste.
- Datensammler und evcc schreiben Probleme ins Protokoll (nur bei Änderungen, nicht alle 15 Minuten).
- Unerwartete Fehler zeigen eine Fehlerseite mit Verweis aufs Protokoll statt einer leeren Seite.
- «Daten importieren» lädt auch nach einem Neustart sofort: Dateiinfos werden dauerhaft zwischengespeichert, der Zeitraum wird ohne vollständiges Einlesen ermittelt.

## 0.1.1

- Hochladen: Dateien werden einzeln hochgeladen, mit Status pro Datei.
- Hochladen: Die Zuordnung liest nur noch den Dateikopf (Messpunkt), das ist auf dem Raspberry Pi deutlich schneller.
- Hochladen: Leere oder unlesbare Dateien brechen den Import nicht mehr ab; der Fehler erscheint in der App und im Log.
- Winterzeit: Doppelte Viertelstunden bei der Zeitumstellung (z. B. 25.10. 02:00–02:45) werden zusammengezählt.

## 0.1.0

- Erste Version: Daten importieren, Übersicht mit 15-Minuten-Aufteilung, Abgleich mit den Primeo-Rechnungen, Wertschöpfung, Quartalsrechnungen mit QR-Einzahlungsschein, Datensammler für Home Assistant und evcc.
