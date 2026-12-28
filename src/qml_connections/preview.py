"""Compose UI-only overlays on owned pixels, never on the live desktop."""

from dataclasses import fields

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtQuick import QQuickImageProvider

from src.desktop import DesktopError
from src.operations import Operations
from src.preview import Scene, Viewport


def initial_state() -> dict:
    return dict(url="", busy=False, preparing=False, duration=0.0, detail="icons",
                error="", count=0, revision=0, hits=[])


class Frames(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.image = QImage()

    def requestImage(self, name, size, requested_size):
        return self.image


def viewport(args: dict) -> Viewport:
    return Viewport(**{f.name: args[f.name] for f in fields(Viewport) if f.name in args})


def render_frame(ops: Operations, args: dict) -> tuple:
    fraction = args["fraction"]
    if not 0 <= fraction <= 1:
        raise ValueError("Preview position must be between zero and one")
    scene = ops.preview_scene(args["id"], args["preset"], viewport(args))
    data = b""
    if scene.targets and scene.detail != "schematic":
        data = ops.desktop.preview(scene, fraction)
        if not data:
            raise DesktopError("Empty preview frame")
    return compose(scene, fraction, data)


def compose(scene: Scene, fraction: float, data: bytes, synthetic=None) -> tuple:
    w, h, size = scene.width, scene.height, scene.size
    if data:
        if len(data) != w * h * 4:
            raise DesktopError("Invalid preview frame")
        image = QImage(data, w, h, w * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()
    else:
        image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)

    points = scene.sample(fraction)
    rects = {key: QRect(x, y, size, size) for key, (x, y) in (points | scene.missing).items()}
    hits = [[r.x() / w, r.y() / h, size / w, size / h, scene.names[key]] for key, r in rects.items()]
    if scene.monitors or scene.missing or scene.preset["labels"] or scene.detail == "schematic" or synthetic:
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor("#517d98"), max(1, w / 750)))
            painter.setCompositionMode(QPainter.CompositionMode_DestinationOver)
            for (x, y), (right, bottom) in scene.monitors:
                painter.drawRect(x, y, right - x, bottom - y)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
            for index, key in enumerate(points):
                if scene.detail == "schematic":
                    painter.fillRect(rects[key], QColor("#4debf3"))
                elif synthetic:
                    synthetic(painter, rects[key], index, scene.preset["badges"])
            painter.setPen(QPen(QColor("#ffbf69"), max(1, size // 20)))
            for key in scene.missing:
                rect = rects[key]
                painter.drawRect(rect)
                painter.drawLine(rect.topLeft(), rect.bottomRight())
            if scene.preset["labels"]:
                _labels(painter, rects, scene)
        finally:
            painter.end()
    return image, dict(hits=hits, duration=scene.duration, detail=scene.detail, count=len(rects))


def _labels(painter: QPainter, rects: dict, scene: Scene) -> None:
    size = scene.size
    font = QFont("Segoe UI")
    font.setPixelSize(max(7, round(size * 0.27)))
    painter.setFont(font)
    metrics = painter.fontMetrics()
    occupied = list(rects.values())
    # Never displace an icon to fit text. The full name stays available on hover.
    for key, icon in rects.items():
        width = int(size * 1.8)
        label = QRect(icon.x() + (size - width) // 2, icon.bottom() + max(2, size // 14),
                      width, metrics.height() + 2)
        if not painter.viewport().contains(label) or any(label.intersects(r) for r in occupied):
            continue
        occupied.append(label)
        painter.fillRect(label, QColor("#b0061524"))
        painter.setPen(QColor("#eaf4fc"))
        painter.drawText(label, Qt.AlignCenter, metrics.elidedText(scene.names[key], Qt.ElideRight, width - 4))
