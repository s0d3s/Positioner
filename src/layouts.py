"""Map saved physical pixel coordinates to the current Windows work areas."""

from typing import Optional

from .domain import AppSettings, IconData, MonitorData, Positions, Snapshot


class PlacementError(ValueError):
    """The requested placement isn't available on the current displays."""


def positions(icons: dict[str, IconData]) -> Positions:
    return {key: (item["x"], item["y"]) for key, item in icons.items()}


def topology(monitors: list[MonitorData]) -> list:
    return sorted((m["id"], tuple(m["bounds"]), m["scale"], m["primary"]) for m in monitors)


def monitor_at(point: tuple, monitors: list[MonitorData]) -> Optional[MonitorData]:
    x, y = point
    for m in monitors:
        l, t, r, b = m["bounds"]
        if l <= x < r and t <= y < b:
            return m
    return None


def primary(monitors: list[MonitorData]) -> MonitorData:
    for m in monitors:
        if m["primary"]:
            return m
    raise PlacementError("No primary display available")


def gather_targets(icons: dict[str, IconData], monitors: list[MonitorData], settings: AppSettings) -> Positions:
    mode = settings["gather"]
    result = {}
    for key, point in positions(icons).items():
        screen = (monitor_at(point, monitors) if mode == "each" else None) or primary(monitors)
        l, t, r, b = screen["work"]
        if mode in ("custom", "window"):
            target = settings["gather_x"], settings["gather_y"]
            if not monitor_at(target, monitors):
                raise ValueError("Gather point is outside the connected displays")
        elif mode == "corner":
            target = l, t
        else:
            target = (l + r) // 2, (t + b) // 2
        result[key] = target
    return result


def _fit(point: tuple[int, int], source: list[int], dest: MonitorData,
         source_size: tuple[int, int] = (0, 0)) -> tuple[int, int]:
    left, top, right, bottom = source
    x, y = point
    l, t, r, b = dest["work"]
    w, h = dest["size"]
    fx = min(1, max(0, (x - left) / max(1, right - left - source_size[0])))
    fy = min(1, max(0, (y - top) / max(1, bottom - top - source_size[1])))
    return l + round(fx * max(0, r - l - w)), t + round(fy * max(0, b - t - h))


def _reserve_cells(targets: Positions, current: Positions, monitors: list[MonitorData]) -> Positions:
    # Reserve before animation so instant restore, preview and verification agree.
    occupied = [p for key, p in current.items() if key not in targets]
    available = {}
    result = {}
    for key, point in targets.items():
        m = monitor_at(point, monitors)
        if not m or m["origin"] is None or min(m["cell"]) <= 0:
            raise PlacementError("No usable grid at a target. Choose Fit or Exact instead.")
        if m["id"] not in available:
            l, t, r, b = m["work"]
            dx, dy = m["cell"]
            ox, oy = m["origin"]
            w, h = m["size"]
            cells = [(x, y) for x in range(l + (ox - l) % dx, r - w + 1, dx)
                     for y in range(t + (oy - t) % dy, b - h + 1, dy)
                     if all(abs(x - a) >= dx or abs(y - c) >= dy for a, c in occupied)]
            available[m["id"]] = cells
        cells = available[m["id"]]
        if not cells:
            raise PlacementError("Not enough free cells on this display")
        x, y = point
        chosen = min(cells, key=lambda p: (x - p[0]) ** 2 + (y - p[1]) ** 2)
        cells.remove(chosen)
        result[key] = chosen
    return result


def plan(row: Snapshot, current: dict[str, IconData], monitors: list[MonitorData], settings: AppSettings) -> Positions:
    saved = positions(row["icons_snapshot"])
    mode = settings["placement"]
    original = row.get("monitor_layout") or monitors
    by_id = {m["id"]: m for m in monitors}
    if mode == "monitor":
        selected = settings.get("monitor")
        if selected not in by_id:
            raise PlacementError("Choose a connected display")
        saved = {k: p for k, p in saved.items() if (monitor_at(p, original) or {}).get("id") == selected}
        if not saved:
            raise PlacementError("No saved icons on this display")
    if mode in ("fit", "primary") and saved:
        rects = [m["work"] for m in original]
        xs, ys = zip(*saved.values())
        extent = [min([min(xs)] + [r[0] for r in rects]), min([min(ys)] + [r[1] for r in rects]),
                  max([max(xs)] + [r[2] for r in rects]), max([max(ys)] + [r[3] for r in rects])]
        remap_all = (mode == "primary" and len(original) > 1) or any(m["id"] not in by_id for m in original)
        for key, point in saved.items():
            source = None if remap_all else monitor_at(point, original)
            if source:
                dest = primary(monitors) if mode == "primary" else by_id[source["id"]]
                w, h = source["size"]
                saved[key] = _fit(point, source["work"], dest, (w, h))
            else:
                saved[key] = _fit(point, extent, primary(monitors))
    if mode == "grid":
        targets = {key: p for key, p in saved.items() if key in current}
        saved.update(_reserve_cells(targets, positions(current), monitors))
    return saved


def normalized(points: list, monitors: Optional[list] = None) -> list:
    if not points:
        return []
    xs, ys = zip(*points)
    if monitors:
        xs += tuple(x for m in monitors for x in m["bounds"][::2])
        ys += tuple(y for m in monitors for y in m["bounds"][1::2])
    left, top = min(xs), min(ys)
    width, height = max(xs) - left, max(ys) - top
    return [((x - left) / width if width else 0.5, (y - top) / height if height else 0.5)
            for x, y in points]
