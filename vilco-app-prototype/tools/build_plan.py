#!/usr/bin/env python3
"""Erzeugt aus den Vectorworks-Grundrissen (PDF) die Isometrie-Ebenen und rooms.json.

Aufruf:  python3 tools/build_plan.py <grundplaene.pdf>
Ausgabe: assets/e0-floor.svg, e0-walls.svg, e1-floor.svg, e1-walls.svg und rooms.json

Abhängigkeiten: pymupdf, shapely, opencv-python-headless, numpy
Die PDF-Seiten (Index ab 0): 0 = E0 Grundriss, 3 = E1 Grundriss,
9 = E0 Übersicht (Flächen), 12 = E1 Übersicht (Flächen).
"""
import sys, json, math, pathlib
import numpy as np, cv2, pymupdf as fitz
from shapely.geometry import Polygon, MultiPolygon, box
from shapely.ops import unary_union

PDF = sys.argv[1]
OUT = pathlib.Path(__file__).resolve().parent.parent
ROI = (335, 65, 905, 745)          # Ausschnitt der Pläne in PDF-Punkten
S = 4                              # Pixel pro Punkt beim Rastern
C, R = 0.9, 0.5                    # Isometrie: Breite pro Punkt, Neigung (2:1)
WALL_H, SLAB = 10, 4               # Wandhöhe und Deckenstärke in Bildpunkten
PT_PER_M = 7.115                   # aus Saalmaß 44,22 m = 314,65 pt

def proj(x, y):
    # Ost = rechts oben, Süd = rechts unten (Blick von Südwest nach Nordost)
    return ((x + y) * C, (y - x) * C * R)

