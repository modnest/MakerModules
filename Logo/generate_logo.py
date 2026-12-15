"""modnest logo generator.

Erzeugt das Logo als reine SVG-Strichzeichnung (keine Fonts, keine Effekte),
damit es 1:1 in KiCad (Footprint-Editor -> Datei -> Grafik importieren) als
Silkscreen verwendet werden kann.

Aufbau (nach Jans Entwurf):
  links  : stilisierte Leiterplatte mit Bus-Leitungen, Bahn und Vias
  mitte  : Haus mit Öse am Giebel und zwei Zahnrädern (Smart Home)
  rechts : Breadboard mit Lochraster
  alles verbunden durch Leiterbahnen; Schriftzug "modnest" optional darunter.

Aufruf:  python generate_logo.py   -> schreibt die SVGs in diesen Ordner.
"""

import math
from pathlib import Path

OUT = Path(__file__).resolve().parent

# ---------------------------------------------------------------- Parameter
ART_W = 720     # Breite der Icon-Mittellinien (x 0..720)
REF_MM = 15     # Referenzbreite des Icons in mm ...
REF_S_MM = 0.2  # ... bei der die Strichstärke so viele mm beträgt
# S so, dass (ART_W + S) Einheiten = REF_MM  ->  S Einheiten = REF_S_MM
S = ART_W * REF_S_MM / (REF_MM - REF_S_MM)   # ~9.73 Einheiten
R_BOX = 24      # Eckradius der Kästen
VIA_OUTER = 18  # Via-Außenradius (bleibt fest, Loch wächst bei dünnerem Strich)
R_VIA = VIA_OUTER - S / 2   # Via-/Ösen-Radius (Mittellinie)
R_DOT = 7       # Breadboard-Löcher (gefüllt)

