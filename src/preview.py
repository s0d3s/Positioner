"""Stable, read-only preview geometry. Desktop coordinates are physical pixels."""

from dataclasses import dataclass
from math import ceil, cos, dist, floor, isfinite, pi, sin, sqrt
from typing import Callable

from .domain import IconData, MonitorData, Positions, TransitionPreset
from .layouts import monitor_at, positions
from .transitions import validate_preset


BUDGETS = {"performance": 500_000, "balanced": 1_500_000, "high": 4_000_000, "export": 8_000_000}


@dataclass(frozen=True)
class Viewport:
    width: int = 640
    height: int = 360
    dpr: float = 1
    zoom: float = 1
    mode: str = "fit"
    monitor: str = ""
    pattern: str = "slide"
    detail: str = "auto"
    quality: str = "balanced"

    def __post_init__(self):
        if not all(isfinite(v) and v > 0 for v in (self.width, self.height, self.dpr, self.zoom)):
            raise ValueError("Invalid preview dimensions")
        if self.quality not in BUDGETS or self.mode not in ("fit", "desktop", "showcase"):
            raise ValueError("Unknown preview mode or quality")
        if self.detail not in ("auto", "icons", "full", "schematic"):
            raise ValueError("Unknown preview detail")


@dataclass
class Scene:
    width: int
    height: int
    size: int
    origins: Positions
    targets: Positions
    missing: Positions
    names: dict
    monitors: list
    preset: TransitionPreset
    detail: str
    durations: dict
    curves: dict
    duration: float

    def sample(self, fraction: float) -> dict:
        result = {}
        for key, start in self.origins.items():
            t = min(1, fraction * self.duration / self.durations[key])
            result[key] = tuple(round(a + curve(t) * (b - a))
                                for a, b, curve in zip(start, self.targets[key], self.curves[key]))
        return result


def _showcase(keys: list, pattern: str) -> tuple:
    if not keys:
        raise ValueError("Showcase needs at least one available icon")
    origins, targets = {}, {}
    for index, key in enumerate(keys[:12]):
        x, y = index % 4 * 116, index // 4 * 124
        angle = 2 * pi * index / min(12, len(keys))
        origins[key] = (x, y)
        if pattern == "slide":
            target = x + 240, y
        elif pattern == "gather":
            target = 260, 124
        elif pattern == "cross":
            target = 580 - x, 248 - y
        elif pattern == "wave":
            target = x + 125, y + round(76 * sin(index % 4 * pi / 2))
        elif pattern in ("circle", "spiral"):
            radius = 240 if pattern == "circle" else 90 + index * 21
            target = 280 + round(radius * cos(angle)), 124 + round(radius * sin(angle))
        else:
            raise ValueError("Unknown showcase pattern")
        targets[key] = target
    return origins, targets


def _seconds(settings: dict, start: tuple, end: tuple) -> float:
    if settings.get("duration") != "distance":
        return max(1, settings["ms"]) / 1000
    seconds = dist(start, end) / settings.get("speed", 1500)
    return min(settings.get("maxMs", 3000) / 1000, max(settings.get("minMs", 100) / 1000, seconds))


def _extent(curve: Callable, settings: dict, name: str) -> tuple:
    if name == "keyframes":
        values = [v for _, v in settings.get("keyframes", [])]
    elif name in ("spring", "bounce", "bezier"):
        values = [curve(i / 512) for i in range(513)]
    else:
        values = []
    return min([0, *values]), max([1, *values])


def _resolution(span_x: float, span_y: float, gutter: int, edge: int, view: Viewport) -> tuple:
    # Fit a uniform transform and its unscaled shader border into the quality budget.
    budget = BUDGETS[view.quality]
    border = 2 * gutter + 1
    half = border * (span_x + span_y) / 2
    area = span_x * span_y
    limit = (sqrt(half * half + area * (budget - border * border)) - half) / area
    limit = min(limit, (8192 - border) / max(span_x, span_y), 512 / edge)
    fit = min(view.width / span_x, view.height / span_y)
    scale = limit if view.quality == "export" else min(limit, max(fit * view.dpr, 32 / edge))
    return scale, ceil(span_x * scale) + 2 * gutter, ceil(span_y * scale) + 2 * gutter


