"""DXF (R12) / SVG / metin çıktıları ve ekran etiketleri. Ölçüler mm."""
from __future__ import annotations

from .model import Feature, Kind, Session
from .geo import dist


def _f(v: float) -> str:
    return f"{v:.3f}"


# ---------------- DXF ----------------
def dxf(s: Session) -> str:
    out: list[str] = []

    def g(code: int, v: str) -> None:
        out.append(f"{code}\r\n{v}\r\n")

    def line(layer: str, x1: float, y1: float, x2: float, y2: float) -> None:
        g(0, "LINE"); g(8, layer)
        g(10, _f(x1)); g(20, _f(y1)); g(30, "0.0")
        g(11, _f(x2)); g(21, _f(y2)); g(31, "0.0")

    def rect(layer: str, x0: float, y0: float, x1: float, y1: float) -> None:
        line(layer, x0, y0, x1, y0); line(layer, x1, y0, x1, y1)
        line(layer, x1, y1, x0, y1); line(layer, x0, y1, x0, y0)

    def point(layer: str, x: float, y: float) -> None:
        g(0, "POINT"); g(8, layer); g(10, _f(x)); g(20, _f(y)); g(30, "0.0")

    g(0, "SECTION"); g(2, "HEADER")
    g(9, "$ACADVER"); g(1, "AC1009")
    g(9, "$INSUNITS"); g(70, "4")
    g(9, "$MEASUREMENT"); g(70, "1")
    g(0, "ENDSEC")
    g(0, "SECTION"); g(2, "ENTITIES")

    x0, y0 = s.to_mm(0, s.img_h)
    x1, y1 = s.to_mm(s.img_w, 0)
    rect("CERCEVE", x0, y0, x1, y1)
    if s.part:
        px0, py0 = s.to_mm(s.part[0], s.part[3])
        px1, py1 = s.to_mm(s.part[2], s.part[1])
        rect("PARCA", px0, py0, px1, py1)

    for f in s.features:
        if not f.complete:
            continue
        if f.kind is Kind.HOLE:
            c = f.circle()
            if c:
                cx, cy = s.to_mm(c[0], c[1])
                g(0, "CIRCLE"); g(8, "DELIK"); g(10, _f(cx)); g(20, _f(cy)); g(30, "0.0"); g(40, _f(s.mm(c[2])))
                point("DELIK_MERKEZ", cx, cy)
        elif f.kind in (Kind.LINE, Kind.SCALE):
            a, b = s.to_mm(*f.pts[0]), s.to_mm(*f.pts[1])
            line("CIZGI" if f.kind is Kind.LINE else "REFERANS", a[0], a[1], b[0], b[1])
        elif f.kind is Kind.POINT:
            point("NOKTA", *s.to_mm(*f.pts[0]))
        elif f.kind is Kind.DIST:
            ca, cb = f.a.circle(), f.b.circle()
            if ca and cb:
                a, b = s.to_mm(ca[0], ca[1]), s.to_mm(cb[0], cb[1])
                line("MESAFE", a[0], a[1], b[0], b[1])
    g(0, "ENDSEC")
    g(0, "EOF")
    return "".join(out)


# ---------------- SVG (mm, y aşağı, resim koordinatı) ----------------
def svg(s: Session) -> str:
    mm = s.mm
    w, h = mm(s.img_w), mm(s.img_h)
    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(w)}mm" height="{_f(h)}mm" viewBox="0 0 {_f(w)} {_f(h)}">',
         '<g fill="none" stroke-width="0.2">',
         f'<rect id="cerceve" x="0" y="0" width="{_f(w)}" height="{_f(h)}" stroke="#999999"/>']
    if s.part:
        x0, y0, x1, y1 = s.part
        o.append(f'<rect id="parca" x="{_f(mm(x0))}" y="{_f(mm(y0))}" width="{_f(mm(x1 - x0))}" '
                 f'height="{_f(mm(y1 - y0))}" stroke="#000000"/>')
    for f in s.features:
        if not f.complete:
            continue
        if f.kind is Kind.HOLE and f.circle():
            cx, cy, r = f.circle()
            o.append(f'<circle cx="{_f(mm(cx))}" cy="{_f(mm(cy))}" r="{_f(mm(r))}" stroke="#000000"/>')
        elif f.kind in (Kind.LINE, Kind.SCALE):
            (ax, ay), (bx, by) = f.pts
            col = "#ff8800" if f.kind is Kind.SCALE else "#0000ff"
            o.append(f'<line x1="{_f(mm(ax))}" y1="{_f(mm(ay))}" x2="{_f(mm(bx))}" y2="{_f(mm(by))}" stroke="{col}"/>')
        elif f.kind is Kind.POINT:
            x, y = f.pts[0]
            o.append(f'<circle cx="{_f(mm(x))}" cy="{_f(mm(y))}" r="0.3" fill="#ff0000" stroke="none"/>')
        elif f.kind is Kind.DIST:
            ca, cb = f.a.circle(), f.b.circle()
            if ca and cb:
                o.append(f'<line x1="{_f(mm(ca[0]))}" y1="{_f(mm(ca[1]))}" x2="{_f(mm(cb[0]))}" y2="{_f(mm(cb[1]))}" '
                         f'stroke="#00aa00" stroke-dasharray="1 1"/>')
    o += ["</g>", "</svg>", ""]
    return "\n".join(o)


