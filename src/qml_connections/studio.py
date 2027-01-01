from typing import Optional

from loguru import logger
from PySide6.QtCore import QObject, Property, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QWindow
from PySide6.QtWidgets import QFileDialog, QMessageBox

import version
from src.operations import Operations, Result

from .panel import position_panel
from .preview import Frames, initial_state
from .state import view_state
from .worker import Worker


class Studio(QObject):
    changed = Signal()
    previewChanged = Signal()
    visibilityChanged = Signal()
    requested = Signal(str, object)
    closing = Signal()
    feedback = Signal(str)

    def __init__(self, ops: Operations, minimized: bool, initial: Optional[Result] = None):
        super().__init__()
        self.frames = Frames()
        self.panel = None
        self._serial = 0
        self._preview = initial_state()
        self._pending_frame = None
        self._frame_key = None
        self._state = dict(view_state(ops), busy=False, progress=0.0, canStop=False, preview="", shader="",
                           status=initial.message if initial else "Ready",
                           error=bool(initial and initial.partial), details=initial.details if initial else [])
        self._visible = bool(initial and initial.partial) or not (minimized or ops.store.settings["start_minimized"])
        self._stop = ops.stop
        self._thread = QThread(self)
        self._worker = Worker(ops)
        self._worker.moveToThread(self._thread)
        self._thread.finished.connect(self._worker.deleteLater)
        self.requested.connect(self._worker.execute)
        self.closing.connect(self._worker.shutdown)
        self._worker.completed.connect(self._complete)
        self._worker.previewed.connect(self._show_frame)
        self._worker.progress.connect(self._progress)
        self._thread.start()

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._state

    @Property("QVariantMap", notify=previewChanged)
    def previewState(self):
        return self._preview

    def _request_frame(self, args: dict):
        if self._preview["busy"] or self._state["busy"]:
            self._pending_frame = args
            return
        key = {k: v for k, v in args.items() if k != "fraction"}
        self._preview.update(busy=True, preparing=key != self._frame_key)
        self._frame_key = key
        self.previewChanged.emit()
        self.requested.emit("preview", args)

    @Slot(object, object)
    def _show_frame(self, image, metadata):
        self._preview.update(busy=False, preparing=False)
        if self._frame_key is not None:
            if image is not None:
                self.frames.image = image
                self._serial += 1
                self._preview.update(metadata, url=f"image://frames/{self._serial}", error="")
                self._state["preview"] = self._preview["url"]
            else:
                self._preview.update(metadata)
        if self._pending_frame is not None and not self._state["busy"]:
            self._drain_preview()
        else:
            self.previewChanged.emit()

    def _drain_preview(self):
        if self._pending_frame is not None and not self._state["busy"]:
            args, self._pending_frame = self._pending_frame, None
            self._request_frame(args)

    @Property(bool, notify=visibilityChanged)
    def showMainWindow(self):
        return self._visible

    @showMainWindow.setter
    def showMainWindow(self, visible):
        self._visible = visible
        self.visibilityChanged.emit()

    @Slot(QWindow, bool)
    def positionPanel(self, panel: QWindow, initial: bool):
        position_panel(panel, initial)

    @Slot(str, "QVariantMap")
    def run(self, action: str, args: dict) -> None:
        if action == "settings":
            slot = args.get("restore_from_snapshot_on_system_startup")
            if type(slot) is float and slot.is_integer():
                args = {**args, "restore_from_snapshot_on_system_startup": int(slot)}
        if action == "preview":
            self._request_frame(args)
            return
        if action == "closePreview":
            self._frame_key = self._pending_frame = None
            self._preview.update(url="", hits=[], error="", duration=0, count=0)
            self._state["preview"] = ""
            self.previewChanged.emit()
            self.requested.emit(action, {})
            return
        if action == "home":
            if not QDesktopServices.openUrl(QUrl(version.home_page)):
                self.feedback.emit("Could not open the project page")
            return
        if action == "stop":
            if self._state["canStop"] and not self._stop.is_set():
                logger.info("Stop requested from the UI")
                self._stop.set()
                self._state.update(status="Stopping", canStop=False)
                self.changed.emit()
            return
        if self._state["busy"]:
            if action not in ("refresh", "displays"):
                self.feedback.emit("Wait for the current operation to finish")
            return
        if action == "shader":
            args = {}
            if not self._state["shader"]:
                path, _ = QFileDialog.getOpenFileName(None, "Load trusted effect", "", "HLSL (*.hlsl)")
                if not path:
                    return
                if QMessageBox.warning(
                    None, "Trust this shader?",
                    f"{path}\n\nOnly load code you reviewed. A shader can freeze or reset the display. "
                    "It replaces preset effects in previews and manual animated restores for this session. "
                    "Automatic layout switching pauses until the shader is cleared.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
                args["path"] = path
        if action in ("importPreset", "exportPreset", "export"):
            if action == "importPreset":
                path, _ = QFileDialog.getOpenFileName(None, "Import preset", "", "JSON (*.json)")
            else:
                pattern = "PNG (*.png)" if action == "export" else "JSON (*.json)"
                path, _ = QFileDialog.getSaveFileName(None, "Export", "", pattern)
            if not path:
                return
            args["path"] = path
        if action == "toggle" and self._state["settings"]["gather"] == "window" and self.panel:
            origin = self.panel.screen().geometry().topLeft()
            offset = self.panel.geometry().center() - origin
            point = origin + offset * self.panel.devicePixelRatio()
            args.update(gather_x=point.x(), gather_y=point.y())
        self._pending_frame = self._frame_key = None
        self._stop.clear()
        moving = action in ("restore", "recover", "undo", "toggle")
        self._state.update(busy=True, progress=0.0, canStop=moving)
        if moving:
            self._state.update(status="Preparing", details=[], error=False)
        self.changed.emit()
        self.requested.emit(action, args)

    @Slot(str, float)
    def _progress(self, stage: str, progress: float):
        if self._stop.is_set() and stage != "Verifying":
            return
        self._state.update(status=stage, progress=progress, canStop=stage != "Verifying" and progress < 1)
        self.changed.emit()

    def notify_result(self, result: Result) -> None:
        if result.partial:
            self.feedback.emit(result.message)
        elif result.missing_count and self._state["settings"]["notify_missing_icons"]:
            missing = "1 saved icon was" if result.missing_count == 1 else f"{result.missing_count} saved icons were"
            self.feedback.emit(f"{result.message}. {missing} not found.")

    @Slot(object, object, object)
    def _complete(self, state, result, action):
        if state is not None:
            self._state.update(state)
        self._state.update(busy=False, canStop=False)
        if result is not None:
            self._state.update(status=result.message, error=result.partial, details=result.details)
            self.notify_result(result)
        self.changed.emit()
        if action not in (None, "export", "exportPreset"):
            self._preview["revision"] += 1
            self.previewChanged.emit()
        self._drain_preview()

    def shutdown(self):
        if self._state["busy"] and not self._stop.is_set():
            logger.info("Stop requested during application shutdown")
        self._stop.set()
        self.closing.emit()
        self._thread.wait()
