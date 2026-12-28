"""Build the artwork binding from the exact engine release in a private Cargo tree."""

import importlib.util
import os
from importlib.metadata import version
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from src.desktop import _compile
from .art import ROOT

REVISION = "4541a0953e26d611439284c4baabf691dc8dc60f"
SOURCE = Path(__file__).with_name("native")
BUILD = (ROOT / "engine").resolve()


def build_binding():
    checkout = Path(os.environ.get("RDI_SOURCE", r"..\rusty-desktop-icons")).resolve()
    if not checkout.is_dir():
        raise FileNotFoundError("Set RDI_SOURCE to a rusty-desktop-icons checkout containing v0.2.30")
    BUILD.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp)
        archive = source / "engine.zip"
        subprocess.run(["git", "-c", "core.autocrlf=false", "-C", checkout, "archive", "--format=zip", "-o", archive,
                        REVISION, "Cargo.toml", "Cargo.lock", "crates", "src", "LICENSE"], check=True)
        with ZipFile(archive) as z:
            z.extractall(source)
        patch = (SOURCE / "artwork.patch").read_text(encoding="utf-8").encode()
        subprocess.run(["git", "apply", "--no-index", "--recount", "--unidiff-zero", "-"],
                       input=patch, cwd=source, check=True)
        shutil.copyfile(SOURCE / "artwork.rs", source / "crates/rdi-python/src/artwork.rs")
        env = dict(os.environ, PYO3_PYTHON=sys.executable, CARGO_TARGET_DIR=str(BUILD / "target"))
        subprocess.run(["cargo", "build", "--locked", "-p", "rdi-python"],
                       cwd=source, env=env, check=True)
    output = BUILD / "_rusty_desktop_icons.pyd"
    shutil.copyfile(BUILD / "target/debug/_rusty_desktop_icons.dll", output)
    spec = importlib.util.spec_from_file_location("promo._rusty_desktop_icons", output)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {output}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "ArtworkScene") or module.__version__ != version("rusty-desktop-icons"):
        raise RuntimeError("Promo renderer and installed Positioner engine versions differ")
    return module


class NativeScene:
    def __init__(self, engine, icons, start, end, preset, size, width, height, warp):
        if len(start) != len(end) or not (0 < len(start) <= len(icons)):
            raise ValueError("Invalid artwork scene endpoints")
        self.width, self.height = width, height

        def positions(points):
            return {str(i): (round(x*width/100-size/2), round(y*height/100-size/2))
                    for i, (x, y) in enumerate(points)}

        artwork = {}
        for i, image in enumerate(icons[:len(start)]):
            scaled = image.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            pixels = scaled.convertToFormat(QImage.Format_ARGB32_Premultiplied)
            artwork[str(i)] = bytes(pixels.constBits())
        specs, _ = _compile(engine, positions(end), preset)
        self.scene = engine.ArtworkScene(engine.Canvas(width, height, icon_size=size), specs,
                                         positions(start), artwork, warp=warp)
        self.duration = self.scene.duration

    def sample(self, seconds: float) -> QImage:
        pixels = self.scene.render_at(seconds)
        if len(pixels) != self.width*self.height*4:
            raise ValueError("Unexpected native frame size")
        return QImage(pixels, self.width, self.height, self.width*4, QImage.Format_ARGB32_Premultiplied).copy()
