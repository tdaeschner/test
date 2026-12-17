#!/usr/bin/env python3
"""Erzeugt druckbare QR-Schilder „Du bist hier“, eines pro Raum.

Der QR-Code enthält  <Basis-URL>#hier=<Raum-ID>.  Wer ihn an der Tür scannt, öffnet die Hallenplan-App
und sieht sofort seinen Standort. Der Standort bleibt nur im Browser des Besuchers.

Aufruf:   python3 tools/make_qr.py https://example.org/hallenplan/ [--only e1_foyer,e0_foyer] [--out qr-schilder.html]
Benötigt: pip install qrcode
"""
import argparse, html, json
from pathlib import Path

import qrcode
import qrcode.image.svg

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('base', help='Adresse, unter der die App erreichbar ist (mit https://)')
ap.add_argument('--only', help='nur diese Raum-IDs, durch Komma getrennt')
ap.add_argument('--rooms', default=str(Path(__file__).resolve().parent.parent / 'rooms.json'))
ap.add_argument('--out', default='qr-schilder.html')
args = ap.parse_args()

if not args.base.startswith(('http://', 'https://')):
    ap.error('Die Basis-URL muss mit https:// beginnen, sonst öffnet das Handy sie nicht als Link.')
base = args.base.split('#')[0].split('?')[0]

data = json.load(open(args.rooms, encoding='utf-8'))
levels = {l['id']: l['name'] for l in data['levels']}
rooms = data['rooms']
if args.only:
    want = [x.strip() for x in args.only.split(',') if x.strip()]
    unknown = [x for x in want if x not in {r['id'] for r in rooms}]
    if unknown:
        ap.error('Unbekannte Raum-ID: ' + ', '.join(unknown))
    rooms = [r for r in rooms if r['id'] in want]

cards = []
for r in rooms:
    img = qrcode.make(f'{base}#hier={r["id"]}', image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    svg = img.to_string(encoding='unicode')
    cards.append(f'<figure><figcaption><b>{html.escape(r["name"])}</b><span>{html.escape(levels[r["level"]])}</span></figcaption>'
                 f'{svg}<p>Scannen: Du bist hier</p><code>{html.escape(r["id"])}</code></figure>')

Path(args.out).write_text(f'''<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>QR-Schilder Standort</title>
<style>
body{{font:16px/1.3 system-ui,sans-serif;margin:0;padding:12mm}}
main{{display:grid;grid-template-columns:repeat(2,1fr);gap:8mm}}
figure{{margin:0;border:1px solid #999;border-radius:4mm;padding:6mm;text-align:center;break-inside:avoid}}
figcaption{{display:flex;flex-direction:column;gap:1mm;font-size:20px}} figcaption span{{font-size:14px;color:#555}}
svg{{width:62mm;height:62mm;margin:4mm 0 1mm}} p{{margin:0;font-weight:600}} code{{font-size:10px;color:#777}}
@page{{size:A4;margin:10mm}}
</style></head><body><main>
{chr(10).join(cards)}
</main></body></html>''', encoding='utf-8')
print(f'{len(cards)} Schilder -> {args.out} (Link-Beispiel: {base}#hier={rooms[0]["id"]})')
