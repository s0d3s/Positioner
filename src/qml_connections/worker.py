"""Serial execution of desktop operations and previews on Studio's worker thread."""

import json
from pathlib import Path
from typing import Optional

from loguru import logger
from PySide6.QtCore import QObject, QTimer, Signal, Slot

from src.data_manager import write_json
from src.desktop import HIDDEN, DesktopError, MovementStopped
from src.layouts import topology
from src.operations import Operations, Result
from src.startup import configure
from src.transitions import validate_preset

from .preview import render_frame
from .state import view_state


class Worker(QObject):
    completed = Signal(object, object, object)
    previewed = Signal(object, object)
    progress = Signal(str, float)

    def __init__(self, ops: Operations):
        super().__init__()
        self.ops = ops
        self.ops.report = self.progress.emit
        self.topology = None
        self.shader = ""
        self.idle = QTimer(self, singleShot=True, interval=2000)
        self.idle.timeout.connect(self.release)

    @Slot()
    def release(self):
        try:
            self.ops.desktop.close_preview()
        except DesktopError as error:
            logger.exception("Could not release the preview")
            self.completed.emit(None, Result(str(error), True), None)

    @Slot()
    def shutdown(self):
        self.idle.stop()
        self.release()
        self.thread().quit()

    def dispatch(self, action: str, args: dict) -> Optional[Result]:
        ops, store = self.ops, self.ops.store
        if action == "shader":
            path = args.get("path")
            source = Path(path).read_text(encoding="utf-8") if path else None
            ops.desktop.set_shader(source)
            self.shader = Path(path).name if path else ""
            return Result("Session effect: " + self.shader if path else "Using preset effects")
        if action in ("refresh", "displays"):
            ops.refresh()
            signature = topology(ops.monitors)
            changed = self.topology is not None and signature != self.topology
            if self.topology is None or action == "displays":
                self.topology = signature
            if action == "displays" and changed and not self.shader and not store.recovery and not ops.flags & HIDDEN:
                for layout in store.layouts:
                    if layout.get("automatic") and topology(layout["monitor_layout"]) == signature:
                        return ops.restore(layout["snapshot_hash"], layout.get("preset_override")
                                           or layout.get("transition_preset"))
            return None
        if action == "save":
            return ops.save(args.get("slot", -1), args.get("name", ""))
        if action == "restore":
            return ops.restore(args["id"], args.get("transition"))
        if action == "toggle":
            return ops.toggle(args)
        if action == "recover":
            return ops.recover()
        if action == "undo":
            return ops.undo()
        if action == "flag":
            return ops.change_flag(args["mask"], args["enabled"])
        if action == "archive":
            return ops.archive()
        if action == "rename":
            store.rename(args["id"], args["name"])
        elif action == "delete":
            store.remove(args["id"])
        elif action == "attach":
            store.attach(args["id"], args["slot"])
        elif action == "detach":
            store.detach(args["id"], args["slot"])
        elif action == "layoutPreset":
            store.assign_preset(args["id"], args["preset"])
        elif action == "settings":
            configure(store, args)
        elif action == "autoLayout":
            ops.automatic(args["id"], args["enabled"])
        elif action == "savePreset":
            store.save_preset(args["preset"])
        elif action == "importPreset":
            store.save_preset(json.loads(Path(args["path"]).read_text(encoding="utf-8")))
        elif action == "exportPreset":
            validate_preset(args["preset"])
            write_json(Path(args["path"]), dict(args["preset"], version=1))
        else:
            raise ValueError(f"Unknown action: {action}")
        return Result("Saved")

    @Slot(str, object)
    def execute(self, action: str, args: dict) -> None:
        self.idle.stop()
        if action == "closePreview":
            self.ops.invalidate_preview()
            self.release()
            return
        try:
            if action == "preview":
                image, metadata = render_frame(self.ops, args)
                self.idle.start()
                self.previewed.emit(image, metadata)
                return
            if action == "export":
                image, _ = render_frame(self.ops, args)
                self.idle.start()
                if not image.save(args["path"], "PNG"):
                    raise OSError("Could not save PNG")
                result = Result("Frame exported")
            else:
                self.ops.desktop.close_preview()
                if action != "settings" or args.keys() & {"placement", "monitor"}:
                    self.ops.invalidate_preview()
                if self.shader and action in ("recover", "toggle", "undo", "flag"):
                    self.ops.desktop.set_shader(None)
                    self.shader = ""
                try:
                    result = self.dispatch(action, args)
                except MovementStopped as exc:
                    logger.info("{} cancelled: {}", action, exc)
                    self.ops.refresh()
                    result = Result(str(exc), details=["Open Recovery to restore the original layout."])
        except (ValueError, OSError, KeyError, TypeError, OverflowError, RuntimeError) as exc:
            logger.exception("Failed to perform {}", action)
            if action == "preview":
                self.ops.invalidate_preview()
                self.release()
                self.previewed.emit(None, {"error": str(exc)})
                return
            result = Result(str(exc), True)
        try:
            state = view_state(self.ops)
            state["shader"] = self.shader
        except (ValueError, OSError, LookupError, TypeError, ArithmeticError, RuntimeError) as exc:
            logger.exception("Failed to build the desktop view after {}", action)
            state = None
            result = Result(f"Could not refresh desktop state: {exc}", True)
        self.completed.emit(state, result, action)