# ---------------------------------------------------------------- Helfer
def f(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def rrect(x0, y0, x1, y1, r):
    return (f"M{f(x0+r)} {f(y0)} H{f(x1-r)} A{r} {r} 0 0 1 {f(x1)} {f(y0+r)} "
            f"V{f(y1-r)} A{r} {r} 0 0 1 {f(x1-r)} {f(y1)} H{f(x0+r)} "
            f"A{r} {r} 0 0 1 {f(x0)} {f(y1-r)} V{f(y0+r)} A{r} {r} 0 0 1 {f(x0+r)} {f(y0)} Z")


def circle(cx, cy, r):
    return (f"M{f(cx-r)} {f(cy)} A{f(r)} {f(r)} 0 1 0 {f(cx+r)} {f(cy)} "
            f"A{f(r)} {f(r)} 0 1 0 {f(cx-r)} {f(cy)} Z")


def gear(cx, cy, teeth, r_tip, r_root, r_hub, phase=0.0):
    """Zahnrad in Strichoptik: Radkranz als Linie (Außenkante = r_root),
    gefüllte Trapezzähne und eine gefüllte Nabe.
    Rückgabe: (strich_pfade, füll_pfade)"""
    rr = r_root - S / 2                  # Mittellinie des Radkranzes
    step = 2 * math.pi / teeth
    teeth_paths = []
    for i in range(teeth):
        a = phase + i * step
        pts = []
        # Fuß (im Kranz verankert), Flanke, Kopf, Flanke
        for frac, r in ((-0.30, rr), (-0.17, r_tip), (0.17, r_tip), (0.30, rr)):
            ang = a + frac * step
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        teeth_paths.append("M" + " L".join(f"{f(x)} {f(y)}" for x, y in pts) + " Z")
    return [circle(cx, cy, rr)], teeth_paths + [circle(cx, cy, r_hub)]


GAP = 74        # Länge einer Unterbrechung (inkl. der beiden Vias)


def trace_outline(pts, radii, closed, gaps):
    """Umriss als "Leiterbahn": Polygon/Polylinie mit verrundeten Ecken und
    Unterbrechungen, deren Enden jeweils auf einem Via landen.

    pts    : Eckpunkte
    radii  : Eckradius je Punkt (bei offener Linie zählen nur innere Punkte)
    gaps   : {kanten_index: [(abstand_mitte_ab_startpunkt, länge), ...]}
    Rückgabe: (liste pfade, liste via-mittelpunkte)
    """
    n = len(pts)

    def sub(a, b):
        return (a[0] - b[0], a[1] - b[1])

    def unit(a, b):
        dx, dy = sub(b, a)
        L = math.hypot(dx, dy)
        return (dx / L, dy / L), L

    tin, tout, arcs = {}, {}, {}
    corners = range(n) if closed else range(1, n - 1)
    for i in corners:
        P, A, B = pts[i], pts[i - 1], pts[(i + 1) % n]
        u1, _ = unit(A, P)
        u2, _ = unit(P, B)
        r = radii[i]
        if r <= 0:
            continue
        phi = math.acos(max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1])))
        d = r * math.tan(phi / 2)
        tin[i] = (P[0] - u1[0] * d, P[1] - u1[1] * d)
        tout[i] = (P[0] + u2[0] * d, P[1] + u2[1] * d)
        sweep = 1 if (u1[0] * u2[1] - u1[1] * u2[0]) > 0 else 0
        arcs[i] = (r, sweep)

    tokens = []   # ("L", p) | ("A", p, r, sweep) | ("BREAK", p_neu)
    vias = []

    def edge(i):
        j = (i + 1) % n
        P0 = pts[i]
        u, L = unit(P0, pts[j])
        s0 = math.dist(P0, tout.get(i, P0))
        s1 = L - math.dist(pts[j], tin.get(j, pts[j]))
        at = lambda s: (P0[0] + u[0] * s, P0[1] + u[1] * s)
        for c, g in sorted(gaps.get(i, [])):
            a, b = c - g / 2, c + g / 2
            tokens.append(("L", at(a)))
            vias.append(at(a + R_VIA))
            vias.append(at(b - R_VIA))
            tokens.append(("BREAK", at(b)))
        tokens.append(("L", at(s1)))

    def corner(i):
        if i in arcs:
            r, sw = arcs[i]
            tokens.append(("A", tout[i], r, sw))

    if closed:
        start = tout.get(0, pts[0])
        for i in range(n):
            edge(i)
            corner((i + 1) % n)
        # so drehen, dass nach der ersten Lücke begonnen wird
        k = next((x for x, t in enumerate(tokens) if t[0] == "BREAK"), None)
        if k is not None:
            start = tokens[k][1]
            tokens = tokens[k + 1:] + tokens[:k]
    else:
        start = pts[0]
        for i in range(n - 1):
            corner(i)
            edge(i)

    paths, cur = [], f"M{f(start[0])} {f(start[1])}"
    for t in tokens:
        if t[0] == "L":
            cur += f" L{f(t[1][0])} {f(t[1][1])}"
        elif t[0] == "A":
            cur += f" A{t[2]} {t[2]} 0 0 {t[3]} {f(t[1][0])} {f(t[1][1])}"
        else:
            paths.append(cur)
            cur = f"M{f(t[1][0])} {f(t[1][1])}"
    paths.append(cur)
    return paths, vias


def box(x0, y0, x1, y1, r, gaps):
    """Rechteck, Kanten: 0 oben (l->r), 1 rechts (o->u), 2 unten (r->l), 3 links (u->o)."""
    return trace_outline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [r] * 4, True, gaps)


R_BEND = 16     # Radius für Knicke in Bahnen


def trace(pts, radii, via_start=False, via_end=False):
    """Offene Bahn durch pts (verrundete Knicke). Mit via_start/via_end liegt
    der jeweilige Endpunkt im Via-Mittelpunkt; die Linie endet am Via-Rand."""
    pts = [tuple(map(float, q)) for q in pts]
    vias = []

    def pull(p, q):
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy)
        return (p[0] + dx / L * R_VIA, p[1] + dy / L * R_VIA)

    if via_start:
        vias.append(pts[0])
        pts[0] = pull(pts[0], pts[1])
    if via_end:
        vias.append(pts[-1])
        pts[-1] = pull(pts[-1], pts[-2])
    paths, _ = trace_outline(pts, radii, False, {})
    return paths, vias


