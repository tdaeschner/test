#!/usr/bin/env python3
"""Erzeugt druckfertige QR-Codes (SVG + PNG) für alle Adventsfenster.

Aufruf:  python3 make_qr.py https://DEIN-NAME.github.io/test/
Ergebnis: Ordner qr/ mit fenster-1.svg, fenster-1.png, ...
"""
import re
import sys
from pathlib import Path

import segno

if len(sys.argv) != 2:
    sys.exit(__doc__)

base = sys.argv[1].rstrip("/") + "/"
nummern = sorted(int(n) for n in re.findall(r"^\s{2}(\d+):\s*\{", Path("stories.js").read_text(encoding="utf-8"), re.M))
out = Path("qr")
out.mkdir(exist_ok=True)

for n in nummern:
    url = f"{base}?fenster={n}"
    qr = segno.make(url, error="q")  # hohe Fehlerkorrektur: robust beim Ausdrucken/Laminieren
    qr.save(out / f"fenster-{n}.svg", scale=10, border=4, dark="#2b1a12")
    qr.save(out / f"fenster-{n}.png", scale=20, border=4, dark="#2b1a12")
    print(f"Fenster {n}: {url}")

# Ein Sammel-QR-Code, der immer das aktuellste Fenster zeigt
qr = segno.make(base, error="q")
qr.save(out / "aktuell.svg", scale=10, border=4, dark="#2b1a12")
qr.save(out / "aktuell.png", scale=20, border=4, dark="#2b1a12")
print(f"Sammel-QR (immer das neueste Fenster): {base}")
