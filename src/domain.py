"""JSON-compatible contracts shared by storage, planning and the desktop adapter."""

from typing import Optional, TypedDict


Positions = dict[str, tuple[int, int]]


class _IconDetails(TypedDict, total=False):
    display_name: str
    path: str
    is_virtual: bool


class IconData(_IconDetails):
    x: int
    y: int


class MonitorData(TypedDict):
    id: str
    primary: bool
    bounds: list[int]
    work: list[int]
    scale: float
    cell: list[int]
    origin: Optional[list[int]]
    size: list[int]


class _Motion(TypedDict, total=False):
    duration: str
    minMs: int
    maxMs: int
    speed: float
    damping: float
    stiffness: float
    mass: float
    bounces: int
    decay: float
    bezier: list[float]
    keyframes: list[list[float]]
    interp: str
    envelope: list[list[float]]
    padding: int
    seed: float
    overrides: dict[str, dict]
    tickHz: int
    tolerance: int
    version: int


class TransitionPreset(_Motion):
    id: str
    name: str
    curve: str
    curveY: str
    effect: str
    intensity: float
    ms: int
    labels: bool
    badges: bool


class _LayoutMetadata(TypedDict, total=False):
    schema_version: int
    snapshot_locked: bool
    monitor_layout: list[MonitorData]
    transition_preset: str
    preset_override: str
    automatic: bool


class Snapshot(_LayoutMetadata):
    snapshot_hash: str
    snapshot_name: str
    snapshot_date: int
    desktop_flags: int
    icons_snapshot: dict[str, IconData]


class RecoveryRecord(TypedDict):
    kind: str
    snapshot: Snapshot


class AppSettings(TypedDict):
    first_slot_main_color: str
    second_slot_main_color: str
    third_slot_main_color: str
    show_waves: bool
    show_miniatures: bool
    compact_panel: bool
    reduce_motion: bool
    expand_experimental_flags: bool
    skipped_release: str
    launch_on_system_startup: bool
    start_minimized: bool
    restore_from_snapshot_on_system_startup: int
    startup_preset: str
    preset: str
    placement: str
    monitor: str
    restore_flags: bool
    notify_missing_icons: bool
    hide_mode: str
    gather: str
    gather_x: int
    gather_y: int


class StoredSettings(AppSettings):
    slots_bindings: list[Optional[str]]
    custom_presets: list[TransitionPreset]
