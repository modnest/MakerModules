"""Weitere Kennzeichnungen für die Platinen (SVG + KiCad-Footprints).

1. Schriftzug "MakerModules" in derselben Monoline-Schrift wie "modnest"
2. Lizenz-Badge CC BY-NC-SA (vier Kreis-Icons in Strichoptik), wahlweise mit
   Text "CC BY-NC-SA 4.0" darunter (KiCad-Strichschrift)

Aufruf:  python make_extras.py      (benötigt: pip install shapely)
Ausgabe: Logo/makermodules_wordmark.svg, Logo/license_cc-by-nc-sa.svg,
         Logo/modnest.pretty/*.kicad_mod
"""

import math
import uuid
from pathlib import Path

from shapely.geometry import LineString, LinearRing, MultiPolygon, box
from shapely.ops import unary_union

import generate_logo as G
import make_footprint as MF
from generate_logo import circle, f

HERE = Path(__file__).resolve().parent

# ---------------------------------------------------------------- Parameter
MM_TEXT = "MakerModules"
MM_W = 20                     # Strichstärke Schriftzug (Einheiten, x-Höhe 100)
MM_SIZES = (15, 20, 30)       # Breite in mm

BADGE_REF_MM = 12             # Bei dieser Badge-Breite ...
BADGE_REF_S_MM = 0.2          # ... ist der Strich so dick
BADGE_PITCH = 115             # Abstand der Icon-Mittelpunkte
BADGE_R = 50                  # Kreisradius (Mittellinie)
BS = BADGE_REF_S_MM * (3 * BADGE_PITCH + 2 * BADGE_R) / (BADGE_REF_MM - BADGE_REF_S_MM)
BADGE_SIZES = (12, 16)        # Breite in mm
LICENSE_TEXT = "CC BY-NC-SA 4.0"


# ---------------------------------------------------------------- Schriftzug
def word_geom(text, w, gap=20):
    L = G.letters(w)
    base = G.ASC
    x, shapes = 0.0, []
    for ch in text:
        wd, fn = L[ch]
        for item in fn(x, base):
            d, top = item if isinstance(item, tuple) else (item, base - G.ASC)
            for sub in MF.parse(d):
                pts = MF.sample(sub, 3)
                line = LinearRing(pts) if sub[2] else LineString(pts)
                g = line.buffer(w / 2, cap_style="flat", join_style="mitre",
                                mitre_limit=4, quad_segs=16)
                shapes.append(g.intersection(box(-1e4, top, 1e5, base)))
        x += wd + gap
    return unary_union(shapes), x - gap


def poly_to_svg_path(geom):
    geoms = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    out = []
    for g in geoms:
        for ring in [g.exterior, *g.interiors]:
            c = list(ring.coords)[:-1]
            out.append("M" + " L".join(f"{f(x)} {f(y)}" for x, y in c) + " Z")
    return " ".join(out)


def makermodules():
    geom, width = word_geom(MM_TEXT, MM_W)
    minx, miny, maxx, maxy = geom.bounds
    m = 10
    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{f(minx-m)} {f(miny-m)} '
           f'{f(maxx-minx+2*m)} {f(maxy-miny+2*m)}" width="{f(maxx-minx+2*m)}" '
           f'height="{f(maxy-miny+2*m)}">\n<title>MakerModules</title>\n'
           f'<path fill="#000" fill-rule="evenodd" d="{poly_to_svg_path(geom)}"/>\n</svg>\n')
    (HERE / "makermodules_wordmark.svg").write_text(svg, encoding="utf-8")

    for wmm in MM_SIZES:
        k = wmm / (maxx - minx)
        name = f"MakerModules_Schriftzug_{wmm}mm_SilkScreen"
        fp = MF.FP(name, k, (minx + maxx) / 2, (miny + maxy) / 2)
        MF.emit_fill_polys(fp, geom)
        fp.write(f"Schriftzug MakerModules, {wmm} mm breit")
        print(f"{name:42} {wmm:>3}x{(maxy-miny)*k:<5.1f} Strich {MM_W*k:.3f} mm")


