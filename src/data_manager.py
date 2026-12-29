"""Positioner's on-disk layouts, slot bindings and crash recovery journal."""

import json
import os
import re
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import uuid4

from .domain import AppSettings, IconData, MonitorData, RecoveryRecord, Snapshot, StoredSettings, TransitionPreset
from .layouts import topology
from .transitions import PRESETS, validate_preset


DEFAULTS: AppSettings = {
    "first_slot_main_color": "#55f1e0",
    "second_slot_main_color": "#70b5ff",
    "third_slot_main_color": "#bb91ff",
    "show_waves": True,
    "show_miniatures": True,
    "compact_panel": False,
    "reduce_motion": False,
    "expand_experimental_flags": False,
    "skipped_release": "",
    "launch_on_system_startup": False,
    "start_minimized": False,
    "restore_from_snapshot_on_system_startup": -1,
    "startup_preset": "instant",
    "preset": "smooth",
    "placement": "exact",
    "monitor": "",
    "restore_flags": True,
    "notify_missing_icons": False,
    "hide_mode": "instant",
    "gather": "primary",
    "gather_x": 0,
    "gather_y": 0,
}


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8")
    temp = Path(stream.name)
    try:
        with stream:
            json.dump(data, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def snapshot(name: str, icons: dict[str, IconData], flags: int, monitors: list[MonitorData],
             preset: str) -> Snapshot:
    return {
        "schema_version": 2,
        "snapshot_hash": uuid4().hex,
        "snapshot_name": name,
        "snapshot_date": time.time_ns() // 1_000_000,
        "snapshot_locked": False,
        "desktop_flags": flags,
        "icons_snapshot": icons,
        "monitor_layout": monitors,
        "transition_preset": preset,
    }


def _coordinate(value: object) -> bool:
    return type(value) is int and -(2**31) <= value < 2**31


def _check_monitors(monitors: list) -> None:
    if not isinstance(monitors, list):
        raise ValueError("Invalid display list")
    seen = set()
    for monitor in monitors:
        if (not isinstance(monitor, dict) or not isinstance(monitor.get("id"), str)
                or not monitor["id"] or monitor["id"] in seen or type(monitor.get("primary")) is not bool):
            raise ValueError("Invalid display identity")
        seen.add(monitor["id"])
        scale = monitor.get("scale")
        if type(scale) not in (int, float) or not 0 < scale <= 100:
            raise ValueError("Invalid display scale")
        for key in ("bounds", "work", "size", "cell", "origin"):
            values = monitor.get(key)
            if key == "origin" and values is None:
                continue
            rect = key in ("bounds", "work")
            if (not isinstance(values, list) or len(values) != (4 if rect else 2)
                    or not all(_coordinate(v) for v in values)
                    or (rect and (values[0] >= values[2] or values[1] >= values[3]))
                    or (key == "size" and min(values) <= 0)
                    or (key == "cell" and min(values) < 0)):
                raise ValueError(f"Invalid display {key}")
    if monitors and sum(m["primary"] for m in monitors) != 1:
        raise ValueError("Expected one primary display")


def check_snapshot(row: Snapshot, presets: dict[str, TransitionPreset]) -> None:
    if (not isinstance(row, dict) or type(row.get("schema_version", 1)) is not int
            or row.get("schema_version", 1) not in (1, 2)):
        raise ValueError("Unsupported snapshot format")
    for key, kind in (("snapshot_hash", str), ("snapshot_name", str), ("snapshot_date", int),
                      ("icons_snapshot", dict), ("desktop_flags", int)):
        if type(row.get(key)) is not kind:
            raise ValueError(f"Invalid snapshot field: {key}")
    if not row["snapshot_hash"] or not 0 <= row["desktop_flags"] <= 0xFFFFFFFF:
        raise ValueError("Invalid snapshot ID or flags")
    try:
        datetime.fromtimestamp(row["snapshot_date"] / 1000)
    except (OSError, ValueError, OverflowError) as exc:
        raise ValueError("Invalid snapshot date") from exc
    if type(row.get("snapshot_locked", False)) is not bool or type(row.get("automatic", False)) is not bool:
        raise ValueError("Invalid snapshot options")
    _check_monitors(row.get("monitor_layout", []))
    if row.get("automatic") and not row.get("monitor_layout"):
        raise ValueError("Automatic layouts require display information")
    if "transition_preset" in row:
        preset = row["transition_preset"]
        if not isinstance(preset, str) or preset not in presets:
            raise ValueError(f"Unknown snapshot transition: {preset}")
    override = row.get("preset_override", "")
    if not isinstance(override, str) or (override and override not in presets):
        raise ValueError(f"Unknown snapshot override: {override}")
    for key, icon in row["icons_snapshot"].items():
        if (not isinstance(key, str) or not key or not isinstance(icon, dict)
                or not all(_coordinate(icon.get(axis)) for axis in ("x", "y"))):
            raise ValueError("Invalid saved icon coordinates or ID")
        if (not isinstance(icon.get("display_name", ""), str) or not isinstance(icon.get("path", ""), str)
                or type(icon.get("is_virtual", False)) is not bool):
            raise ValueError("Invalid saved icon metadata")


class DataManager:
    def __init__(self, directory: Path):
        self.directory = directory
        self.config_path = directory / "app_config.json"
        self.rows_path = directory / "snapshots_data.json"
        self.pending_path = directory / "recovery.json"
        self.undo_path = directory / "undo.json"
        config = self._read(self.config_path, {})
        if not isinstance(config, dict):
            raise ValueError("Invalid application settings")
        self.settings: StoredSettings = {**DEFAULTS, "slots_bindings": [], "custom_presets": [], **config}
        slots = self.settings["slots_bindings"]
        if not isinstance(slots, list) or not all(s is None or isinstance(s, str) for s in slots):
            raise ValueError("Invalid quick slot bindings")
        self.settings["slots_bindings"] = slots + [None] * max(0, 3 - len(slots))
        self.presets = dict(PRESETS)
        if not isinstance(self.settings["custom_presets"], list):
            raise ValueError("Invalid saved transitions")
        for preset in self.settings["custom_presets"]:
            self._add_preset(preset)
        self.validate_settings({k: config[k] for k in DEFAULTS if k in config})
        self.rows: list[Snapshot] = self._read(self.rows_path, [])
        if not isinstance(self.rows, list):
            raise ValueError("Invalid snapshot list")
        for row in self.rows:
            check_snapshot(row, self.presets)
        self.pending: Optional[RecoveryRecord] = self._read(self.pending_path, None)
        if self.pending is not None:
            if (not isinstance(self.pending, dict)
                    or self.pending.get("kind") not in ("visibility", "gather", "restore", "undo")
                    or "snapshot" not in self.pending):
                raise ValueError("Invalid recovery journal; keep the file for manual recovery")
            check_snapshot(self.pending["snapshot"], self.presets)
        self.undo: Optional[Snapshot] = self._read(self.undo_path, None)
        if self.undo is not None:
            check_snapshot(self.undo, self.presets)

    def validate_settings(self, changes: dict) -> None:
        choices = {
            "preset": self.presets, "startup_preset": self.presets,
            "placement": ("exact", "grid", "fit", "primary", "monitor"),
            "gather": ("each", "primary", "corner", "window", "custom"),
            "hide_mode": ("instant", "gather", "custom"),
            "restore_from_snapshot_on_system_startup": range(-1, len(self.slots)),
        }
        for key, value in changes.items():
            if (key not in DEFAULTS or type(value) is not type(DEFAULTS[key])
                    or (key in choices and value not in choices[key])
                    or (key in ("gather_x", "gather_y") and not _coordinate(value))):
                raise ValueError(f"Invalid setting: {key}")
            if key.endswith("_slot_main_color") and (
                len(value) not in (4, 7, 9) or not re.fullmatch(r"#[0-9a-fA-F]+", value)
            ):
                raise ValueError("Invalid slot color")

    @staticmethod
    def _read(path: Path, default):
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    @property
    def slots(self) -> list[Optional[str]]:
        return self.settings["slots_bindings"]

    @property
    def layouts(self) -> list[Snapshot]:
        return [row for row in self.rows if not row.get("snapshot_locked")]

    @property
    def recovery(self) -> Optional[RecoveryRecord]:
        if self.pending is not None:
            return self.pending
        # Legacy pairs have the same hash. Identify them by role, lock and order instead.
        if len(self.rows) >= 2:
            hidden, original = self.rows[-2:]
            if (hidden.get("snapshot_locked") and original.get("snapshot_locked")
                    and hidden["snapshot_name"] == "HiddenPoint" and original["snapshot_name"] == "RestorePoint"):
                return {"kind": "legacy", "snapshot": original}
        return None

    def layout(self, key: str) -> Snapshot:
        matches = [row for row in self.layouts if row["snapshot_hash"] == key]
        if len(matches) != 1:
            raise ValueError("Select a unique, unlocked layout first")
        return matches[0]

    def slot_id(self, slot: int) -> str:
        key = self.slots[slot] if 0 <= slot < len(self.slots) else None
        if not key:
            raise ValueError("Quick slot is empty or out of range")
        return key

    def _save(self, path: Path, data: object) -> None:
        backup = path.with_suffix(".json.bak")
        if path.exists() and not backup.exists():
            shutil.copyfile(path, backup)
        write_json(path, data)

    def update(self, changes: dict) -> None:
        settings: StoredSettings = {**self.settings, **changes}
        self._save(self.config_path, settings)
        self.settings = settings

    def _save_rows(self, rows: list[Snapshot]) -> None:
        self._save(self.rows_path, rows)
        self.rows = rows

    def add(self, row: Snapshot, slot: int = -1) -> None:
        check_snapshot(row, self.presets)
        if not -1 <= slot < len(self.slots):
            raise ValueError("Quick slot out of range")
        self._save_rows([row, *self.rows])
        if slot >= 0:
            self.attach(row["snapshot_hash"], slot)

    def attach(self, key: str, slot: int) -> None:
        self.layout(key)
        if not 0 <= slot < len(self.slots):
            raise ValueError("Quick slot out of range")
        slots = [None if value == key else value for value in self.slots]
        slots[slot] = key
        self.update({"slots_bindings": slots})

    def detach(self, key: str, slot: int) -> None:
        if self.slot_id(slot) != key:
            raise ValueError("The quick slot has changed")
        slots = self.slots.copy()
        slots[slot] = None
        self.update({"slots_bindings": slots})

    def assign_preset(self, key: str, preset: str) -> None:
        if preset and preset not in self.presets:
            raise ValueError("Unknown transition preset")
        row = self.layout(key)
        self._save_rows([{**r, "preset_override": preset} if r is row else r for r in self.rows])

    def rename(self, key: str, name: str) -> None:
        if not name.strip():
            raise ValueError("Enter a layout name")
        row = self.layout(key)
        self._save_rows([{**r, "snapshot_name": name.strip()} if r is row else r for r in self.rows])

    def remove(self, key: str) -> None:
        row = self.layout(key)
        self.update({"slots_bindings": [None if s == key else s for s in self.slots]})
        self._save_rows([r for r in self.rows if r is not row])

    def set_automatic(self, key: str, signature: list, enabled: bool) -> None:
        self._save_rows([
            {**row, "automatic": enabled and row["snapshot_hash"] == key}
            if not row.get("snapshot_locked") and topology(row.get("monitor_layout", [])) == signature
            else row for row in self.rows
        ])

    def _add_preset(self, preset: TransitionPreset) -> None:
        if not isinstance(preset, dict):
            raise ValueError("Expected a JSON transition preset")
        validate_preset(preset)
        if preset["id"] in self.presets:
            raise ValueError("Choose a different ID for a custom preset")
        self.presets[preset["id"]] = preset

    def save_preset(self, preset: TransitionPreset) -> None:
        validate_preset(preset)
        preset = {**preset, "version": 1}
        if preset["id"] in self.presets:
            preset.update(id=uuid4().hex, name=preset["name"][:123] + " copy")
        previous = self.presets.copy()
        self._add_preset(preset)
        custom = [p for key, p in self.presets.items() if key not in PRESETS]
        try:
            self.update({"custom_presets": custom, "preset": preset["id"]})
        except (OSError, ValueError, TypeError):
            self.presets = previous
            raise

    def begin(self, kind: str, original: Snapshot) -> None:
        if self.recovery:
            raise ValueError("Recover or archive the previous desktop first")
        check_snapshot(original, self.presets)
        record: RecoveryRecord = {"kind": kind, "snapshot": original}
        write_json(self.pending_path, record)
        self.pending = record

    def finish(self, *, keep_undo: bool = False, archive: bool = False) -> None:
        recovery = self.recovery
        if not recovery:
            raise ValueError("There is no pending desktop recovery")
        row = recovery["snapshot"]
        if keep_undo:
            write_json(self.undo_path, row)
            self.undo = row
        if archive:
            self.add({**row, "snapshot_locked": False, "snapshot_hash": uuid4().hex,
                      "snapshot_name": "Archived recovery"})
        if recovery["kind"] == "legacy":
            self._save_rows(self.rows[:-2])
        else:
            self.pending_path.unlink()
            self.pending = None
