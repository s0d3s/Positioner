"""Shared desktop operations for the GUI, tray, CLI and Windows startup."""

import time
from dataclasses import dataclass, field
from threading import Event
from typing import Callable, Optional

from loguru import logger

from .data_manager import DataManager, snapshot
from .desktop import AUTO, FLAGS, HIDDEN, LABELS, SNAP, Desktop, DesktopError, IconViewNotReady, MovementStopped
from .domain import AppSettings, IconData, MonitorData, Positions, Snapshot, TransitionPreset
from .layouts import PlacementError, gather_targets, plan, positions, topology
from .preview import Scene, Viewport, build_scene


MANAGED = sum(mask for mask, _ in FLAGS)
GATHER_FLAGS = AUTO | SNAP | LABELS


@dataclass
class RestorePlan:
    expected: Positions
    targets: Positions
    missing: set[str]
    extra: set[str]
    mask: int
    desired: int
    flags_changed: bool

    @property
    def available(self) -> int:
        return len(self.expected) - len(self.missing)

    @property
    def changes(self) -> bool:
        return bool(self.targets) or self.flags_changed


@dataclass
class Result:
    message: str
    partial: bool = False
    details: list = field(default_factory=list)
    missing_count: int = 0


class Operations:
    def __init__(self, store: DataManager, desktop: Desktop):
        self.store = store
        self.desktop = desktop
        self.icons: dict[str, IconData] = {}
        self.monitors: list[MonitorData] = []
        self.flags = 0
        self._preview_key = None
        self._preview_scene: Optional[Scene] = None
        self._preview_source = None
        self.stop = Event()
        self.report: Callable[[str, float], None] = lambda stage, progress: None

    def refresh(self) -> None:
        self.invalidate_preview()
        icons = self.desktop.icons()
        monitors = self.desktop.monitors()
        flags = self.desktop.flags()
        self.icons, self.monitors, self.flags = icons, monitors, flags

    def capture(self, name: str) -> Snapshot:
        self.refresh()
        return snapshot(name, self.icons, self.flags, self.monitors, self.store.settings["preset"])

    def save(self, slot: int = -1, name: str = "") -> Result:
        if self.store.recovery:
            raise ValueError("Recover or archive the previous desktop before saving")
        row = self.capture(name.strip() or time.strftime("Layout %Y-%m-%d %H:%M"))
        self.store.add(row, slot)
        return Result(f"Saved {len(self.icons)} icons")

    def change_flag(self, mask: int, enabled: bool) -> Result:
        if mask not in dict(FLAGS):
            raise ValueError("Unknown desktop flag")
        if self.store.recovery and mask != HIDDEN:
            raise ValueError("Finish desktop recovery before changing settings")
        if mask == HIDDEN:
            if self.store.recovery and not enabled:
                return self.recover()
            if bool(self.desktop.flags() & HIDDEN) != enabled:
                return self.toggle({"hide_mode": "instant"})
        self._apply(mask, mask if enabled else 0)
        return Result("Desktop setting updated")

    def _apply(self, mask: int, values: int) -> None:
        self.desktop.apply_flags(mask, values & mask)
        self.flags = self.desktop.flags()
        if (self.flags ^ values) & mask:
            raise DesktopError("Explorer did not apply the requested desktop settings")

    def _move(self, targets: Positions, preset: TransitionPreset) -> set[str]:
        if self.stop.is_set():
            raise MovementStopped("Operation stopped")
        if not targets:
            return set()
        self.report("Preparing", 0)
        return self.desktop.move(targets, preset,
                                 lambda value: self.report("Moving icons", value), self.stop)

    def toggle(self, overrides: Optional[dict] = None) -> Result:
        if self.store.recovery:
            return self.recover()
        settings: AppSettings = {**self.store.settings, **(overrides or {})}
        if self.desktop.flags() & HIDDEN:
            self._apply(HIDDEN, 0)
            return Result("Icons visible")
        original = self.capture("Before hiding")
        mode = settings["hide_mode"]
        targets = {} if mode == "instant" else gather_targets(self.icons, self.monitors, settings)
        if mode == "gather":
            original["transition_preset"] = "smooth"
        self.store.begin("visibility" if mode == "instant" else "gather", original)
        if targets:
            preset = self.store.presets[original["transition_preset"]]
            try:
                self._apply(GATHER_FLAGS, LABELS)
                missing = self._move(targets, preset)
                if missing:
                    self.icons = self.desktop.icons()
                    actual = positions(self.icons)
                    failed = [k for k, p in targets.items() if k in actual and actual[k] != p]
                    if failed:
                        return Result("Some icons could not be gathered. Recover the desktop.", True,
                                      [self.icons[k]["display_name"] for k in failed])
                self._apply(HIDDEN, HIDDEN)
            finally:
                if not self.desktop.flags() & HIDDEN:
                    self._apply(GATHER_FLAGS, original["desktop_flags"])
        else:
            self._apply(HIDDEN, HIDDEN)
        return Result("Icons hidden")

    def restore(self, key: str, transition: Optional[str] = None, *, startup: bool = False) -> Result:
        if self.store.recovery:
            raise ValueError("Recover or archive the previous desktop first")
        row = self.store.layout(key)
        return self._restore(row, transition or row.get("preset_override"), "restore", startup=startup)

    def archive(self) -> Result:
        pending = self.store.recovery
        if not pending:
            raise ValueError("No recovery is pending")
        if pending["kind"] in ("gather", "legacy"):
            mask = GATHER_FLAGS if pending["kind"] == "gather" else SNAP | LABELS
            self._apply(mask, pending["snapshot"]["desktop_flags"])
        self.store.finish(archive=True)
        return Result("Saved recovery as a layout")

    def recover(self) -> Result:
        pending = self.store.recovery
        if not pending:
            raise ValueError("No recovery is pending")
        if pending["kind"] == "visibility":
            self._apply(HIDDEN, pending["snapshot"]["desktop_flags"])
            self.store.finish()
            return Result("Icons visible")
        preset = "instant"
        if pending["kind"] == "gather":
            preset = pending["snapshot"].get("transition_preset", "smooth")
        # Some Explorer versions cannot enumerate a hidden desktop.
        if self.desktop.flags() & HIDDEN:
            self._apply(HIDDEN, 0)
        return self._restore(pending["snapshot"], preset, "recover")

    def undo(self) -> Result:
        if not self.store.undo or self.store.recovery:
            raise ValueError("Undo is not available")
        return self._restore(self.store.undo, "instant", "undo")

    def _capture_when_ready(self, saved: dict[str, IconData], startup: bool) -> Snapshot:
        # Explorer populates the view incrementally both at logon and after showing icons.
        delays = (0, 0.05, 0.1, 0.2, 0.4, 0.5, 0.75)
        if startup:
            delays += (0.75, 1, 1)
        for attempt, delay in enumerate(delays, 1):
            if delay:
                self.report("Waiting for desktop icons", 0)
            if self.stop.wait(delay):
                raise MovementStopped("Operation stopped")
            try:
                before = self.capture("Before restore")
            except DesktopError as exc:
                if attempt == len(delays) or not (startup or isinstance(exc, IconViewNotReady)):
                    raise
                continue
            if startup and not self.monitors:
                continue
            if saved.keys() <= self.icons.keys() or attempt == len(delays):
                return before
        raise DesktopError("Explorer is not ready for layout restoration")

    def restore_plan(self, row: Snapshot, action: str = "restore") -> RestorePlan:
        expected = (plan(row, self.icons, self.monitors, self.store.settings) if action == "restore"
                    else positions(row["icons_snapshot"]))
        current = positions(self.icons)
        mask = MANAGED if action != "restore" or self.store.settings["restore_flags"] else 0
        pending = self.store.recovery
        if action == "recover" and pending and pending["kind"] == "gather":
            mask = GATHER_FLAGS | HIDDEN
        desired = (self.flags & ~mask) | (row["desktop_flags"] & mask)
        return RestorePlan(
            expected=expected,
            targets={k: p for k, p in expected.items() if k in current and current[k] != p},
            missing=expected.keys() - current.keys(),
            extra=current.keys() - row["icons_snapshot"].keys(),
            mask=mask, desired=desired, flags_changed=desired != self.flags,
        )

    def matches(self, row: Snapshot) -> bool:
        try:
            request = self.restore_plan(row)
        except PlacementError:
            # A disconnected monitor or unavailable grid cannot be a match.
            return False
        return request.available > 0 and not request.changes

    def _restore(self, row: Snapshot, transition: Optional[str], action: str, *, startup: bool = False) -> Result:
        preset_id = transition or self.store.settings["preset"]
        if preset_id not in self.store.presets:
            raise ValueError(f"Unknown transition: {preset_id}")
        preset = self.store.presets[preset_id]
        pending = self.store.recovery
        if startup or (action == "recover" and pending and pending["kind"] in ("gather", "legacy")):
            before = self._capture_when_ready(row["icons_snapshot"], startup)
        else:
            before = self.capture("Before restore")
        original_flags = self.flags
        request = self.restore_plan(row, action)
        expected, targets = request.expected, request.targets
        if action != "recover":
            if not request.changes or (expected and not request.available):
                return self._result(row, before, request, set())
            self.store.begin(action, before)
        mask, desired = request.mask, request.desired
        temporary = (AUTO | SNAP | HIDDEN) if targets else 0
        try:
            if temporary & original_flags:
                self._apply(temporary, 0)
            self._move(targets, preset)
        except (ValueError, OSError, RuntimeError, TypeError, OverflowError):
            if temporary:
                self._apply(temporary, original_flags)
            raise
        self.report("Verifying", 1)
        if (mask | temporary) and (self.desktop.flags() ^ desired) & (mask | temporary):
            self._apply(mask | temporary, desired)
        # Direct moves may be acknowledged before Explorer reflects the coordinates.
        delays = (0, 0.05, 0.15, 0.3)
        for attempt, delay in enumerate(delays, 1):
            if delay:
                time.sleep(delay)
            try:
                self.icons = self.desktop.icons()
            except IconViewNotReady:
                if attempt == len(delays):
                    raise
                continue
            actual = positions(self.icons)
            # Explorer's final listing distinguishes deleted icons from rejected moves.
            missing = expected.keys() - actual.keys()
            different = {k for k, p in expected.items() if k in actual and actual[k] != p}
            if not different and missing <= request.missing:
                break
        request.missing = missing
        self.flags = self.desktop.flags()
        if (self.flags ^ desired) & (mask | temporary):
            raise DesktopError("Desktop settings changed during restoration")
        if not different:
            changed = request.flags_changed or bool(targets.keys() - missing)
            self.store.finish(keep_undo=action != "recover" and changed)
        return self._result(row, before, request, different)

    def _result(self, row: Snapshot, before: Snapshot, request: RestorePlan, different: set[str]) -> Result:
        missing, extra = request.missing, request.extra
        details = []
        for keys, label in ((missing, "Missing"), (different, "Not at target"), (extra, "New, not targeted")):
            for key in sorted(keys):
                item = row["icons_snapshot"].get(key) or before["icons_snapshot"].get(key, {})
                details.append(f"{label}: {item.get('display_name', key)}")
        if self.flags & AUTO:
            details.append("Windows Auto Arrange can reposition icons.")
        partial = bool(different)
        available = request.available
        count = available - len(different)
        message = f"{count}/{available} icons restored"
        if missing:
            logger.info("Saved icons skipped because they were missing: {}", len(missing))
            if not available:
                message = "No icons to restore"
            elif not partial:
                message = "1 icon restored" if count == 1 else f"{count} icons restored"
        if partial and self.store.recovery:
            message += " - recovery retained"
        return Result(message, partial, details, missing_count=len(missing))

    def automatic(self, key: str, enabled: bool) -> None:
        selected = self.store.layout(key)
        signature = topology(selected.get("monitor_layout", []))
        if not signature:
            raise ValueError("Save the layout with display information first")
        self.store.set_automatic(key, signature, enabled)

    def invalidate_preview(self) -> None:
        self._preview_source = self._preview_scene = self._preview_key = None

    def preview_scene(self, key: str, preset: TransitionPreset, view: Viewport) -> Scene:
        request = key, preset, view
        if self._preview_scene is not None and request == self._preview_key:
            return self._preview_scene
        self.desktop.close_preview()
        if self._preview_source is None:
            self.refresh()
            self._preview_source = self.icons, self.monitors
        icons, monitors = self._preview_source
        if view.mode == "showcase":
            saved, planned = {}, {}
        else:
            row = self.store.layout(key)
            saved = row["icons_snapshot"]
            planned = self.restore_plan(row).expected
        scene = build_scene(icons, saved, planned, monitors, preset, view, self.desktop.preview_curve)
        self._preview_key, self._preview_scene = request, scene
        return scene
