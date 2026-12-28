"""Encode deterministic frames and verify the actual delivery files."""

import hashlib
import json
import re
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter

from src.transitions import PRESETS
from .art import CARDS, CAPTURES, MEDIA, ROOT, canvas, load, save, text
from .native import REVISION
from .timeline import FEATURED, FPS, GALLERY, LAYOUTS, ROUTES, SHUFFLES, STORIES, STUDIES, Renderer, check_story

MOTION = ("restore", "layout-switch", "hide-show", "displays", "studio")
TOUR = ("panel", "compact", "layouts", "transitions", "curves", "advanced",
        "files", "displays", "recovery", "flags", "settings")
README = MEDIA / "readme"
SOCIAL = ROOT / "social"
FRAMES = MEDIA / "frames"
SAMPLES = (0, 0.1, 0.25, 0.5, 0.75, 0.9, 1)
PROFILES = {"lite": (640, 360, 30, 21), "balanced": (854, 480, 60, 20)}


def desktop_scale(width, height):
    # The artwork is full-range sRGB. Convert the matrix and levels, not just the MP4 tags.
    return (f"scale={width}:{height}:flags=lanczos+accurate_rnd:in_range=pc:"
            "out_range=tv:out_color_matrix=bt709,format=yuv420p,"
            "setparams=range=limited:color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709")


def encode(*args) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)


@contextmanager
def master(name: str, width: int, height: int):
    path = ROOT / "masters" / f"{name}.mkv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra",
        "-s", f"{width}x{height}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264rgb",
        "-preset", "ultrafast", "-crf", "0", str(path)
    ], stdin=subprocess.PIPE) as process:
        assert process.stdin is not None
        def write(image):
            if (image.width(), image.height()) != (width, height):
                raise ValueError(f"Wrong frame dimensions for {name}")
            process.stdin.write(image.constBits())

        yield path, write
        process.stdin.close()
        if process.wait():
            raise RuntimeError(f"FFmpeg failed on {name}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def delivery(source, output, width):
    # Particle-heavy stories need more compression than the short comparison clips.
    quality = {"hero.mp4": "19", "layout-switch.mp4": "18"}.get(output.name, "16")
    encode("-i", source, "-vf", f"scale={width}:-2:flags=lanczos", "-an", "-c:v", "libx264",
           "-crf", quality, "-preset", "fast", "-g", "60", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", output)
    return fidelity(source, output, width)


def fidelity(source, output, width):
    return compare_frames(source, output, f"scale={width}:-2:flags=lanczos,format=yuv420p", FPS)


def compare_frames(source, output, filters, rate):
    # MKV timestamps have millisecond precision. Compare frame i to frame i, not to its previous PTS.
    score = subprocess.run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", source, "-i", output, "-filter_complex",
        f"[0:v]{filters},settb=1/{rate},setpts=N[ref];"
        f"[1:v]settb=1/{rate},setpts=N[out];[out][ref]ssim", "-f", "null", "-"
    ], stderr=subprocess.PIPE, check=True, text=True).stderr
    match = re.search(r"All:([0-9.]+)", score)
    if not match or float(match[1]) < 0.98:
        raise ValueError(f"Delivery fidelity check failed: {output}: {score[-400:]}")
    return float(match[1])


