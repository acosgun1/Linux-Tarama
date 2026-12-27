"""Yakınlaştırılabilir resim alanı, sürüklenebilir tutamaçlar ve büyüteç."""
from __future__ import annotations

import math
import time
from typing import Callable

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QBrush,
                           QPolygonF)
from PySide6.QtWidgets import QWidget

from ..geo import Align, sort_corners
from ..model import Feature, Kind, Session
from .. import export

Mapper = Callable[[float, float], QPointF]

C_PAPER = QColor(0, 230, 118)
C_HANDLE = QColor(255, 152, 0)
C_HANDLE_SEL = QColor(255, 235, 59)
C_SCALE = QColor(255, 152, 0)
C_HOLE = QColor(0, 229, 255)
C_LINE = QColor(68, 138, 255)
C_POINT = QColor(255, 64, 129)
C_DIST = QColor(118, 255, 3)
KIND_COLOR = {Kind.SCALE: C_SCALE, Kind.HOLE: C_HOLE, Kind.LINE: C_LINE, Kind.POINT: C_POINT, Kind.DIST: C_DIST}


def to_qimage(img: np.ndarray) -> QImage:
    rgb = np.ascontiguousarray(img[:, :, ::-1])
    h, w = rgb.shape[:2]
    q = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888)
    return q.copy()  # numpy belleğinden bağımsız kopya


