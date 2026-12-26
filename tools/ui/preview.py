import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QFileSystemWatcher, QTimer, Qt, QUrl
from PySide6.QtGui import QColor, QFont, QFontDatabase, QKeySequence, QShortcut
from PySide6.QtQml import QQmlAbstractUrlInterceptor, QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

ENTRY = Path(__file__).with_name("Preview.qml").resolve()
UI = ENTRY.parents[2] / "src" / "positioner_ui"
WINDOW_FLAGS = {
    "app-settings": "showAppSettingWindow",
    "snapshots": "showSnaphotsSettingWindow",
    "desktop-flags": "showDesktopFlagsWindow",
}
WINDOWS = ("main", *WINDOW_FLAGS)
SCENARIOS = (
    "default", "empty-snapshots", "all-slots-filled", "icons-hidden",
    "locked-snapshot", "long-names", "many-snapshots", "disabled-controls",
    "startup-restore", "high-dpi",
)


def application(offscreen: bool, scale: Optional[float] = None) -> QApplication:
    if offscreen:
        os.environ.update(
            QT_QPA_PLATFORM="offscreen",
            QT_QUICK_BACKEND="software",
            QT_QUICK_CONTROLS_STYLE="Basic",
            QT_SCALE_FACTOR=str(scale or 1),
        )
        if sys.platform == "win32":
            os.environ["QT_QPA_FONTDIR"] = str(Path(os.environ["WINDIR"]) / "Fonts")
    elif scale:
        os.environ["QT_SCALE_FACTOR"] = str(scale)
    app = QApplication(["Positioner UI"])
    if offscreen and sys.platform == "win32":
        # Offscreen's generic "Sans Serif" can resolve to the first installed font.
        app.setFont(QFont("Segoe UI", 9))
    app.setQuitOnLastWindowClosed(False)
    return app


class AssetUrls(QQmlAbstractUrlInterceptor):
    """Qt Quick's image cache survives replacing the QML engine."""

    generation = 0

    def intercept(self, url: QUrl, kind: QQmlAbstractUrlInterceptor.DataType) -> QUrl:
        if kind == self.DataType.UrlString and url.isLocalFile() and not url.hasQuery():
            url = QUrl(url)
            url.setQuery(f"preview={self.generation}")
        return url


class Preview:
    def __init__(self, scenario: str, windows: tuple[str, ...], background: Optional[QColor] = None):
        self.scenario = scenario
        self.selected = windows
        self.background = background
        self.assets = AssetUrls()
        self.engine: Optional[QQmlApplicationEngine] = None
        self.windows: dict[str, QQuickWindow] = {}
        self.watcher = QFileSystemWatcher()
        self.timer = QTimer(singleShot=True, interval=180)
        self.timer.timeout.connect(self.reload)
        self.watcher.fileChanged.connect(self.schedule_reload)
        self.watcher.directoryChanged.connect(self.schedule_reload)

    def schedule_reload(self, path: str) -> None:
        self.timer.start()

    def watch(self) -> None:
        # Editors may replace files on save, invalidating the original file watch.
        paths = {str(ENTRY.parent), str(ENTRY), str(UI)}
        paths.update(str(path) for path in UI.rglob("*"))
        missing = paths.difference(self.watcher.files(), self.watcher.directories())
        if missing:
            for path in self.watcher.addPaths(sorted(missing)):
                print(f"Cannot watch {path}", file=sys.stderr)

    def load(self) -> None:
        font = UI / "fonts" / "Orbitron.ttf"
        if QFontDatabase.addApplicationFontFromData(font.read_bytes()) == -1:
            raise RuntimeError(f"Cannot load {font}")
        engine = QQmlApplicationEngine()
        self.assets.generation += 1
        engine.addUrlInterceptor(self.assets)
        engine.setInitialProperties({"scenario": self.scenario})
        engine.load(str(ENTRY))
        if not engine.rootObjects():
            raise RuntimeError(f"Cannot load {ENTRY}")

        main = engine.rootObjects()[0]
        windows = {"main": main}
        for name, flag in WINDOW_FLAGS.items():
            child = main.findChild(QQuickWindow, name)
            if child is None or not main.setProperty(flag, name in self.selected):
                raise RuntimeError(f"Missing window or visibility property: {name}, {flag}")
            windows[name] = child
        settings = main.property("appSettings")
        if not settings.setProperty("showMainWindow", "main" in self.selected):
            raise RuntimeError("Missing appSettings.showMainWindow")
        for window in windows.values():
            if self.background is not None:
                window.setColor(self.background)

        self.engine = engine
        self.windows = windows

    def arrange(self) -> None:
        center = self.windows["main"].screen().availableGeometry().center()
        for index, name in enumerate(("app-settings", "main", "desktop-flags", "snapshots")):
            window = self.windows[name]
            x = center.x() - window.width() // 2
            y = center.y() - window.height() // 2
            if len(self.selected) > 1:
                x += 210 if index % 2 else -210
                y += 110 if index >= 2 else -210
            elif self.selected == ("main",) and name != "main":
                x += 410 if name == "snapshots" else -410
                y += -210 if name == "app-settings" else 110
            window.setPosition(x, y)

    def reload(self) -> None:
        if self.watcher.directories():
            self.watch()
        previous = self.engine
        QFontDatabase.removeAllApplicationFonts()
        try:
            self.load()
        except (OSError, RuntimeError) as error:
            print(f"Reload failed: {error}", file=sys.stderr)
            return
        if previous:
            previous.deleteLater()
        self.arrange()
        for window in self.windows.values():
            window.visibleChanged.connect(self.check_visible, Qt.QueuedConnection)
            for key, action in (("Ctrl+R", self.reload), ("Escape", QApplication.quit)):
                shortcut = QShortcut(QKeySequence(key), window)
                shortcut.activated.connect(action)
        print(f"Preview: {self.scenario} ({', '.join(self.selected)})", flush=True)

    def check_visible(self) -> None:
        if not any(window.isVisible() for window in self.windows.values()):
            QApplication.quit()
