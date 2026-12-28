"""Boundary between Positioner data and the Windows desktop icon engine."""

from contextlib import contextmanager
from functools import lru_cache
from threading import Event, Lock
from typing import Callable, Optional, Protocol

from .domain import IconData, MonitorData, Positions, TransitionPreset
from .preview import Scene
from .transitions import PRESETS, validate_preset

AUTO = 0x1
SNAP = 0x4
HIDDEN = 0x1000
LABELS = 0x20000
FLAGS = [
    (AUTO, "Auto arrange"),
    (SNAP, "Snap to grid"),
    (0x40, "Select one icon at a time"),
    (HIDDEN, "Hide icons"),
    (0x8000, "Open with a single click"),
    (LABELS, "Hide filenames"),
    (0x40000, "Select with checkboxes"),
    (0x4000000, "Use three-state checkboxes"),
    (0x8000000, "Show checkboxes automatically"),
]


class DesktopError(RuntimeError):
    """A desktop operation failed or was interrupted."""


class IconViewNotReady(DesktopError):
    """Explorer's desktop view is not ready to enumerate icons."""


class MovementStopped(DesktopError):
    """Positioner requested cancellation before or during playback."""


class Desktop(Protocol):
    def icons(self) -> dict[str, IconData]: ...
    def flags(self) -> int: ...
    def apply_flags(self, mask: int, values: int) -> None: ...
    def monitors(self) -> list[MonitorData]: ...
    def move(self, targets: Positions, preset: TransitionPreset,
             progress: Callable[[float], None], stop: Event) -> set[str]: ...
    def preview_curve(self, name: str, settings: dict) -> Callable[[float], float]: ...
    def preview(self, scene: Scene, fraction: float) -> bytes: ...
    def close_preview(self) -> None: ...
    def set_shader(self, source: Optional[str]) -> None: ...


@contextmanager
def _engine():
    # The wheel is Windows-only. Mock previews need only the portable data.
    try:
        import rusty_desktop_icons as rdi
    except ImportError as exc:
        raise DesktopError(f"Desktop engine unavailable: {exc}") from exc
    try:
        yield rdi
    except rdi.RustyDesktopError as exc:
        message = str(exc)
        # 0.2.30 embeds the HRESULT in the message alongside localized Windows text.
        if (isinstance(exc, rdi.BackendUnavailable) and "IFolderView2::Items(SVGIO_ALLVIEW)" in message
                and "0x80070490" in message):
            raise IconViewNotReady(message) from exc
        raise DesktopError(message) from exc


def _curve(rdi, name, settings):
    curve = rdi.Curve
    if name == "spring":
        return curve.spring(settings.get("damping", 0.5), settings.get("stiffness", 180),
                            settings.get("mass", 1))
    if name == "bounce":
        return curve.bounce(settings.get("bounces", 3), settings.get("decay", 0.5))
    if name == "bezier":
        return curve.cubic_bezier(*settings.get("bezier", [0.25, 0.1, 0.25, 1]))
    if name == "keyframes":
        return curve.keyframes(settings.get("keyframes", [[0, 0], [0.5, 0.8], [1, 1]]),
                               settings.get("interp", "linear"))
    return {
        "linear": curve.linear, "ease_in": curve.ease_in, "ease_out": curve.ease_out,
        "ease_in_out": curve.ease_in_out, "cubic": curve.cubic_out,
    }[name]()


@lru_cache(maxsize=4)
def _shader(rdi, name):
    return rdi.Shader.compile(rdi.ShaderSource.builtin(name))


def _effect(rdi, settings, shader):
    name, strength = settings["effect"], settings["intensity"]
    if (name == "none" and shader is None) or strength == 0:
        return None
    if "envelope" in settings:
        keys = settings["envelope"]
    elif name in ("dust-transfer", "silk-flow"):
        keys = [(0, 1), (1, 1)]
    else:
        keys = [(0, 0), (0.15, 1), (0.85, 1), (1, 0)]
    envelope = rdi.Curve.keyframes([(t, value * strength) for t, value in keys], "smoothstep")
    return rdi.Effect(shader if shader is not None else _shader(rdi, name), envelope=envelope,
                      padding_px=settings.get("padding", 16), seed=settings.get("seed", 0))


def _motion(rdi, settings, shader=None):
    if settings.get("duration") == "distance":
        duration = rdi.Duration.distance_clamped(
            settings.get("speed", 1500), settings.get("minMs", 100) / 1000,
            settings.get("maxMs", 3000) / 1000,
        )
    else:
        # Off-screen scenes require positive durations.
        duration = rdi.Duration.fixed(max(1, settings["ms"]) / 1000)
    x, y = settings["curve"], settings["curveY"]
    return {
        "duration": duration, "curve": _curve(rdi, x, settings),
        "curve_y": _curve(rdi, y, settings) if y and y != x else None,
        "effect": _effect(rdi, settings, shader),
    }


def _compile(rdi, targets, preset, shader=None, durations=None):
    options = rdi.AnimationOptions(
        tick_hz=preset.get("tickHz"), position_tolerance_px=preset.get("tolerance"),
        draw_labels=preset["labels"], draw_shortcut_overlay=preset["badges"],
        draw_shield_overlay=preset["badges"],
    )
    common = _motion(rdi, preset, shader)
    overrides = preset.get("overrides", {})
    specs = []
    for key, target in targets.items():
        motion = _motion(rdi, preset | overrides[key], shader) if key in overrides else common
        if durations is not None:
            motion = dict(motion, duration=rdi.Duration.fixed(durations[key]))
        specs.append(rdi.IconAnimationSpec(key, target, **motion))
    return specs, options