class ImageCanvas(QWidget):
    """Tekerlek: yakınlaştır · orta/sağ tuş ya da boşlukta sol sürükleme: kaydır ·
    tutamaç: sol tuşla sürükle, ok tuşlarıyla ince ayar (Shift: hızlı)."""

    changed = Signal()

    HIT = 12  # tutamaç yakalama yarıçapı (ekran px)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(400, 300)
        self.pix: QPixmap | None = None
        self.img_w = self.img_h = 0
        self.scale = 1.0
        self.ox = self.oy = 0.0
        self._fit_pending = True
        self.drag_handle = -1
        self.sel_handle = -1
        self.hover_handle = -1
        self._grab_off = (0.0, 0.0)
        self._press = None
        self._last = None
        self._panning = False
        self._moved = False
        self._mouse = QPointF(0, 0)
        self._nudge_until = 0.0
        self._loupe_timer = QTimer(self, singleShot=True, timeout=self.update)

    # ---------- resim ve görünüm ----------
    def set_image(self, img: np.ndarray | None) -> None:
        if img is None:
            self.pix = None
            self.img_w = self.img_h = 0
        else:
            self.pix = QPixmap.fromImage(to_qimage(img))
            self.img_h, self.img_w = img.shape[:2]
        self.sel_handle = self.drag_handle = -1
        self._fit_pending = True
        self.update()

    def fit(self) -> None:
        if not self.pix or self.width() < 10:
            self._fit_pending = True
            return
        s = min(self.width() / self.img_w, self.height() / self.img_h) * 0.94
        self.scale = s
        self.ox = (self.width() - self.img_w * s) / 2
        self.oy = (self.height() - self.img_h * s) / 2
        self._fit_pending = False
        self.update()

    def zoom_at(self, factor: float, sx: float, sy: float) -> None:
        fit = min(self.width() / max(self.img_w, 1), self.height() / max(self.img_h, 1))
        new = max(fit * 0.3, min(60.0, self.scale * factor))
        factor = new / self.scale
        self.ox = sx - (sx - self.ox) * factor
        self.oy = sy - (sy - self.oy) * factor
        self.scale = new
        self.update()

    def to_screen(self, x: float, y: float) -> QPointF:
        return QPointF(x * self.scale + self.ox, y * self.scale + self.oy)

    def to_image(self, sx: float, sy: float) -> tuple[float, float]:
        return (sx - self.ox) / self.scale, (sy - self.oy) / self.scale

    def resizeEvent(self, e):
        if self._fit_pending:
            self.fit()
        super().resizeEvent(e)

    # ---------- alt sınıfların tanımladıkları ----------
    def handles(self) -> list[tuple[float, float]]:
        return []

    def move_handle(self, i: int, x: float, y: float) -> None:
        pass

    def draw_overlay(self, p: QPainter, m: Mapper, sc: float) -> None:
        pass

    def on_click(self, x: float, y: float) -> None:
        pass

    def status_text(self) -> str:
        return ""

    # ---------- çizim ----------
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(17, 19, 24))
        if not self.pix:
            p.setPen(QColor(120, 126, 140))
            f = QFont(self.font())
            f.setPointSize(13)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter,
                       "Fotoğraf açmak için Ctrl+O\nya da dosyayı buraya sürükleyip bırak\n(panodan yapıştırmak için Ctrl+V)")
            return
        if self._fit_pending:
            self.fit()
        self._draw_image(p, self.scale, self.ox, self.oy)
        p.setRenderHint(QPainter.Antialiasing)
        self.draw_overlay(p, self.to_screen, self.scale)
        self._draw_handles(p, self.to_screen)
        if self._loupe_visible():
            self._draw_loupe(p)
        txt = self.status_text()
        if txt:
            self._draw_tag(p, txt, 12, self.height() - 12)

    def _draw_image(self, p: QPainter, sc: float, ox: float, oy: float) -> None:
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform, sc < 4)
        p.translate(ox, oy)
        p.scale(sc, sc)
        p.drawPixmap(0, 0, self.pix)
        p.restore()

    def _draw_handles(self, p: QPainter, m: Mapper) -> None:
        for i, (x, y) in enumerate(self.handles()):
            c = m(x, y)
            sel = i in (self.sel_handle, self.drag_handle)
            hov = i == self.hover_handle
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(0, 0, 0, 160), 4))
            p.drawEllipse(c, 9, 9)
            p.setPen(QPen(C_HANDLE_SEL if sel else (QColor(255, 200, 120) if hov else C_HANDLE), 2))
            p.drawEllipse(c, 9, 9)
            p.setPen(QPen(QColor(255, 255, 255, 200), 1))
            p.drawLine(QPointF(c.x() - 3, c.y()), QPointF(c.x() + 3, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 3), QPointF(c.x(), c.y() + 3))

    def _loupe_visible(self) -> bool:
        return self.drag_handle >= 0 or (self.sel_handle >= 0 and time.monotonic() < self._nudge_until)

    def _draw_loupe(self, p: QPainter) -> None:
        hs = self.handles()
        i = self.drag_handle if self.drag_handle >= 0 else self.sel_handle
        if not (0 <= i < len(hs)):
            return
        hx, hy = hs[i]
        r = 120.0
        margin = 16
        cx, cy = margin + r, margin + r
        if self._mouse.x() < 2 * r + 3 * margin and self._mouse.y() < 2 * r + 3 * margin:
            cx = self.width() - margin - r
        k = max(2.0, min(6.0, 40.0 / self.scale)) if self.scale < 40 else 1.0
        sc = self.scale * k
        ox, oy = cx - hx * sc, cy - hy * sc

        def m(x, y):
            return QPointF(x * sc + ox, y * sc + oy)

        path = QPainterPath()
        path.addEllipse(QPointF(cx, cy), r, r)
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(cx - r, cy - r, 2 * r, 2 * r), QColor(40, 40, 40))
        self._draw_image(p, sc, ox, oy)
        p.setRenderHint(QPainter.Antialiasing)
        self.draw_overlay(p, m, sc)
        p.setPen(QPen(QColor(255, 60, 60), 1))
        g = 8
        p.drawLine(QPointF(cx - r, cy), QPointF(cx - g, cy))
        p.drawLine(QPointF(cx + g, cy), QPointF(cx + r, cy))
        p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy - g))
        p.drawLine(QPointF(cx, cy + g), QPointF(cx, cy + r))
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255), 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), r, r)
        self._draw_tag(p, f"×{k:.0f}  ({hx:.1f}, {hy:.1f}) px", cx - r + 20, cy + r + 22)

    def _draw_tag(self, p: QPainter, text: str, x: float, y: float, center: bool = False) -> None:
        fm = p.fontMetrics()
        w = fm.horizontalAdvance(text)
        if center:
            x -= w / 2
        rect = QRectF(x - 6, y - fm.ascent() - 4, w + 12, fm.height() + 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 175))
        p.drawRoundedRect(rect, 5, 5)
        p.setPen(QColor(240, 240, 240))
        p.drawText(QPointF(x, y), text)

    # ---------- fare ----------
    def _hit(self, sx: float, sy: float) -> int:
        best, bd = -1, self.HIT
        for i, (x, y) in enumerate(self.handles()):
            c = self.to_screen(x, y)
            d = math.hypot(c.x() - sx, c.y() - sy)
            if d <= bd:
                best, bd = i, d
        return best

    def wheelEvent(self, e):
        if not self.pix:
            return
        steps = e.angleDelta().y() / 120
        pos = e.position()
        self.zoom_at(1.2 ** steps, pos.x(), pos.y())

    def mousePressEvent(self, e):
        if not self.pix:
            return
        pos = e.position()
        self._press = self._last = pos
        self._moved = False
        if e.button() in (Qt.MiddleButton, Qt.RightButton):
            self._panning = True
            self.setCursor(Qt.ClosedHandCursor)
            return
        if e.button() == Qt.LeftButton:
            h = self._hit(pos.x(), pos.y())
            if h >= 0:
                hx, hy = self.handles()[h]
                ix, iy = self.to_image(pos.x(), pos.y())
                self._grab_off = (hx - ix, hy - iy)
                self.drag_handle = self.sel_handle = h
                self.setCursor(Qt.BlankCursor)
            self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        self._mouse = pos
        if self._press is not None and math.hypot(pos.x() - self._press.x(), pos.y() - self._press.y()) > 4:
            self._moved = True
        if self._panning or (self._press is not None and self.drag_handle < 0 and self._moved
                             and e.buttons() & Qt.LeftButton):
            self._panning = True
            self.ox += pos.x() - self._last.x()
            self.oy += pos.y() - self._last.y()
            self.setCursor(Qt.ClosedHandCursor)
        elif self.drag_handle >= 0:
            ix, iy = self.to_image(pos.x(), pos.y())
            self.move_handle(self.drag_handle, ix + self._grab_off[0], iy + self._grab_off[1])
            self.changed.emit()
        else:
            h = self._hit(pos.x(), pos.y())
            if h != self.hover_handle:
                self.hover_handle = h
                self.setCursor(Qt.OpenHandCursor if h >= 0 else self.idle_cursor())
        self._last = pos
        self.update()

    def idle_cursor(self):
        return Qt.ArrowCursor

    def mouseReleaseEvent(self, e):
        pos = e.position()
        was_drag = self.drag_handle >= 0
        if e.button() == Qt.LeftButton and not self._moved and not self._panning:
            ix, iy = self.to_image(pos.x(), pos.y())
            if not was_drag or self.accepts_click_on_handle():
                self.on_click(ix, iy)
        self.drag_handle = -1
        self._press = None
        self._panning = False
        self.setCursor(self.idle_cursor())
        if was_drag:
            self.changed.emit()
        self.update()

    def accepts_click_on_handle(self) -> bool:
        return False

    # ---------- klavye ----------
    def keyPressEvent(self, e):
        step = 2.0 if e.modifiers() & Qt.ShiftModifier else 0.25
        d = {Qt.Key_Left: (-step, 0), Qt.Key_Right: (step, 0), Qt.Key_Up: (0, -step), Qt.Key_Down: (0, step)}
        hs = self.handles()
        if e.key() in d and 0 <= self.sel_handle < len(hs):
            x, y = hs[self.sel_handle]
            dx, dy = d[e.key()]
            self.move_handle(self.sel_handle, x + dx, y + dy)
            self._nudge_until = time.monotonic() + 1.5
            self._loupe_timer.start(1600)
            self.changed.emit()
            self.update()
            return
        if e.key() == Qt.Key_Tab and hs:
            self.sel_handle = (self.sel_handle + 1) % len(hs)
            self._nudge_until = time.monotonic() + 1.5
            self._loupe_timer.start(1600)
            self.update()
            return
        super().keyPressEvent(e)

    def focusNextPrevChild(self, nxt):  # Tab tuşu tutamaçlar arasında gezinsin
        return False


