import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest

from tools.ui import preview
from tools.ui.__main__ import arguments


def click(window: QQuickWindow, name: str) -> None:
    button = window.findChild(QQuickItem, name)
    center = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, center.toPoint())
    QTest.qWait(30)


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = preview.application(offscreen=True)

    def test_buttons_operate_on_mock_models(self):
        ui = preview.Preview("empty-snapshots", ("main",))
        ui.load()
        QTest.qWait(100)
        main = ui.windows["main"]
        model = main.property("targetSnapshotsListModel")
        self.assertEqual(model.rowCount(), 0)
        click(main, "toggleIcons")
        self.assertTrue(model.property("hideShowIsActive"))
        for button, name in (("openSettings", "app-settings"), ("openSnapshots", "snapshots"),
                             ("openFlags", "desktop-flags")):
            child = ui.windows[name]
            self.assertFalse(child.isVisible())
            click(main, button)
            self.assertTrue(child.isVisible())
        click(ui.windows["snapshots"], "addSnapshot")
        self.assertEqual(model.rowCount(), 1)
        self.assertNotIn("positioner_c_part", sys.modules)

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
                shutil.copyfile(assets / "desktop_flags.svg", assets / "eye_open.svg")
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
            expected = {"main": (800, 400), "app-settings": (800, 400),
                        "snapshots": (800, 800), "desktop-flags": (600, 800)}
            self.assertEqual(set(report["windows"]), set(expected))
            for name, size in expected.items():
                info = report["windows"][name]
                image = QImage(str(output / info["file"]))
                self.assertEqual((image.width(), image.height()), size)
                self.assertEqual((info["width"], info["height"]), size)
