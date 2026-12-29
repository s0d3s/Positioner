import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QFontDatabase, QIcon, QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .operations import Operations, Result
from .qml_connections.panel import position_panel
from .qml_connections.studio import Studio
from .qml_connections.updates import ReleaseChecker


def show_panel(studio: Studio, window: QWindow) -> None:
    studio.showMainWindow = True
    window.showNormal()
    position_panel(window)
    window.raise_()
    window.requestActivate()


def tray_menu(menu: QMenu, studio: Studio, window, app: QApplication) -> None:
    state = studio.state
    menu.clear()

    def command(parent, name, action, args, enabled=True):
        item = parent.addAction(name)
        item.setEnabled(enabled and not state["busy"])
        item.triggered.connect(lambda checked=False: studio.run(action, args))
        return item

    menu.addAction("Show control panel").triggered.connect(lambda: show_panel(studio, window))
    toggle = "Show icons" if state["hidden"] else "Recover desktop" if state["recovery"] else "Hide icons"
    command(menu, toggle, "toggle", {})
    menu.addSeparator()
    for index, slot in enumerate(state["slots"]):
        title = f"{index + 1}. {slot['name'].replace('&', '&&')}"
        item = command(menu, title, "restore", {"id": slot["id"]}, bool(slot["id"]) and not state["recovery"])
        item.setCheckable(True)
        item.setChecked(slot["active"])
    menu.addSeparator()
    transitions = menu.addMenu("Transition")
    for preset in state["presets"]:
        item = command(transitions, preset["name"], "settings", {"preset": preset["id"]})
        item.setCheckable(True)
        item.setChecked(preset["id"] == state["settings"]["preset"])
    save = menu.addMenu("Save current layout")
    for index, slot in enumerate(state["slots"]):
        command(save, f"{index + 1}. {slot['name']}", "save", {"slot": index}, not state["recovery"])
    command(menu, "Undo last restore", "undo", {}, state["undo"])
    menu.addAction("Open Positioner Studio").triggered.connect(
        lambda: window.setProperty("showSnaphotsSettingWindow", True))
    menu.addAction("Settings").triggered.connect(lambda: window.setProperty("showAppSettingWindow", True))
    menu.addSeparator()
    menu.addAction("Quit").triggered.connect(app.quit)


def run_gui(ops: Operations, minimized: bool, initial: Optional[Result]) -> int:
    ui = Path(__file__).parent / "positioner_ui"
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(str(ui / "assets" / "favicon_positioner.ico")))
    QFontDatabase.addApplicationFont(str(ui / "fonts" / "Orbitron.ttf"))
    studio = Studio(ops, minimized, initial)
    updates = ReleaseChecker(app)
    engine = QQmlApplicationEngine()
    try:
        engine.addImageProvider("frames", studio.frames)
        engine.setInitialProperties({"studio": studio, "updates": updates})
        engine.load(QUrl.fromLocalFile(str(ui / "App.qml")))
        if not engine.rootObjects():
            return 1
        window = engine.rootObjects()[0]
        studio.panel = window
        tray = QSystemTrayIcon(app.windowIcon(), app)
        tray.setToolTip("Positioner")
        menu = QMenu()
        menu.aboutToShow.connect(lambda: tray_menu(menu, studio, window, app))
        tray.setContextMenu(menu)

        def activate(reason):
            if reason == QSystemTrayIcon.ActivationReason.Trigger:
                show_panel(studio, window)

        tray.activated.connect(activate)
        studio.feedback.connect(lambda text: tray.showMessage("Positioner", text))
        tray.show()
        if initial:
            studio.notify_result(initial)
        refresh = QTimer(singleShot=True, interval=250)
        refresh.timeout.connect(lambda: studio.run("refresh", {}))
        app.applicationStateChanged.connect(
            lambda state: refresh.start() if state == Qt.ApplicationState.ApplicationActive else refresh.stop())
        displays = QTimer(singleShot=True, interval=1500)
        displays.timeout.connect(lambda: displays.start() if studio.state["busy"] else studio.run("displays", {}))
        placement = QTimer(singleShot=True, interval=0)
        placement.timeout.connect(lambda: position_panel(window))

        def displays_changed():
            placement.start()
            displays.start()

        def watch_screen(screen):
            screen.geometryChanged.connect(displays_changed)
            screen.logicalDotsPerInchChanged.connect(displays_changed)
            screen.availableGeometryChanged.connect(lambda: placement.start())

        for screen in app.screens():
            watch_screen(screen)
        app.screenAdded.connect(watch_screen)
        app.screenAdded.connect(displays_changed)
        app.screenRemoved.connect(displays_changed)
        app.primaryScreenChanged.connect(lambda: placement.start())
        studio.run("refresh", {})
        updates.start()
        return app.exec()
    finally:
        studio.shutdown()
