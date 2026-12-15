"""Kombination Logo + Schriftzüge + Lizenz als ein Footprint und Test-Platine
für ein Rendering mit kicad-cli.

  [Icon]  [  Marke      ]  [CC BY NC SA]
          [MakerModules ]  [CC BY-NC-SA 4.0]

Alle Blöcke haben die Höhe des Icons. Strichstärke überall gleich (STROKE_MM),
Schrift minimal kräftiger (TEXT_MM).

Aufruf:  python make_board_preview.py [Markenname]
Ausgabe: modnest.pretty/Kennzeichnung_<Marke>_SilkScreen.kicad_mod,
         _preview/preview.kicad_pcb, _preview/render.png
"""

import re
import subprocess
import sys
from pathlib import Path

import generate_logo as G
import make_footprint as MF
import make_extras as X

HERE = Path(__file__).resolve().parent
KICAD_CLI = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
LAYER_SRC = HERE.parent / "PowerSupply" / "48V EPR Netzteil.kicad_pcb"

BRAND = sys.argv[1] if len(sys.argv) > 1 else "modnest"
ICON_W = 20.0          # mm
GAP = 3.0              # mm zwischen den Blöcken
WORD_GAP = 1.2         # mm zwischen den Schriftzügen
STROKE_MM = ICON_W * G.S / (G.icon()[2] + G.S / 2)   # Strich des Icons
TEXT_MM = 1.15 * STROKE_MM
LIC_TH = 1.4           # Texthöhe Lizenztext (mm)
LIC_GAP = 0.5


class Placer(X.TextFP):
    def place(self, k, xmin, ymin, px, py):
        """Einheiten-Koordinaten mit Faktor k so legen, dass (xmin, ymin) auf (px, py) mm liegt."""
        self.k, self.ox, self.oy = k, xmin - px / k, ymin - py / k


def word_fit(text, width_mm, w=None):
    """Schriftzug auf Breite width_mm. Ohne w: Strich = TEXT_MM.
    Mit w: feste Strichstärke in Einheiten (gleiches Verhältnis zur Schriftgröße).
    Gibt (geom, k, bounds, w)."""
    fixed = w is not None
    w = w or 15.0
    for _ in range(4 if not fixed else 0):   # Strich hängt von Skalierung ab
        geom, _ = X.word_geom(text, w)
        x0, y0, x1, y1 = geom.bounds
        k = width_mm / (x1 - x0)
        w = TEXT_MM / k
    geom, _ = X.word_geom(text, w)
    return geom, width_mm / (geom.bounds[2] - geom.bounds[0]), geom.bounds, w