def web_clips(name, source, duration):
    scores = {}
    for profile, (width, height, rate, crf) in PROFILES.items():
        output = MEDIA / f"{name}-{profile}.mp4"
        # The reference studies include an extra endpoint for scrubbing, not playback.
        scale = (desktop_scale(width, height) if name in ROUTES else
                 f"scale={width}:{height}:flags=lanczos,format=yuv420p")
        filters = f"fps={rate}:round=up,trim=end_frame={round(duration*rate)},{scale}"
        encode("-i", source, "-vf", filters, "-an", "-c:v", "libx264", "-preset", "fast",
               "-crf", str(crf), "-g", str(rate//2), "-movflags", "+faststart", output)
        scores[output.name] = compare_frames(source, output, filters, rate)
    return scores


def clip_manifest(scores):
    clips = {}
    for filename in scores:
        name, _, profile = Path(filename).stem.rpartition("-")
        if profile in PROFILES:
            path = MEDIA / filename
            clips.setdefault(name, {})[profile] = {
                "url": f"media/{filename}?v={digest(path)[:16]}", "bytes": path.stat().st_size,
            }
    return clips


def animate(path: Path, *inputs, filters: str) -> None:
    README.mkdir(parents=True, exist_ok=True)
    encode(*inputs, "-filter_complex", filters, "-an", "-loop", "0", "-c:v", "libwebp_anim",
           "-quality", "73", "-compression_level", "4", path)


def render(renderer: Renderer, name: str, target: str = "all") -> dict:
    print(f"Rendering {name}", flush=True)
    MEDIA.mkdir(parents=True, exist_ok=True)
    check_story(STORIES[name])
    size = (2560, 1440) if name == "hero" else (1280, 720)
    if name == "hero":
        at, _, key = STORIES[name]["moves"][0]
        poster = round((at + PRESETS[key]["ms"]/1000 * GALLERY[key][0])*FPS)
    with master(name, *size) as (source, write):
        for index in range(STORIES[name]["duration"]*FPS):
            image = renderer.frame(name, index/FPS)
            write(image)
            if name == "hero" and index == poster:
                save(image.scaledToWidth(1920, Qt.SmoothTransformation), MEDIA / "poster.webp")
    scores = {}
    if target != "readme":
        output = MEDIA / f"{name}.mp4"
        scores[output.name] = delivery(source, output, 1920 if name == "hero" else 1280)
        scores.update(web_clips(name, source, STORIES[name]["duration"]))
        if name == "hero":
            encode("-i", source, "-vf", "scale=1920:1080:flags=lanczos", "-an", "-c:v", "libvpx-vp9", "-b:v", "0",
                   "-crf", "34", "-pix_fmt", "yuv420p", "-row-mt", "1", "-speed", "5", MEDIA / "hero.webm")
            scores["hero.webm"] = fidelity(source, MEDIA / "hero.webm", 1920)
            if target == "all":
                SOCIAL.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(output, SOCIAL / "hero.mp4")
    if target != "website" and (name == "hero" or name in MOTION):
        filters = "fps=30,scale=960:540" if name == "hero" else "fps=24,scale=576:324"
        animate(README / f"{name}.webp", "-i", source, filters=filters)
    return scores


def sheets(name, scene, composite=None):
    """Six frames per lossless sheet. Endpoints are inclusive, even for non-second durations."""
    count = round(scene.duration*FPS)
    w, h = scene.width, scene.height
    FRAMES.mkdir(parents=True, exist_ok=True)
    for index in range(count+1):
        if index % 6 == 0:
            sheet = canvas(w*3, h*2)
        frame = scene.sample(min(index/FPS, scene.duration))
        if composite is not None:
            image = composite.copy()
            with QPainter(image) as p:
                p.drawImage(0, 0, frame)
            frame = image
        with QPainter(sheet) as p:
            p.drawImage(index%3*w, index%6//3*h, frame)
        if index%6 == 5 or index == count:
            path = FRAMES / f"{name}-{index//6}.webp"
            # Re-encoding lossless WebP dominates repeat builds. Reuse only identical decoded pixels.
            existing = QImage(str(path)).convertToFormat(sheet.format()) if path.is_file() else None
            if existing != sheet and not sheet.save(str(path), "WEBP", 100):
                raise RuntimeError(f"Could not write native sheet: {path}")
        yield frame


def verify_master(source, expected, width, height):
    selection = "+".join(f"eq(n\\,{i})" for i in expected)
    decoded = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", source, "-vf", f"select={selection}", "-fps_mode", "passthrough",
        "-f", "rawvideo", "-pix_fmt", "bgra", "-"
    ])
    stride = width*height*4
    if len(decoded) != len(expected)*stride:
        raise ValueError(f"Missing reference frames in {source}")
    for j, (index, reference) in enumerate(expected.items()):
        if decoded[j*stride:(j+1)*stride] != reference:
            raise ValueError(f"Native master mismatch in {source} at frame {index}")


def gallery(renderer, target, scores):
    report = {"revision": REVISION, "driver": "warp" if renderer.warp else "hardware", "scores": scores}
    for study, geometry in STUDIES.items():
        for key in GALLERY:
            name = f"{study}-{key}"
            print(f"Native study: {name}", flush=True)
            preset = PRESETS[key]
            scene = renderer.scene(*geometry, preset)
            if preset["effect"] != "none":
                plain = renderer.scene(*geometry, dict(preset, effect="none"))
                if scene.sample(scene.duration/2) == plain.sample(scene.duration/2):
                    raise ValueError(f"Native shader did not change pixels: {name}")
            checks = {round(f*scene.duration*FPS) for f in SAMPLES}
            preview = round(GALLERY[key][0]*scene.duration*FPS)
            expected = {}
            with master(name, 1280, 720) as (source, write):
                for i, frame in enumerate(sheets(name, scene, renderer.small)):
                    if study == "closeup" and key == FEATURED and i == preview:
                        save(frame, MEDIA / "featured.webp")
                    if i in checks:
                        expected[i] = bytes(frame.constBits())
                    write(frame)
            verify_master(source, expected, 1280, 720)
            output = MEDIA / f"{name}.mp4"
            scores[output.name] = delivery(source, output, 1280)
            if target != "readme":
                scores.update(web_clips(name, source, scene.duration))
            for i, raw in expected.items():
                sheet = QImage(str(FRAMES / f"{name}-{i//6}.webp"))
                tile = sheet.copy(i%3*1280, i%6//3*720, 1280, 720).convertToFormat(QImage.Format_ARGB32)
                if bytes(tile.constBits()) != raw:
                    raise ValueError(f"Browser sheet mismatch: {name} at frame {i}")
    if target != "readme":
        background = renderer.background.scaled(960, 540, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        # A paused, single-frame video takes the same browser color path as the route clips.
        with master("desktop-still", 960, 540) as (source, write):
            write(background)
        still = MEDIA / "desktop-still.mp4"
        filters = desktop_scale(*PROFILES["balanced"][:2])
        encode("-i", source, "-vf", filters, "-frames:v", "1", "-c:v", "libx264",
               "-preset", "fast", "-crf", "18", "-movflags", "+faststart", still)
        scores[still.name] = compare_frames(source, still, filters, FPS)
        for route, (a, b, key) in ROUTES.items():
            scene = renderer.scene(LAYOUTS[a], LAYOUTS[b], 48, PRESETS[key], 960)
            with master(route, 960, 540) as (source, write):
                for i in range(round(scene.duration*FPS)+1):
                    image = background.copy()
                    with QPainter(image) as painter:
                        painter.drawImage(0, 0, scene.sample(min(i/FPS, scene.duration)))
                    write(image)
            scores.update(web_clips(route, source, scene.duration))
    if target != "website":
        montage()
    report["files"] = {path.relative_to(MEDIA).as_posix(): digest(path)
                       for path in [*(p for study in STUDIES for p in FRAMES.glob(f"{study}-*.webp")),
                                    *(MEDIA / name for name in scores)]}
    (MEDIA / "native.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def montage() -> None:
    effects = [key for key in GALLERY if PRESETS[key]["effect"] != "none"]
    inputs = [arg for name in effects for arg in ("-i", MEDIA / f"closeup-{name}.mp4")]
    animate(README / "featured.webp", "-i", MEDIA / f"closeup-{FEATURED}.mp4",
            filters="fps=30,scale=640:360,tpad=stop_mode=clone:stop_duration=1,trim=duration=2")
    filters = "".join(f"[{i}:v]fps=30,scale=480:270,tpad=stop_mode=clone:stop_duration=2,"
                      f"trim=duration=2[v{i}];" for i in range(4))
    filters += "[v0][v1][v2][v3]xstack=inputs=4:layout=0_0|480_0|0_270|480_270"
    animate(README / "gallery.webp", *inputs, filters=filters)


def check_video(path: Path, w: int, h: int, seconds: float, fps: int = FPS) -> None:
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=width,height,nb_read_frames,color_range,color_space,color_primaries,color_transfer:format=duration",
        "-of", "json", path
    ])
    info = json.loads(result)
    stream = info["streams"][0]
    if ((stream["width"], stream["height"]) != (w, h)
            or abs(float(info["format"]["duration"])-seconds) > 0.05
            or int(stream["nb_read_frames"]) != round(fps*seconds)):
        raise ValueError(f"Wrong video dimensions or timing: {path}: {info}")
    if path.stem == "desktop-still" or path.stem.rpartition("-")[0] in ROUTES:
        tags = tuple(stream.get(k) for k in ("color_range", "color_space", "color_primaries", "color_transfer"))
        if tags != ("tv", "bt709", "bt709", "iec61966-2-1"):
            raise ValueError(f"Incorrect desktop color space: {path}: {tags}")
        if path.stem == "desktop-still":
            return
    samples = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-vf", "fps=4,scale=48:27",
                                       "-f", "rawvideo", "-pix_fmt", "gray", "-"])
    frames = {samples[i:i+1296] for i in range(0, len(samples), 1296)}
    if len(frames) < 2 or any(max(frame)-min(frame) < 15 for frame in frames):
        raise ValueError(f"Blank or frozen clip: {path}")


