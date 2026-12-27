import math
import random

import cv2
import ezdxf
import numpy as np
import pytest

from sadetarama import export, imaging
from sadetarama.geo import Align, circle3, plan, sort_corners
from sadetarama.model import Feature, Kind, Session


def test_sort_corners():
    pts = [(900, 1300), (100, 120), (110, 1250), (880, 90)]
    assert sort_corners(pts) == [(100, 120), (880, 90), (900, 1300), (110, 1250)]


def test_circle3():
    cx, cy, r = circle3((10, 0), (0, 10), (-10, 0))
    assert abs(cx) < 1e-9 and abs(cy) < 1e-9 and abs(r - 10) < 1e-9
    assert circle3((0, 0), (1, 1), (2, 2)) is None


def test_plan_orientation():
    p = plan(sort_corners([(100, 100), (1100, 100), (1100, 1514), (100, 1514)]), 297, 210)
    assert (p.mm_w, p.mm_h) == (210, 297)


@pytest.mark.parametrize("deg", [0, 23, -31, 44, 70, -110])
def test_align_keeps_size(deg):
    rnd = random.Random(deg)
    W, H = 856, 539.8
    t = math.radians(deg)
    loc = [(-W / 2, -H / 2), (W / 2, -H / 2), (W / 2, H / 2), (-W / 2, H / 2)]
    c = [(x * math.cos(t) - y * math.sin(t) + 1000 + rnd.gauss(0, .5),
          x * math.sin(t) + y * math.cos(t) + 1400 + rnd.gauss(0, .5)) for x, y in loc]
    al = Align.compute(c, 50)
    x0, y0, x1, y1 = al.part
    assert sorted([x1 - x0, y1 - y0]) == pytest.approx(sorted([W, H]), abs=2)
    for fx, fy in al.fitted:  # uydurulan köşeler dikdörtgen köşelerine gider
        mx, my = al.map(fx, fy)
        assert min(abs(mx - x0), abs(mx - x1)) < 1e-6 and min(abs(my - y0), abs(my - y1)) < 1e-6


def _session():
    s = Session(10, 2100, 2970)
    r = Feature(Kind.SCALE, [[100, 100], [431, 100]], ref_mm=32.4)
    h1 = Feature(Kind.HOLE, [[130, 100], [100, 130], [70, 100]])
    h2 = Feature(Kind.HOLE, [[461, 100], [431, 130], [401, 100]])
    d = Feature(Kind.DIST, a=h1, b=h2)
    s.features += [r, h1, h2, d, Feature(Kind.LINE, [[0, 0], [500, 0]]), Feature(Kind.POINT, [[300, 300]])]
    return s, h1, h2, d


def test_session_and_exports(tmp_path):
    s, h1, h2, d = _session()
    assert s.ppmm() == pytest.approx(331 / 32.4)
    assert export.canvas_label(d, s).startswith("D1–D2 32.4")
    p = tmp_path / "a.dxf"
    p.write_text(export.dxf(s))
    doc = ezdxf.readfile(p)
    layers = {e.dxf.layer for e in doc.modelspace()}
    assert {"DELIK", "MESAFE", "CIZGI", "NOKTA", "REFERANS", "CERCEVE"} <= layers
    assert "D1–D2: 32.40 mm" in export.summary(s)
    s.remove(h1)
    assert d not in s.features and s.hole_number(h2) == 1


def test_part_origin():
    s = Session(10, 1000, 800)
    s.set_part(50, 50, 950, 750)
    assert s.to_mm(50, 750) == (0, 0)
    assert s.to_mm(950, 50) == pytest.approx((90, 70))


def test_png_dpi():
    from PIL import Image
    import io
    b = imaging.png_bytes(np.zeros((40, 50, 3), np.uint8), 10)
    im = Image.open(io.BytesIO(b))
    im.load()
    assert im.info["dpi"][0] == pytest.approx(254, abs=0.1)


