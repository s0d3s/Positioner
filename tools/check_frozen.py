"""Load only the frozen dependencies, without executing the desktop entry point."""

import marshal
import os
import sys
import tempfile
from pathlib import Path
from types import CodeType
from zipfile import ZipFile


def check_bytecode(name: str, data: bytes) -> None:
    # The build and this check run with the same Python and its 16-byte pyc header.
    pending = [marshal.loads(data[16:])]
    while pending:
        code = pending.pop()
        if Path(code.co_filename).is_absolute():
            raise RuntimeError(f"Absolute source path in {name}")
        if name == "BUILD_CONSTANTS.pyc" and "BUILD_HOST" in code.co_names:
            raise RuntimeError("Build hostname included in frozen constants")
        pending.extend(value for value in code.co_consts if isinstance(value, CodeType))


def check_distribution(root: Path) -> None:
    lib = root / "lib"
    for path in lib.rglob("*.pyc"):
        check_bytecode(path.name, path.read_bytes())
    with ZipFile(lib / "library.zip") as archive:
        for name in archive.namelist():
            if name.endswith(".pyc"):
                check_bytecode(name, archive.read(name))

    for notice in (
        "LICENSE", "frozen_application_license.txt", "lib/src/positioner_ui/fonts/OFL.txt",
        "licenses/NOTICES.txt", "licenses/Python.txt", "licenses/colorama/LICENSE.txt",
        "licenses/loguru/LICENSE", "licenses/packaging/LICENSE", "licenses/packaging/LICENSE.APACHE",
        "licenses/packaging/LICENSE.BSD", "licenses/rusty-desktop-icons/LICENSE",
        "licenses/win32-setctime/LICENSE", "licenses/Expat.txt", "licenses/libffi.txt",
        "licenses/GPL-3.0-only.txt", "licenses/LGPL-3.0-only.txt", "licenses/LGPL-2.1.txt",
    ):
        if not (root / notice).read_bytes().strip():
            raise RuntimeError(f"Empty license file: {notice}")


def check(root: Path) -> None:
    if not sys.flags.isolated or not sys.flags.no_site:
        raise RuntimeError("Run with python -I -S to exclude source and site packages")
    check_distribution(root)
    lib = root / "lib"
    sys.executable = str((root / "Positioner.exe").resolve(strict=True))
    sys.path[:0] = [str(lib), str(lib / "library.zip")]
    os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                      QT_QPA_FONTDIR=str(Path(os.environ["WINDIR"]) / "Fonts"),
                      QT_PLUGIN_PATH=str(lib / "PySide6" / "plugins"))

    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtWidgets import QApplication, QMenu

    from src.data_manager import DataManager
    from src.desktop import RustDesktop, build_presets_check
    from src.operations import Operations
    from src.positioner import tray_menu
    from src.qml_connections.studio import Studio
    from src.qml_connections.updates import ReleaseChecker
    from unittest.mock import create_autospec

    build_presets_check()
    app = QApplication([])
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(lib / "PySide6" / "qml"))
    with tempfile.TemporaryDirectory() as directory:
        desktop = create_autospec(RustDesktop, instance=True)
        model = Studio(Operations(DataManager(Path(directory)), desktop), False)
        try:
            engine.addImageProvider("frames", model.frames)
            updates = ReleaseChecker(app)
            engine.setInitialProperties({"studio": model, "updates": updates})
            engine.load(str(lib / "src" / "positioner_ui" / "App.qml"))
            if not engine.rootObjects():
                raise RuntimeError("Failed to load packaged QML")
            app.processEvents()
            menu = QMenu()
            tray_menu(menu, model, engine.rootObjects()[0], app)
            if menu.isEmpty():
                raise RuntimeError("Missing tray actions")
        finally:
            model.shutdown()
            del engine
    print("Frozen bytecode and licenses checked; presets, QML and tray loaded")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(strict=True))