# ---------------------------------------------------------------- Icon
def icon():
    """Liefert (svg_elemente, breite, höhe). Ursprung oben links."""
    strokes = []   # Pfade mit Strich
    fills = []     # gefüllte Pfade

    def add(pts, radii, via_start=False, via_end=False):
        ps, vs = trace(pts, radii, via_start, via_end)
        strokes.extend(ps)
        strokes.extend(circle(x, y, R_VIA) for x, y in vs)

    B, K = R_BOX, R_BEND

    # --- Leiterplatte links -------------------------------------------
    # Platinenumriss x 80..240, y 80..320; Beinchen bei y 155 / 200 / 245
    # oberes Beinchen: hoch, am Umriss entlang über die rechte obere Ecke
    add([(0, 155), (80, 155), (80, 80), (240, 80), (240, 140)],
        [0, K, B, B, 0], via_end=True)
    # mittleres Beinchen: in die Mitte zum Via
    add([(0, 200), (125, 200), (165, 240)], [0, K, 0], via_end=True)
    # unteres Beinchen: runter, um die Ecke bis zum Via unten links
    add([(0, 245), (80, 245), (80, 320), (139, 320)], [0, K, B, 0], via_end=True)
    # vom Via unten um die rechte untere Ecke hoch bis zur Bahn zum Haus (T-Abzweig)
    add([(191, 320), (240, 320), (240, 175)], [0, B, 0], via_start=True)

    # --- Haus Mitte -----------------------------------------------------
    hx0, hx1, floor_y = 290, 510, 320
    apex_x = (hx0 + hx1) / 2           # 400
    ring_r = R_VIA                      # Öse = normales Via
    ring_y = 30
    eave_y = ring_y + (apex_x - hx0)    # 45°-Dach
    e = ring_r / math.sqrt(2)
    # Bahn von der Platine: Via -> Hauswand -> über das Dach (Öse) -> rechte Wand
    add([(200, 175), (hx0, 175), (hx0, eave_y), (apex_x - e, ring_y + e)],
        [0, K, 0, 0], via_start=True)
    strokes.append(circle(apex_x, ring_y, ring_r))
    add([(apex_x + e, ring_y + e), (hx1, eave_y), (hx1, 228)], [0, 0, 0], via_end=True)
    # Bahn: Via links unter der Verbindung -> Boden -> rechte Wand -> Breadboard
    #       -> am Breadboard links hoch bis zum Via auf der Ecke
    add([(hx0, 213), (hx0, floor_y), (hx1, floor_y), (hx1, 265),
         (550, 265), (550, 80)], [0, B, B, K, K, 0], True, True)

    # Zahnräder
    g1 = dict(cx=428, cy=184, teeth=8, r_tip=62, r_root=46, r_hub=12)
    rp1 = (g1["r_tip"] + g1["r_root"]) / 2
    g2_tip, g2_root, g2_teeth = 42, 30, 7
    rp2 = (g2_tip + g2_root) / 2
    dist = rp1 + rp2 + 8               # etwas Luft, damit sich die Zähne nicht berühren
    ang = math.radians(138)            # nach links unten
    g2 = dict(cx=g1["cx"] + dist * math.cos(ang), cy=g1["cy"] + dist * math.sin(ang),
              teeth=g2_teeth, r_tip=g2_tip, r_root=g2_root, r_hub=8)
    # Phasen so wählen, dass Zahn in Lücke greift
    g1["phase"] = ang
    g2["phase"] = ang + math.pi + math.pi / g2_teeth
    for g in (g1, g2):
        st, fi = gear(**g)
        strokes.extend(st)
        fills.extend(fi)
    # "Stiel" vom kleinen Zahnrad auf die Bodenbahn (T-Abzweig)
    strokes.append(f"M{f(g2['cx'])} {f(g2['cy']+g2_root)} V{floor_y}")

    # --- Breadboard rechts ---------------------------------------------
    rx0, ry0, rx1, ry1 = 550, 80, 720, 320
    # oben: Via neben dem Eck-Via -> um die rechte obere Ecke -> ~2/3 rechte Seite
    add([(598, ry0), (rx1, ry0), (rx1, 232)], [0, B, 0], True, True)
    # Restsegment: Via rechts -> um die rechte untere Ecke -> Via auf der Ecke unten links
    add([(rx1, 280), (rx1, ry1), (rx0, ry1)], [0, B, 0], True, True)
    cols = (595, 635, 675)
    rows = (148, 192, 236, 280)
    for cy in rows:
        for cx in cols:
            fills.append(circle(cx, cy, R_DOT))

    pad = S / 2
    width = rx1 + pad
    height = floor_y + pad
    top = ring_y - ring_r - pad
    return strokes, fills, width, height, top


