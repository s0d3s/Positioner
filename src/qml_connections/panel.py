from PySide6.QtGui import QGuiApplication, QRegion, QWindow


def position_panel(panel: QWindow, initial: bool = False) -> None:
    primary = QGuiApplication.primaryScreen()
    if primary is None:
        return
    area = primary.availableGeometry()
    rect = panel.geometry()
    largest = 0
    if not initial:
        # A panel spanning adjacent displays can be fully accessible on their union.
        uncovered = QRegion(rect)
        for screen in QGuiApplication.screens():
            work = screen.availableGeometry()
            uncovered -= QRegion(work)
            if uncovered.isEmpty():
                return
            overlap = rect.intersected(work)
            size = overlap.width() * overlap.height()
            if size > largest:
                area, largest = work, size

    right = area.x() + area.width() - rect.width() - 16
    bottom = area.y() + area.height() - rect.height() - 16
    x = min(rect.x(), right) if largest else right
    y = min(rect.y(), bottom) if largest else bottom
    panel.setPosition(max(area.x(), x), max(area.y(), y))
