import os
import sys
from math import cos, pi
from pathlib import Path
from typing import Optional

from PySide6.QtCore import (Property, QAbstractListModel, QFileSystemWatcher,
                            QModelIndex, QObject, QTimer, Qt, QUrl, Signal, Slot)
from PySide6.QtGui import QColor, QFont, QFontDatabase, QKeySequence, QShortcut, QWindow
from PySide6.QtQml import QQmlAbstractUrlInterceptor, QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

from src.data_manager import DEFAULTS
from src.preview import build_scene
from src.qml_connections.panel import position_panel
from src.qml_connections.preview import Frames, compose, initial_state, viewport
from src.qml_connections.state import snapshot_displays
from src.transitions import PRESETS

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
    "startup-restore", "custom-gather", "high-dpi", "animation-running", "animation-preparing",
    "missing-icons", "partial-restore", "recovery-required", "monitor-mismatch", "backend-unavailable",
    "transition-preview", "dense-preview", "compact", "reduced-motion", "minimal-artwork",
    "update-available", "release-notes", "compact-update",
    "experimental-active", "experimental-expanded", "layout-displays", "layout-mismatch", "promo",
)


def draw_icon(painter, rect, index, badges):
    painter.save()
    painter.setPen(Qt.NoPen)
    painter.translate(rect.topLeft())
    painter.scale(rect.width() / 48, rect.height() / 48)
    if index % 4 == 0:
        painter.setBrush(QColor("#ffb541"))
        painter.drawRoundedRect(1, 7, 19, 12, 3, 3)
        painter.drawRoundedRect(1, 11, 46, 30, 4, 4)
        painter.fillRect(5, 14, 38, 20, QColor("#fff1df"))
        painter.setBrush(QColor("#ffcf58"))
        painter.drawRoundedRect(1, 17, 46, 25, 4, 4)
    else:
        color = QColor(["#63e1ef", "#866bf2", "#e56182", "#3695ed"][index % 4])
        painter.setBrush(QColor("#edf6ff"))
        painter.drawRoundedRect(8, 2, 32, 44, 4, 4)
        painter.fillRect(15, 9, 18, 3, color)
        painter.fillRect(15, 16, 12, 3, color)
        painter.setBrush(color)
        painter.drawRoundedRect(3, 23, 42, 18, 4, 4)
        painter.fillRect(12, 30, 23, 3, QColor("#ffffff"))
    if badges and index % 5 == 0:
        painter.fillRect(0, 34, 14, 14, QColor("#eefaff"))
        painter.fillRect(4, 38, 7, 6, QColor("#2470d3"))
    painter.restore()


