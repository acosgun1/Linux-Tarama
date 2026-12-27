"""OpenCV ile resim yükleme, kağıt düzeltme, obje hizalama ve kaydetme."""
from __future__ import annotations

import numpy as np
import cv2

from .geo import Align, Plan, Point


def load(path: str, max_side: int = 8000) -> np.ndarray:
    """Resmi BGR olarak yükler; EXIF yönünü uygular, çok büyükse küçültür."""
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)  # IMREAD_COLOR EXIF yönünü uygular
    if img is None:
        raise ValueError("Resim okunamadı")
    h, w = img.shape[:2]
    if max(w, h) > max_side:
        k = max_side / max(w, h)
        img = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    return img


def warp_paper(img: np.ndarray, sorted_pts: list[Point], p: Plan) -> np.ndarray:
    W, H = p.mm_w * p.ppmm, p.mm_h * p.ppmm
    src = np.float32(sorted_pts)
    dst = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(img, M, (p.out_w, p.out_h), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))


def warp_align(img: np.ndarray, al: Align) -> np.ndarray:
    M = np.float32(al.matrix())
    return cv2.warpAffine(img, M, (al.out_w, al.out_h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))


def png_bytes(img: np.ndarray, ppmm: float) -> bytes:
    """PNG + pHYs (çözünürlük) bilgisi: CAD/görüntü programları resmi gerçek boyutunda açabilir."""
    import struct
    import zlib
    ok, buf = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise ValueError("PNG oluşturulamadı")
    b = buf.tobytes()
    ppm = round(ppmm * 1000)
    data = struct.pack(">IIB", ppm, ppm, 1)
    chunk = struct.pack(">I", len(data)) + b"pHYs" + data + struct.pack(">I", zlib.crc32(b"pHYs" + data) & 0xFFFFFFFF)
    return b[:33] + chunk + b[33:]  # IHDR'den hemen sonra
