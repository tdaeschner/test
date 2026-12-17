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
| `tools/make_qr.py` | Druckbare QR-Schilder „Du bist hier“, eines pro Raum |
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

## „Wo bin ich?“ (grobe Indoor-Ortung)

Ohne Hardware, auf Raumebene. Es gibt drei Wege, den Standort zu setzen:

1. **QR-Code oder NFC-Tag an der Tür.** Er enthält `<App-Adresse>#hier=<Raum-ID>`. Wer ihn scannt, sieht sofort
   seinen Standort. Das ist der genaueste Weg, weil der Besucher den Raum nicht angeben muss.
   Schilder drucken: `python3 tools/make_qr.py https://deine-adresse/ [--only e1_foyer,e0_foyer]`
   (`pip install qrcode`) erzeugt `qr-schilder.html`, die Ausgabe liegt nicht im Repository.
2. **Antippen.** Pin-Knopf oben rechts auf der Karte, dann den Raum antippen.
3. **Im Raum.** In der Raumansicht „Ich bin hier“.

Die Karte zeigt einen Marker, an der Ebenenauswahl einen Punkt bei deiner Ebene, und bei einem gewählten Raum
die Entfernung als **Luftlinie** samt gestrichelter Linie. Ein echter Weg um Wände und über Treppen und Aufzüge
braucht ein Wegenetz und ist nicht enthalten. Der Standort liegt nur im Browser (`localStorage`) und verfällt
nach drei Stunden. Es werden weder GPS noch WLAN- oder Bluetooth-Daten gelesen.

Genauere Ortung im Gebäude geht nur mit einer nativen App und Bluetooth-Beacons (oder WLAN-Positionierung).
Die Raum-IDs und das Marker-Konzept bleiben dabei gleich, nur die Quelle des Standorts ändert sich.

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
