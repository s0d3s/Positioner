"""Photograph only QML windows backed by MockStudio, never the screen."""

import json
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QTimer, QtMsgType, qInstallMessageHandler
from PySide6.QtQuick import QQuickWindow

from tools.ui.__main__ import capture
from tools.ui.preview import Preview
from .timeline import SLOTS


def settle() -> None:
    loop = QEventLoop()
    QTimer.singleShot(600, loop.quit)
    loop.exec()


def photograph(window: QQuickWindow, directory: Path, name: str) -> None:
    settle()
    if not window.isVisible() or not window.grabWindow().save(str(directory / f"{name}.png")):
        raise RuntimeError(f"Cannot capture {name}")


def screenshots(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    errors = []

    def message(kind, context, text):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            errors.append(text)

    previous = qInstallMessageHandler(message)
    try:
        for name, scenario, window in (
            ("panel", "promo", "main"),
            ("layouts", "default", "snapshots"),
            ("displays", "monitor-mismatch", "snapshots"),
            ("recovery", "recovery-required", "snapshots"),
            ("settings", "custom-gather", "app-settings"),
            ("flags", "default", "desktop-flags"),
            ("expanded", "experimental-expanded", "desktop-flags"),
            ("transitions", "transition-preview", "snapshots"),
        ):
            preview = Preview(scenario, (window,))
            if capture(preview, directory / name):
                raise RuntimeError(f"Inspect {directory / name / 'diagnostics.json'}")
            image = directory / name / f"{window}.png"
            (directory / f"{name}.png").write_bytes(image.read_bytes())
            view = preview.windows[window]
            if name == "panel":
                model = view.property("appSettings")
                model.run("settings", {"compact_panel": True})
                photograph(view, directory, "compact")
                model.run("settings", {"compact_panel": False})
                for index, (slot, preset) in enumerate(SLOTS.items(), 1):
                    model.run("settings", {"preset": preset})
                    model.run("restore", {"id": str(index)})
                    photograph(view, directory, slot)
                model.run("toggle", {})
                photograph(view, directory, "hide")
            if name == "transitions":
                page = view.findChild(QObject, "transitionsPage")
                for position, label in ((0, "preview-start"), (1, "preview-end")):
                    page.seek(position)
                    photograph(view, directory, label)
                page.seek(0.5)
                files = view.findChild(QObject, "previewFiles")
                files.click()
                photograph(view, directory, "files")
                files.click()
                for advanced, label in ((False, "curves"), (True, "advanced")):
                    page.openEditor(advanced)
                    photograph(view, directory, label)
            view.hide()
            preview.engine.deleteLater()
            settle()
    finally:
        qInstallMessageHandler(previous)
        (directory / "errors.json").write_text(json.dumps(errors, indent=2), encoding="utf-8")
    if errors:
        raise RuntimeError("\n".join(errors))