def build():
    fp = Placer(f"Kennzeichnung_{BRAND}_SilkScreen", 1, 0, 0)

    # --- Icon ---------------------------------------------------------
    strokes, fills, iw, ih, itop = G.icon()
    left = -G.S / 2
    ki = ICON_W / (iw - left)
    H = (ih - itop) * ki
    fp.place(ki, left, itop, 0, 0)
    for d in strokes:
        MF.emit_stroke(fp, d, G.S)
    for d in fills:
        MF.emit_fill(fp, d)
    x = ICON_W + GAP

    # --- Schriftzüge: gleiche Breite, zusammen so hoch wie das Icon ----------
    # Höhe ~ Breite * (h/b); Breite so wählen, dass Summe + Abstand = H
    # beide Schriftzüge mit gleichem Strich/Schriftgröße-Verhältnis
    # (Strich von "MakerModules" = TEXT_MM, die größere Marke entsprechend kräftiger)
    wd = 30.0
    for _ in range(4):
        gm, km, bm, wu = word_fit("MakerModules", wd)
        gb, kb, bb, _ = word_fit(BRAND, wd, wu)
        hsum = (bb[3] - bb[1]) * kb + (bm[3] - bm[1]) * km
        wd *= (H - WORD_GAP) / hsum
    fp.place(kb, bb[0], bb[1], x, 0)
    MF.emit_fill_polys(fp, gb)
    fp.place(km, bm[0], bm[1], x, H - (bm[3] - bm[1]) * km)
    MF.emit_fill_polys(fp, gm)
    x += wd + GAP

    # --- Lizenz: Icons + Text, zusammen so hoch wie das Icon -----------------
    st, fi = X.badge_parts()
    icons_h = H - LIC_GAP - LIC_TH
    kl = (icons_h - STROKE_MM) / (2 * X.BADGE_R)
    bs = STROKE_MM / kl
    half = X.BADGE_R + bs / 2
    bx0, bx1 = -half, 3 * X.BADGE_PITCH + half
    fp.place(kl, bx0, -half, x, 0)
    for d in st:
        MF.emit_stroke(fp, d, bs)
    for d in fi:
        MF.emit_fill(fp, d)
    bw = (bx1 - bx0) * kl
    fp.k, fp.ox, fp.oy = 1, 0, 0
    fp.text(X.LICENSE_TEXT, (x + bw / 2, H - LIC_TH / 2), LIC_TH, LIC_TH * 0.85,
            max(0.15, TEXT_MM))
    total_w = x + bw

    # gesamten Block um (0,0) zentrieren
    cx, cy = total_w / 2, H / 2
    fp.items = [shift(it, -cx, -cy) for it in fp.items]
    fp.write(f"Kennzeichnung: Logo, {BRAND}, MakerModules, Lizenz CC BY-NC-SA 4.0")
    print(f"Block {total_w:.1f} x {H:.1f} mm; Strich {STROKE_MM:.3f} mm, Schrift {TEXT_MM:.3f} mm")
    return total_w, H


def shift(item, dx, dy):
    def rep(m):
        return f"({m.group(1)} {float(m.group(2)) + dx:.4f} {float(m.group(3)) + dy:.4f}"
    return re.sub(r"\((start|mid|end|center|xy|at) (-?[\d.]+) (-?[\d.]+)", rep, item)


def board(w, h):
    out = HERE / "_preview"
    out.mkdir(exist_ok=True)
    src = LAYER_SRC.read_text(encoding="utf-8")
    i = src.index("\t(layers")
    depth, j = 0, i
    while True:
        c = src[j]
        depth += c == "("
        depth -= c == ")"
        j += 1
        if depth == 0:
            break
    layers = src[i:j]
    fp = (MF.OUT / f"Kennzeichnung_{BRAND}_SilkScreen.kicad_mod").read_text(encoding="utf-8")
    fp = fp.replace(f'(footprint "Kennzeichnung_{BRAND}_SilkScreen"',
                    f'(footprint "modnest:Kennzeichnung_{BRAND}_SilkScreen"\n\t(at 100 100)', 1)
    fp = "\n".join("\t" + ln for ln in fp.splitlines()
                   if not ln.lstrip().startswith(("(version", "(generator")))
    m = 4.0
    x0, y0, x1, y1 = 100 - w / 2 - m, 100 - h / 2 - m, 100 + w / 2 + m, 100 + h / 2 + m
    pcb = (f'(kicad_pcb\n\t(version 20260206)\n\t(generator "modnest_preview")\n'
           f'\t(general (thickness 1.6))\n\t(paper "A4")\n{layers}\n'
           f'\t(net 0 "")\n'
           f'\t(gr_rect (start {x0:.3f} {y0:.3f}) (end {x1:.3f} {y1:.3f}) '
           f'(stroke (width 0.1) (type solid)) (fill no) (layer "Edge.Cuts"))\n'
           f'{fp}\n)\n')
    pcbf = out / "preview.kicad_pcb"
    pcbf.write_text(pcb, encoding="utf-8")
    png = out / f"render_{BRAND}.png"
    r = subprocess.run([KICAD_CLI, "pcb", "render", "--side", "top", "--quality", "high",
                        "--width", "2400", "--height", "560", "--zoom", "2.6",
                        "-o", str(png), str(pcbf)], capture_output=True, text=True)
    print(r.stdout[-400:], r.stderr[-800:])
    return png


if __name__ == "__main__":
    w, h = build()
    print(board(w, h))