def test_full_pipeline():
    """Sentetik fotoğraf: A4 üzerinde 23° eğik bir plaka ve 2 delik; perspektifle çekilmiş.
    Kağıt köşeleri + obje köşeleri + delik kenarındaki 3 nokta → ölçüler doğru çıkmalı."""
    ppmm = 8.0
    A4w, A4h = 210, 297
    paper = np.full((int(A4h * ppmm), int(A4w * ppmm), 3), 245, np.uint8)
    # obje: 80x50 mm plaka, merkez (105,150) mm, 23° eğik; delikler plaka koordinatında (±25, 0), Ø6
    t = math.radians(23)
    ctr = np.array([105, 150])

    def plate(x, y):  # plaka koordinatı (mm, merkezden) → kağıt mm
        return ctr + [x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)]

    corners_mm = [plate(-40, -25), plate(40, -25), plate(40, 25), plate(-40, 25)]
    cv2.fillPoly(paper, [np.int32(np.array(corners_mm) * ppmm * 16)], (60, 60, 60), cv2.LINE_AA, shift=4)
    holes_mm = [plate(-25, 0), plate(25, 0)]
    for h in holes_mm:
        cv2.circle(paper, tuple(np.int32(h * ppmm * 16)), int(3 * ppmm * 16), (245, 245, 245), -1, cv2.LINE_AA, shift=4)

    # perspektifli "fotoğraf"
    src = np.float32([[0, 0], [A4w * ppmm, 0], [A4w * ppmm, A4h * ppmm], [0, A4h * ppmm]])
    photo_c = np.float32([[300, 200], [1700, 280], [1800, 2300], [180, 2150]])
    Hm = cv2.getPerspectiveTransform(src, photo_c)
    photo = cv2.warpPerspective(paper, Hm, (2000, 2500), borderValue=(90, 70, 50))

    def to_photo(p_mm):
        v = Hm @ np.array([p_mm[0] * ppmm, p_mm[1] * ppmm, 1.0])
        return v[0] / v[2], v[1] / v[2]

    # 1) kağıt
    sp = sort_corners([tuple(map(float, p)) for p in photo_c])
    pl = plan(sp, 210, 297)
    rect = imaging.warp_paper(photo, sp, pl)
    k = pl.ppmm

    # 2) obje çerçevesi (düzeltilmiş resimde px)
    obj = [(p[0] * k, p[1] * k) for p in corners_mm]
    al = Align.compute(obj, 5 * k)
    aligned = imaging.warp_align(rect, al)
    assert aligned.shape[1] == al.out_w
    x0, y0, x1, y1 = al.part
    assert (x1 - x0) / k == pytest.approx(80, abs=0.1) and (y1 - y0) / k == pytest.approx(50, abs=0.1)
    # plaka gerçekten düz mü: hizalanmış resimde çerçevenin hemen içi koyu, dışı açık
    mid = int((y0 + y1) / 2)
    assert aligned[mid, int(x0 + 3)].mean() < 120 and aligned[mid, int(x0 - 6)].mean() > 200

    # 3) delikler: kenarda 3 nokta (gerçek konumdan hesaplanır)
    s = Session(k, aligned.shape[1], aligned.shape[0])
    s.set_part(*al.part)
    hs = []
    for hc in holes_mm:
        pts = []
        for a in (0, 2.1, 4.2):
            pm = hc + 3 * np.array([math.cos(a), math.sin(a)])
            pts.append(list(al.map(pm[0] * k, pm[1] * k)))
        hs.append(Feature(Kind.HOLE, pts))
    s.features += hs
    c1, c2 = hs[0].circle(), hs[1].circle()
    assert s.mm(2 * c1[2]) == pytest.approx(6, abs=0.01)
    assert s.mm(math.dist(c1[:2], c2[:2])) == pytest.approx(50, abs=0.01)
    # obje köşesine göre koordinat: delik 1 merkezi = (40-25, 25) mm
    assert s.to_mm(c1[0], c1[1]) == pytest.approx((15, 25), abs=0.05)
    # hizalanmış resimde delik merkezi gerçekten açık renkte mi (OpenCV dönüşümü ile map() uyumlu)
    assert aligned[int(c1[1]), int(c1[0])].mean() > 200
