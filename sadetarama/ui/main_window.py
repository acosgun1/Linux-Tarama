"""Ana pencere: solda adımlar ve araçlar, sağda resim alanı."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QBrush, QDesktopServices, QIcon, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import export, imaging
from ..geo import Align, plan, sort_corners
from ..model import Feature, Kind, Session
from .canvas import KIND_COLOR, CornerCanvas, MeasureCanvas

PAPERS = [("A4", 210, 297), ("A5", 148, 210), ("A3", 297, 420), ("Letter", 215.9, 279.4), ("Legal", 215.9, 355.6)]
IMAGE_FILTER = "Resimler (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff);;Tüm dosyalar (*)"
ASSETS = Path(__file__).resolve().parent.parent / "assets"

TOOLS = [  # (tür, etiket, kısayol)
    (Kind.SCALE, "Ölçek", "S"),
    (Kind.HOLE, "Delik", "D"),
    (Kind.DIST, "Mesafe", "M"),
    (Kind.LINE, "Çizgi", "C"),
    (Kind.POINT, "Nokta", "N"),
]
TOOL_HINT = {
    Kind.SCALE: "Ölçek: kumpasla ölçtüğün mesafenin iki ucuna tıkla",
    Kind.HOLE: "Delik: deliğin kenarında birbirinden uzak 3 noktaya tıkla",
    Kind.DIST: "Mesafe: merkezleri arası ölçülecek iki deliğe tıkla",
    Kind.LINE: "Çizgi: iki uca tıkla",
    Kind.POINT: "Nokta: işaretlenecek yere tıkla",
}


class StepPill(QLabel):
    def __init__(self, text, idx, on_click):
        super().__init__(text)
        self.setObjectName("step")
        self.setAlignment(Qt.AlignCenter)
        self.idx = idx
        self.on_click = on_click
        self.setCursor(Qt.PointingHandCursor)

    def set_state(self, state):
        self.setProperty("state", state)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        self.on_click(self.idx)


def section(text):
    lab = QLabel(text.upper())
    lab.setObjectName("sectionTitle")
    return lab


def hint(text):
    lab = QLabel(text)
    lab.setObjectName("hint")
    lab.setWordWrap(True)
    return lab


def button(text, slot, primary=False, name=None):
    b = QPushButton(text)
    if primary:
        b.setObjectName("primary")
    elif name:
        b.setObjectName(name)
    b.clicked.connect(slot)
    b.setCursor(Qt.PointingHandCursor)
    return b


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sade Tarama")
        icon = ASSETS / "icon.svg"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1400, 900)
        self.setAcceptDrops(True)
        self.settings = QSettings("SadeTarama", "SadeTarama")

        # durum
        self.src: np.ndarray | None = None
        self.corners: list | None = None
        self.rect_base: np.ndarray | None = None
        self.base_ppmm = 0.0
        self.part_corners: list | None = None
        self.rect: np.ndarray | None = None
        self.session: Session | None = None
        self.step = 0
        self.last_msg = ""
        self.src_name = "tarama"

        self._build()
        self._shortcuts()
        self.go_step(0)

    # ================= arayüz =================
    def _build(self):
        root = QWidget(objectName="root")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        side = QWidget(objectName="sidebar")
        side.setFixedWidth(340)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(18, 18, 18, 18)
        sl.setSpacing(12)
        t = QLabel("Sade Tarama", objectName="title")
        sl.addWidget(t)
        sl.addWidget(QLabel("Fotoğraftan ölçekli 2B çizim", objectName="subtitle"))

        steps = QHBoxLayout()
        steps.setSpacing(6)
        self.pills = [StepPill(txt, i + 1, self.go_step) for i, txt in enumerate(["1  Kağıt", "2  Obje", "3  Ölçüm"])]
        for p in self.pills:
            steps.addWidget(p)
        sl.addLayout(steps)

        self.panels = QStackedWidget()
        self.panels.addWidget(self._panel_start())
        self.panels.addWidget(self._panel_paper())
        self.panels.addWidget(self._panel_object())
        self.panels.addWidget(self._panel_measure())
        sl.addWidget(self.panels, 1)

        self.status = QLabel(objectName="status")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        sl.addWidget(self.status)
        lay.addWidget(side)

        self.views = QStackedWidget()
        self.cc = CornerCanvas()
        self.mc = MeasureCanvas()
        self.views.addWidget(self.cc)
        self.views.addWidget(self.mc)
        self.cc.changed.connect(self.update_status)
        self.mc.changed.connect(self.on_measure_changed)
        self.mc.on_feature_completed = self.on_feature_completed
        lay.addWidget(self.views, 1)
        self.setCentralWidget(root)

    def _panel_start(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(12)
        v.addWidget(button("Fotoğraf aç…   Ctrl+O", self.open_dialog, primary=True))
        v.addWidget(button("Panodan yapıştır   Ctrl+V", self.paste))
        v.addWidget(hint(
            "Dosyayı pencereye sürükleyip de bırakabilirsin.\n\n"
            "Çekim ipuçları\n"
            "• Obje kağıdın ortasında olsun, kağıdın 4 köşesi görünsün.\n"
            "• Telefonu tam tepeden ve yüksekten tut, 2x yakınlaştırma paralaksı azaltır.\n"
            "• 0.5x geniş açı lensini kullanma.\n"
            "• Işık eşit olsun, sert gölge olmasın.\n"
            "• İki delik merkezi arasını kumpasla ölçersen ölçek daha doğru olur."))
        v.addStretch(1)
        return w

    def _panel_paper(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(10)
        v.addWidget(section("Kağıdın köşeleri"))
        v.addWidget(hint("Turuncu halkaları kağıdın 4 köşesine sürükle. Sürüklerken büyüteç açılır. "
                         "Seçili halkayı ok tuşlarıyla ince ayarlayabilirsin (Shift ile hızlı), Tab ile sonrakine geçersin."))
        v.addWidget(section("Kağıt ölçüsü"))
        self.paper = QComboBox()
        for n, a, b in PAPERS:
            self.paper.addItem(f"{n}  ({a:g} × {b:g} mm)", (a, b))
        self.paper.addItem("Özel ölçü", None)
        v.addWidget(self.paper)
        row = QHBoxLayout()
        self.cw = QDoubleSpinBox(suffix=" mm", decimals=1, minimum=10, maximum=2000, value=210)
        self.ch = QDoubleSpinBox(suffix=" mm", decimals=1, minimum=10, maximum=2000, value=297)
        row.addWidget(self.cw)
        row.addWidget(QLabel("×"))
        row.addWidget(self.ch)
        self.custom_row = QWidget()
        self.custom_row.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.custom_row)
        idx = int(self.settings.value("paper", 0))
        self.paper.setCurrentIndex(min(idx, self.paper.count() - 1))
        self.cw.setValue(float(self.settings.value("cw", 210)))
        self.ch.setValue(float(self.settings.value("ch", 297)))
        self.paper.currentIndexChanged.connect(self._paper_changed)
        self._paper_changed()
        r = QHBoxLayout()
        r.addWidget(button("Sığdır  F", lambda: self.cc.fit()))
        r.addWidget(button("Düzelt  →", self.rectify, primary=True), 1)
        v.addLayout(r)
        v.addWidget(button("Başka fotoğraf aç…", self.open_dialog))
        v.addStretch(1)
        return w

    def _panel_object(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(10)
        v.addWidget(section("Obje çerçevesi"))
        v.addWidget(hint("Halkaları objenin köşelerine sürükle. Yuvarlak köşelerde kenarların kesiştiği yere koy. "
                         "Beyaz kesikli çizgi oluşacak dikdörtgen.\n\n"
                         "Hizala: obje ekrana paralel oturur ve çerçeveye kırpılır. Ölçek değişmez."))
        row = QHBoxLayout()
        row.addWidget(QLabel("Kenar payı"))
        self.margin = QDoubleSpinBox(suffix=" mm", decimals=0, minimum=0, maximum=100,
                                     value=float(self.settings.value("margin", 5)))
        row.addWidget(self.margin, 1)
        v.addLayout(row)
        r = QHBoxLayout()
        r.addWidget(button("Atla", self.skip_align))
        r.addWidget(button("Hizala  →", self.align, primary=True), 1)
        v.addLayout(r)
        v.addWidget(button("←  Kağıt köşeleri", lambda: self.go_step(1)))
        v.addStretch(1)
        return w

    def _panel_measure(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(10)
        v.addWidget(section("Araçlar"))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.tool_buttons = {}
        for i, (kind, label, key) in enumerate(TOOLS):
            b = QPushButton(f"{label}\t{key}")
            b.setObjectName("tool")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=kind: self.toggle_tool(k))
            self.tool_buttons[kind] = b
            grid.addWidget(b, i // 2, i % 2)
        v.addLayout(grid)

        self.part_box = QWidget()
        pb = QVBoxLayout(self.part_box)
        pb.setContentsMargins(0, 4, 0, 0)
        pb.setSpacing(6)
        pb.addWidget(section("Objenin gerçek ölçüsü (isteğe bağlı)"))
        row = QHBoxLayout()
        self.pw = QDoubleSpinBox(prefix="En ", suffix=" mm", decimals=2, minimum=0, maximum=5000)
        self.ph = QDoubleSpinBox(prefix="Boy ", suffix=" mm", decimals=2, minimum=0, maximum=5000)
        self.pw.setSpecialValueText("En —")
        self.ph.setSpecialValueText("Boy —")
        row.addWidget(self.pw)
        row.addWidget(self.ph)
        pb.addLayout(row)
        pb.addWidget(button("Ölçek olarak uygula", self.apply_part_size))
        v.addWidget(self.part_box)

        v.addWidget(section("Öğeler"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Öğe", "Değer"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tree.header().setStretchLastSection(True)
        self.tree.itemSelectionChanged.connect(self.on_tree_select)
        self.tree.itemDoubleClicked.connect(self.on_tree_double)
        v.addWidget(self.tree, 1)
        r = QHBoxLayout()
        r.addWidget(button("Sil  Del", self.delete_selected))
        r.addWidget(button("Geri al  Ctrl+Z", self.undo))
        v.addLayout(r)
        r2 = QHBoxLayout()
        r2.addWidget(button("←  Obje", lambda: self.go_step(2)))
        r2.addWidget(button("Kaydet…  Ctrl+S", self.save, primary=True), 1)
        v.addLayout(r2)
        return w

    def _shortcuts(self):
        def sc(key, fn):
            s = QShortcut(QKeySequence(key), self)
            s.activated.connect(fn)

        sc("Ctrl+O", self.open_dialog)
        sc("Ctrl+V", self.paste)
        sc("Ctrl+S", self.save)
        sc("Ctrl+Z", self.undo)
        sc("F", self.fit)
        sc("Delete", self.delete_selected)
        sc("Escape", lambda: self.toggle_tool(None) if self.step == 3 else None)
        for kind, _, key in TOOLS:
            sc(key, lambda k=kind: self.toggle_tool(k) if self.step == 3 else None)

    # ================= yardımcılar =================
    def busy(self, on: bool):
        if on:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            QApplication.processEvents()
        else:
            QApplication.restoreOverrideCursor()

    def error(self, text):
        QMessageBox.warning(self, "Sade Tarama", text)

    def fit(self):
        (self.mc if self.step == 3 else self.cc).fit()

    def undo(self):
        if self.step == 3:
            self.mc.undo()

    def _paper_changed(self):
        self.custom_row.setVisible(self.paper.currentData() is None)

    def paper_size(self):
        d = self.paper.currentData()
        return d if d else (self.cw.value(), self.ch.value())

    def _remember(self):
        if self.step == 1 and self.cc.pts:
            self.corners = self.cc.pts
        elif self.step == 2 and self.cc.pts:
            self.part_corners = self.cc.pts

    def _confirm_discard(self) -> bool:
        if self.session and any(f.complete for f in self.session.features):
            r = QMessageBox.question(self, "Sade Tarama", "Mevcut ölçümler silinecek. Devam edilsin mi?")
            return r == QMessageBox.Yes
        return True

    # ================= adımlar =================
    def go_step(self, n: int):
        allowed = {0: True, 1: self.src is not None, 2: self.rect_base is not None, 3: self.session is not None}
        if not allowed.get(n):
            return
        self._remember()
        if self.step == 3 and n != 3:
            self.mc.set_tool(None)
        self.step = n
        self.panels.setCurrentIndex(n)
        for p in self.pills:
            p.set_state("active" if p.idx == n else ("done" if allowed.get(p.idx) else "todo"))
        if n == 1:
            self.cc.set_image(self.src)
            self.cc.show_fit = False
            self.cc.ppmm_hint = None
            self.cc.set_corners(self.corners, 0.12)
            self.views.setCurrentWidget(self.cc)
        elif n == 2:
            self.cc.set_image(self.rect_base)
            self.cc.show_fit = True
            self.cc.ppmm_hint = self.base_ppmm
            self.cc.set_corners(self.part_corners, 0.33)
            self.views.setCurrentWidget(self.cc)
        elif n == 3:
            if self.mc.session is not self.session:
                self.mc.set_image(self.rect)
                self.mc.set_session(self.session)
            self.part_box.setVisible(self.session.part is not None)
            self.views.setCurrentWidget(self.mc)
            self.refresh_tree()
        else:
            self.cc.set_image(None)
            self.views.setCurrentWidget(self.cc)
        self.views.currentWidget().setFocus()
        self.update_status()

    # ---------- 0: fotoğraf ----------
    def open_dialog(self):
        d = self.settings.value("last_dir", str(Path.home()))
        path, _ = QFileDialog.getOpenFileName(self, "Fotoğraf aç", d, IMAGE_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path: str):
        if not self._confirm_discard():
            return
        self.busy(True)
        try:
            img = imaging.load(path)
        except Exception as e:  # noqa: BLE001
            self.busy(False)
            self.error(f"Fotoğraf açılamadı:\n{e}")
            return
        self.busy(False)
        self.settings.setValue("last_dir", str(Path(path).parent))
        self.src_name = Path(path).stem
        self.set_source(img)

    def paste(self):
        q = QApplication.clipboard().image()
        if q.isNull():
            self.error("Panoda resim yok.")
            return
        if not self._confirm_discard():
            return
        q = q.convertToFormat(QImage.Format_RGB888)
        w, h, bpl = q.width(), q.height(), q.bytesPerLine()
        arr = np.frombuffer(q.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)[:, :w * 3].reshape(h, w, 3)
        self.src_name = "pano"
        self.set_source(np.ascontiguousarray(arr[:, :, ::-1]))

    def set_source(self, img):
        self.src = img
        self.corners = self.part_corners = None
        self.rect_base = self.rect = None
        self.session = None
        self.mc.set_session(None)
        self.last_msg = f"Fotoğraf: {img.shape[1]} × {img.shape[0]} px"
        self.step = 0
        self.go_step(1)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.isLocalFile():
                self.open_path(u.toLocalFile())
                break

    # ---------- 1: kağıt ----------
    def rectify(self):
        if self.src is None or not self._confirm_discard():
            return
        self.corners = self.cc.pts
        a, b = self.paper_size()
        self.settings.setValue("paper", self.paper.currentIndex())
        self.settings.setValue("cw", self.cw.value())
        self.settings.setValue("ch", self.ch.value())
        sp = sort_corners(self.cc.corners())
        pl = plan(sp, a, b)
        self.busy(True)
        try:
            self.rect_base = imaging.warp_paper(self.src, sp, pl)
        finally:
            self.busy(False)
        self.base_ppmm = pl.ppmm
        self.part_corners = None
        self.rect = None
        self.session = None
        self.mc.set_session(None)
        self.last_msg = f"Kağıt düzeltildi: {pl.mm_w:g} × {pl.mm_h:g} mm, {pl.ppmm:g} px/mm ({pl.out_w} × {pl.out_h} px)"
        self.go_step(2)

    # ---------- 2: obje ----------
    def skip_align(self):
        if self.rect_base is None or not self._confirm_discard():
            return
        self.part_corners = self.cc.pts
        self.rect = self.rect_base
        self.session = Session(self.base_ppmm, self.rect.shape[1], self.rect.shape[0])
        self.last_msg = "Hizalama atlandı; orijin resmin sol-alt köşesi."
        self.go_step(3)

    def align(self):
        if self.rect_base is None or not self._confirm_discard():
            return
        self.part_corners = self.cc.pts
        self.settings.setValue("margin", self.margin.value())
        al = Align.compute(self.cc.corners(), self.margin.value() * self.base_ppmm)
        if al.out_w < 10 or al.out_h < 10:
            self.error("Çerçeve çok küçük.")
            return
        self.busy(True)
        try:
            self.rect = imaging.warp_align(self.rect_base, al)
        finally:
            self.busy(False)
        self.session = Session(self.base_ppmm, al.out_w, al.out_h)
        self.session.set_part(*al.part)
        self.pw.setValue(0)
        self.ph.setValue(0)
        k = self.base_ppmm
        self.last_msg = (f"Hizalandı: döndürme {al.angle_deg:+.2f}°, köşe sapması {al.max_dev_px / k:.2f} mm")
        self.go_step(3)

    # ---------- 3: ölçüm ----------
    def toggle_tool(self, kind):
        if self.step != 3:
            return
        new = None if kind is None or self.mc.tool is kind else kind
        self.mc.set_tool(new)
        for k, b in self.tool_buttons.items():
            b.setChecked(k is new)
        self.mc.setFocus()

    def on_feature_completed(self, f: Feature):
        if f.kind is Kind.SCALE:
            self.ask_ref(f, new=True)

    def ask_ref(self, f: Feature, new=False):
        seen = (f.length_px() or 0) / self.session.nominal_ppmm
        val, ok = QInputDialog.getDouble(self, "Kumpas ölçüsü",
                                         f"Kağıda göre bu mesafe {seen:.2f} mm görünüyor.\nGerçek mesafe (mm):",
                                         f.ref_mm if f.ref_mm > 0 else round(seen, 2), 0.001, 100000, 3)
        if ok and val > 0:
            f.ref_mm = val
        elif new:
            self.session.remove(f)
        self.on_measure_changed()
        self.mc.update()

    def apply_part_size(self):
        s = self.session
        if not s or not s.part:
            return
        for f in [f for f in s.features if f.auto]:
            s.remove(f)
        x0, y0, x1, y1 = s.part
        if self.pw.value() > 0:
            s.features.append(Feature(Kind.SCALE, [[x0, y0], [x1, y0]], ref_mm=self.pw.value(), auto="w"))
        if self.ph.value() > 0:
            s.features.append(Feature(Kind.SCALE, [[x0, y0], [x0, y1]], ref_mm=self.ph.value(), auto="h"))
        self.on_measure_changed()
        self.mc.update()

    def on_measure_changed(self):
        self.refresh_tree()
        self.update_status()

    def refresh_tree(self):
        s = self.session
        sel = self.mc.highlight
        self.tree.blockSignals(True)
        self.tree.clear()
        self._items = {}
        if s:
            for f in s.features:
                it = QTreeWidgetItem([export.name(f, s) if f.complete else f"{f.kind.value} …",
                                      export.value(f, s)])
                it.setForeground(0, QBrush(KIND_COLOR[f.kind]))
                self.tree.addTopLevelItem(it)
                self._items[id(it)] = f
                if f is sel:
                    it.setSelected(True)
        self.tree.blockSignals(False)

    def _selected_feature(self):
        items = self.tree.selectedItems()
        return self._items.get(id(items[0])) if items else None

    def on_tree_select(self):
        self.mc.highlight = self._selected_feature()
        self.mc.update()

    def on_tree_double(self, item, col):
        f = self._items.get(id(item))
        if f and f.kind is Kind.SCALE:
            self.ask_ref(f)

    def delete_selected(self):
        if self.step != 3 or not self.session:
            return
        f = self._selected_feature()
        if f:
            if f is self.mc.pending:
                self.mc.pending = None
            self.session.remove(f)
            self.mc.highlight = None
            self.mc.sel_handle = -1
            self.on_measure_changed()
            self.mc.update()

    # ---------- durum satırı ----------
    def update_status(self):
        lines = []
        if self.last_msg:
            lines.append(self.last_msg)
        if self.step == 2:
            st = self.cc.status_text()
            if st:
                lines.append(st)
        if self.step == 3 and self.session:
            s = self.session
            refs = s.ref_ppmms()
            if not refs:
                lines.append(f"Ölçek kağıttan: {s.ppmm():.3f} px/mm. Kumpas ölçüsü için Ölçek aracını "
                             f"ya da obje ölçüsünü kullan.")
            else:
                t = f"Ölçek: {len(refs)} referans, {s.ppmm():.3f} px/mm (kağıda göre ×{s.nominal_ppmm / s.ppmm():.4f})"
                d = s.discrepancy_pct()
                if d is not None:
                    t += f", referanslar arası fark %{d:.2f}" + ("  ⚠ köşeleri/noktaları kontrol et" if d > 1 else "")
                lines.append(t)
            if self.mc.tool is Kind.DIST and self.mc.dist_first is not None:
                lines.append(f"Mesafe: D{s.hole_number(self.mc.dist_first)} seçili, ikinci deliğe tıkla")
            elif self.mc.tool:
                n = len(self.mc.pending.pts) if self.mc.pending else 0
                need = {Kind.SCALE: 2, Kind.HOLE: 3, Kind.LINE: 2}.get(self.mc.tool)
                lines.append(TOOL_HINT[self.mc.tool] + (f" ({n}/{need})" if need else ""))
            else:
                lines.append("Bir araç seç. Noktaları sürükleyerek ya da ok tuşlarıyla ince ayar yapabilirsin.")
        self.status.setText("\n".join(lines))
        self.status.setVisible(bool(lines))

    # ---------- kaydet ----------
    def save(self):
        if self.step != 3 or self.session is None or self.rect is None:
            return
        d = self.settings.value("save_dir", self.settings.value("last_dir", str(Path.home())))
        name = f"{self.src_name}_olcum_{datetime.now():%Y%m%d_%H%M%S}.png"
        path, _ = QFileDialog.getSaveFileName(self, "Kaydet (PNG + DXF + SVG + TXT)", os.path.join(d, name),
                                              "PNG (*.png)")
        if not path:
            return
        base = path[:-4] if path.lower().endswith(".png") else path
        s = self.session
        summary = export.summary(s)
        self.busy(True)
        try:
            Path(base + ".png").write_bytes(imaging.png_bytes(self.rect, s.ppmm()))
            Path(base + ".dxf").write_text(export.dxf(s), encoding="ascii")
            Path(base + ".svg").write_text(export.svg(s), encoding="utf-8")
            Path(base + ".txt").write_text(summary, encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            self.busy(False)
            self.error(f"Kaydedilemedi:\n{e}")
            return
        self.busy(False)
        self.settings.setValue("save_dir", str(Path(base).parent))
        self.show_summary(base, summary)

    def show_summary(self, base, summary):
        dlg = QDialog(self)
        dlg.setWindowTitle("Kaydedildi")
        dlg.resize(560, 520)
        v = QVBoxLayout(dlg)
        v.addWidget(hint(f"{Path(base).name}.png / .dxf / .svg / .txt\n{Path(base).parent}"))
        te = QPlainTextEdit(summary)
        te.setReadOnly(True)
        v.addWidget(te, 1)
        bb = QDialogButtonBox()
        b_open = bb.addButton("Klasörü aç", QDialogButtonBox.ActionRole)
        b_copy = bb.addButton("Özeti kopyala", QDialogButtonBox.ActionRole)
        bb.addButton("Kapat", QDialogButtonBox.AcceptRole)
        b_open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(base).parent))))
        b_copy.clicked.connect(lambda: QApplication.clipboard().setText(summary))
        bb.accepted.connect(dlg.accept)
        v.addWidget(bb)
        dlg.exec()
