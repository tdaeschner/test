# Hallenplan live (Prototyp, Variante B: 2.5D-Karte aus den Grundrissen)

Klickbare Karte mit zwei Ebenen (E0, E1). Räume färben sich ein, wenn dort laut Programm gerade etwas läuft.
Tippen auf einen Raum zeigt dessen Tagesprogramm. Das Programm im Repository sind **Beispieldaten**.
Die Raumflächen stammen dagegen aus den Vectorworks-Grundrissen („Locationpläne Vilco“) und sind maßhaltig.

## Dateien

| Datei | Inhalt |
|---|---|
| `index.html` | Die komplette App (HTML, CSS, JS, keine Abhängigkeiten außer Google Fonts) |
| `rooms.json` | Ebenen, Raumgruppen und Raumflächen als Polygone (Format siehe unten) |
| `sessions.json` | Programm: Raum-ID, Typ, Start, Ende, Status |
| `tools/build_plan.py` | Erzeugt `rooms.json` und die Bildebenen direkt aus dem Grundriss-PDF |
| `tools/plan_beacons.py` | Schlägt Beacon-Positionen vor, schreibt `beacons.json` und die Montageliste |
| `beacons.json` | Beacon-Nummern, Räume und Positionen |
| `assets/*.svg` | Erzeugte Bildebenen (Boden und Wände je Ebene), **nicht im Repository** |

## Wie die Karte entsteht

Ein fertiges Isometrie-Bild passte nicht zu den Grundrissen (es ist perspektivisch, der Maßstab schwankt um etwa
20 % zwischen den Gebäudeteilen). Deshalb zeichnet `tools/build_plan.py` die Ansicht selbst aus den Vektordaten
des PDF: Wände werden aus dem Grundriss gelesen und als Isometrie (2:1) mit einheitlicher Höhe aufgestellt. Die
Raumflächen kommen aus den Seiten „Übersicht mit Flächen“, im selben Koordinatensystem. Beim Erzeugen vergleicht das
Skript jede Fläche mit der Angabe im Plan. Fast alle liegen innerhalb von 1–2 %.
Ausnahmen: `e0_foyer` (Plan nennt „ca. 950 m²“ inklusive Rampe, die Fläche im Plan hat 775 m²) und
`e1_kurhaus_nord` (120 gegen 102 m²).

```bash
pip install pymupdf shapely opencv-python-headless numpy
cd vilco-app-prototype
python3 tools/build_plan.py /Pfad/zu/locationplaene_vilco.pdf
```

Das PDF und die daraus erzeugten SVG-Dateien liegen **nicht im Repository**: Das Repository ist öffentlich und
die Rechte am Plan liegen beim Betreiber (`assets/` steht in `.gitignore`). `rooms.json` enthält nur Polygone und
Flächenangaben.

## Lokal starten

```bash
cd vilco-app-prototype
python3 tools/build_plan.py /Pfad/zu/locationplaene_vilco.pdf   # einmalig, erzeugt assets/
python3 -m http.server 8000
# http://localhost:8000
```

Die App lädt `rooms.json` und `sessions.json` per `fetch()`, daher reicht ein Doppelklick auf die Datei nicht.

## Datenformat

```json
// rooms.json
{ "rev": 2,
  "iso": { "c": 0.9, "r": 0.5, "ptPerM": 7.115 },
  "levels": [ { "id": "e0", "name": "E0", "floor": "assets/e0-floor.svg", "walls": "assets/e0-walls.svg", "w": 1100, "h": 431 } ],
  "groups": { "e1_saal": { "name": "Großer Saal", "rooms": ["e1_saal_west", "e1_saal_mitte", "e1_saal_ost"] } },
  "rooms":  [ { "id": "e1_saal_west", "level": "e1", "name": "Großer Saal West", "area": 478,
                "poly": [[x, y], …], "label": [x, y] } ] }

// sessions.json
{ "id": "p3", "title": "…", "type": "panel|foto|workshop|sonst",
  "room": "e1_saal_west", "start": "14:00", "end": "15:00", "status": "scheduled|cancelled" }
```