# ---- Flächen aus den Übersichtsseiten --------------------------------------
def verts(d):
    pts = []
    for it in d['items']:
        k = it[0]
        if k == 'l':
            for p in (it[1], it[2]):
                if not pts or abs(pts[-1][0] - p.x) > .05 or abs(pts[-1][1] - p.y) > .05:
                    pts.append((p.x, p.y))
        elif k == 're':
            r = it[1]; pts += [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
    if len(pts) > 1 and pts[0] == pts[-1]: pts = pts[:-1]
    return pts

def largest(g):
    return max(g.geoms, key=lambda x: x.area) if hasattr(g, 'geoms') else g

def drawing_poly(page, idx):
    p = Polygon(verts(page.get_drawings()[idx]))
    return largest(p if p.is_valid else p.buffer(0))

def rect(x0, y0, x1, y1): return box(x0, y0, x1, y1)

doc = fitz.open(PDF)
p10, p13 = doc[9], doc[12]
# Gartensaal 1: vier kleine Räume in der westlichen Spalte (Maße aus dem Plan)
gx0, gy0, gy1 = 512.03, 82.49, 203.56
gx1 = gx0 + 7.56 * PT_PER_M
rows = [5.22, 3.89, 3.89, 4.12]; tot = sum(rows); ys = [gy0]
for r in rows: ys.append(ys[-1] + r / tot * (gy1 - gy0))

# id, Ebene, Name, Fläche in m², Polygon (PDF-Punkte)
ROOMS = [
 ('e0_gs1',  'e0', 'Gartensaal 1',      185,  drawing_poly(p10, 11669)),
 ('e0_gs2',  'e0', 'Gartensaal 2',      140,  drawing_poly(p10, 11668)),
 ('e0_gs3',  'e0', 'Gartensaal 3',      240,  drawing_poly(p10, 11667)),
 ('e0_gs1a', 'e0', 'Gartensaal 1a',      41,  rect(gx0, ys[0], gx1, ys[1])),
 ('e0_gs1b', 'e0', 'Gartensaal 1b',      29.5, rect(gx0, ys[1], gx1, ys[2])),
 ('e0_gs1c', 'e0', 'Gartensaal 1c',      30,  rect(gx0, ys[2], gx1, ys[3])),
 ('e0_gs1d', 'e0', 'Gartensaal 1d',      31,  rect(gx0, ys[3], gx1, ys[4])),
 ('e0_foyer_gs', 'e0', 'Foyer Gartensaal', 200, drawing_poly(p10, 11658)),
 ('e0_foyer', 'e0', 'Foyer',            950,  drawing_poly(p10, 11657)),
 ('e0_flaeche168', 'e0', 'Bereich 168 m²', 168, drawing_poly(p10, 11666)),
 ('e0_kurhaus_foyer', 'e0', 'Kurhaus Foyer', 190, drawing_poly(p10, 5)),
 ('e0_kurhaus_zugang', 'e0', 'Kurhaus Zugang', 53, drawing_poly(p10, 6)),
 ('e1_saal_west', 'e1', 'Großer Saal West', 478, drawing_poly(p13, 8121)),
 ('e1_saal_mitte', 'e1', 'Großer Saal Mitte', 330, drawing_poly(p13, 8122)),
 ('e1_saal_ost', 'e1', 'Großer Saal Ost', 417, drawing_poly(p13, 8123)),
 ('e1_nr82', 'e1', 'Nebenraum 82,5 m²', 82.5, drawing_poly(p13, 8119)),
 ('e1_nr24', 'e1', 'Nebenraum 24 m²', 24,   drawing_poly(p13, 8111)),
 ('e1_nr54', 'e1', 'Nebenraum 54 m²', 54,   drawing_poly(p13, 8120)),
 ('e1_foyer', 'e1', 'Foyer',           973,  drawing_poly(p13, 8118)),
 ('e1_kurhaus_saal', 'e1', 'Kurhaus Saal', 496, drawing_poly(p13, 6)),
 ('e1_kurhaus_nord', 'e1', 'Kurhaus Nordraum', 120, drawing_poly(p13, 41)),
]
GROUPS = {
 'e1_saal': {'name': 'Großer Saal', 'rooms': ['e1_saal_west', 'e1_saal_mitte', 'e1_saal_ost']},
 'e0_gartensaal': {'name': 'Gartensaal', 'rooms': ['e0_gs1', 'e0_gs2', 'e0_gs3']},
}

# ---- Wände aus dem Raster ---------------------------------------------------
def wall_polys(page):
    clip = fitz.Rect(*ROI)
    pix = page.get_pixmap(matrix=fitz.Matrix(S, S), colorspace=fitz.csGRAY, alpha=False, clip=clip)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    m = (a < 90).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
    # Kompassrose entfernen
    x0, y0, x1, y1 = [int(v * S) for v in (440 - ROI[0], 510 - ROI[1], 490 - ROI[0], 555 - ROI[1])]
    m[y0:y1, x0:x1] = 0
    cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    to_pt = lambda c: [(ROI[0] + p[0][0] / S, ROI[1] + p[0][1] / S) for p in c]
    polys = []
    for i, c in enumerate(cnts):
        if hier[0][i][3] != -1 or len(c) < 3: continue
        holes = []; j = hier[0][i][2]
        while j != -1:
            if len(cnts[j]) >= 3: holes.append(to_pt(cnts[j]))
            j = hier[0][j][0]
        try:
            p = Polygon(to_pt(c), holes)
            if not p.is_valid: p = p.buffer(0)
            if p.area >= 3: polys.append(p.simplify(0.3, preserve_topology=True))
        except Exception:
            pass
    return unary_union(polys)

def parts(g):
    if g.is_empty: return []
    return list(g.geoms) if hasattr(g, 'geoms') else [g]

def ring_d(coords, dx=0, dy=0):
    pts = [proj(x, y) for x, y in coords]
    return 'M' + 'L'.join(f'{p[0] + dx:.1f} {p[1] + dy:.1f}' for p in pts) + 'Z'

def geom_d(g, dx=0, dy=0):
    out = []
    for p in parts(g):
        if p.geom_type != 'Polygon': continue
        out.append(ring_d(p.exterior.coords, dx, dy))
        for h in p.interiors: out.append(ring_d(h.coords, dx, dy))
    return ''.join(out)

levels = {}
for lid, pno in (('e0', 0), ('e1', 3)):
    walls = wall_polys(doc[pno])
    areas = unary_union([r[4] for r in ROOMS if r[1] == lid])
    closed = walls.buffer(6).buffer(-6)
    shell = unary_union([Polygon(p.exterior) for p in parts(closed) if p.geom_type == 'Polygon'])
    foot = unary_union([shell, areas.buffer(0.5)]).buffer(0)
    foot = unary_union([Polygon(p.exterior) for p in parts(foot) if p.geom_type == 'Polygon']).simplify(0.6)
    levels[lid] = dict(walls=walls, foot=foot)

# gemeinsame Bildgrenzen, damit beide Ebenen deckungsgleich bleiben
xs, ys_ = [], []
for L in levels.values():
    for g in (L['walls'], L['foot']):
        for p in parts(g):
            for x, y in p.exterior.coords:
                px, py = proj(x, y); xs.append(px); ys_.append(py)
PAD = 24
minx, miny = min(xs) - PAD, min(ys_) - WALL_H - PAD
W, H = math.ceil(max(xs) + PAD - minx), math.ceil(max(ys_) + SLAB + PAD - miny)
def shift(coords): return [(proj(x, y)[0] - minx, proj(x, y)[1] - miny) for x, y in coords]

def lerp(c0, c1, t): return '#%02x%02x%02x' % tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))