# ---------------- Etiketler ----------------
def name(f: Feature, s: Session) -> str:
    if f.kind is Kind.HOLE:
        return f"D{s.hole_number(f)}"
    if f.kind is Kind.DIST:
        return f"D{s.hole_number(f.a)}–D{s.hole_number(f.b)}"
    prefix = {Kind.SCALE: "Ref", Kind.LINE: "Ç", Kind.POINT: "N"}[f.kind]
    if f.auto:
        return "Obje " + ("eni" if f.auto == "w" else "boyu")
    return f"{prefix}{s.number(f)}"


def value(f: Feature, s: Session) -> str:
    """Öğenin ölçüsü (kısa)."""
    if not f.complete:
        return "…"
    if f.kind is Kind.SCALE:
        ln = f.length_px() or 0
        return f"{f.ref_mm:.2f} mm (kağıda göre {ln / s.nominal_ppmm:.2f})"
    if f.kind is Kind.HOLE:
        c = f.circle()
        if not c:
            return "? (noktalar aynı doğruda)"
        x, y = s.to_mm(c[0], c[1])
        return f"Ø{s.mm(2 * c[2]):.2f}  ({x:.2f}, {y:.2f})"
    if f.kind in (Kind.LINE, Kind.DIST):
        ln = f.length_px()
        return "?" if ln is None else f"{s.mm(ln):.2f} mm"
    x, y = s.to_mm(*f.pts[0])
    return f"({x:.2f}, {y:.2f})"


def canvas_label(f: Feature, s: Session) -> str:
    if not f.complete or f.kind is Kind.POINT:
        return ""
    if f.kind is Kind.SCALE:
        return f"Ref {f.ref_mm:.2f}"
    if f.kind is Kind.HOLE:
        c = f.circle()
        return f"{name(f, s)} Ø{s.mm(2 * c[2]):.2f}" if c else f"{name(f, s)} ?"
    ln = f.length_px()
    return "" if ln is None else (f"{name(f, s)} {s.mm(ln):.2f}" if f.kind is Kind.DIST else f"{s.mm(ln):.2f} mm")


def part_label(s: Session) -> str:
    if not s.part:
        return ""
    x0, y0, x1, y1 = s.part
    return f"Obje {s.mm(x1 - x0):.2f} × {s.mm(y1 - y0):.2f} mm"


# ---------------- Özet ----------------
def summary(s: Session) -> str:
    L: list[str] = []
    p = s.ppmm()
    L.append(f"Ölçek: {p:.3f} px/mm ({p * 25.4:.1f} DPI)")
    refs = s.ref_ppmms()
    if not refs:
        L.append("Kaynak: kağıt ölçüsü (referans yok)")
    else:
        d = s.discrepancy_pct()
        L.append(f"Kaynak: {len(refs)} kumpas referansı" + (f", aralarındaki fark %{d:.2f}" if d is not None else ""))
        L.append(f"Kağıda göre düzeltme oranı: {s.nominal_ppmm / p:.4f}")
    L.append(f"Resim: {s.mm(s.img_w):.1f} × {s.mm(s.img_h):.1f} mm")
    if s.part:
        L.append(part_label(s) + " (orijin: objenin sol-alt köşesi)")

    dists = [f for f in s.features if f.kind is Kind.DIST and f.length_px() is not None]
    if dists:
        L += ["", "Seçilen mesafeler (merkezden merkeze):"]
        L += [f"{name(f, s)}: {s.mm(f.length_px()):.2f} mm" for f in dists]
    holes = [(h, h.circle()) for h in s.holes() if h.circle()]
    if holes:
        L += ["", "Delikler (merkez, " + ("objenin" if s.part else "resmin") + " sol-alt köşesine göre mm):"]
        for h, c in holes:
            x, y = s.to_mm(c[0], c[1])
            L.append(f"{name(h, s)}: Ø{s.mm(2 * c[2]):.2f}  x={x:.2f}  y={y:.2f}")
        if 2 <= len(holes) <= 8:
            L += ["", "Tüm merkezler arası mesafeler:"]
            for i in range(len(holes)):
                for j in range(i + 1, len(holes)):
                    (hi, ci), (hj, cj) = holes[i], holes[j]
                    L.append(f"{name(hi, s)}–{name(hj, s)}: {s.mm(dist(ci[:2], cj[:2])):.2f} mm")
    lines = [f for f in s.features if f.kind is Kind.LINE and f.complete]
    if lines:
        L += ["", "Çizgiler:"] + [f"{name(f, s)}: {s.mm(f.length_px()):.2f} mm" for f in lines]
    pts = [f for f in s.features if f.kind is Kind.POINT and f.complete]
    if pts:
        L += ["", "Noktalar:"] + [f"{name(f, s)}: {value(f, s)}" for f in pts]
    return "\n".join(L) + "\n"
