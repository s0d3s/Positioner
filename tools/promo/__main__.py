import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

from src.transitions import PRESETS
from tools.ui.preview import UI, application
from .art import CAPTURES, CARDS, MEDIA, ROOT, SITE, banner, load, save, theme
from .capture import screenshots
from .media import (MOTION, README, SOCIAL, TOUR, clip_manifest, contact_sheet, gallery,
                    render, validate)
from .native import build_binding
from .timeline import STORIES, Renderer, motion_data


def cards(palette, version):
    for name in CARDS:
        image = banner(name, palette, version)
        save(image, SOCIAL / f"{name}.png")
        if name == "banner":
            save(image, README / "banner.webp")
        if name == "og":
            save(image, MEDIA / "og.png")


def release_links(html: str, release: dict) -> str:
    tag = release["tag_name"]
    if tag in (".", "..") or not re.fullmatch(r"[a-zA-Z0-9.+_-]{1,32}", tag):
        raise ValueError(f"Invalid release tag: {tag}")
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Expected a published stable release")
    published = datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
    if published.tzinfo is None:
        raise ValueError("Release publication date must include a timezone")
    repo = "https://github.com/s0d3s/Positioner/releases"
    assets = {asset["name"] for asset in release["assets"] if asset["state"] == "uploaded"}
    for element, extension, label in (("installer", "exe", "Get installer"), ("portable", "zip", "Portable ZIP")):
        name = f"positioner_installer_x64.{extension}"
        if name in assets:
            html = re.sub(f'id="{element}" href="{repo}/latest">[^<]+',
                          f'id="{element}" href="{repo}/download/{tag}/{name}">{label} ↓', html)
    html = html.replace(f'"downloadUrl": "{repo}/latest"',
                        f'"softwareVersion": "{tag}",\n    "datePublished": "{published.isoformat()}",\n'
                        f'    "downloadUrl": "{repo}/tag/{tag}"')
    return html.replace(f'{repo}/latest">Latest release', f'{repo}/tag/{tag}">{tag}')


def site_files(release=None, check_readme=True) -> None:
    shutil.copytree("website", SITE, dirs_exist_ok=True)
    shutil.copyfile("LICENSE", SITE / "LICENSE.txt")
    shutil.copyfile(UI / "fonts" / "OFL.txt", MEDIA / "OFL.txt")
    index = SITE / "index.html"
    if release:
        info = json.loads(release.read_text(encoding="utf-8-sig"))
        index.write_text(release_links(index.read_text(encoding="utf-8"), info), encoding="utf-8")
    for source in ("index.html", "style.css", "site.js", "clips.js"):
        code = (SITE / source).read_text(encoding="utf-8")
        for asset in re.findall(r'media/([\w./-]+\.\w+)', code):
            if not (MEDIA / asset).is_file():
                raise ValueError(f"Missing asset in {source}: {asset}")
        for kind, name in re.findall(r'data-(film|shot)="([\w-]+)"', code):
            extension = "mp4" if kind == "film" else "webp"
            if not (MEDIA / f"{name}.{extension}").is_file():
                raise ValueError(f"Missing {kind}: {name}")
    if check_readme:
        readme = Path("README.md").read_text(encoding="utf-8")
        for asset in re.findall(r'https://s0d3s.github.io/Positioner/(media/[\w./-]+)', readme):
            if not (SITE / asset).is_file():
                raise ValueError(f"Missing README asset: {asset}")
    for page in Path("website").rglob("*.html"):
        output = SITE / page.relative_to("website")
        for link in re.findall(r'(?:src|href|poster)="([^"]+)"', output.read_text(encoding="utf-8")):
            if not link.startswith(("#", "https://")) and not (output.parent / link.split("#")[0]).is_file():
                raise ValueError(f"Missing site file in {page}: {link}")


def artwork(renderer):
    for name in TOUR:
        image = load(CAPTURES / f"{name}.png")
        if image.width() > 1600:
            from PySide6.QtCore import Qt
            image = image.scaledToWidth(1600, Qt.SmoothTransformation)
        save(image, MEDIA / f"{name}.webp")
    for i, image in enumerate(renderer.icons):
        save(image, MEDIA / f"icon-{i}.png")
    for wave in ("aqua", "blue", "violet"):
        save(load(UI / "assets" / "waves" / f"{wave}.png"), MEDIA / f"{wave}.webp")
    save(renderer.background, MEDIA / "wallpaper.webp")
    shutil.copyfile(UI / "fonts" / "Orbitron.ttf", MEDIA / "Orbitron.ttf")


def main():
    parser = argparse.ArgumentParser(description="Build Positioner launch media using only mock data.")
    parser.add_argument("action", choices=("capture", "banners", "render", "gallery", "build", "validate", "site"))
    parser.add_argument("story", nargs="?", choices=tuple(STORIES))
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--target", choices=("website", "readme", "all"), default="all")
    output.add_argument("--all", dest="target", action="store_const", const="all", help="Generate all formats (default)")
    parser.add_argument("--warp", action="store_true", help="Use the Direct3D software driver for native rendering")
    parser.add_argument("--release-json", type=Path, help="GitHub latest-release metadata for download links")
    parser.add_argument("--offscreen", action="store_true", help="Use Basic controls for headless checks")
    parser.add_argument("--version", default=json.loads(Path("version.json").read_text(encoding="utf-8"))["version"])
    args = parser.parse_args()
    if (args.action == "render") != bool(args.story):
        parser.error("Only render requires a story")
    if not re.fullmatch(r"[a-zA-Z0-9.+_-]{1,32}", args.version):
        parser.error("Invalid version")
    if args.action == "site":
        site_files(args.release_json, args.target == "all")
        return
    if not args.offscreen:
        for key in ("QT_QPA_PLATFORM", "QT_QUICK_BACKEND", "QT_QUICK_CONTROLS_STYLE"):
            os.environ.pop(key, None)
    app = application(args.offscreen, 1)
    if args.action == "validate":
        validate(args.target)
        if args.target != "readme":
            site_files(args.release_json, args.target == "all")
        return
    if args.action in ("capture", "build") or (
            args.action != "gallery" and not (CAPTURES / "panel.png").exists()):
        screenshots(CAPTURES)
        contact_sheet()
    if args.action == "capture":
        return
    palette = theme()
    if args.action in ("banners", "build"):
        cards(palette, args.version)
        contact_sheet()
    if args.action == "banners":
        return
    if sys.platform != "win32":
        parser.error("Preset timing requires the Windows engine")
    renderer = Renderer(palette, build_binding(), args.warp)
    if args.action == "render":
        render(renderer, args.story, args.target)
        return
    MEDIA.mkdir(parents=True, exist_ok=True)
    for old in PRESETS:
        (MEDIA / f"{old}.mp4").unlink(missing_ok=True)
    scores = {}
    if args.action == "build":
        artwork(renderer)
        for story in STORIES:
            if args.target != "readme" or story in ("hero", *MOTION):
                scores.update(render(renderer, story, args.target))
    gallery(renderer, args.target, scores)
    data = dict(motion_data(), palette=palette, native=True, clips=clip_manifest(scores))
    (MEDIA / "motion.js").write_text("const motion = " + json.dumps(data) + ";\n", encoding="utf-8")
    if args.action == "build":
        validate(args.target)
        if args.target != "readme":
            site_files(args.release_json, args.target == "all")
        if args.target == "all":
            shutil.make_archive(str(ROOT / f"Positioner-{args.version}-promo"), "zip", SOCIAL)
    app.quit()


if __name__ == "__main__":
    main()
