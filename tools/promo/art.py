"""Shared visual assets for the site, social cards and frame renderer."""

from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient)
from PySide6.QtQml import QQmlComponent, QQmlEngine

from tools.ui.preview import UI, draw_icon

ROOT = Path("artifacts/promo")
CAPTURES = ROOT / "captures"
SITE = ROOT / "site"
MEDIA = SITE / "media"
CARDS = {"banner": (1920, 600), "social": (1280, 640), "og": (1200, 630),
         "poster": (1920, 1080), "release": (1600, 900), "square": (1080, 1080),
         "vertical": (1080, 1920)}
NAMES = ("Projects", "Brief", "Photos", "Music", "Studio", "Notes",
         "Design", "Budget", "Travel", "Mix", "Source", "Ideas")


def theme() -> dict:
    from PySide6.QtCore import QUrl

    if QFontDatabase.addApplicationFont(str(UI / "fonts" / "Orbitron.ttf")) < 0:
        raise RuntimeError("Cannot load Positioner brand font")
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(b'import QtQuick\nimport "."\nQtObject {property var palette: '
                      b'[Theme.window,Theme.accent,Theme.text,Theme.muted,Theme.colors,Theme.brand]}',
                      QUrl.fromLocalFile(str(UI / "theme" / "Promo.qml")))
    obj = component.create()
    if not obj:
        raise RuntimeError(component.errorString())
    base, accent, text, muted, colors, brand = obj.property("palette").toVariant()
    return dict(base=base.name(), accent=accent.name(), text=text.name(), muted=muted.name(),
                colors=colors, brand=brand)


def save(image: QImage, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(path), quality=90 if path.suffix == ".webp" else -1):
        raise RuntimeError(f"Failed to save {path}")


@lru_cache(maxsize=40)
def load(path: Path) -> QImage:
    image = QImage(str(path))
    if image.isNull():
        raise ValueError(f"Missing or invalid artwork: {path}")
    return image


def canvas(w: int, h: int) -> QImage:
    image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    return image


def text(p: QPainter, rect: QRectF, value: str, size: float, color: str,
         face: str = "Segoe UI", center: bool = False) -> None:
    font = QFont(face)
    font.setPixelSize(round(size))
    p.setFont(font)
    p.setPen(QColor(color))
    if p.fontMetrics().horizontalAdvance(value) > rect.width():
        raise ValueError(f"Text overflows composition: {value}")
    p.drawText(rect, Qt.AlignCenter if center else Qt.AlignVCenter | Qt.AlignLeft, value)


def icon(index: int, colors: list) -> QImage:
    image = canvas(144, 144)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(3, 3)
        if index % 6 in (0, 1):
            draw_icon(p, QRectF(0, 0, 48, 48), index % 6, False)
        else:
            gradient = QLinearGradient(4, 1, 38, 44)
            color = QColor(colors[index % len(colors)])
            gradient.setColorAt(0, color.lighter(125))
            gradient.setColorAt(1, color.darker(185))
            p.setPen(Qt.NoPen)
            p.setBrush(gradient)
            p.drawRoundedRect(2, 2, 44, 44, 11, 11)
            p.setBrush(Qt.white)
            if index % 6 == 2:
                p.drawEllipse(27, 10, 8, 8)
                p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in
                                         [(7, 35), (18, 17), (26, 29), (33, 22), (41, 35)]]))
            elif index % 6 == 3:
                p.drawEllipse(10, 29, 11, 8)
                p.drawEllipse(26, 25, 11, 8)
                p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in
                                         [(18, 33), (18, 13), (37, 9), (37, 29),
                                          (34, 29), (34, 16), (21, 19), (21, 33)]]))
            elif index % 6 == 4:
                text(p, QRectF(2, 1, 44, 44), ">_", 22, "#ffffff", "Consolas", True)
            else:
                for y in (13, 22, 31):
                    p.drawRoundedRect(11, y, 17 if y == 31 else 26, 4, 2, 2)
    return image


def wallpaper(w: int, h: int, palette: dict) -> QImage:
    image = canvas(w, h)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(image.rect(), QColor(palette["base"]))
        for i, (x, y) in enumerate(((0.15, 0.8), (0.6, 0.38), (0.96, 0.65))):
            glow = QRadialGradient(x*w, y*h, w*0.48)
            color = QColor(palette["colors"][i])
            color.setAlpha(48)
            glow.setColorAt(0, color)
            color.setAlpha(0)
            glow.setColorAt(1, color)
            p.fillRect(image.rect(), glow)
        for i in range(48):
            f = i / 47
            pen = QColor(palette["colors"][int(2.99*f)])
            pen.setAlpha(100 if i % 16 == 0 else 32)
            p.setPen(QPen(pen, max(1., w/1600)))
            path = QPainterPath(QPointF(0, h*(0.64+0.24*f)))
            path.cubicTo(w*0.34, h*(1.36-0.9*f), w*0.63, h*(-0.34+1.21*f), w, h*(0.47-0.3*f))
            p.drawPath(path)
    return image


def banner(name: str, palette: dict, version: str) -> QImage:
    w, h = CARDS[name]
    stacked = h >= w
    result = wallpaper(w, h, palette)
    with QPainter(result) as p:
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        unit = w / (1050 if stacked else 1920)
        left = w*0.065
        top = (h*0.20-155*unit if stacked else h*0.5-210*unit)
        for y, value, size, color, face in (
            (0, "Positioner", 96, palette["accent"], palette["brand"]),
            (155, "Your desktop.", 74, palette["text"], "Segoe UI Semibold"),
            (242, "In perfect motion.", 74, palette["text"], "Segoe UI Semibold"),
            (369, f"Windows 10 / 11   ·   {version}" if name == "release" else
             "Save. Switch. Animate.", 38, palette["muted"], "Segoe UI"),
        ):
            text(p, QRectF(left, top+y*unit, w-2*left if stacked else w*0.42, size*1.4*unit),
                 value, size*unit, color, face, stacked)
        panel = load(CAPTURES / "panel.png")
        width = w*(0.88 if stacked else 0.45)
        height = width*panel.height()/panel.width()
        x, y = ((w-width)/2, h*0.74-height/2) if stacked else (w*0.49, (h-height)/2)
        p.drawImage(QRectF(x, y, width, height), panel)
        for i in range(6):
            size = 54*unit
            cx = x + width*(0.09+i*0.16)
            cy = y - min(y*0.6, width*0.18)*(0.85+0.2*sin(i*2))
            if stacked:
                cy = (top+425*unit+y)/2 + 6*unit*sin(i*2)
            elif i % 2:
                cy = h-cy
            radius = size*0.61
            if cy-radius < 0 or cy+radius > h or (cy+radius > y and cy-radius < y+height):
                raise ValueError(f"Clipped or occluded icon {i} in {name}")
            if stacked and cy-radius < top+423*unit:
                raise ValueError(f"Icon overlaps the heading in {name}")
            p.save()
            p.translate(cx, cy)
            p.rotate(12*cos(pi*i))
            p.drawImage(QRectF(-size/2, -size/2, size, size), icon(i, palette["colors"]))
            p.restore()
    return result