def build_presets_check() -> None:
    """Compile the bundled presets, including built-in effects, without a desktop."""
    with _engine() as rdi:
        for preset in PRESETS.values():
            validate_preset(preset)
            _compile(rdi, {"sample": (10, 20)}, preset)


def _wait(rdi, handle, progress, stop):
    reason = None
    try:
        while not stop.is_set():
            reason = handle.wait_timeout(1 / 60)
            if reason is not None or stop.is_set():
                break
            value = handle.progress()
            if 0 < value < 1:
                progress(value)
    finally:
        # Even if a callback fails, don't leave a worker moving desktop icons.
        if reason is None:
            try:
                handle.stop(rdi.StopMode.LeaveInPlace)
            finally:
                # Completion or a commit error can win the race with a stop request.
                reason = handle.wait()
    if reason.kind == "stopped":
        if stop.is_set():
            raise MovementStopped("Movement stopped")
        raise DesktopError("Animation stopped unexpectedly")
    if reason.kind != "completed":
        raise DesktopError(reason.message or "Movement failed")
    missing = set(handle.missing_icons())
    outcome = handle.final_commit()
    if outcome is not None:
        # moved_ids confirms a commit, not every individual icon's position.
        missing.update(outcome.missing_ids)
    return missing


class RustDesktop:
    def __init__(self):
        self._controller = None
        self._lock = Lock()
        self._scene = None
        self._scene_key = None
        self._shader = None

    def close_preview(self) -> None:
        if self._scene is not None:
            with _engine():
                self._scene.close()
            self._scene = self._scene_key = None

    def set_shader(self, source: Optional[str]) -> None:
        self.close_preview()
        with _engine() as rdi:
            self._shader = rdi.Shader.compile(source) if source is not None else None

    def _get(self, rdi):
        with self._lock:
            if self._controller is None:
                self._controller = rdi.DesktopController()
            return self._controller

    def icons(self) -> dict[str, IconData]:
        with _engine() as rdi:
            icons = self._get(rdi).list_icons()
            result: dict[str, IconData] = {
                icon.id: {
                    "display_name": icon.display_name, "path": icon.path or "",
                    "is_virtual": icon.is_virtual, "x": icon.position[0], "y": icon.position[1],
                }
                for icon in icons
            }
            if len(result) != len(icons):
                raise DesktopError("Explorer returned duplicate icon identifiers; layout not changed")
            return result

    def flags(self) -> int:
        with _engine() as rdi:
            return int(self._get(rdi).get_flags())

    def apply_flags(self, mask: int, values: int) -> None:
        self.close_preview()
        with _engine() as rdi:
            self._get(rdi).apply_flags(mask, values)

    def monitors(self) -> list[MonitorData]:
        with _engine() as rdi:
            info = self._get(rdi).desktop_info()
            grids = {grid.monitor_id: grid for grid in info.grids}
            monitors: list[MonitorData] = []
            for monitor in info.monitors:
                grid = grids.get(monitor.id)
                if grid is None:
                    raise DesktopError(f"Missing grid for display {monitor.id}")
                monitors.append({
                    "id": monitor.id, "primary": monitor.is_primary,
                    "bounds": list(monitor.bounds.as_tuple()), "work": list(monitor.work_area.as_tuple()),
                    "scale": monitor.scale_factor, "cell": list(grid.cell_size),
                    "origin": list(grid.origin) if grid.origin is not None else None,
                    "size": list(grid.icon_size),
                })
            return monitors

    def move(self, targets: Positions, preset: TransitionPreset,
             progress: Callable[[float], None], stop: Event) -> set[str]:
        self.close_preview()
        validate_preset(preset)
        progress(0.0)
        if stop.is_set():
            raise MovementStopped("Movement stopped")
        if not targets:
            progress(1.0)
            return set()
        instant = (preset["ms"] == 0 and not preset.get("overrides")
                   and preset.get("duration") != "distance")
        with _engine() as rdi:
            request = None if instant else _compile(rdi, targets, preset, self._shader)
            controller = self._get(rdi)
            if stop.is_set():
                raise MovementStopped("Movement stopped")
            if request is None:
                missing = set(controller.set_positions(list(targets.items())))
            else:
                with controller.prepare(*request) as prepared:
                    if stop.is_set():
                        raise MovementStopped("Stopped before starting movement")
                    handle = prepared.start()
                missing = _wait(rdi, handle, progress, stop)
        progress(1.0)
        return missing

    def preview_curve(self, name: str, settings: dict) -> Callable[[float], float]:
        with _engine() as rdi:
            return _curve(rdi, name, settings).eval

    def preview(self, scene: Scene, fraction: float) -> bytes:
        """Only the off-screen scene path is allowed to render preview artwork."""
        if not 0 <= fraction <= 1:
            raise DesktopError("Invalid preview time")
        with _engine() as rdi:
            if self._scene is None or self._scene_key is not scene:
                self.close_preview()
                # Preview labels are fitted separately by Qt, not by Explorer's fixed cell metrics.
                targets = {k: (x, y - 5) for k, (x, y) in scene.targets.items()}
                specs, options = _compile(rdi, targets, dict(scene.preset, labels=False),
                                          self._shader, scene.durations)
                dip = min(256, max(16, round(scene.size / 2)))
                canvas = rdi.Canvas(scene.width, scene.height, dpi_scale=scene.size / dip, icon_size=dip)
                positions = [(k, (x, y - 5)) for k, (x, y) in scene.origins.items()]
                self._scene = self._get(rdi).prepare_scene(canvas, specs, positions, options)
                self._scene_key = scene
                scene.duration = self._scene.duration
            try:
                return self._scene.render_at(fraction * self._scene.duration).pixels
            except (rdi.RustyDesktopError, ValueError, RuntimeError):
                self.close_preview()
                raise
