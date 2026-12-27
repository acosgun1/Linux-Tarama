"""Ölçüm oturumu: düzeltilmiş resim üzerindeki öğeler (px) ve ölçek."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .geo import Point, circle3, dist


class Kind(Enum):
    SCALE = "Ölçek"   # 2 nokta + gerçek mm
    HOLE = "Delik"    # kenarda 3 nokta
    DIST = "Mesafe"   # iki deliğin merkezleri arası
    LINE = "Çizgi"    # 2 nokta
    POINT = "Nokta"   # 1 nokta


NEEDED = {Kind.SCALE: 2, Kind.HOLE: 3, Kind.DIST: 0, Kind.LINE: 2, Kind.POINT: 1}


@dataclass(eq=False)
class Feature:
    kind: Kind
    pts: list[list[float]] = field(default_factory=list)  # [[x, y], ...]
    ref_mm: float = 0.0                                     # SCALE
    a: "Feature | None" = None                              # DIST
    b: "Feature | None" = None
    auto: str = ""                                          # obje ölçüsünden gelen referans: "w" / "h"

    @property
    def complete(self) -> bool:
        if self.kind is Kind.DIST:
            return self.a is not None and self.b is not None
        return len(self.pts) == NEEDED[self.kind]

    def add(self, x: float, y: float) -> None:
        if self.kind is not Kind.DIST and not self.complete:
            self.pts.append([x, y])

    def circle(self) -> tuple[float, float, float] | None:
        if self.kind is not Kind.HOLE or not self.complete:
            return None
        return circle3(*[tuple(p) for p in self.pts])

    def length_px(self) -> float | None:
        if self.kind is Kind.DIST:
            ca = self.a.circle() if self.a else None
            cb = self.b.circle() if self.b else None
            if ca is None or cb is None:
                return None
            return dist(ca[:2], cb[:2])
        if len(self.pts) < 2:
            return None
        return dist(tuple(self.pts[0]), tuple(self.pts[1]))


class Session:
    def __init__(self, nominal_ppmm: float, img_w: int, img_h: int):
        self.nominal_ppmm = nominal_ppmm
        self.img_w = img_w
        self.img_h = img_h
        self.features: list[Feature] = []
        self.part: tuple[float, float, float, float] | None = None
        self.origin: Point = (0.0, float(img_h))

    def set_part(self, x0: float, y0: float, x1: float, y1: float) -> None:
        self.part = (x0, y0, x1, y1)
        self.origin = (x0, y1)

    # ---- ölçek ----
    def ref_ppmms(self) -> list[float]:
        out = []
        for f in self.features:
            if f.kind is Kind.SCALE and f.complete and f.ref_mm > 0:
                ln = f.length_px()
                if ln:
                    out.append(ln / f.ref_mm)
        return out

    def ppmm(self) -> float:
        r = self.ref_ppmms()
        return sum(r) / len(r) if r else self.nominal_ppmm

    def discrepancy_pct(self) -> float | None:
        r = self.ref_ppmms()
        if len(r) < 2:
            return None
        return (max(r) - min(r)) / (sum(r) / len(r)) * 100

    def mm(self, px: float) -> float:
        return px / self.ppmm()

    def to_mm(self, x: float, y: float) -> Point:
        """Resim px → çıktı mm (orijin sol-alt, y yukarı)."""
        return self.mm(x - self.origin[0]), self.mm(self.origin[1] - y)

    # ---- öğeler ----
    def remove(self, f: Feature) -> None:
        if f in self.features:
            self.features.remove(f)
        self.features = [d for d in self.features if not (d.kind is Kind.DIST and (d.a is f or d.b is f))]

    def holes(self) -> list[Feature]:
        return [f for f in self.features if f.kind is Kind.HOLE and f.complete]

    def hole_number(self, h: Feature) -> int:
        for i, f in enumerate(self.holes(), 1):
            if f is h:
                return i
        return 0

    def has_dist(self, a: Feature, b: Feature) -> bool:
        return any(f.kind is Kind.DIST and {id(f.a), id(f.b)} == {id(a), id(b)} for f in self.features)

    def number(self, f: Feature) -> int:
        """Aynı türdeki öğeler arasında sıra numarası (1'den)."""
        k = 0
        for g in self.features:
            if g.kind is f.kind and g.complete:
                k += 1
                if g is f:
                    return k
        return 0