# ---------------------------------------------------------------- Lizenz-Badge
def badge_parts():
    """Liefert (strich_pfade, füll_pfade) der vier Icons, Mittelpunkte auf y=0."""
    st, fi = [], []
    P = BADGE_PITCH

    def pt(cx, cy, r, deg):
        a = math.radians(deg)
        return cx + r * math.cos(a), cy + r * math.sin(a)

    # 1) CC: zwei "c", Öffnung nach rechts
    x = 0
    st.append(circle(x, 0, BADGE_R))
    for cx in (x - 19, x + 19):
        p0, p1 = pt(cx, 0, 13, -45), pt(cx, 0, 13, 45)
        st.append(f"M{f(p0[0])} {f(p0[1])} A13 13 0 1 0 {f(p1[0])} {f(p1[1])}")

    # 2) BY: Person (Kopf, Schultern/Arme, Rumpf, Beine)
    x = P
    st.append(circle(x, 0, BADGE_R))
    fi.append(circle(x, -28, 8))
    st.append(f"M{x-15} 14 V-3 A7 7 0 0 1 {x-8} -10 H{x+8} A7 7 0 0 1 {x+15} -3 V14")
    st.append(f"M{x} -10 V8 M{x-10} 34 L{x} 8 L{x+10} 34")

    # 3) NC: Dollarzeichen, diagonal durchgestrichen
    x = 2 * P
    st.append(circle(x, 0, BADGE_R))
    rx = ry = 10                                # KiCad-Bögen sind kreisförmig
    c1, c2 = -ry, ry
    a0, a1 = math.radians(-25), math.radians(155)
    q0 = (x + rx * math.cos(a0), c1 + ry * math.sin(a0))
    q1 = (x + rx * math.cos(a1), c2 + ry * math.sin(a1))
    st.append(f"M{f(q0[0])} {f(q0[1])} A{rx} {ry} 0 1 0 {x} 0 A{rx} {ry} 0 1 1 {f(q1[0])} {f(q1[1])}")
    st.append(f"M{x} -27 V27")
    s0, s1 = pt(x, 0, BADGE_R - 4, -135), pt(x, 0, BADGE_R - 4, 45)
    st.append(f"M{f(s0[0])} {f(s0[1])} L{f(s1[0])} {f(s1[1])}")

    # 4) SA: Kreispfeil, Pfeilspitze oben links nach unten zeigend
    x = 3 * P
    st.append(circle(x, 0, BADGE_R))
    r = 22
    e0, e1 = pt(x, 0, r, 135), pt(x, 0, r, -165)
    st.append(f"M{f(e0[0])} {f(e0[1])} A{r} {r} 0 1 0 {f(e1[0])} {f(e1[1])}")
    a = math.radians(-165)
    dx, dy = math.sin(a), -math.cos(a)          # Laufrichtung am Ende
    nx, ny = -dy, dx
    tip = (e1[0] + dx * 13, e1[1] + dy * 13)
    b1 = (e1[0] - dx * 2 + nx * 11, e1[1] - dy * 2 + ny * 11)
    b2 = (e1[0] - dx * 2 - nx * 11, e1[1] - dy * 2 - ny * 11)
    fi.append(f"M{f(tip[0])} {f(tip[1])} L{f(b1[0])} {f(b1[1])} L{f(b2[0])} {f(b2[1])} Z")
    return st, fi


class TextFP(MF.FP):
    def text(self, s, p, h, w, t):
        self.items.append(
            f'\t(fp_text user "{s}"\n\t\t(at {self.xy(p)} 0)\n\t\t(layer "{MF.LAYER}")\n'
            f'\t\t(uuid "{uuid.uuid4()}")\n'
            f'\t\t(effects (font (size {h:.3f} {w:.3f}) (thickness {t:.3f})))\n\t)\n')


def badge():
    st, fi = badge_parts()
    half = BADGE_R + BS / 2
    x0, x1 = -half, 3 * BADGE_PITCH + half
    m = 10
    body = (f'<g fill="none" stroke="#000" stroke-width="{f(BS)}" stroke-linecap="round" '
            f'stroke-linejoin="round">\n' + "".join(f'  <path d="{d}"/>\n' for d in st) +
            '</g>\n<g fill="#000">\n' + "".join(f'  <path d="{d}"/>\n' for d in fi) + "</g>\n")
    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{f(x0-m)} {f(-half-m)} '
           f'{f(x1-x0+2*m)} {f(2*half+2*m)}" width="{f(x1-x0+2*m)}" height="{f(2*half+2*m)}">\n'
           f'<title>CC BY-NC-SA</title>\n{body}</svg>\n')
    (HERE / "license_cc-by-nc-sa.svg").write_text(svg, encoding="utf-8")

    for wmm in BADGE_SIZES:
        k = wmm / (x1 - x0)
        for with_text in (False, True):
            name = f"Lizenz_CC-BY-NC-SA_{wmm}mm{'_Text' if with_text else ''}_SilkScreen"
            th = 1.0 * wmm / 12                # Texthöhe mm (1 mm bei 12 mm Breite)
            gap_mm = 0.5 * wmm / 12
            # Ursprung: Mitte des Gesamtblocks
            icon_h = 2 * half * k
            tot_h = icon_h + (gap_mm + th if with_text else 0)
            oy_units = -half + tot_h / 2 / k
            fp = TextFP(name, k, (x0 + x1) / 2, oy_units)
            for d in st:
                MF.emit_stroke(fp, d, BS)
            for d in fi:
                MF.emit_fill(fp, d)
            if with_text:
                ty = half + (gap_mm + th / 2) / k
                fp.text(LICENSE_TEXT, ((x0 + x1) / 2, ty), th, th * 0.8, max(0.15, th * 0.15))
            fp.write(f"Lizenzkennzeichnung CC BY-NC-SA 4.0, {wmm} mm breit"
                     + (", mit Text" if with_text else ""))
            print(f"{name:42} {wmm:>3}x{tot_h:<5.1f} Strich {BS*k:.3f} mm")


if __name__ == "__main__":
    MF.OUT.mkdir(exist_ok=True)
    makermodules()
    badge()
