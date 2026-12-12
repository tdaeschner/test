# Hallenplan live (Prototyp, Variante B: 2.5D-Karte)

Klickbare Karte mit zwei Ebenen. Räume färben sich ein, wenn dort laut Programm gerade etwas läuft.
Tippen auf einen Raum zeigt dessen Tagesprogramm. Alle Daten im Repository sind **Beispieldaten**.

## Dateien

| Datei | Inhalt |
|---|---|
| `index.html` | Die komplette App (HTML, CSS, JS, keine Abhängigkeiten außer Google Fonts) |
| `rooms.json` | Raumflächen als Polygone in Pixelkoordinaten des Originalbilds, pro Ebene (`e1`, `e2`) |
| `sessions.json` | Programm: Raum-ID, Typ, Start, Ende, Status |
| `assets/ebene-1.webp`, `assets/ebene-2.webp` | Die beiden Ansichten (siehe unten) |

## Bilder

Die Bilder sind **nicht im Repository**, weil das Repository öffentlich ist und die Rechte am Plan
beim Betreiber liegen. Lege `ebene-1.webp` und `ebene-2.webp` selbst in `assets/` ab.
Es sind die beiden Isometrie-Ansichten, einzeln ausgeschnitten, Hintergrund transparent.
Ebene 1 wird bei `x=31, y=158` mit 1137 × 479 Pixeln platziert, Ebene 2 bei `x=108, y=584`
mit 1028 × 578 Pixeln. Das steht in `LEVELS` am Anfang des Skripts.

## Lokal starten

```bash
cd vilco-app-prototype
python3 -m http.server 8000
# http://localhost:8000
```

Die App lädt `rooms.json` und `sessions.json` per `fetch()`, daher reicht ein Doppelklick auf die Datei nicht.

## Datenformat

```json
// sessions.json
{ "id": "p3", "title": "…", "type": "panel|foto|workshop|sonst",
  "room": "e1_haupthalle", "start": "14:00", "end": "15:00", "status": "scheduled|cancelled" }
```

`room` ist die `id` aus `rooms.json`. Läuft etwas gerade? Das entscheidet nur der Vergleich von Uhrzeit und
Start/Ende im Browser. `demoMove` ist ein reines Demo-Feld für den Knopf „Raumwechsel simulieren“.

## Von Demo zu echtem Live-Betrieb

1. `sessions.json` durch einen Endpunkt ersetzen (Supabase, Firestore, eigene API). Die Struktur bleibt gleich.
   In `loadSessions()` steht heute ein Polling alle 30 Sekunden. Ein Realtime-Kanal ersetzt nur diese Funktion.
2. Datum statt nur Uhrzeit speichern (`start`/`end` als ISO-Zeit) und die Zeit vom Server holen, nicht vom Handy.
3. Raumwechsel und Absagen als Statusänderung am Eintrag pflegen. Push-Nachrichten kommen aus demselben Ereignis.
4. Modell und Programm lokal cachen, damit die Karte auch bei überlastetem Hallennetz funktioniert.

## Raumflächen anpassen

Die Flächen sind **Platzhalter**, von Hand über das Bild gelegt, die Namen sind geraten.
Oben rechts auf „Editor“ tippen: Fläche wählen, Punkte ziehen, Namen ändern, neue Flächen zeichnen.
„JSON kopieren“ liefert den Inhalt für `rooms.json`. Erhöhe dort `rev` um 1, damit alte lokale
Änderungen im Browser die neue Datei nicht überdecken.

## Später: echtes 3D

Dieselben `rooms.json`-IDs und dieselbe Programmlogik tragen weiter. Mit einem 3D-Modell (GLB, ein Mesh pro Raum,
Meshname = Raum-ID) ersetzt nur die Darstellung die SVG-Flächen.
