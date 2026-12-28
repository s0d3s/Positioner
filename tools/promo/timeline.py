"""Native fixed-clock artwork scenes. No controller or user assets."""

import json
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF

from src.desktop import RustDesktop
from src.transitions import PRESETS
from .art import CAPTURES, NAMES, icon, load, text, wallpaper
from .native import NativeScene

GALLERY = {
    "disintegration": (0.20, "Watch each icon dissolve into particles and reassemble in place."),
    "silk": (0.50, "Follow the ribbons of color from one position to the next."),
    "vortex": (0.45, "Send icons spinning through a swirling cloud of particles."),
    "digital": (0.35, "Break the image into shifting bands of color."),
    "smooth": (0.50, "See the same move without a shader."),
}
FEATURED = next(iter(GALLERY))
SLOTS = {"work": FEATURED, "focus": "silk", "play": "vortex"}
SHUFFLES = ("shuffle", "scatter", "mix")
FPS = 60
LAYOUTS = {
    "work": [(8 + i//6*9, 10 + i%6*14) for i in range(12)],
    "focus": [(86 + i//6*9, 10 + i%6*14) for i in range(12)],
    "play": [(22.5 + i%6*11, 10 + i//6*16) for i in range(12)],
    "hide": [(50, 52)] * 12,
    "shuffle": [(11, 14), (34, 17), (18, 71), (45, 29), (92, 65), (62, 13),
                (10, 45), (25, 32), (79, 23), (92, 41), (16, 86), (68, 31)],
    "scatter": [(88, 13), (15, 52), (54, 14), (10, 26), (39, 28), (90, 82),
                (72, 27), (13, 78), (26, 12), (56, 31), (91, 51), (22, 34)],
    "mix": [(29, 27), (84, 19), (11, 40), (61, 26), (16, 10), (22, 67),
            (90, 72), (45, 13), (10, 83), (75, 10), (90, 39), (14, 55)],
    "laptop": [(35+i//4*10, 26+i%4*15) for i in range(12)],
    "dual": [(12+i//6*50+i%2*10, 25+i%3*16) for i in range(12)],
}
STUDIES = {
    "desktop": (LAYOUTS["shuffle"], LAYOUTS["work"], 64),
    "closeup": ([(21, 50)], [(79, 50)], 192),
    "showcase": ([(13, 23), (27, 50), (18, 77), (44, 23), (52, 50), (41, 77)],
                 [(54, 23), (48, 50), (61, 77), (84, 23), (78, 50), (88, 77)], 96),
}
ROUTES = {f"{a}-{b}": (a, b, "smooth" if "hide" in (a, b) else SLOTS[b])
          for a in (*SHUFFLES, *SLOTS, "hide") for b in (*SLOTS, "hide")
          if a != b and not (a in SHUFFLES and b == "hide")}


def load_stories() -> dict:
    stories = json.loads(Path(__file__).with_name("scenes.json").read_text(encoding="utf-8"))
    for story in stories.values():
        for move in story.get("moves", []):
            if move[2] == "slot":
                move[2] = SLOTS[move[1]]
    return stories


STORIES = load_stories()


def motion_data() -> dict:
    curve = RustDesktop().preview_curve(PRESETS["smooth"]["curve"], PRESETS["smooth"])
    presets = {key: dict(name=PRESETS[key]["name"], ms=PRESETS[key]["ms"], preview=preview,
                         description=description) for key, (preview, description) in GALLERY.items()}
    return dict(presets=presets, featured=FEATURED, shuffles=list(SHUFFLES), layouts=LAYOUTS, names=NAMES, fps=FPS,
                smooth=[round(curve(i/120), 6) for i in range(121)],
                routes={key: preset for key, (_, _, preset) in ROUTES.items()})


def check_story(story: dict) -> None:
    end = 0
    if "shots" in story:
        if story["shots"][0][0] != 0:
            raise ValueError("First shot must start at zero")
        for at, shot in story["shots"]:
            if at < end or at >= story["duration"] or not (CAPTURES / f"{shot}.png").is_file():
                raise ValueError(f"Invalid shot: {shot} at {at}")
            end = at
        return
    last = story["start"]
    if last not in LAYOUTS:
        raise ValueError(f"Unknown initial layout: {last}")
    for at, layout, preset in story["moves"]:
        if at < end or layout not in LAYOUTS or preset not in GALLERY:
            raise ValueError(f"Invalid timeline event: {at} {layout} {preset}")
        end = at + PRESETS[preset]["ms"]/1000
        last = layout
    if last != story["start"] or end > story["duration"]:
        raise ValueError("Timeline must finish at the initial layout")


def mix(a, b, f):
    return a + (b-a)*f


class Renderer:
    def __init__(self, palette, engine, warp):
        self.palette = palette
        self.engine = engine
        self.warp = warp
        self.background = wallpaper(2560, 1440, palette)
        self.small = wallpaper(1280, 720, palette)
        self.icons = [icon(i, palette["colors"]) for i in range(len(NAMES))]
        self.last = None

    def scene(self, start, end, size, preset, width=1280):
        return NativeScene(self.engine, self.icons, start, end, preset, size,
                           width, width*9//16, self.warp)

    def frame(self, name: str, seconds: float) -> QImage:
        image = (self.background if name == "hero" else self.small).copy()
        with QPainter(image) as p:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            p.scale(image.width()/1920, image.height()/1080)
            if "shots" in STORIES[name]:
                shots = STORIES[name]["shots"]
                index = max(i for i, (at, _) in enumerate(shots) if seconds >= at)
                at, shot = shots[index]
                blend = min(1, (seconds-at)*5)
                for key, opacity in ((shots[index-1][1], 1-blend), (shot, blend)):
                    photo = load(CAPTURES / f"{key}.png")
                    scale = min(1480/photo.width(), 920/photo.height(), 2)
                    w, h = photo.width()*scale, photo.height()*scale
                    if key == "compact":
                        w, h = w*0.77, h*0.77
                    p.setOpacity(opacity)
                    p.drawImage(QRectF(960-w/2, 503-h/2, w, h), photo)
                p.setOpacity(1)
                caption = {"studio": "Edit curves   /   Scrub the preview", "compact": "Quick panel   /   Compact mode",
                           "presets": "Custom presets   /   Import & export",
                           "features": "Desktop features   /   Experimental settings"}[name]
            else:
                caption = self.desktop(p, name, seconds)
            text(p, QRectF(0, 978, 1920, 84), caption, 38, self.palette["text"], "Segoe UI Semibold", True)
        return image

    def desktop(self, p, name, seconds):
        story = STORIES[name]
        src = dst = story["start"]
        start = 0
        key = "smooth"
        for at, layout, preset in story["moves"]:
            if seconds < at:
                break
            src, dst, key, start = dst, layout, preset, at
        width = p.device().width()
        stage = (name, src, dst, key)
        if self.last != stage:
            self.active = self.scene(LAYOUTS[src], LAYOUTS[dst], round(width*0.05), PRESETS[key], width)
            self.last = stage
            self.last_time = None
        local = min(seconds-start, self.active.duration) if src != dst else 0
        if local != self.last_time:
            self.layer = self.active.sample(local)
            self.last_time = local
        if name in ("displays", "reconnect"):
            p.setBrush(QColor("#a0041321"))
            p.setPen(QPen(QColor(self.palette["accent"]), 5))
            for x in ([65, 1025] if dst == "dual" else [490]):
                p.drawRoundedRect(QRectF(x, 140, 830, 710), 36, 36)
                p.drawLine(x+290, 901, x+540, 901)
        if dst != "hide" or local < self.active.duration:
            p.save()
            p.resetTransform()
            p.drawImage(0, 0, self.layer)
            p.restore()
        if name in ("displays", "reconnect"):
            return ("Reconnect   /   Restore automatically" if name == "reconnect" else
                    "One laptop   /   Two displays")
        if name == "cli":
            return "> Positioner.exe --restore-slot 0 --restore-transition smooth --exit"
        if name == "recovery":
            return "Restore Play" if dst == "play" else "Undo   /   Back to Work"
        enter, leave = story.get("panel", (0, story["duration"]))
        if enter <= seconds < leave:
            panel = "panel" if dst == "shuffle" else dst
            p.setOpacity(min(1, (seconds-enter)*4, (leave-seconds)*4) if "panel" in story else 1)
            p.drawImage(QRectF(550, 440, 1040, 434), load(CAPTURES / f"{panel}.png"))
            pointer = (1660, 890)
            previous = story["start"]
            for at, layout, _ in story["moves"]:
                if layout == "shuffle":
                    continue
                target = {"work": (720, 652), "focus": (1020, 652), "play": (1310, 652),
                          "hide": (1280, 490)}["hide" if previous == "hide" else layout]
                previous = layout
                f = min(1, max(0, (seconds-at+0.48)/0.48))
                pointer = tuple(mix(a, b, f*f*(3-2*f)) for a, b in zip(pointer, target))
            p.save()
            p.translate(*pointer)
            if start and seconds-start < 0.28 and dst != "shuffle":
                p.setPen(QPen(QColor(self.palette["accent"]), 5))
                r = (seconds-start)*185
                p.drawEllipse(QPointF(), r, r)
            p.setPen(QPen(QColor("#041321"), 3))
            p.setBrush(Qt.white)
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in
                                     [(0, 0), (1, 42), (11, 32), (20, 49), (28, 45), (19, 28), (35, 28)]]))
            p.restore()
            p.setOpacity(1)
        return {"work": "Work   /   Everything in place", "focus": "Focus   /   Room to think",
                "play": "Play   /   Switch layouts", "hide": "Gather   /   Hide icons",
                "shuffle": "Windows moved your icons?"}[dst]