class MockStudio(QAbstractListModel):
    """In-memory preview only. No desktop, file dialog or persistence services."""

    changed = Signal()
    previewChanged = Signal()
    visibilityChanged = Signal()

    def __init__(self, scenario: str, parent):
        super().__init__(parent)
        self._release = {}
        self.copied_url = self.opened_url = ""
        if scenario in ("update-available", "release-notes", "compact-update"):
            self._release = {
                "title": "Layout previews and smoother transitions",
                "tag": "v0.9.0",
                "date": "2026-12-26",
                "notes": "Explore your layouts in the new transition viewer.\n\n"
                         "• Zoom in on individual icons, or fit the entire desktop.\n"
                         "• Preview transitions without changing the desktop.\n"
                         "• Switch to compact mode for smaller displays.\n\n"
                         "This example release is for UI previews only.",
                "url": "https://github.com/s0d3s/Positioner/releases/tag/v0.9.0",
            }
        self._shown = False
        self._preview = initial_state()
        self.frames = Frames()
        self._serial = 0
        self._scene_key = None
        self._next = 0
        self._assigned = ["1", "2", "3" if scenario in ("all-slots-filled", "promo") else ""]
        self._active = "1"
        self._layouts = []
        monitors = [
            dict(id="Display 1", primary=True, bounds=[0, 0, 2560, 1440],
                 work=[0, 0, 2560, 1380], scale=1.5, cell=[112, 112], size=[72, 72], origin=[20, 20]),
            dict(id="Display 2", primary=False, bounds=[-1920, 360, 0, 1440],
                 work=[-1920, 360, 0, 1040], scale=1, cell=[75, 75], size=[48, 48], origin=[-1900, 380]),
        ]
        if scenario in ("layout-displays", "layout-mismatch"):
            monitors[0].update(bounds=[0, 0, 1920, 1080], work=[0, 0, 1920, 1040])
            monitors[1].update(bounds=[1920, -600, 3840, 480], work=[1920, -600, 3840, 440],
                               origin=[1940, -580])
        self._monitors = monitors
        for name in ("Work", "Focus", "Play", "Laptop"):
            self._add(name)
        if scenario == "many-snapshots":
            while len(self._layouts) < 50:
                self._add(f"Snapshot {self._next + 1}")
        elif scenario == "long-names":
            self._layouts[0]["name"] = "Ultrawide workstation before docking"
        elif scenario == "empty-snapshots":
            self._layouts.clear()
            self._assigned = ["", "", ""]
        elif scenario == "monitor-mismatch":
            extra = dict(monitors[1], id="Display 3", bounds=[2560, 0, 3640, 1920])
            self._set_displays(self._layouts[0], [*monitors, extra])
        elif scenario == "layout-mismatch":
            saved_monitors = monitors
            self._monitors = monitors = saved_monitors[:1]
            for layout in self._layouts:
                self._set_displays(layout, saved_monitors)
        elif scenario == "dense-preview":
            self._layouts[0]["count"] = 200
            self._set_displays(self._layouts[0], monitors)
        presets = [dict(p) for p in PRESETS.values()]
        flags = [
            dict(title=title, mask=mask, active=mask == 4)
            for title, mask in (("Auto arrange icons", 1), ("Snap to grid", 4),
                                ("Hide icons", 0x1000), ("Hide filenames", 0x20000),
                                ("Single selection", 0x40), ("Single-click activation", 0x8000),
                                ("Select with checkboxes", 0x40000),
                                ("Use three-state checkboxes", 0x4000000),
                                ("Show checkboxes automatically", 0x8000000))
        ]
        self._state = dict(
            version="Preview", layouts=self._layouts, flags=flags, monitors=monitors, presets=presets,
            status="Desktop connected", busy=False, progress=0, canStop=False, hidden=False,
            recovery=False, error=False, undo=False, preview="", details=[], shader="",
            settings=dict(DEFAULTS),
        )
        if scenario == "promo":
            from tools.promo.timeline import FEATURED, LAYOUTS

            self._active = ""
            self._state["settings"]["preset"] = FEATURED
            for layout in self._layouts[:3]:
                points = LAYOUTS[layout["name"].lower()]
                layout.update(count=len(points), points=[[x/100, y/100] for x, y in points])
        elif scenario == "experimental-active":
            for flag in flags:
                if flag["mask"] in (0x40, 0x4000000):
                    flag["active"] = True
        elif scenario == "experimental-expanded":
            self._state["settings"]["expand_experimental_flags"] = True
        elif scenario == "all-slots-filled":
            self._state["settings"]["preset"] = "digital"
            self._state["status"] = "28/28 restored"
        elif scenario in ("compact", "compact-update"):
            self._state["settings"]["compact_panel"] = True
        elif scenario == "reduced-motion":
            self._state["settings"]["reduce_motion"] = True
        elif scenario == "minimal-artwork":
            self._state["settings"].update(show_waves=False, show_miniatures=False)
        elif scenario in ("disabled-controls", "animation-preparing"):
            self._state.update(busy=True, status="Preparing animation…")
        elif scenario == "animation-running":
            self._state.update(busy=True, canStop=True, progress=0.46, status="Restoring Work…")
        elif scenario in ("locked-snapshot", "recovery-required"):
            self._state.update(recovery=True, error=True, status="Recovery required",
                               details=["A protected desktop layout is available."])
        elif scenario == "icons-hidden":
            self._state.update(hidden=True, recovery=True, status="Icons hidden")
        elif scenario == "startup-restore":
            self._state["settings"].update(restore_from_snapshot_on_system_startup=1,
                                           launch_on_system_startup=True)
        elif scenario == "custom-gather":
            self._state["settings"].update(hide_mode="gather", gather="custom", gather_x=-320, gather_y=550)
        elif scenario == "backend-unavailable":
            self._state.update(error=True, status="Desktop unavailable", monitors=[], flags=[],
                               details=["Explorer is not responding. Check your desktop and refresh."])
        elif scenario == "missing-icons":
            self._state.update(status="26 icons restored", undo=True,
                               details=["Missing: Notes.txt", "Missing: Photo.jpg"])
        elif scenario == "partial-restore":
            self._state.update(error=True, recovery=True, status="40/41 icons restored - recovery retained",
                               details=["Missing: Notes.txt", "Not at target: Photo.jpg", "3 new icons untouched"])

    def _set_displays(self, layout, monitors):
        saved = {}
        for i in range(layout["count"]):
            display = monitors[i % len(monitors)]
            x, y, _, bottom = display["bounds"]
            dx, dy = display["cell"]
            col, row = divmod(i // len(monitors), (bottom - y) // dy)
            saved[str(i)] = (x + 20 + col * dx, y + 20 + row * dy)
        displays = snapshot_displays(saved, monitors, self._monitors)
        layout.update(monitors=len(displays), displays=displays, mismatch=any(d["missing"] for d in displays))

    def _add(self, name):
        self._next += 1
        count = [28, 12, 8, 20][(self._next - 1) % 4]
        if self._next == 1:
            points = [[(i // 14) * 0.13, (i % 14) / 13] for i in range(count)]
        elif self._next == 2:
            points = [[i // 6, (i % 6) / 10] for i in range(count)]
        elif self._next == 3:
            points = [[0.35 + (i % 4) * 0.1, (i // 4) * 0.33] for i in range(count)]
        else:
            points = [[0.35 + (i % 4) * 0.1, (i // 4) / max(1, (count - 1) // 4)] for i in range(count)]
        self._layouts.append(dict(id=str(self._next), name=name, count=count, points=points,
                                  date="2026-08-12", preset="Smooth", automatic=False))
        self._set_displays(self._layouts[-1], self._monitors)
        return str(self._next)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._layouts)

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role == Qt.DisplayRole:
            return self._layouts[index.row()]["name"]

    @Property(bool, notify=visibilityChanged)
    def showMainWindow(self):
        return self._shown

    @showMainWindow.setter
    def showMainWindow(self, value):
        self._shown = value
        self.visibilityChanged.emit()

    @Slot(QWindow, bool)
    def positionPanel(self, panel: QWindow, initial: bool):
        position_panel(panel, initial)

    @Property(bool, notify=changed)
    def hideShowIsActive(self):
        return self._state["hidden"]

    @Property("QVariantMap", notify=previewChanged)
    def previewState(self):
        return self._preview

    @Property("QVariantMap", constant=True)
    def release(self):
        return self._release

    @Slot(result=bool)
    def copyReleaseUrl(self):
        self.copied_url = self._release["url"]
        return True

    @Slot(result=bool)
    def openRelease(self):
        self.opened_url = self._release["url"]
        return True

    @Property("QVariantMap", notify=changed)
    def state(self):
        slots = []
        for key, prefix in zip(self._assigned, ("first", "second", "third")):
            color = self._state["settings"][prefix + "_slot_main_color"]
            item = next((row for row in self._layouts if row["id"] == key), None)
            slots.append(dict(id=key if item else "", name=item["name"] if item else "",
                              color=color, count=item["count"] if item else 0,
                              points=item["points"] if item else [], override=item.get("override", "") if item else "",
                              active=bool(item and self._active == key)))
        for flag in self._state["flags"]:
            if flag["mask"] == 0x1000:
                flag["active"] = self._state["hidden"]
        for row in self._layouts:
            row["active"] = row["id"] == self._active
        return dict(self._state, slots=slots)

    @Slot(str, "QVariantMap")
    def run(self, action, args):
        state = self._state
        item = next((row for row in self._layouts if row["id"] == args.get("id")), None)
        if action == "preview":
            try:
                self._render(args, item)
            except (ValueError, KeyError, TypeError) as error:
                self._preview.update(error=str(error))
            self.previewChanged.emit()
            return
        if action == "closePreview":
            self._scene_key = None
            return
        if action in ("save", "archive", "delete"):
            self.beginResetModel()
            if action == "delete":
                self._layouts.remove(item)
            elif action == "archive":
                self._add("Archived recovery")
                state.update(recovery=False, status="Recovery archived")
            else:
                self._active = self._add(args.get("name") or f"Layout {self._next + 1}")
                if args["slot"] >= 0:
                    self._assigned[args["slot"]] = self._active
                state.update(status="Layout saved")
            self.endResetModel()
        elif action == "settings":
            state["settings"].update(args)
        elif action == "flag":
            if args["mask"] == 0x1000:
                state.update(hidden=args["enabled"], recovery=args["enabled"])
            for flag in state["flags"]:
                if flag["mask"] == args["mask"]:
                    flag["active"] = args["enabled"]
        elif action == "rename":
            item["name"] = args["name"]
        elif action == "autoLayout":
            item["automatic"] = args["enabled"]
        elif action == "attach":
            self._assigned = ["" if key == item["id"] else key for key in self._assigned]
            self._assigned[args["slot"]] = item["id"]
        elif action == "detach":
            self._assigned[args["slot"]] = ""
        elif action == "layoutPreset":
            item["override"] = args["preset"]
            item["preset"] = args["preset"] or state["settings"]["preset"]
        elif action == "restore":
            self._active = item["id"]
            state.update(status=f"Restored {item['name']}", undo=True)
        elif action in ("recover", "toggle"):
            hidden = action == "toggle" and not state["hidden"] and not state["recovery"]
            state.update(hidden=hidden, recovery=hidden, error=False,
                         status="Icons hidden" if hidden else "Icons visible")
        elif action == "savePreset":
            state["presets"].append(args["preset"])
            state["settings"]["preset"] = args["preset"]["id"]
            state.update(status="Preset saved")
        elif action == "undo":
            state.update(status="Restore undone", undo=False)
        elif action == "stop":
            state.update(status="Animation stopped", busy=False, canStop=False)
        elif action == "refresh":
            state.update(status="Desktop refreshed")
        elif action == "home":
            state.update(status="Links disabled in preview")
        else:
            state.update(status="File dialogs disabled in preview")
        self.changed.emit()

    def _render(self, args, item):
        view = viewport(args)
        request = args["id"], args["preset"], view
        if request != self._scene_key:
            count = item["count"] if item else 12
            columns = 20 if count > 50 else 7
            icons, planned = {}, {}
            for i in range(count):
                x, y = i % columns * 112 + 32, i // columns * 116 + 120
                key = str(i)
                name = ["Projects", "Presentation.pptx", "Recording.mp3", "Notes.txt"][i % 4]
                icons[key] = dict(x=x, y=y, display_name=f"{name} {i + 1}")
                planned[key] = (x + 210, y + (i % columns) * 18)
            self._scene = build_scene(icons, icons, planned, self._state["monitors"], args["preset"], view,
                                      lambda name, settings: lambda t: (1 - cos(t * pi)) / 2)
            self._scene_key = request
        self.frames.image, meta = compose(self._scene, args["fraction"], b"", draw_icon)
        self._serial += 1
        self._preview.update(meta, url=f"image://frames/{self._serial}", error="")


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
        model = MockStudio(self.scenario, engine)
        engine.addImageProvider("frames", model.frames)
        engine.setInitialProperties({"scenario": self.scenario, "mockStudio": model})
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
        if self.scenario == "release-notes" and "main" in self.selected:
            main.findChild(QObject, "releaseDialog").open()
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