def d_shift(g):  # Pfad mit Bildverschiebung für die gemeinsame Bildgrenze
    out = []
    for p in parts(g):
        if p.geom_type != 'Polygon': continue
        for ring in [p.exterior] + list(p.interiors):
            pts = shift(ring.coords)
            out.append('M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in pts) + 'Z')
    return ''.join(out)

(OUT / 'assets').mkdir(exist_ok=True)
for lid, L in levels.items():
    foot_d, walls_d = d_shift(L['foot']), d_shift(L['walls'])
    floor = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
             f'<path d="{foot_d}" transform="translate(0,{SLAB})" fill="#97a0b0" fill-rule="evenodd"/>'
             f'<path d="{foot_d}" fill="#eceff4" stroke="#b7bfcc" stroke-width="0.8" stroke-linejoin="round" fill-rule="evenodd"/></svg>')
    layers = []
    n = WALL_H
    for k in range(0, n):
        layers.append(f'<use href="#w" y="{-k}" fill="{lerp((140,149,165), (190,197,210), k / n)}"/>')
    layers.append(f'<use href="#w" y="{-n}" fill="#f7f8fa" stroke="#4f586d" stroke-width="0.7" stroke-linejoin="round"/>')
    wsvg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
            f'<defs><path id="w" fill-rule="evenodd" d="{walls_d}"/></defs>' + ''.join(layers) + '</svg>')
    (OUT / 'assets' / f'{lid}-floor.svg').write_text(floor, encoding='utf-8')
    (OUT / 'assets' / f'{lid}-walls.svg').write_text(wsvg, encoding='utf-8')
    print(lid, 'Wandpolygone', len(parts(L['walls'])), 'Floor', len(floor) // 1024, 'kB', 'Walls', len(wsvg) // 1024, 'kB')

rooms = []
for rid, lid, name, area, poly in ROOMS:
    print(f'{rid:18s} Soll {area:7.1f} m²  Plan {poly.area / PT_PER_M ** 2:7.1f} m²')
    ring = shift(poly.exterior.coords)[:-1]
    c = poly.centroid
    if not poly.contains(c): c = poly.representative_point()
    lx, ly = shift([(c.x, c.y)])[0]
    rooms.append(dict(id=rid, level=lid, name=name, area=area,
                      poly=[[round(x, 1), round(y, 1)] for x, y in ring], label=[round(lx, 1), round(ly, 1)]))
data = dict(rev=2,
            levels=[dict(id='e0', name='E0', floor='assets/e0-floor.svg', walls='assets/e0-walls.svg', w=W, h=H),
                    dict(id='e1', name='E1', floor='assets/e1-floor.svg', walls='assets/e1-walls.svg', w=W, h=H)],
            groups=GROUPS, rooms=rooms)
with open(OUT / 'rooms.json', 'w', encoding='utf-8') as f:
    iso = dict(c=C, r=R, ptPerM=PT_PER_M)   # für Entfernungen im Client: Bildpunkt -> Meter
    f.write('{\n "rev": %d,\n "iso": %s,\n "levels": %s,\n "groups": %s,\n "rooms": [\n' % (data['rev'], json.dumps(iso), json.dumps(data['levels'], ensure_ascii=False), json.dumps(GROUPS, ensure_ascii=False))
            + ',\n'.join('  ' + json.dumps(r, ensure_ascii=False) for r in rooms) + '\n ]\n}\n')
print('Bild', W, 'x', H, '| Räume', len(rooms))
