"""Portable, data-only transition presets. All times are in milliseconds.

Use duration="distance" with speed (pixels/second), minMs and maxMs for
distance-based timing. The axes share any bezier control points [x1,y1,x2,y2],
keyframes [[time,value], ...], interp, spring (damping/stiffness/mass) or
bounce (bounces/decay) settings. An optional envelope uses the same keyframe
format for effect strength, multiplied by intensity. overrides maps opaque icon
IDs to partial motion/effect settings; drawing and tick options are scene-wide.
"""

from array import array

from .domain import TransitionPreset


def _preset(key: str, curve: str, ms: int, effect: str = "none") -> TransitionPreset:
    return {
        "id": key, "name": key.title(), "curve": curve, "curveY": curve,
        "ms": ms, "effect": effect, "intensity": 1.0, "labels": True, "badges": True,
    }


PRESETS = {
    item["id"]: item for item in (
        _preset("instant", "linear", 0),
        _preset("classic", "ease_out", 1000),
        _preset("smooth", "ease_in_out", 650),
        _preset("snappy", "cubic", 350),
        _preset("elastic", "spring", 900),
        _preset("digital", "ease_out", 700, "glitch"),
        _preset("vortex", "ease_in_out", 1200, "particle-vortex"),
        _preset("disintegration", "ease_in_out", 1500, "dust-transfer"),
        _preset("silk", "ease_in_out", 1000, "silk-flow"),
    )
}

_CURVES = ("linear", "ease_in", "ease_out", "ease_in_out", "cubic",
           "spring", "bounce", "bezier", "keyframes")
_CHOICES = {
    "curve": _CURVES,
    "curveY": _CURVES + ("",),
    "effect": ("none", "glitch", "particle-vortex", "dust-transfer", "silk-flow"),
    "duration": ("fixed", "distance"),
    "interp": ("linear", "smoothstep", "step"),
}
_INTEGER_RANGES = {
    "ms": (0, 60000), "minMs": (1, 60000), "maxMs": (1, 60000),
    "bounces": (1, 20), "padding": (0, 128), "tickHz": (1, 240),
    "tolerance": (0, 64),
}
_NUMBER_RANGES = {
    "intensity": (0, 1), "speed": (1, 100000), "damping": (0.01, 10),
    "stiffness": (0.01, 10000), "mass": (0.01, 100), "decay": (0.01, 1),
    "seed": (-65535, 65535),
}
_REQUIRED = frozenset(PRESETS["classic"])
_MOTION = (set(_CHOICES) | set(_INTEGER_RANGES) | set(_NUMBER_RANGES)
           | {"bezier", "keyframes", "envelope"}) - {"tickHz", "tolerance"}
_ALLOWED = _REQUIRED | _MOTION | {"version", "tickHz", "tolerance", "overrides"}


def _number(key, value, low, high, integer=False):
    if (type(value) not in (int, float) or (integer and type(value) is not int)
            or not low <= value <= high):
        kind = "an integer" if integer else "a number"
        raise ValueError(f"{key} must be {kind} between {low} and {high}")


def _text(key, value, limit):
    if (type(value) is not str or len(value) > limit or not value.strip()
            or "\0" in value):
        raise ValueError(f"Invalid {key}")
    value.encode("utf-8")


def _frames(key, frames):
    if type(frames) is not list or not 2 <= len(frames) <= 256:
        raise ValueError(f"{key} requires 2 to 256 [time, value] pairs")
    low, high = (0, 1) if key == "envelope" else (-4, 4)
    # The native curve uses f32 times. Distinct JSON numbers can round to one key.
    times = array("f")
    for pair in frames:
        if type(pair) is not list or len(pair) != 2:
            raise ValueError(f"Expected [time, value] in {key}")
        t, value = pair
        _number(key, t, 0, 1)
        _number(key, value, low, high)
        times.append(t)
        if len(times) > 1 and times[-1] <= times[-2]:
            raise ValueError(f"{key} times must be strictly increasing")
    if frames[0][0] != 0 or frames[-1][0] != 1:
        raise ValueError(f"{key} times must start at 0 and end at 1")


def _validate_settings(settings):
    for key, choices in _CHOICES.items():
        if key in settings and (type(settings[key]) is not str or settings[key] not in choices):
            raise ValueError(f"Unknown {key}")
    for key, bounds in _INTEGER_RANGES.items():
        if key in settings:
            _number(key, settings[key], *bounds, integer=True)
    for key, bounds in _NUMBER_RANGES.items():
        if key in settings:
            _number(key, settings[key], *bounds)
    if settings.get("minMs", 100) > settings.get("maxMs", 3000):
        raise ValueError("minMs cannot exceed maxMs")
    if "bezier" in settings:
        points = settings["bezier"]
        if type(points) is not list or len(points) != 4:
            raise ValueError("bezier requires [x1, y1, x2, y2]")
        for x, y in (points[:2], points[2:]):
            _number("bezier x", x, 0, 1)
            _number("bezier y", y, -4, 4)
    for key in ("keyframes", "envelope"):
        if key in settings:
            _frames(key, settings[key])


def validate_preset(preset: TransitionPreset) -> None:
    """Reject unknown fields and unsafe values before touching the native engine."""
    if type(preset) is not dict or not _REQUIRED <= preset.keys() <= _ALLOWED:
        raise ValueError("Missing or unsupported transition fields")
    if preset.get("version", 1) != 1:
        raise ValueError("Unsupported transition version")
    _text("id", preset["id"], 128)
    _text("name", preset["name"], 128)
    for key in ("labels", "badges"):
        if type(preset[key]) is not bool:
            raise ValueError(f"{key} must be a boolean")
    _validate_settings(preset)
    overrides = preset.get("overrides", {})
    if type(overrides) is not dict or len(overrides) > 4096:
        raise ValueError("Expected overrides keyed by icon ID (maximum 4096)")
    for icon_id, settings in overrides.items():
        _text("icon ID", icon_id, 32768)
        if type(settings) is not dict or not settings.keys() <= _MOTION:
            raise ValueError("Unsupported icon override")
        _validate_settings(preset | settings)