* `room` ist eine `id` aus `rooms.json` **oder eine Gruppe** aus `groups`. Ein Panel im ganzen Großen Saal
  (`e1_saal`) färbt alle drei Segmente ein, auch wenn der Plan nur Teilflächen kennt.
* `area` ist die Fläche in m² laut Plan, `label` optional die Position der Beschriftung.
* `iso` rechnet Bildpunkte in Meter um (für die Entfernung bei „Wo bin ich?“).
* Läuft etwas gerade? Das entscheidet nur der Vergleich von Uhrzeit und Start/Ende im Browser.
  `demoMove` ist ein reines Demo-Feld für den Knopf „Raumwechsel simulieren“.

## Indoor-Ortung („Wo bin ich?“)

**Was fertig ist (Software):** Die App erkennt aus Funkmesswerten selbst, in welchem Raum man ist, zeigt Marker und
Entfernung (Luftlinie) und folgt auf Wunsch über die Ebenen. Niemand muss etwas scannen.

**Was fehlt (Hardware und native App):** Ohne Funksender in der Halle gibt es keine Ortung, und eine Webseite darf
Bluetooth nicht im Hintergrund mitlesen (iOS-Safari gar nicht, Android-Chrome nur eingeschränkt). Die Messwerte muss
deshalb eine native App einsammeln und der Karte übergeben:

1. **Beacons aufhängen.** `python3 tools/plan_beacons.py` schlägt Positionen vor (`beacons.json`, Montageliste
   `beacon-liste.csv`): jeder Raum mindestens einer, große Räume einer je ~250 m². Aktuell **31 Beacons**
   (E0: 15, E1: 16). Nummern: `major` = Ebene (E0 = 0, E1 = 1), `minor` = laufende Nummer. In der App zeigt
   „Beacon-Plan“ die Positionen. Eigene UUID in `beacons.json` eintragen.
2. **Native App** (oder Hülle um diese Seite, z. B. Capacitor) scannt nach der UUID (iOS: CoreLocation-Ranging,
   Android: BLE-Scan mit Bluetooth-Berechtigung) und ruft etwa einmal pro Sekunde auf:
   ```js
   window.hallenplan.locate([{ major: 1, minor: 7, rssi: -68 }, { major: 1, minor: 8, rssi: -81 }]);
   ```
   `window.hallenplan.here()` liefert `{ room, source: 'auto'|'manual', lost }`.
3. **Einmessen.** Mit der echten Halle durchlaufen und `LOC_CFG` (Glättung, Vorsprung in dB, Haltezeit) sowie die
   Beacon-Sendeleistung anpassen. Die Werte stehen am Anfang von `index.html`.

**Wie entschieden wird:** Die Werte jedes Beacons werden geglättet, der Raum mit dem stärksten Beacon gewinnt. Ein
Nachbarraum muss mindestens 4 dB stärker sein und das 2,5 Sekunden halten, bevor die App wechselt (kein Springen).
Fällt der Empfang 20 Sekunden aus, steht „zuletzt: …“ und der Marker wird gestrichelt. Wer sich selbst per „Ich bin hier“
setzt, gilt zwei Minuten, außer die Ortung erkennt einen Raumwechsel. Das Pill-Kreuz pausiert die Ortung, der Pin-Knopf
schaltet sie wieder ein. Die Berechnung läuft auf dem Gerät, es geht kein Standort an einen Server.

**Simulation:** „Demo → Ortung“ lässt einen virtuellen Besucher mit **errechneten** Funkwerten durch die Halle laufen
(Pfadverlust, Rauschen, Verluste, Dämpfung durch Wände und Decke). Das prüft Technik und Bedienung, aber **nicht**
die echte Funkumgebung. Treffsicherheit im Rechenmodell (`hallenplan.sim.evaluate(...)` in der Browserkonsole, 1,2 m/s,
fünf Durchläufe): etwa 9 von 10 Zeitpunkten stimmen, sobald man mindestens 5 Sekunden im Raum ist. Echte Hallen mit
vielen Menschen (sie dämpfen Bluetooth) liegen vermutlich darunter. Verlässliche Zahlen gibt nur ein Test vor Ort.

