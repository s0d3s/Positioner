import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QEventLoop, QObject, QPointF, QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkReply
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

from tools.ui import preview
from tools.ui.__main__ import arguments
from src.data_manager import DataManager
from src.operations import Operations, Result
from src.positioner import tray_menu
from src.qml_connections.panel import position_panel
from src.qml_connections.studio import Studio
from src.qml_connections.updates import ReleaseChecker, newer_release


class ReleaseTests(unittest.TestCase):
    def test_only_newer_published_versions_are_announced(self):
        release = dict(tag_name="v0.8.7a10", html_url="https://github.com/s0d3s/Positioner/releases/tag/v0.8.7a10")
        self.assertEqual(newer_release(release, "0.8.7a9")["tag"], "v0.8.7a10")
        for version in ("0.8.7a10", "0.8.7", "0.10.0"):
            self.assertFalse(newer_release(release, version))
        for flag in ("draft", "prerelease"):
            self.assertFalse(newer_release({**release, flag: True}, "0.8.6"))
        with self.assertRaises(ValueError):
            newer_release(dict(release, html_url="https://example.com"), "0.8.6")


def click(window: QQuickWindow, name: str, mouse_button=Qt.LeftButton) -> None:
    # Repeater and popup delegates can have a different QObject parent.
    pending = [window.contentItem()]
    while pending:
        button = pending.pop()
        if button.objectName() == name and button.isVisible():
            break
        pending.extend(button.childItems())
    else:
        raise AssertionError(f"Control {name} is not visible")
    center = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
    QTest.mouseClick(window, mouse_button, Qt.NoModifier, center.toPoint())
    QTest.qWait(30)


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = preview.application(offscreen=True)

    def test_release_arrives_after_load_and_only_opens_on_click(self):
        engine = QQmlApplicationEngine()
        checker = ReleaseChecker(engine)
        studio = preview.MockStudio("default", engine)
        engine.setInitialProperties({"studio": studio, "updates": checker})
        engine.load(str(preview.UI / "App.qml"))
        panel = engine.rootObjects()[0]
        studio.showMainWindow = True
        QTest.qWait(60)
        badge = panel.findChild(QQuickItem, "updateBadge")
        dialog = panel.findChild(QObject, "releaseDialog")
        self.assertFalse(badge.isVisible())

        url = "https://github.com/s0d3s/Positioner/releases/tag/v1.2.3"
        reply = Mock()
        reply.error.return_value = QNetworkReply.NetworkError.NoError
        reply.readAll.return_value = json.dumps(dict(tag_name="v1.2.3", name="Release title",
                                                     body="## Highlights\n\n**Better** previews", html_url=url)).encode()
        with patch("src.qml_connections.updates.version.version", "1.2.2"):
            checker._finished(reply)
        QTest.qWait(50)
        self.assertTrue(badge.isVisible())
        self.assertFalse(dialog.property("visible"))
        click(panel, "updateBadge")
        self.assertTrue(dialog.property("modal"))
        self.assertTrue(dialog.property("visible"))
        self.assertIn("Better previews", panel.findChild(QQuickItem, "releaseNotes").property("text"))
        with patch("src.qml_connections.updates.QGuiApplication") as app, \
                patch("src.qml_connections.updates.QDesktopServices") as services:
            clipboard = app.clipboard.return_value
            clipboard.text.return_value = url
            click(panel, "copyReleaseUrl")
            clipboard.setText.assert_called_once_with(url)
            self.assertEqual(panel.findChild(QQuickItem, "releaseFeedback").property("text"), "Link copied")
            services.openUrl.return_value = True
            click(panel, "openRelease")
            services.openUrl.assert_called_once_with(QUrl(url))
        self.assertFalse(dialog.property("visible"))

    def test_network_failure_does_not_interrupt_the_panel(self):
        checker = ReleaseChecker(self.app)
        reply = Mock()
        reply.error.return_value = QNetworkReply.NetworkError.TimeoutError
        with patch("src.qml_connections.updates.logger") as log:
            checker._finished(reply)
            self.assertFalse(checker.release)
            log.warning.assert_called_once()
        reply.readAll.assert_not_called()

    def test_skip_persists_only_the_displayed_release_after_successful_save(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for restart in (False, True):
                store = DataManager(path)
                model = Studio(Operations(store, Mock()), False)
                engine = QQmlApplicationEngine()
                checker = ReleaseChecker(engine)

                def publish(tag):
                    reply = Mock()
                    reply.error.return_value = QNetworkReply.NetworkError.NoError
                    reply.readAll.return_value = json.dumps({
                        "tag_name": tag, "html_url": f"https://github.com/s0d3s/Positioner/releases/tag/{tag}"
                    }).encode()
                    with patch("src.qml_connections.updates.version.version", "1.0"):
                        checker._finished(reply)
                    QTest.qWait(50)

                def skip():
                    click(panel, "skipRelease")
                    for _ in range(100):
                        if not model.state["busy"]:
                            break
                        QTest.qWait(20)
                    self.assertFalse(model.state["busy"])

                try:
                    engine.setInitialProperties({"studio": model, "updates": checker})
                    engine.load(str(preview.UI / "App.qml"))
                    panel = engine.rootObjects()[0]
                    badge = panel.findChild(QQuickItem, "updateBadge")
                    dialog = panel.findChild(QObject, "releaseDialog")
                    publish("v1.1")
                    if restart:
                        self.assertFalse(badge.isVisible())
                        publish("v1.2")
                        self.assertTrue(badge.isVisible())
                        continue
                    click(panel, "updateBadge")
                    with patch.object(store, "update", side_effect=OSError("disk full")), \
                            patch("src.qml_connections.worker.logger"):
                        skip()
                    self.assertTrue(model.state["error"])
                    self.assertTrue(dialog.property("visible"))
                    self.assertTrue(badge.isVisible())
                    skip()
                    self.assertFalse(dialog.property("visible"))
                    self.assertFalse(badge.isVisible())
                finally:
                    model.shutdown()
                    del engine

    def test_production_bindings_with_a_fake_desktop(self):
        desktop = Mock()
        desktop.icons.return_value = {"virtual": {"x": -10, "y": 5, "path": "", "is_virtual": True,
                                                 "display_name": "This PC"}}
        desktop.flags.return_value = 0
        desktop.monitors.return_value = []
        desktop.preview.side_effect = lambda scene, fraction: bytes(scene.width * scene.height * 4)
        desktop.preview_curve.return_value = lambda t: t
        with tempfile.TemporaryDirectory() as directory:
            model = Studio(Operations(DataManager(Path(directory)), desktop), False)
            engine = QQmlApplicationEngine()
            loop = QEventLoop()
            timeout = QTimer(singleShot=True, interval=3000)
            timeout.timeout.connect(loop.quit)
            model.changed.connect(lambda: None if model.state["busy"] else loop.quit())
            model.previewChanged.connect(lambda: None if model.previewState["busy"] else loop.quit())

            def wait():
                timeout.start()
                if model.state["busy"] or model.previewState["busy"]:
                    loop.exec()
                timeout.stop()
                self.assertFalse(model.state["busy"])
                self.assertFalse(model.previewState["busy"])
                self.assertFalse(model.previewState["error"], model.previewState["error"])
                self.assertFalse(model.state["error"], model.state["status"])

            try:
                engine.addImageProvider("frames", model.frames)
                updates = ReleaseChecker(engine)
                engine.setInitialProperties({"studio": model, "updates": updates})
                engine.load(str(preview.UI / "App.qml"))
                main = engine.rootObjects()[0]
                QTest.qWait(60)
                click(main, "quickSave")
                click(main, "confirmLayout")
                wait()
                self.assertEqual(model.state["layouts"][0]["count"], 1)
                messages = []
                model.feedback.connect(messages.append)
                restore = {"id": model.state["layouts"][0]["id"]}
                with patch.object(desktop, "icons", return_value={}):
                    model.run("restore", restore)
                    wait()
                    self.assertFalse(messages)
                    self.assertFalse(model.state["recovery"])
                    self.assertIn("Missing: This PC", model.state["details"])
                    click(main, "openSettings")
                    settings = main.findChild(QQuickWindow, "app-settings")
                    click(settings, "notify_missing_icons")
                    wait()
                    self.assertTrue(DataManager(Path(directory)).settings["notify_missing_icons"])
                    model.run("restore", restore)
                    wait()
                    self.assertEqual(len(messages), 1)
                    self.assertIn("1 saved icon was not found", messages[0])
                model.run("settings", {"hide_mode": "gather", "gather": "custom"})
                wait()
                for field, value in (("gatherX", "-320"), ("gatherY", "150")):
                    coordinate = settings.findChild(QQuickItem, field)
                    coordinate.setProperty("text", value)
                    coordinate.editingFinished.emit()
                    wait()
                saved = DataManager(Path(directory)).settings
                self.assertEqual((saved["gather_x"], saved["gather_y"]), (-320, 150))
                args = {"id": model.state["layouts"][0]["id"], "preset": model.state["presets"][0]}
                for fraction in (0.1, 0.4, 0.7, 1):
                    model.run("preview", dict(args, fraction=fraction))
                self.assertFalse(model.state["busy"])
                wait()
                self.assertTrue(model.state["preview"].startswith("image://frames/"))
                self.assertEqual([c.args[1] for c in desktop.preview.call_args_list], [0.1, 1])
                self.assertIs(desktop.preview.call_args_list[0].args[0], desktop.preview.call_args_list[1].args[0])
                desktop.move.assert_not_called()
                desktop.apply_flags.assert_not_called()
            finally:
                model.shutdown()
                del engine

    def test_startup_layout_choice_persists_and_updates_registration(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Studio(Operations(DataManager(Path(directory)), Mock()), False)
            engine = QQmlApplicationEngine()
            try:
                engine.setInitialProperties({"studio": model, "updates": ReleaseChecker(engine)})
                engine.load(str(preview.UI / "App.qml"))
                main = engine.rootObjects()[0]
                QTest.qWait(60)
                click(main, "openSettings")
                settings = main.findChild(QQuickWindow, "app-settings")
                choice = settings.findChild(QQuickItem, "startupLayout")
                with patch("src.startup.register") as register:
                    for index, slot in ((1, 0), (2, 1), (3, 2), (0, -1)):
                        with self.subTest(slot=slot):
                            choice.activated.emit(index)
                            for _ in range(100):
                                if not model.state["busy"]:
                                    break
                                QTest.qWait(20)
                            self.assertFalse(model.state["busy"])
                            self.assertFalse(model.state["error"], model.state["status"])
                            saved = DataManager(Path(directory)).settings
                            self.assertEqual(saved["restore_from_snapshot_on_system_startup"], slot)
                            self.assertIs(type(saved["restore_from_snapshot_on_system_startup"]), int)
                            command = register.call_args.args[0]
                            if slot >= 0:
                                self.assertIn(f"--restore-slot {slot}", command)
                            else:
                                self.assertIsNone(command)
                    self.assertEqual(register.call_count, 4)
                    for invalid in (0.5, 3.0, True, "1"):
                        with self.subTest(invalid=invalid):
                            model.run("settings", {"restore_from_snapshot_on_system_startup": invalid})
                            for _ in range(100):
                                if not model.state["busy"]:
                                    break
                                QTest.qWait(20)
                            self.assertFalse(model.state["busy"])
                            self.assertTrue(model.state["error"])
                            self.assertEqual(DataManager(Path(directory)).settings[
                                "restore_from_snapshot_on_system_startup"], -1)
                    self.assertEqual(register.call_count, 4)
            finally:
                model.shutdown()
                del engine

    def test_missing_startup_icons_respect_minimized_and_notification_preferences(self):
        with tempfile.TemporaryDirectory() as directory:
            store = DataManager(Path(directory))
            initial = Result("No icons to restore", missing_count=2)
            for enabled in (False, True):
                store.update({"notify_missing_icons": enabled})
                model = Studio(Operations(store, Mock()), True, initial)
                try:
                    messages = []
                    model.feedback.connect(messages.append)
                    model.notify_result(initial)
                    self.assertFalse(model.showMainWindow)
                    self.assertFalse(model.state["error"])
                    self.assertEqual(len(messages), int(enabled))
                    model.notify_result(Result("Move failed", partial=True, missing_count=1))
                    self.assertEqual(messages[-1], "Move failed")
                finally:
                    model.shutdown()

    def test_buttons_operate_on_mock_models(self):
        loaded_engine = sys.modules.get("rusty_desktop_icons")
        ui = preview.Preview("empty-snapshots", ("main",))
        ui.load()
        QTest.qWait(100)
        main = ui.windows["main"]
        model = main.property("targetSnapshotsListModel")
        self.assertEqual(model.rowCount(), 0)
        click(main, "toggleIcons")
        self.assertTrue(model.property("hideShowIsActive"))
        self.assertFalse(main.findChild(QQuickItem, "quickSave").isEnabled())
        click(main, "toggleIcons")
        self.assertFalse(model.property("hideShowIsActive"))
        for button, name in (("openSettings", "app-settings"), ("openSnapshots", "snapshots"),
                             ("openFlags", "desktop-flags")):
            child = ui.windows[name]
            self.assertFalse(child.isVisible())
            click(main, button)
            self.assertTrue(child.isVisible())
        click(ui.windows["snapshots"], "addSnapshot")
        self.assertEqual(model.rowCount(), 1)
        self.assertNotIn("positioner_c_part", sys.modules)
        self.assertIs(sys.modules.get("rusty_desktop_icons"), loaded_engine)

    def test_experimental_section_disclosure_and_active_count(self):
        ui = preview.Preview("default", ("desktop-flags",))
        ui.load()
        window = ui.windows["desktop-flags"]
        model = ui.windows["main"].property("appSettings")
        counter = window.findChild(QQuickItem, "experimentalCount")
        QTest.qWait(100)
        self.assertFalse(window.property("expanded"))
        self.assertFalse(counter.isVisible())  # Snap to grid is on but is not experimental.
        click(window, "experimentalToggle")
        self.assertTrue(model.state["settings"]["expand_experimental_flags"])
        click(window, "desktopFlag64")
        click(window, "desktopFlag67108864")
        click(window, "experimentalToggle")
        self.assertFalse(window.property("expanded"))
        self.assertFalse(model.state["settings"]["expand_experimental_flags"])
        self.assertTrue(counter.isVisible())
        self.assertEqual(counter.property("text"), "2 active")
        click(window, "closeWindow")
        ui.windows["main"].setProperty("showDesktopFlagsWindow", True)
        QTest.qWait(60)
        self.assertTrue(window.property("expanded"))
        click(window, "desktopFlag64")
        self.assertEqual(counter.property("text"), "1 active")

    def test_recovery_blocks_restore_until_archived(self):
        ui = preview.Preview("recovery-required", ("snapshots",))
        ui.load()
        QTest.qWait(80)
        studio = ui.windows["snapshots"]
        self.assertTrue(studio.isVisible())
        model = ui.windows["main"].property("appSettings")
        count = model.rowCount()
        self.assertFalse(studio.findChild(QQuickItem, "restoreLayout").isEnabled())
        click(studio, "archiveRecovery")
        self.assertTrue(model.state["recovery"])
        click(studio, "archiveRecovery")
        self.assertFalse(model.state["recovery"])
        self.assertEqual(model.rowCount(), count + 1)
        studio.setProperty("page", 0)
        QTest.qWait(30)
        click(studio, "automaticLayout")
        self.assertTrue(model.state["layouts"][0]["automatic"])

    def test_quick_panel_starts_in_primary_work_area_and_tray_recovers_it(self):
        primary, secondary = Mock(), Mock()
        primary.availableGeometry.return_value = QRect(0, 40, 1920, 1040)
        secondary.availableGeometry.return_value = QRect(1920, -600, 1920, 1080)
        with patch("src.qml_connections.panel.QGuiApplication") as screens:
            screens.primaryScreen.return_value = primary
            screens.screens.return_value = [primary, secondary]
            ui = preview.Preview("default", ("main",))
            ui.load()
            panel = ui.windows["main"]
            expected = QRect(1224, 780, 680, 284)
            self.assertEqual(panel.geometry(), expected)
            menu = QMenu()
            tray_menu(menu, panel.property("appSettings"), panel, self.app)
            show = next(action for action in menu.actions() if action.text() == "Show control panel")
            for x, y, restored in ((2050, -400, QRect(2050, -400, 680, 284)),
                                   (1700, 100, QRect(1700, 100, 680, 284)),
                                   (3144, 1380, expected)):
                with self.subTest(x=x, y=y):
                    panel.setPosition(x, y)
                    panel.close()
                    self.assertFalse(panel.isVisible())
                    show.trigger()
                    self.assertTrue(panel.isVisible())
                    self.assertEqual(panel.geometry(), restored)

    def test_panel_expands_on_left_display_and_recovers_after_removal(self):
        primary, left = Mock(), Mock()
        primary.availableGeometry.return_value = QRect(0, 0, 1536, 824)
        left.availableGeometry.return_value = QRect(-1920, 0, 1920, 1040)
        with patch("src.qml_connections.panel.QGuiApplication") as screens:
            screens.primaryScreen.return_value = primary
            screens.screens.return_value = [primary, left]
            ui = preview.Preview("compact", ("main",))
            ui.load()
            panel = ui.windows["main"]
            QTest.qWait(30)
            self.assertEqual(panel.geometry(), QRect(952, 596, 568, 212))
            panel.setPosition(-584, 812)
            panel.property("appSettings").run("settings", {"compact_panel": False})
            QTest.qWait(30)
            self.assertTrue(left.availableGeometry().contains(panel.geometry()))
            screens.screens.return_value = [primary]
            position_panel(panel)
            self.assertTrue(primary.availableGeometry().contains(panel.geometry()))

    def test_quick_panel_context_detach_save_and_appearance(self):
        ui = preview.Preview("all-slots-filled", ("main",))
        ui.load()
        QTest.qWait(180)
        panel = ui.windows["main"]
        model = panel.property("appSettings")
        click(panel, "slot1", Qt.RightButton)
        click(panel, "slotAction7")
        self.assertFalse(model.state["slots"][1]["id"])
        self.assertEqual(model.rowCount(), 4)
        click(panel, "slot1")
        self.assertEqual(model.rowCount(), 5)
        self.assertTrue(model.state["slots"][1]["active"])
        click(panel, "openSettings")
        settings = ui.windows["app-settings"]
        click(settings, "accent4")
        self.assertEqual(model.state["slots"][0]["color"], "#ff829c")
        click(settings, "compact_panel")
        self.assertEqual((panel.width(), panel.height()), (568, 212))
        click(settings, "closeWindow")
        self.assertFalse(settings.isVisible())
        self.assertTrue(panel.isVisible())
        click(panel, "minimizeWindow")
        self.assertFalse(panel.isVisible())

    def test_transition_selector_fits_long_names_and_respects_compact_footer(self):
        ui = preview.Preview("default", ("main",))
        ui.load()
        panel = ui.windows["main"]
        model = panel.property("appSettings")
        selector = panel.findChild(QQuickItem, "transitionSelector")
        label = selector.property("contentItem")
        button = panel.findChild(QQuickItem, "openSnapshots")
        QTest.qWait(250)
        initial = selector.width()
        model.run("settings", {"preset": "disintegration"})
        QTest.qWait(250)
        self.assertGreater(selector.width(), initial)
        self.assertFalse(label.property("truncated"))
        model.run("settings", {"reduce_motion": True, "compact_panel": True})
        QTest.qWait(30)
        self.assertFalse(label.property("truncated"))
        model.run("settings", {"preset": "silk"})
        QTest.qWait(30)
        self.assertLess(selector.width(), initial)
        model.run("savePreset", {"preset": {"id": "custom", "name": "Long custom name " * 6}})
        QTest.qWait(30)
        self.assertLess(selector.x() + selector.width(), button.x())
        self.assertTrue(label.property("truncated"))

    def test_layout_map_preserves_staggered_displays_and_focus_is_preview_only(self):
        ui = preview.Preview("layout-mismatch", ("snapshots",))
        ui.load()
        window = ui.windows["snapshots"]
        model = ui.windows["main"].property("appSettings")
        settings = dict(model.state["settings"])
        panel = window.findChild(QQuickItem, "layoutPreview")
        window.requestActivate()
        for width, height in ((1160, 760), (840, 558)):
            window.resize(width, height)
            QTest.qWait(100)
            displays = {item.objectName(): item for item in panel.childItems()}
            primary, other = displays["savedDisplay0"], displays["savedDisplay1"]
            self.assertTrue(other.property("missing"))
            self.assertAlmostEqual(primary.width() / primary.height(), 1920 / 1080)
            self.assertAlmostEqual(other.x() - primary.x(), primary.width())
            self.assertAlmostEqual(primary.y() - other.y(), primary.height() * 600 / 1080)
            self.assertGreaterEqual(other.y(), 0)
            self.assertLessEqual(primary.y() + primary.height(), panel.height())

        original = other.width()
        click(window, "savedDisplay1")
        QTest.qWait(self.app.styleHints().mouseDoubleClickInterval() + 100)
        self.assertEqual(panel.property("selectedDisplay"), 1)
        self.assertFalse(primary.isVisible())
        self.assertGreater(other.width(), original)
        click(window, "expandLayout")
        self.assertTrue(window.property("previewExpanded"))
        QTest.keyClick(window, Qt.Key_Escape)
        self.assertFalse(window.property("previewExpanded"))
        self.assertEqual(panel.property("selectedDisplay"), 1)
        QTest.keyClick(window, Qt.Key_Escape)
        self.assertTrue(primary.isVisible())
        self.assertEqual(model.state["settings"], settings)

    def test_legacy_layout_grid_centers_on_unmodified_icon_positions_after_resize(self):
        ui = preview.Preview("default", ("snapshots",))
        ui.load()
        window = ui.windows["snapshots"]
        panel = window.findChild(QQuickItem, "layoutPreview")
        model = ui.windows["main"].property("appSettings")
        points = [[0, 0], [0.317, 0.463], [1, 1]]
        model._layouts[0].update(points=points, displays=[], monitors=0)
        model.changed.emit()
        for width, height in ((1160, 760), (991, 680)):
            window.resize(width, height)
            QTest.qWait(200)
            image = window.grabWindow()
            origin = panel.mapToScene(QPointF())
            for u, v in points:
                # Original 12 px inset, 9 x 8 marker, and room for its caption.
                cx = origin.x() + 12 + (panel.width() - 34) * u + 4.5
                cy = origin.y() + 12 + (panel.height() - 36) * v + 4
                self.assertGreater(image.pixelColor(int(cx), int(cy)).green(), 120)
                corners = []
                for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    dots = [(x + 0.5, y + 0.5)
                            for x in range(int(cx) - 13, int(cx) + 14)
                            for y in range(int(cy) - 13, int(cy) + 14)
                            if (x + 0.5 - cx) * sx > 5 and (y + 0.5 - cy) * sy > 5
                            and image.pixelColor(x, y).green() > 30]
                    self.assertTrue(dots, (u, v, sx, sy))
                    corners.append(tuple(sum(axis) / len(axis) for axis in zip(*dots)))
                for axis, center in zip(zip(*corners), (cx, cy)):
                    self.assertAlmostEqual(sum(axis) / 4, center, delta=0.75)

    def test_editing_time_updates_preview_and_saves_integer_milliseconds(self):
        ui = preview.Preview("transition-preview", ("snapshots",))
        ui.load()
        window = ui.windows["snapshots"]
        model = ui.windows["main"].property("appSettings")
        window.requestActivate()
        model.run("settings", {"preset": "vortex"})
        QTest.qWait(200)
        click(window, "previewTiming")
        QTest.keyClick(window, Qt.Key_A, Qt.ControlModifier)
        for key in (Qt.Key_1, Qt.Key_2, Qt.Key_0, Qt.Key_9):
            QTest.keyClick(window, key)
        QTest.qWait(100)
        self.assertFalse(model.previewState["error"])
        self.assertAlmostEqual(model.previewState["duration"], 1.209)
        QTest.keyClick(window, Qt.Key_Return)
        click(window, "savePreset")
        saved = model.state["presets"][-1]
        self.assertIs(type(saved["ms"]), int)
        self.assertEqual(saved["ms"], 1209)

    def test_preview_saves_a_copy_without_replacing_the_original(self):
        ui = preview.Preview("transition-preview", ("snapshots",))
        ui.load()
        QTest.qWait(80)
        studio = ui.windows["snapshots"]
        model = ui.windows["main"].property("appSettings")
        before = model.state["settings"]["preset"]
        click(studio, "savePreset")
        after = model.state["settings"]["preset"]
        self.assertNotEqual(before, after)
        self.assertIn(before, [preset["id"] for preset in model.state["presets"]])
        self.assertEqual(model.state["presets"][-1]["id"], after)

    def test_preview_fits_artwork_and_keeps_room_in_compact_and_expanded_modes(self):
        ui = preview.Preview("transition-preview", ("snapshots",))
        ui.load()
        window = ui.windows["snapshots"]
        window.requestActivate()
        QTest.qWait(300)
        page = window.findChild(QQuickItem, "transitionsPage")
        viewport = window.findChild(QQuickItem, "previewViewport")
        image = window.findChild(QQuickItem, "previewImage")
        model = ui.windows["main"].property("appSettings")
        self.assertEqual(len(model.previewState["hits"]), 28)
        area = image.property("paintedWidth") * image.property("paintedHeight")
        self.assertGreater(area / (viewport.width() * viewport.height()), 0.8)
        click(window, "zoomIn")
        self.assertGreater(viewport.property("zoom"), 1)
        QTest.keyClick(window, Qt.Key_0, Qt.ControlModifier)
        self.assertEqual(viewport.property("zoom"), 1)
        QTest.keyClick(window, Qt.Key_End)
        self.assertEqual(page.property("fraction"), 1)
        normal = viewport.height()
        QTest.keyClick(window, Qt.Key_F)
        QTest.qWait(180)
        self.assertGreater(viewport.height(), normal)
        QTest.keyClick(window, Qt.Key_Escape)
        window.resize(840, 558)
        QTest.qWait(200)
        self.assertTrue(page.property("compact"))
        self.assertGreaterEqual(viewport.height(), 240)
        self.assertFalse(model.previewState["error"])

    def test_watch_refreshes_svg_and_restores_scenario(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            entry = root / "tools" / "ui" / "Preview.qml"
            entry.parent.mkdir(parents=True)
            shutil.copyfile(preview.ENTRY, entry)
            source = shutil.copytree(preview.UI, root / "src" / "positioner_ui")
            with patch.object(preview, "UI", source), patch.object(preview, "ENTRY", entry):
                ui = preview.Preview("icons-hidden", ("main",))
                ui.watch()
                ui.reload()
                QTest.qWait(600)
                main = ui.windows["main"]
                before = main.grabWindow()
                click(main, "toggleIcons")
                assets = source / "assets"
                shutil.copyfile(assets / "desktop_flags.svg", assets / "eye_close.svg")
                for _ in range(50):
                    QTest.qWait(50)
                    if ui.windows["main"] is not main:
                        break
                current = ui.windows["main"]
                self.assertIsNot(current, main)
                self.assertTrue(current.property("targetSnapshotsListModel").property("hideShowIsActive"))
                QTest.qWait(600)
                self.assertNotEqual(before, current.grabWindow())

    def test_windows_capture_defaults_to_native_and_allows_offscreen(self):
        with patch.object(sys, "platform", "win32"):
            for flags, expected in (([], "native"), (["--native"], "native"), (["--offscreen"], "offscreen")):
                with self.subTest(flags=flags), patch.object(sys, "argv", ["tools.ui", "capture", *flags]):
                    self.assertEqual(arguments().mode, expected)

    def test_high_dpi_capture_writes_separate_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(
                [sys.executable, "-m", "tools.ui", "capture", "--offscreen", "--all",
                 "--scenario", "high-dpi", "--output", directory],
                check=True, timeout=30,
            )
            output = Path(directory)
            report = json.loads((output / "diagnostics.json").read_text(encoding="utf-8"))
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["platform"], "offscreen")
            self.assertEqual(report["style"], "Basic")
            expected = {"main": (1360, 568), "app-settings": (960, 1360),
                        "snapshots": (2320, 1520), "desktop-flags": (940, 904)}
            self.assertEqual(set(report["windows"]), set(expected))
            for name, size in expected.items():
                info = report["windows"][name]
                image = QImage(str(output / info["file"]))
                self.assertEqual((image.width(), image.height()), size)
                self.assertEqual((info["width"], info["height"]), size)
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0, name)
                self.assertEqual(image.pixelColor(40, 40).alpha(), 255, name)
