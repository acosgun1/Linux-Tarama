"""Saf geometri: köşe sıralama, çember, perspektif planı, obje hizalama (Qt/OpenCV bağımsız)."""
from __future__ import annotations

import math
from dataclasses import dataclass

Point = tuple[float, float]


def dist(a: Point, b: Point) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def sort_corners(pts: list[Point]) -> list[Point]:
    """4 noktayı saat yönünde sıralar: sol-üst, sağ-üst, sağ-alt, sol-alt (y aşağı)."""
    cx = sum(p[0] for p in pts) / 4
    cy = sum(p[1] for p in pts) / 4
    order = sorted(pts, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    start = min(range(4), key=lambda k: order[k][0] + order[k][1])
    return [order[(start + k) % 4] for k in range(4)]


def circle3(a: Point, b: Point, c: Point) -> tuple[float, float, float] | None:
    """Üç noktadan geçen çember (cx, cy, r); doğrusal ise None."""
    (x1, y1), (x2, y2), (x3, y3) = a, b, c
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-9:
        return None
    s1, s2, s3 = x1 * x1 + y1 * y1, x2 * x2 + y2 * y2, x3 * x3 + y3 * y3
    ux = (s1 * (y2 - y3) + s2 * (y3 - y1) + s3 * (y1 - y2)) / d
    uy = (s1 * (x3 - x2) + s2 * (x1 - x3) + s3 * (x2 - x1)) / d
    return ux, uy, math.hypot(ux - x1, uy - y1)


@dataclass
class Plan:
    mm_w: float
    mm_h: float
    ppmm: float

    @property
    def out_w(self) -> int:
        return math.ceil(self.mm_w * self.ppmm)

    @property
    def out_h(self) -> int:
        return math.ceil(self.mm_h * self.ppmm)


def plan(sorted_pts: list[Point], paper_a: float, paper_b: float, max_side: int = 8000) -> Plan:
    """Kağıt düzeltme planı: yön fotoğraftan, çözünürlük fotoğrafın kendi detayından (4..20 px/mm)."""
    tl, tr, br, bl = sorted_pts
    w = (dist(tl, tr) + dist(bl, br)) / 2
    h = (dist(tl, bl) + dist(tr, br)) / 2
    lng, shr = max(paper_a, paper_b), min(paper_a, paper_b)
    mm_w, mm_h = (lng, shr) if w >= h else (shr, lng)
    src = (w / mm_w + h / mm_h) / 2
    p = max(4.0, min(20.0, float(round(src))))
    cap = math.floor(max_side / lng)
    if cap < 1:
        cap = max_side / lng
    return Plan(mm_w, mm_h, min(p, cap))


@dataclass
class Align:
    """Obje çerçevesine uydurulan dikdörtgen ve resmi düz oturtan döndürme+kaydırma.

    Çıktı = R(angle) * kaynak + (tx, ty); ölçek değişmez.
    OpenCV: M = [[cos, -sin, tx], [sin, cos, ty]] (cos/sin açısı = angle_rad).
    """
    angle_rad: float
    tx: float
    ty: float
    out_w: int
    out_h: int
    part: tuple[float, float, float, float]  # çıktı resminde x0, y0, x1, y1
    max_dev_px: float
    fitted: list[Point]                      # uydurulan dikdörtgen, kaynak koordinatında

    @property
    def angle_deg(self) -> float:
        return math.degrees(self.angle_rad)

    def matrix(self) -> list[list[float]]:
        c, s = math.cos(self.angle_rad), math.sin(self.angle_rad)
        return [[c, -s, self.tx], [s, c, self.ty]]

    def map(self, x: float, y: float) -> Point:
        c, s = math.cos(self.angle_rad), math.sin(self.angle_rad)
        return x * c - y * s + self.tx, x * s + y * c + self.ty

    @staticmethod
    def compute(corners: list[Point], margin_px: float) -> "Align":
        s = sort_corners(corners)
        sx = sc = 0.0
        for k in range(4):
            a, b = s[k], s[(k + 1) % 4]
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln, phi = math.hypot(dx, dy), math.atan2(dy, dx)
            sx += ln * math.sin(4 * phi)
            sc += ln * math.cos(4 * phi)
        theta = math.atan2(sx, sc) / 4          # objenin eğimi (-45°..45°)
        ang = -theta                              # resmi bu kadar döndürürüz
        c, sn = math.cos(ang), math.sin(ang)
        rot = [(x * c - y * sn, x * sn + y * c) for x, y in corners]
        r = sort_corners(rot)
        xl, xr = (r[0][0] + r[3][0]) / 2, (r[1][0] + r[2][0]) / 2
        yt, yb = (r[0][1] + r[1][1]) / 2, (r[2][1] + r[3][1]) / 2
        xl, xr = min(xl, xr), max(xl, xr)
        yt, yb = min(yt, yb), max(yt, yb)
        dev = 0.0
        for x, y in r:
            cx = xl if abs(x - xl) < abs(x - xr) else xr
            cy = yt if abs(y - yt) < abs(y - yb) else yb
            dev = max(dev, math.hypot(x - cx, y - cy))
        # dikdörtgeni kaynağa geri döndür (ters dönüşüm)
        fitted = [(x * c + y * sn, -x * sn + y * c) for x, y in [(xl, yt), (xr, yt), (xr, yb), (xl, yb)]]
        m = margin_px
        return Align(
            angle_rad=ang,
            tx=-(xl - m),
            ty=-(yt - m),
            out_w=math.ceil(xr - xl + 2 * m),
            out_h=math.ceil(yb - yt + 2 * m),
            part=(m, m, m + (xr - xl), m + (yb - yt)),
            max_dev_px=dev,
            fitted=fitted,
        )