# ---------------------------------------------------------------- Schriftzug
# Geometrische Monoline-Buchstaben, x-Höhe 100, Strich W. Mittellinien-Konstruktion.
W = 15          # Strichstärke Schriftzug (vor Skalierung, ~1,2 x Icon-Strich)
H = 100
ASC = 140
R = (H - W) / 2          # 38


def letters(w=None):
    """dict: buchstabe -> (breite_aussen, funktion(x, base) -> liste pfade)

    w: Strichstärke (Standard W). Ein Pfad-Eintrag kann statt eines Strings
    auch (pfad, y_oben) sein: dann wird er oben bei y_oben abgeschnitten
    (nur von make_extras.py ausgewertet, für schräge Strichenden)."""
    Wl = W if w is None else w
    h = Wl / 2
    R = (H - Wl) / 2
    cy = lambda b: b - H / 2

    def o(x, b):
        return [circle(x + 50, cy(b), R)]

    def n(x, b):
        return [f"M{x+h} {b} V{b-H}",
                f"M{x+h} {cy(b)} A{R} {R} 0 0 1 {x+100-h} {cy(b)} V{b}"]

    def u(x, b):
        return [f"M{x+h} {b-H} V{cy(b)} A{R} {R} 0 0 0 {x+100-h} {cy(b)}",
                f"M{x+100-h} {b-H} V{b}"]

    def m(x, b):
        r = 28
        c = b - H + h + r
        return [f"M{x+h} {b} V{b-H}",
                f"M{x+h} {c} A{r} {r} 0 0 1 {x+h+2*r} {c} V{b}",
                f"M{x+h+2*r} {c} A{r} {r} 0 0 1 {x+h+4*r} {c} V{b}"]

    def d(x, b):
        return [circle(x + 50, cy(b), R), f"M{x+100-h} {b} V{b-ASC}"]

    def e(x, b):
        a = math.radians(42)
        ex, ey = x + 50 + R * math.cos(a), cy(b) + R * math.sin(a)
        bar = cy(b) + 2
        # Balken leicht unter Mitte; Bogen ab rechtem Balkenende
        bx = x + 50 + math.sqrt(R * R - (bar - cy(b)) ** 2)
        return [f"M{x+h} {f(bar)} H{f(bx)} A{R} {R} 0 1 0 {f(ex)} {f(ey)}"]

    def s(x, b):
        rx, ry = 27, 19
        cx = x + rx + h
        c1, c2 = b - h - 3 * ry, b - h - ry
        a0 = math.radians(-25)
        a1 = math.radians(155)
        p0 = (cx + rx * math.cos(a0), c1 + ry * math.sin(a0))
        pm = (cx, c1 + ry)
        p1 = (cx + rx * math.cos(a1), c2 + ry * math.sin(a1))
        return [f"M{f(p0[0])} {f(p0[1])} A{rx} {ry} 0 1 0 {f(pm[0])} {f(pm[1])} "
                f"A{rx} {ry} 0 1 1 {f(p1[0])} {f(p1[1])}"]

    def t(x, b):
        sx = x + 22
        r = 24
        return [f"M{sx} {b-128} V{b-h-r} A{r} {r} 0 0 0 {sx+r} {b-h} H{sx+r+14}",
                f"M{x} {b-H+h} H{x+62}"]

    def a(x, b):
        return [circle(x + 50, cy(b), R), f"M{x+100-h} {b} V{b-H}"]

    def l(x, b):
        return [f"M{x+h} {b} V{b-ASC}"]

    def r(x, b):
        return [f"M{x+h} {b} V{b-H}",
                f"M{x+h} {cy(b)} A{R} {R} 0 0 1 {x+h+R} {b-H+h} H{x+h+R+10}"]

    def k(x, b):
        # Arm: vom Stamm schräg nach oben rechts, oben auf x-Höhe abgeschnitten
        p0 = (x + h, b - 30)
        p1 = (x + 70, b - H)
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        arm = f"M{f(p0[0])} {f(p0[1])} L{f(p1[0]+ux*30)} {f(p1[1]+uy*30)}"
        # Bein: von der Arm-Mitte nach unten rechts, an der Grundlinie abgeschnitten
        q = (p0[0] + dx * 0.42, p0[1] + dy * 0.42)
        e = (x + 74, b)
        lx, ly = e[0] - q[0], e[1] - q[1]
        lL = math.hypot(lx, ly)
        leg = f"M{f(q[0])} {f(q[1])} L{f(e[0]+lx/lL*30)} {f(e[1]+ly/lL*30)}"
        return [f"M{x+h} {b} V{b-ASC}", (arm, b - H), leg]

    def M(x, b):
        wd = 130
        return [f"M{x+h} {b} V{b-ASC} L{x+wd/2} {b-30} L{x+wd-h} {b-ASC} V{b}"]

    return {"m": (112 + Wl, m), "o": (100, o), "d": (100, d),
            "u": (100, u), "n": (100, n), "e": (100, e),
            "s": (2 * 27 + Wl, s), "t": (68, t),
            "a": (100, a), "l": (Wl, l), "r": (h + R + 10, r),
            "k": (84, k), "M": (130, M)}