**Beacons an Wänden und Säulen:** Meist lassen sich Beacons nicht mittig aufhängen.
`python3 tools/plan_beacons.py --mount wand` setzt sie an die nächste Wand und bevorzugt dabei Wände, die nicht an einen
Nachbarraum grenzen. Dann taugt „stärkster Beacon gewinnt“ schlechter. Besser ist **Einmessen per Fingerabdruck**:
pro Raum einige Messpunkte aufnehmen (je ca. 5 Sekunden stehen), die App vergleicht später das aktuelle Signalmuster mit
den ähnlichsten Messpunkten (`createLocator(..., fp)`). Im Rechenmodell (fünf Durchläufe, Wert „nach 5 s im Raum“):

| Montage | stärkster Beacon | mit Fingerabdruck |
|---|---|---|
| Raummitte | 92 % | 96 % |
| Wand, möglichst nicht zum Nachbarraum | 82 % | 92 % |
| nächste Wand, egal welche | 83 % | 94 % |

Einmessen und Prüfen laufen hier im selben Rechenmodell, die Fingerabdruck-Werte sind deshalb eher zu optimistisch.
Vor Ort ändern Menschenmengen das Signalmuster; am besten bei Betrieb einmessen oder nachmessen. Einen Einmess-Modus
für die echte App gibt es noch nicht.

Alternativ gibt es fertige Ortungssysteme mit eigenem SDK (z. B. MazeMap, Infsoft, Pointr, Mapsted), die Hardware,
Einmessen und App-Baustein mitbringen. Die Schnittstelle bleibt dieselbe: Raum-ID rein, Marker raus.

Für Tests gibt es zusätzlich den Link `<App-Adresse>#hier=<Raum-ID>` und das Antippen der Karte (Pin-Knopf, solange
keine Ortung läuft) oder „Ich bin hier“ im Raum. Fürs Publikum sind das nur Notlösungen.

## Von Demo zu echtem Live-Betrieb

1. `sessions.json` durch einen Endpunkt ersetzen (Supabase, Firestore, eigene API). Die Struktur bleibt gleich.
   In `loadSessions()` steht heute ein Polling alle 30 Sekunden. Ein Realtime-Kanal ersetzt nur diese Funktion.
2. Datum statt nur Uhrzeit speichern (`start`/`end` als ISO-Zeit) und die Zeit vom Server holen, nicht vom Handy.
3. Raumwechsel und Absagen als Statusänderung am Eintrag pflegen. Push-Nachrichten kommen aus demselben Ereignis.
4. Modell und Programm lokal cachen, damit die Karte auch bei überlastetem Hallennetz funktioniert.

## Räume benennen und anpassen

Namen wie „Großer Saal“, „Gartensaal“, „Kurhaus“ und „Foyer“ stehen so im Plan. Die Nebenräume (82,5 / 24 / 54 m²)
und der „Bereich 168 m²“ haben im Plan keinen Namen und tragen hier ihre Fläche als Arbeitstitel.
Oben rechts auf „Editor“ tippen: Fläche wählen, Punkte ziehen, Namen ändern, neue Flächen zeichnen.
„JSON kopieren“ liefert die komplette `rooms.json`. Erhöhe dort `rev` um 1, damit alte lokale Änderungen im Browser
die neue Datei nicht überdecken. Wird `build_plan.py` neu ausgeführt, überschreibt es `rooms.json`; Namen
daher im Skript (Liste `ROOMS`) pflegen.

## Später: echtes 3D

Dieselben `rooms.json`-IDs und dieselbe Programmlogik tragen weiter. Mit einem 3D-Modell (GLB, ein Mesh pro Raum,
Meshname = Raum-ID) ersetzt nur die Darstellung die SVG-Flächen.
