#!/usr/bin/env python3
"""Schlägt Beacon-Positionen für die grobe Indoor-Ortung vor und schreibt beacons.json (+ Montageliste als CSV).

Regel: jeder Raum bekommt mindestens einen Beacon, große Räume einen je ~250 m² (gleichmäßig verteilt).
Räume, die andere, kleinere Räume umschließen (Gartensaal 1 mit den Slots 1a–d), bekommen ihren Beacon
nur in der Restfläche. Beacon-Nummern: major = Ebene (E0 = 0, E1 = 1), minor = laufende Nummer.

Aufruf:   python3 tools/plan_beacons.py [--csv beacon-liste.csv]
Benötigt: pip install shapely numpy
"""
import argparse, csv, json, math
from pathlib import Path

import numpy as np
from shapely import contains_xy
from shapely.geometry import Point, Polygon
from shapely.ops import nearest_points
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent.parent
M2_PER_BEACON = 250     # Fläche, die ein Beacon grob abdecken soll
EDGE = 1.0              # Abstand zur Wand in Metern, wenn es die Form zulässt

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--csv', default='beacon-liste.csv')
ap.add_argument('--mount', choices=['mitte', 'wand', 'wand-egal'], default='mitte',
                help='mitte: frei im Raum; wand: an die nächste Wand, bevorzugt Außen- oder Flurwände statt Wände '
                     'zu einem Nachbarraum; wand-egal: an die nächste Wand, auch zum Nachbarraum (ungünstigster Fall)')
ap.add_argument('--out', default=str(Path(__file__).resolve().parent.parent / 'beacons.json'))
args = ap.parse_args()

data = json.load(open(HERE / 'rooms.json', encoding='utf-8'))
iso = data['iso']; C, R, PT = iso['c'], iso['r'], iso['ptPerM']
lv_no = {l['id']: i for i, l in enumerate(data['levels'])}


def to_m(X, Y):          # Bildpunkt -> Meter (beliebiger, aber fester Ursprung)
    return ((X / C - Y / (C * R)) / 2 / PT, (X / C + Y / (C * R)) / 2 / PT)


def to_px(x, y):         # Meter -> Bildpunkt
    return ((x + y) * PT * C, (y - x) * PT * C * R)


polys = {r['id']: Polygon([to_m(*p) for p in r['poly']]).buffer(0) for r in data['rooms']}
beacons, summary = [], []
for lid in lv_no:
    rooms = [r for r in data['rooms'] if r['level'] == lid]
    for r in sorted(rooms, key=lambda r: -polys[r['id']].area):
        poly = polys[r['id']]
        kids = [polys[o['id']] for o in rooms if o['id'] != r['id'] and polys[o['id']].area < poly.area and poly.contains(polys[o['id']].representative_point())]
        eff = poly.difference(unary_union(kids)) if kids else poly
        if eff.is_empty or eff.area < 5:
            eff = poly
        inner = eff.buffer(-EDGE)
        area = eff.area
        n = max(1, math.ceil(area / M2_PER_BEACON))
        region = inner if (not inner.is_empty and inner.area > 0.5 * area) else eff
        x0, y0, x1, y1 = region.bounds
        gx, gy = np.meshgrid(np.arange(x0, x1, 1.0), np.arange(y0, y1, 1.0))
        pts = np.column_stack([gx.ravel(), gy.ravel()])
        pts = pts[contains_xy(region, pts[:, 0], pts[:, 1])]
        if len(pts) == 0:
            c = region.representative_point(); pts = np.array([[c.x, c.y]])
        # Farthest-first als Start, dann k-means (deterministisch)
        cen = [pts[np.argmin(((pts - pts.mean(0)) ** 2).sum(1))]]
        while len(cen) < min(n, len(pts)):
            d = np.min([((pts - c) ** 2).sum(1) for c in cen], axis=0); cen.append(pts[np.argmax(d)])
        cen = np.array(cen)
        for _ in range(25):
            lab = np.argmin(((pts[:, None, :] - cen[None]) ** 2).sum(2), axis=1)
            cen = np.array([pts[lab == k].mean(0) if np.any(lab == k) else cen[k] for k in range(len(cen))])
        # auf einen Punkt innerhalb des Raums einrasten
        cen = [pts[np.argmin(((pts - c) ** 2).sum(1))] for c in cen]
        if args.mount != 'mitte':
            edge = eff.exterior if eff.geom_type == 'Polygon' else max(eff.geoms, key=lambda g: g.area).exterior
            others = unary_union([polys[o['id']] for o in rooms if o['id'] != r['id'] and not poly.contains(polys[o['id']].representative_point())])
            free = edge.difference(others.buffer(1.0)) if args.mount == 'wand' else edge
            target = free if (not free.is_empty and free.length > 2) else edge
            moved = []
            for c in cen:
                w = nearest_points(target, Point(c))[0]
                v = np.array([c[0] - w.x, c[1] - w.y]); d = np.linalg.norm(v)
                moved.append(np.array([w.x, w.y]) + (v / d * 0.3 if d > 0.3 else 0))   # 30 cm vor der Wand
            cen = moved
        for c in sorted(cen, key=lambda c: (c[1] - c[0], c[0] + c[1])):
            minor = sum(1 for b in beacons if b['major'] == lv_no[lid]) + 1
            X, Y = to_px(c[0], c[1])
            beacons.append(dict(id=f'{lv_no[lid]}-{minor}', major=lv_no[lid], minor=minor, room=r['id'], level=lid,
                                x=round(X, 1), y=round(Y, 1), mx=round(float(c[0]), 1), my=round(float(c[1]), 1)))
        summary.append((lid, r['name'], round(area), len(cen)))

out = dict(uuid=None, txPower=-59, note='uuid = eigene UUID der Beacons eintragen. major = Ebene, minor = laufende Nummer. '
           'x/y in Kartenpunkten, mx/my in Metern (Ursprung beliebig).', beacons=beacons)
Path(args.out).write_text('{\n "uuid": null,\n "txPower": -59,\n "note": %s,\n "beacons": [\n%s\n ]\n}\n' % (
    json.dumps(out['note'], ensure_ascii=False), ',\n'.join('  ' + json.dumps(b, ensure_ascii=False) for b in beacons)), encoding='utf-8')
names = {r['id']: r['name'] for r in data['rooms']}
with open(args.csv, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f, delimiter=';'); w.writerow(['Beacon', 'Major', 'Minor', 'Ebene', 'Raum', 'Raum-ID', 'x [m]', 'y [m]'])
    for b in beacons:
        w.writerow([b['id'], b['major'], b['minor'], b['level'].upper(), names[b['room']], b['room'], b['mx'], b['my']])
for lid, name, area, n in summary:
    print(f'{lid.upper()} {name:22s} {area:5d} m²  {n} Beacon')
print(f'Summe: {len(beacons)} Beacons -> {args.out}, {args.csv}')
