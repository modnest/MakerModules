"""modunest-Logo -> KiCad-Footprints (Silkscreen).

Icon     : native Linien / Bögen / Kreise (runde Enden = wie im SVG), Zahnräder
           und Breadboard-Löcher als gefüllte Flächen.
Schrift  : gefüllte Polygone (eckige Strichenden wie im SVG), via shapely.

Aufruf:  python make_footprint.py      (benötigt: pip install shapely)
Ausgabe: Logo/modunest.pretty/*.kicad_mod
"""

import math
import re
import uuid
from pathlib import Path

from shapely.geometry import LineString, LinearRing, Polygon, MultiPolygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

import generate_logo as G

OUT = Path(__file__).resolve().parent / "modunest.pretty"
LAYER = "F.SilkS"

ICON_SIZES = (15, 20, 30)        # Breite in mm
LOGO_SIZES = (20, 30, 40)        # Breite in mm (Icon + Schriftzug)


# ------------------------------------------------------------ SVG-Pfade lesen
def parse(d):
    """Eigene Pfade (nur absolute M L H V A Z) -> Liste von Teilpfaden.
    Teilpfad = (startpunkt, [segmente], geschlossen)
    Segment  = ("L", p0, p1) | ("A", p0, p1, rx, ry, large, sweep)"""
    toks = re.findall(r"[MLHVAZ]|-?\d*\.?\d+(?:e-?\d+)?", d)
    subs, i, cur, start, segs = [], 0, None, None, []
    num = lambda: float(toks[i])
    while i < len(toks):
        c = toks[i]; i += 1
        if c == "M":
            if segs or start is not None and segs:
                subs.append((start, segs, False))
            start = cur = (float(toks[i]), float(toks[i + 1])); i += 2; segs = []
        elif c == "L":
            p = (float(toks[i]), float(toks[i + 1])); i += 2
            segs.append(("L", cur, p)); cur = p
        elif c == "H":
            p = (float(toks[i]), cur[1]); i += 1
            segs.append(("L", cur, p)); cur = p
        elif c == "V":
            p = (cur[0], float(toks[i])); i += 1
            segs.append(("L", cur, p)); cur = p
        elif c == "A":
            rx, ry, _rot, la, sw, x, y = (float(t) for t in toks[i:i + 7]); i += 7
            p = (x, y)
            segs.append(("A", cur, p, rx, ry, int(la), int(sw))); cur = p
        elif c == "Z":
            if math.dist(cur, start) > 1e-6:
                segs.append(("L", cur, start))
            subs.append((start, segs, True)); segs = []; cur = start; start = None
    if segs:
        subs.append((start, segs, False))
    return subs


def arc_center(p0, p1, rx, ry, la, sw):
    """SVG-Endpunkt-Bogen (Rotation 0) -> Mittelpunkt, Startwinkel, Winkelspanne."""
    x1, y1 = p0; x2, y2 = p1
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    lam = (dx / rx) ** 2 + (dy / ry) ** 2
    if lam > 1:
        rx *= math.sqrt(lam); ry *= math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * dy * dy - ry * ry * dx * dx
    den = rx * rx * dy * dy + ry * ry * dx * dx
    co = math.sqrt(max(0, num / den)) * (-1 if la == sw else 1)
    cxp, cyp = co * rx * dy / ry, -co * ry * dx / rx
    cx, cy = cxp + (x1 + x2) / 2, cyp + (y1 + y2) / 2
    a1 = math.atan2((dy - cyp) / ry, (dx - cxp) / rx)
    a2 = math.atan2((-dy - cyp) / ry, (-dx - cxp) / rx)
    da = a2 - a1
    if sw and da < 0:
        da += 2 * math.pi
    if not sw and da > 0:
        da -= 2 * math.pi
    return (cx, cy), rx, ry, a1, da


def sample(sub, step_deg=4):
    """Teilpfad -> Punktliste (Bögen fein unterteilt)."""
    start, segs, _ = sub
    pts = [start]
    for s in segs:
        if s[0] == "L":
            pts.append(s[2])
        else:
            (cx, cy), rx, ry, a1, da = arc_center(*s[1:])
            n = max(2, int(abs(math.degrees(da)) / step_deg))
            for k in range(1, n + 1):
                a = a1 + da * k / n
                pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


# ------------------------------------------------------------ KiCad-Ausgabe
class FP:
    def __init__(self, name, k, ox, oy):
        self.name, self.k, self.ox, self.oy = name, k, ox, oy
        self.items = []

    def xy(self, p):
        return f"{(p[0] - self.ox) * self.k:.4f} {(p[1] - self.oy) * self.k:.4f}"

    def _tail(self, width, fill):
        return (f"\t\t(stroke (width {width * self.k:.4f}) (type solid))\n"
                f"\t\t(fill {'yes' if fill else 'no'})\n"
                f"\t\t(layer \"{LAYER}\")\n\t\t(uuid \"{uuid.uuid4()}\")\n\t)\n")

    def line(self, p0, p1, w):
        self.items.append(f"\t(fp_line\n\t\t(start {self.xy(p0)})\n\t\t(end {self.xy(p1)})\n"
                          + self._tail(w, False).replace("\t\t(fill no)\n", ""))

    def arc(self, p0, pm, p1, w):
        self.items.append(f"\t(fp_arc\n\t\t(start {self.xy(p0)})\n\t\t(mid {self.xy(pm)})\n"
                          f"\t\t(end {self.xy(p1)})\n"
                          + self._tail(w, False).replace("\t\t(fill no)\n", ""))

    def circle(self, c, r, w, fill=False):
        self.items.append(f"\t(fp_circle\n\t\t(center {self.xy(c)})\n"
                          f"\t\t(end {self.xy((c[0] + r, c[1]))})\n" + self._tail(w, fill))

    def poly(self, pts):
        body = " ".join(f"(xy {self.xy(p)})" for p in pts)
        self.items.append(f"\t(fp_poly\n\t\t(pts {body})\n" + self._tail(0, True))

    def write(self, descr):
        h = (f'(footprint "{self.name}"\n\t(version 20260206)\n\t(generator "modunest_make_footprint")\n'
             f'\t(layer "F.Cu")\n\t(descr "{descr}")\n\t(tags "Logo modunest")\n')
        for prop, val, lay in (("Reference", "REF**", "F.SilkS"), ("Value", self.name, "F.Fab")):
            h += (f'\t(property "{prop}" "{val}"\n\t\t(at 0 0 0)\n\t\t(layer "{lay}")\n'
                  f'\t\t(hide yes)\n\t\t(uuid "{uuid.uuid4()}")\n'
                  f'\t\t(effects (font (size 1 1) (thickness 0.15)))\n\t)\n')
        h += "\t(attr board_only exclude_from_pos_files exclude_from_bom)\n"
        (OUT / f"{self.name}.kicad_mod").write_text(h + "".join(self.items) + ")\n",
                                                   encoding="utf-8")