def wordmark(text="modnest", gap=20):
    L = letters()
    x, base = 0, ASC
    paths = []
    for ch in text:
        wdt, fn = L[ch]
        paths += fn(x, base)
        x += wdt + gap
    return paths, x - gap, ASC + 0  # breite, höhe (Grundlinie unten)


# ---------------------------------------------------------------- SVG-Ausgabe
def svg_doc(body, vb, title, color="#000"):
    x, y, w, h = vb
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{f(x)} {f(y)} {f(w)} {f(h)}" '
            f'width="{f(w)}" height="{f(h)}">\n<title>{title}</title>\n'
            f'<g fill="none" stroke="{color}" stroke-linecap="round" stroke-linejoin="round">\n'
            f'{body}</g>\n</svg>\n')


def icon_group(color="#000"):
    strokes, fills, w, h, top = icon()
    out = f'<g stroke-width="{S}">\n'
    out += "".join(f'  <path d="{p}"/>\n' for p in strokes)
    out += "</g>\n"
    out += f'<g fill="{color}" stroke="none" fill-rule="evenodd">\n'
    out += "".join(f'  <path d="{p}"/>\n' for p in fills)
    out += "</g>\n"
    return out, w, h, top


def word_group(scale, dx, dy):
    paths, ww, wh = wordmark()
    out = (f'<g transform="translate({f(dx)} {f(dy)}) scale({f(scale)})" '
           f'stroke-width="{W}" stroke-linecap="butt" stroke-linejoin="miter">\n')
    out += "".join(f'  <path d="{p}"/>\n' for p in paths)
    out += "</g>\n"
    return out


def main():
    m = 10  # Rand
    ib, iw, ih, itop = icon_group()
    _, ww, wh = wordmark()

    # 1) nur Icon
    (OUT / "modnest_icon.svg").write_text(
        svg_doc(ib, (-m, itop - m, iw + 2 * m, ih - itop + 2 * m), "modnest icon"),
        encoding="utf-8")

    # 2) nur Schriftzug
    (OUT / "modnest_wordmark.svg").write_text(
        svg_doc(word_group(1, 0, 0), (-m, -m, ww + 2 * m, wh + 2 * m), "modnest wordmark"),
        encoding="utf-8")

    # 3) Icon + Schriftzug darunter (Schrift so breit wie das Icon)
    sc = (iw - S / 2) / ww
    gap = 70
    wy = ih + gap
    body = ib + word_group(sc, 0, wy)
    total_h = wy + wh * sc
    (OUT / "modnest_logo.svg").write_text(
        svg_doc(body, (-m, itop - m, iw + 2 * m, total_h - itop + 2 * m), "modnest logo"),
        encoding="utf-8")
    print(f"icon {iw:.0f}x{ih-itop:.0f}, wordmark {ww:.0f}x{wh:.0f}, scale {sc:.3f}")


if __name__ == "__main__":
    main()