class CornerCanvas(ImageCanvas):
    """Dört köşe: 1. aşamada kağıt, 2. aşamada obje çerçevesi."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pts: list[list[float]] = []
        self.show_fit = False
        self.ppmm_hint: float | None = None  # 2. aşamada dikdörtgen ölçüsünü göstermek için

    def set_corners(self, pts: list[list[float]] | None, inset: float = 0.2) -> None:
        if pts:
            self.pts = [list(p) for p in pts]
        else:
            w, h = self.img_w, self.img_h
            ix, iy = w * inset, h * inset
            self.pts = [[ix, iy], [w - ix, iy], [w - ix, h - iy], [ix, h - iy]]
        self.update()

    def corners(self) -> list[tuple[float, float]]:
        return [tuple(p) for p in self.pts]

    def handles(self):
        return [tuple(p) for p in self.pts]

    def move_handle(self, i, x, y):
        self.pts[i] = [max(0.0, min(self.img_w, x)), max(0.0, min(self.img_h, y))]

    def draw_overlay(self, p, m, sc):
        if len(self.pts) != 4:
            return
        s = sort_corners(self.corners())
        poly = QPolygonF([m(*q) for q in s])
        p.setPen(QPen(C_PAPER, 1.5))
        p.setBrush(QColor(0, 230, 118, 28 if not self.show_fit else 18))
        p.drawPolygon(poly)
        if self.show_fit:
            al = Align.compute(self.corners(), 0)
            pen = QPen(QColor(255, 255, 255), 1.8, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPolygon(QPolygonF([m(*q) for q in al.fitted]))

    def status_text(self):
        if not self.show_fit or len(self.pts) != 4 or not self.ppmm_hint:
            return ""
        al = Align.compute(self.corners(), 0)
        x0, y0, x1, y1 = al.part
        k = self.ppmm_hint
        return (f"Dikdörtgen {(x1 - x0) / k:.2f} × {(y1 - y0) / k:.2f} mm · açı {al.angle_deg:+.2f}° · "
                f"köşe sapması {al.max_dev_px / k:.2f} mm")


class MeasureCanvas(ImageCanvas):
    """3. aşama: ölçek, delik, mesafe, çizgi, nokta."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.session: Session | None = None
        self.tool: Kind | None = None
        self.pending: Feature | None = None
        self.dist_first: Feature | None = None
        self.highlight: Feature | None = None
        self.on_feature_completed: Callable[[Feature], None] | None = None

    def set_session(self, s: Session | None) -> None:
        self.session = s
        self.pending = self.dist_first = self.highlight = None
        self.update()

    def set_tool(self, t: Kind | None) -> None:
        if self.pending is not None and self.session:
            self.session.remove(self.pending)
            self.pending = None
        self.dist_first = None
        self.tool = t
        self.setCursor(self.idle_cursor())
        self.changed.emit()
        self.update()

    def idle_cursor(self):
        return Qt.CrossCursor if self.tool else Qt.ArrowCursor

    def undo(self) -> None:
        s = self.session
        if not s:
            return
        if self.dist_first is not None:
            self.dist_first = None
        elif self.pending is not None:
            self.pending.pts.pop()
            if not self.pending.pts:
                s.remove(self.pending)
                self.pending = None
        elif s.features:
            s.remove(s.features[-1])
        self.sel_handle = -1
        self.changed.emit()
        self.update()

    # tutamaçlar: tüm öğelerin noktaları
    def _index(self):
        out = []
        if self.session:
            for f in self.session.features:
                for j in range(len(f.pts)):
                    out.append((f, j))
        return out

    def handles(self):
        return [tuple(f.pts[j]) for f, j in self._index()]

    def move_handle(self, i, x, y):
        idx = self._index()
        if 0 <= i < len(idx):
            f, j = idx[i]
            f.pts[j] = [x, y]

    def accepts_click_on_handle(self) -> bool:
        return self.tool is not None

    def on_click(self, x, y):
        s = self.session
        if not s or self.tool is None:
            return
        if self.tool is Kind.DIST:
            best, bd = None, float("inf")
            for h in s.holes():
                c = h.circle()
                if not c:
                    continue
                d = math.hypot(c[0] - x, c[1] - y)
                if d <= max(c[2] * 1.3, 25 / self.scale) and d < bd:
                    best, bd = h, d
            if best is None:
                return
            if self.dist_first is None:
                self.dist_first = best
            elif best is self.dist_first:
                self.dist_first = None
            else:
                if not s.has_dist(self.dist_first, best):
                    f = Feature(Kind.DIST, a=self.dist_first, b=best)
                    s.features.append(f)
                    if self.on_feature_completed:
                        self.on_feature_completed(f)
                self.dist_first = None
        else:
            if self.pending is None:
                self.pending = Feature(self.tool)
                s.features.append(self.pending)
            self.pending.add(x, y)
            self.sel_handle = len(self.handles()) - 1
            if self.pending.complete:
                f, self.pending = self.pending, None
                if self.on_feature_completed:
                    self.on_feature_completed(f)
        self.changed.emit()
        self.update()

    def draw_overlay(self, p, m, sc):
        s = self.session
        if not s:
            return
        if s.part:
            x0, y0, x1, y1 = s.part
            a, b = m(x0, y0), m(x1, y1)
            p.setPen(QPen(QColor(255, 255, 255, 200), 1.5, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(a, b))
            self._draw_tag(p, export.part_label(s), (a.x() + b.x()) / 2, b.y() + 24, center=True)
        labels = []
        for f in s.features:
            col = KIND_COLOR[f.kind]
            w = 3.5 if f is self.highlight else 2.0
            if f.kind is Kind.DIST:
                ca, cb = f.a.circle(), f.b.circle()
                if ca and cb:
                    a, b = m(ca[0], ca[1]), m(cb[0], cb[1])
                    p.setPen(QPen(col, w, Qt.DashLine))
                    p.drawLine(a, b)
                    labels.append((export.canvas_label(f, s), (a.x() + b.x()) / 2, (a.y() + b.y()) / 2 - 8))
                continue
            p.setPen(QPen(col, w))
            p.setBrush(Qt.NoBrush)
            pts = [m(*q) for q in f.pts]
            if f.complete and f.kind in (Kind.SCALE, Kind.LINE):
                p.drawLine(pts[0], pts[1])
                labels.append((export.canvas_label(f, s), (pts[0].x() + pts[1].x()) / 2,
                               (pts[0].y() + pts[1].y()) / 2 - 10))
            elif f.kind is Kind.HOLE and f.complete:
                c = f.circle()
                if c:
                    cc = m(c[0], c[1])
                    rr = c[2] * sc
                    p.drawEllipse(cc, rr, rr)
                    p.drawLine(QPointF(cc.x() - 6, cc.y()), QPointF(cc.x() + 6, cc.y()))
                    p.drawLine(QPointF(cc.x(), cc.y() - 6), QPointF(cc.x(), cc.y() + 6))
                    labels.append((export.canvas_label(f, s), cc.x(), cc.y() - rr - 10))
                    if f is self.dist_first:
                        p.setPen(QPen(C_DIST, 3))
                        p.drawEllipse(cc, rr + 7, rr + 7)
            elif f.kind is Kind.POINT and f.pts:
                c = pts[0]
                p.drawLine(QPointF(c.x() - 7, c.y() - 7), QPointF(c.x() + 7, c.y() + 7))
                p.drawLine(QPointF(c.x() - 7, c.y() + 7), QPointF(c.x() + 7, c.y() - 7))
            for q in pts:  # öğenin kendi renginde küçük nokta
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                p.drawEllipse(q, 2.2, 2.2)
                p.setBrush(Qt.NoBrush)
        for text, x, y in labels:
            if text:
                self._draw_tag(p, text, x, y, center=True)

    def status_text(self):
        return ""