def check_image(path: Path, dimensions=None, seconds=0) -> None:
    reader = QImageReader(str(path))
    first = reader.read()
    if first.isNull() or (dimensions and (first.width(), first.height()) != dimensions):
        raise ValueError(f"Invalid dimensions or unreadable image: {path}")
    thumb = first.scaled(64, 48)
    if len({thumb.pixel(x, y) for x in range(64) for y in range(48)
            if thumb.pixelColor(x, y).alpha() > 0}) < 10:
        raise ValueError(f"Blank artwork: {path}")
    if seconds:
        ms = reader.nextImageDelay()
        if reader.imageCount() < 2:
            raise ValueError(f"Missing animation: {path}")
        while reader.canRead():
            if reader.read().isNull():
                raise ValueError(f"Broken animation: {path}")
            ms += reader.nextImageDelay()
        if abs(ms-seconds*1000) > 100:
            raise ValueError(f"Unexpected duration of {path}: {ms} ms")


def budget(path: Path, kb: int) -> None:
    if path.stat().st_size > kb*1000:
        raise ValueError(f"{path} exceeds {kb} KB")


def validate(target: str) -> None:
    for report in CAPTURES.glob("*/diagnostics.json"):
        if json.loads(report.read_text())["errors"]:
            raise ValueError(f"Capture errors: {report}")
    if json.loads((CAPTURES / "errors.json").read_text()):
        raise ValueError("QML warnings during capture")
    for story in STORIES.values():
        check_story(story)
    for key in TOUR:
        path = MEDIA / f"{key}.webp"
        check_image(path)
        budget(path, 500)
    for i in range(12):
        check_image(MEDIA / f"icon-{i}.png", (144, 144))
    report = json.loads((MEDIA / "native.json").read_text(encoding="utf-8"))
    if report["revision"] != REVISION:
        raise ValueError("Stale native engine revision")
    def verified(path):
        if report["files"][path.relative_to(MEDIA).as_posix()] != digest(path):
            raise ValueError(f"Changed native media: {path}")
        if path.suffix in (".webm", ".mp4") and report["scores"][path.name] < 0.98:
            raise ValueError(f"Insufficient fidelity: {path}")

    sequences = {f"{study}-{key}": key for study in STUDIES for key in GALLERY}
    for name, key in sequences.items():
        clip = MEDIA / f"{name}.mp4"
        verified(clip)
        check_video(clip, 1280, 720, PRESETS[key]["ms"]/1000+1/FPS)
        budget(clip, 5000)
    for name, key in sequences.items():
        for i in range(round(PRESETS[key]["ms"]*FPS/1000)//6+1):
            verified(FRAMES / f"{name}-{i}.webp")
    data = (MEDIA / "motion.js").read_text(encoding="utf-8")
    manifest = json.loads(data.removeprefix("const motion = ").removesuffix(";\n"))
    if (not manifest["native"] or list(manifest["presets"]) != list(GALLERY)
            or manifest["featured"] != FEATURED or manifest["shuffles"] != list(SHUFFLES)
            or manifest["layouts"] != {name: list(map(list, points)) for name, points in LAYOUTS.items()}
            or manifest["routes"] != {key: preset for key, (_, _, preset) in ROUTES.items()}):
        raise ValueError("Stale demo layouts, preset metadata or native clip declaration")
    check_image(MEDIA / "featured.webp", (1280, 720))
    budget(MEDIA / "featured.webp", 150)
    if target != "website":
        check_image(README / "featured.webp", (640, 360), 2)
        budget(README / "featured.webp", 1500)
        check_image(README / "banner.webp", CARDS["banner"])
        budget(README / "banner.webp", 500)
        for name in ("hero", *MOTION, "gallery"):
            path = README / f"{name}.webp"
            size = (960, 540) if name in ("hero", "gallery") else (576, 324)
            check_image(path, size, 2 if name == "gallery" else STORIES[name]["duration"])
            budget(path, 5000 if name == "hero" else 1500)
    if target != "readme":
        still = MEDIA / "desktop-still.mp4"
        verified(still)
        check_video(still, *PROFILES["balanced"][:2], 1/FPS)
        budget(still, 25)
        sequences.update({name: spec[2] for name, spec in ROUTES.items()})
        durations = {name: PRESETS[key]["ms"]/1000 for name, key in sequences.items()}
        durations.update({name: story["duration"] for name, story in STORIES.items()})
        if manifest["clips"] != clip_manifest(report["scores"]) or set(manifest["clips"]) != set(durations):
            raise ValueError("Stale or incomplete web clip manifest")
        for name, seconds in durations.items():
            for profile, (width, height, rate, _) in PROFILES.items():
                path = MEDIA / f"{name}-{profile}.mp4"
                verified(path)
                check_video(path, width, height, seconds, rate)
                if name in (f"closeup-{FEATURED}", f"{SHUFFLES[0]}-work"):
                    budget(path, 250 if profile == "lite" else 500)
        check_image(MEDIA / "poster.webp", (1920, 1080))
        budget(MEDIA / "poster.webp", 500)
        for name in STORIES:
            size = (1920, 1080) if name == "hero" else (1280, 720)
            verified(MEDIA / f"{name}.mp4")
            check_video(MEDIA / f"{name}.mp4", *size, STORIES[name]["duration"])
            budget(MEDIA / f"{name}.mp4", 12000 if name == "hero" else 4000)
        verified(MEDIA / "hero.webm")
        check_video(MEDIA / "hero.webm", 1920, 1080, STORIES["hero"]["duration"])
        budget(MEDIA / "hero.webm", 12000)
    if target == "all":
        for name, size in CARDS.items():
            check_image(SOCIAL / f"{name}.png", size)
        budget(SOCIAL / "social.png", 1000)
        verified_hero = report["files"]["hero.mp4"]
        if digest(SOCIAL / "hero.mp4") != verified_hero:
            raise ValueError("Social hero differs from the verified native output")
        check_video(SOCIAL / "hero.mp4", 1920, 1080, STORIES["hero"]["duration"])


def contact_sheet() -> None:
    paths = sorted(CAPTURES.glob("*.png")) + sorted(SOCIAL.glob("*.png"))
    sheet = canvas(1320, 288*((len(paths)+2)//3))
    sheet.fill(QColor("#041321"))
    with QPainter(sheet) as p:
        for i, path in enumerate(paths):
            img = load(path).scaled(420, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            x, y = i%3*440, i//3*288
            p.drawImage(x+(440-img.width())//2, y+(240-img.height())//2, img)
            text(p, QRect(x, y+242, 440, 40), path.stem, 16, "#eaf4fc", center=True)
    save(sheet, ROOT / "contact.png")
