"""Project the latest desktop and saved layouts into QML's read-only view."""

from datetime import datetime

import version
from src.data_manager import DEFAULTS
from src.desktop import FLAGS, HIDDEN
from src.domain import MonitorData, Positions
from src.layouts import monitor_at, normalized, positions, topology
from src.operations import Operations


def snapshot_displays(saved: Positions, monitors: list[MonitorData], connected: list[MonitorData]) -> list[dict]:
    if not monitors:
        return []
    current = {m["id"] for m in connected}
    points: dict[str, list] = {m["id"]: [] for m in monitors}
    for x, y in saved.values():
        screen = monitor_at((x, y), monitors)
        if screen:
            left, top, right, bottom = screen["bounds"]
            points[screen["id"]].append([(x - left) / (right - left), (y - top) / (bottom - top)])
    return [
        {"bounds": m["bounds"], "primary": m["primary"], "scale": m["scale"], "cell": m["cell"],
         "missing": bool(current) and m["id"] not in current, "points": points[m["id"]]}
        for m in monitors
    ]


def view_state(ops: Operations) -> dict:
    store = ops.store
    layouts = []
    by_id = {}
    signature = topology(ops.monitors)
    for row in store.layouts:
        saved = positions(row["icons_snapshot"])
        monitors = row.get("monitor_layout", [])
        layout = {
            "id": row["snapshot_hash"], "name": row["snapshot_name"],
            "count": len(saved), "monitors": len(monitors),
            "displays": snapshot_displays(saved, monitors, ops.monitors),
            "date": datetime.fromtimestamp(row["snapshot_date"] / 1000).strftime("%Y-%m-%d %H:%M"),
            "preset": row.get("preset_override") or store.settings["preset"],
            "override": row.get("preset_override", ""),
            "points": [list(point) for point in normalized(list(saved.values()), monitors)],
            "active": ops.matches(row),
            "mismatch": bool(monitors and topology(monitors) != signature),
            "automatic": row.get("automatic", False),
        }
        layouts.append(layout)
        by_id[layout["id"]] = layout
    colors = [store.settings[f"{num}_slot_main_color"] for num in ("first", "second", "third")]
    slots = []
    for index, key in enumerate(store.slots):
        layout = by_id.get(key, {})
        slots.append({"id": layout.get("id", ""), "name": layout.get("name", "Empty"),
                      "active": layout.get("active", False), "count": layout.get("count", 0),
                      "color": colors[index % len(colors)], "points": layout.get("points", []),
                      "override": layout.get("override", "")})
    return {
        "version": version.version, "layouts": layouts, "slots": slots,
        "settings": {key: store.settings[key] for key in DEFAULTS},
        "presets": list(store.presets.values()), "monitors": ops.monitors,
        "flags": [{"title": title, "mask": mask, "active": bool(ops.flags & mask)} for mask, title in FLAGS],
        "hidden": bool(ops.flags & HIDDEN), "recovery": bool(store.recovery),
        "undo": bool(store.undo and not store.recovery),
    }