def is_circle(sub):
    _, segs, closed = sub
    return (closed and len(segs) == 2 and all(s[0] == "A" for s in segs)
            and abs(segs[0][3] - segs[1][3]) < 1e-6)


def emit_stroke(fp, d, w):
    for sub in parse(d):
        if is_circle(sub):
            (c, r, *_r) = arc_center(*sub[1][0][1:])
            fp.circle(c, r, w)
            continue
        for s in sub[1]:
            if s[0] == "L":
                if math.dist(s[1], s[2]) > 1e-6:
                    fp.line(s[1], s[2], w)
            else:
                (cx, cy), rx, _, a1, da = arc_center(*s[1:])
                am = a1 + da / 2
                fp.arc(s[1], (cx + rx * math.cos(am), cy + rx * math.sin(am)), s[2], w)


def keyhole(poly):
    """Polygon mit Löchern -> ein einziger Umriss (Stegverbindung zu jedem Loch)."""
    poly = orient(poly, 1.0)
    ring = list(poly.exterior.coords)[:-1]
    for hole in poly.interiors:
        h = list(hole.coords)[:-1]
        best = min(((math.dist(a, b), i, j) for i, a in enumerate(ring)
                    for j, b in enumerate(h)))
        _, i, j = best
        ring = ring[:i + 1] + h[j:] + h[:j + 1] + ring[i:]
    return ring


def emit_fill_polys(fp, geom):
    geoms = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    for g in geoms:
        fp.poly(keyhole(g))


def emit_fill(fp, d):
    subs = parse(d)
    if len(subs) == 1 and is_circle(subs[0]):
        c, r, *_ = arc_center(*subs[0][1][0][1:])
        fp.circle(c, r / 2, r, fill=True)   # gefüllter Kreis: Mittellinie r/2, Breite r
        return
    outer, holes = sample(subs[0]), [sample(s) for s in subs[1:]]
    emit_fill_polys(fp, Polygon(outer, holes))


def wordmark_geom(scale, dx, dy):
    shapes = []
    for d in G.wordmark()[0]:
        for sub in parse(d):
            pts = [(dx + x * scale, dy + y * scale) for x, y in sample(sub, 3)]
            line = LinearRing(pts) if sub[2] else LineString(pts)
            shapes.append(line.buffer(G.W * scale / 2, cap_style="flat",
                                      join_style="mitre", quad_segs=16))
    return unary_union(shapes)


# ------------------------------------------------------------ Hauptprogramm
def build(name, width_mm, with_word, descr):
    strokes, fills, iw, ih, itop = G.icon()
    left = -G.S / 2
    total_w = iw - left
    k = width_mm / total_w
    bottom = ih
    word = None
    if with_word:
        _, ww, wh = G.wordmark()
        sc = (iw - G.S / 2) / ww
        wy = ih + 70
        word = wordmark_geom(sc, 0, wy)
        bottom = wy + wh * sc
    ox, oy = (left + iw) / 2, (itop + bottom) / 2
    fp = FP(name, k, ox, oy)
    for d in strokes:
        emit_stroke(fp, d, G.S)
    for d in fills:
        emit_fill(fp, d)
    if word is not None:
        emit_fill_polys(fp, word)
    fp.write(descr)
    return k, (bottom - itop) * k


def main():
    OUT.mkdir(exist_ok=True)
    print(f"{'Footprint':32} {'Größe mm':>12} {'Strich':>7} {'Via-Loch':>9} {'Via-Lücke':>9} {'Schrift':>8}")
    for w in ICON_SIZES:
        n = f"modunest_Icon_{w}mm_SilkScreen"
        k, h = build(n, w, False, f"modunest Logo, nur Icon, {w} mm breit")
        report(n, w, h, k)
    for w in LOGO_SIZES:
        n = f"modunest_Logo_{w}mm_SilkScreen"
        k, h = build(n, w, True, f"modunest Logo mit Schriftzug, {w} mm breit")
        report(n, w, h, k)


def report(n, w, h, k):
    hole = 2 * (G.R_VIA - G.S / 2) * k          # freie Öffnung im Via
    gap = (48 - 2 * (G.R_VIA + G.S / 2)) * k     # Lücke zwischen zwei Vias
    _, ww, _ = G.wordmark()
    word = G.W * (G.icon()[2] - G.S / 2) / ww * k if "Logo" in n else float("nan")
    print(f"{n:32} {w:>5}x{h:<6.1f} {G.S*k:7.3f} {hole:9.3f} {gap:9.3f} {word:8.3f}")


if __name__ == "__main__":
    main()