def build_scene(icons: dict[str, IconData], saved: dict[str, IconData], planned: Positions,
                monitors: list[MonitorData], preset: TransitionPreset,
                view: Viewport, curve_factory: Callable) -> Scene:
    validate_preset(preset)
    current = positions(icons)
    displays = []
    if view.mode == "showcase":
        origins, destinations = _showcase(sorted(current), view.pattern)
    else:
        destinations = planned.copy()
        if view.mode == "desktop":
            displays = [m for m in monitors if not view.monitor or m["id"] == view.monitor]
            if view.monitor and not displays:
                raise ValueError("The selected display is not connected")
            if view.monitor:
                destinations = {k: p for k, p in planned.items() if monitor_at(p, displays)}
        origins = {k: current[k] for k in destinations if k in current}
    if not destinations and not displays:
        raise ValueError("There are no icons in this layout")

    # The engine has one artwork scale per canvas. Use the smaller cell on mixed-DPI layouts.
    relevant = {m["id"] for p in (*origins.values(), *destinations.values())
                if (m := monitor_at(p, monitors))}
    sizes = [min(m["size"]) for m in monitors if m["id"] in relevant and m.get("size")]
    edge = 48 if view.mode == "showcase" else max(16, min(sizes, default=48))
    names, durations, curves = {}, {}, {}
    axes = {}
    xs, ys = [], []
    padding = 0
    for key, end in destinations.items():
        names[key] = (icons.get(key) or saved[key]).get("display_name", key)
        start = origins.get(key, end)
        settings = preset | preset.get("overrides", {}).get(key, {})
        if settings["effect"] != "none":
            padding = max(padding, settings.get("padding", 16))
        if key in origins:
            durations[key] = _seconds(settings, start, end)
        pair = []
        for a, b, axis, bounds in zip(start, end, ("curve", "curveY"), (xs, ys)):
            name = settings[axis] or settings["curve"]
            cache_key = (name, key if key in preset.get("overrides", {}) else None)
            if cache_key not in axes:
                curve = curve_factory(name, settings)
                axes[cache_key] = curve, _extent(curve, settings, name)
            curve, limits = axes[cache_key]
            pair.append(curve)
            bounds.extend(a + (b - a) * v for v in limits)
        curves[key] = pair

    # Frame the whole motion once, including overshoot, not just the current frame.
    margin = edge * 0.2
    if xs:
        xs.extend([min(xs) - edge * 0.5, max(xs) + edge * 1.5])
        ys.append(max(ys) + edge * 1.65)
    for monitor in displays:
        xs.extend(monitor["bounds"][::2])
        ys.extend(monitor["bounds"][1::2])
    left, top = min(xs) - margin, min(ys) - margin
    span_x, span_y = max(xs) - left + margin, max(ys) - top + margin
    gutter = padding + 6
    scale, width, height = _resolution(span_x, span_y, gutter, edge, view)
    size = max(1, floor(edge * scale))
    displayed = size * min(view.width / width, view.height / height) * view.zoom
    detail = view.detail
    if detail == "auto":
        detail = "schematic" if displayed < 10 else "icons" if displayed < 40 else "full"
    # Native artwork has a 16-pixel floor. Never inflate it over adjacent icons.
    if size < 16:
        detail = "schematic"
    if detail == "schematic":
        marker = max(1, min(size, round(7 / min(view.width / width, view.height / height))))
        inset = (size - marker) // 2
        size = marker
    else:
        inset = 0

    def pixel(point, offset=inset):
        return (round((point[0] - left) * scale) + gutter + offset,
                round((point[1] - top) * scale) + gutter + offset)

    outlines = [(pixel(m["bounds"][:2], 0), pixel(m["bounds"][2:], 0)) for m in displays]
    labels = preset["labels"] and detail == "full"
    badges = preset["badges"] and (view.detail != "auto" or displayed >= 24)
    return Scene(width, height, size, {k: pixel(p) for k, p in origins.items()},
                 {k: pixel(destinations[k]) for k in origins},
                 {k: pixel(p) for k, p in destinations.items() if k not in origins},
                 names, outlines, {**preset, "labels": labels, "badges": badges}, detail, durations, curves,
                 max(durations.values(), default=max(1, preset["ms"]) / 1000))
