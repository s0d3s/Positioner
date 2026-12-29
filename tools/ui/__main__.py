import argparse
import json
import math
import os
import sys
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer, QtMsgType, qInstallMessageHandler, qVersion
from PySide6.QtGui import QColor
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

from .preview import Preview, SCENARIOS, WINDOWS, application


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m tools.ui", description="Run Positioner's QML with in-memory models."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    preview = commands.add_parser("preview", help="Open interactive windows (Ctrl+R reloads, Esc quits)")
    preview.add_argument("--watch", action="store_true", help="Reload QML and assets on save")
    capture = commands.add_parser("capture", help="Render mock windows to PNGs and diagnostics")
    mode = capture.add_mutually_exclusive_group()
    mode.add_argument("--native", dest="mode", action="store_const", const="native",
                      help="Use the desktop platform and controls (default on Windows)")
    mode.add_argument("--offscreen", dest="mode", action="store_const", const="offscreen",
                      help="Use software rendering with Basic controls (default elsewhere)")
    capture.set_defaults(mode="native" if sys.platform == "win32" else "offscreen")
    capture.add_argument("--output", type=Path, default=Path("artifacts/ui"))
    for command in (preview, capture):
        group = command.add_mutually_exclusive_group()
        group.add_argument("--window", choices=WINDOWS)
        group.add_argument("--all", action="store_true", help="Show all four windows")
        command.add_argument("--scenario", choices=SCENARIOS, default="default")
        command.add_argument("--scale", type=float, help="Qt scale factor (high-dpi defaults to 2)")
        command.add_argument("--background", type=QColor, help="Override transparent window color")
    args = parser.parse_args()
    if args.scale is not None and (not math.isfinite(args.scale) or args.scale <= 0):
        parser.error("--scale must be a positive finite number")
    if args.background is not None and not args.background.isValid():
        parser.error("invalid --background color")
    if args.scenario == "high-dpi" and args.scale is None:
        args.scale = 2
    if not args.window:
        if args.scenario in ("empty-snapshots", "locked-snapshot", "long-names", "many-snapshots",
                             "transition-preview", "dense-preview", "layout-displays", "layout-mismatch",
                             "missing-icons"):
            args.window = "snapshots"
        elif args.scenario in ("startup-restore", "custom-gather"):
            args.window = "app-settings"
        elif args.scenario in ("experimental-active", "experimental-expanded"):
            args.window = "desktop-flags"
        else:
            args.window = "main"
    return args


def capture(preview: Preview, output: Path) -> int:
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    images = {}

    def message(kind, context, text):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            location = f"{context.file}:{context.line}: " if context.file and not text.startswith(context.file) else ""
            errors.append(location + text)

    previous = qInstallMessageHandler(message)
    try:
        preview.load()
        # Dispatch native window events while the 500 ms color transitions finish.
        loop = QEventLoop()
        QTimer.singleShot(600, loop.quit)
        loop.exec()
        for name in preview.selected:
            window = preview.windows[name]
            image = window.grabWindow()
            path = output / f"{name}.png"
            if not window.isVisible() or image.isNull() or not image.save(str(path)):
                raise RuntimeError(f"Failed to capture {name} to {path}")
            images[name] = {"file": path.name, "width": image.width(), "height": image.height()}
    except (OSError, RuntimeError) as error:
        errors.append(str(error))
    finally:
        qInstallMessageHandler(previous)

    platform = QApplication.platformName()
    report = {
        "scenario": preview.scenario,
        "qt": qVersion(),
        "mode": "offscreen" if platform == "offscreen" else "native",
        "platform": platform,
        "style": QQuickStyle.name(),
        "windows": images,
        "errors": errors,
    }
    diagnostics = output / "diagnostics.json"
    diagnostics.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(diagnostics)
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


def main() -> int:
    args = arguments()
    if args.command == "capture" and args.mode == "native":
        # Do not inherit the offscreen test runner's platform or Basic style.
        for key in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "QT_QUICK_CONTROLS_STYLE"):
            os.environ.pop(key, None)
    app = application(args.command == "capture" and args.mode == "offscreen", args.scale)
    preview = Preview(args.scenario, WINDOWS if args.all else (args.window,), args.background)
    if args.command == "capture":
        return capture(preview, args.output)
    qInstallMessageHandler(lambda kind, context, text: print(text, file=sys.stderr))
    if args.watch:
        preview.watch()
    preview.reload()
    if not preview.engine and not args.watch:
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
