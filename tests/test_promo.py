import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtGui import QColor, QImage

from src.transitions import PRESETS
from tools.promo.__main__ import release_links
from tools.promo.media import sheets
from tools.promo.timeline import STORIES, STUDIES, check_story, motion_data


class PromoTests(unittest.TestCase):
    def test_bad_scenes_fail_before_encoding(self):
        cases = (
            [[1, "unknown", "smooth"]],
            [[1, "work", "misspelled"]],
            [[1, "work", "elastic"]],
            [[1, "focus", "smooth"]],
            [[1, "focus", "silk"], [1.5, "work", "smooth"]],
            [[1, "focus", "silk"], [2, "work", "vortex"]],
        )
        for moves in cases:
            with self.subTest(moves=moves), self.assertRaises(ValueError):
                check_story(dict(duration=3, start="work", moves=moves))

    def test_browser_motion_uses_isolated_curves_and_visible_endpoints(self):
        engine = Mock(spec_set=["preview_curve"])
        engine.preview_curve.return_value = lambda t: t*t
        with patch("tools.promo.timeline.RustDesktop", return_value=engine):
            data = motion_data()
        self.assertEqual(data["smooth"][60], 0.25)
        work, focus = data["layouts"]["work"], data["layouts"]["focus"]
        self.assertEqual(len(work), len(focus))
        self.assertLess(max(x for x, _ in work), min(x for x, _ in focus) - 5)
        self.assertEqual({key for key in data["presets"] if PRESETS[key]["effect"] == "none"}, {"smooth"})
        self.assertEqual({p["effect"] for p in PRESETS.values()},
                         {PRESETS[key]["effect"] for key in data["presets"]})
        for start, end, size in STUDIES.values():
            self.assertEqual(len(start), len(end))
            for x, y in start + end:
                self.assertGreater(min(x, 100-x)*12.8, size/2)
                self.assertGreater(min(y, 100-y)*7.2, size/2)

    def test_featured_restore_matches_browser_and_loops_without_overlap(self):
        with patch("tools.promo.timeline.RustDesktop") as engine:
            engine.return_value.preview_curve.return_value = lambda t: t
            data = motion_data()
        featured = data["featured"]
        self.assertEqual(next(iter(data["presets"])), featured)
        self.assertEqual(PRESETS[featured]["effect"], "dust-transfer")
        hero = STORIES["hero"]
        self.assertLessEqual(hero["moves"][0][0], 1.5)
        self.assertEqual(hero["start"], data["shuffles"][0])
        for name in ("hero", "restore", "layout-switch"):
            story = STORIES[name]
            check_story(story)
            self.assertEqual(story["moves"][0][1:], ["work", featured])
        arrangements = [data["layouts"][key] for key in data["shuffles"]]
        self.assertEqual(len({tuple(points) for points in arrangements}), 3)
        for key in data["shuffles"]:
            for slot, preset in (("work", featured), ("focus", "silk"), ("play", "vortex")):
                self.assertEqual(data["routes"][f"{key}-{slot}"], preset)

    def test_sheets_round_trip_alpha_and_end_time_across_sheet_boundary(self):
        class TestScene:
            width, height, duration = 8, 8, 0.1

            def sample(self, seconds):
                frame = QImage(8, 8, QImage.Format_ARGB32_Premultiplied)
                frame.fill(QColor(255, 0, 0, round(seconds*1200)))
                return frame

        with tempfile.TemporaryDirectory() as temp, patch("tools.promo.media.FRAMES", Path(temp)):
            frames = list(sheets("route", TestScene()))
            self.assertEqual(len(frames), 7)
            first = QImage(str(Path(temp) / "route-0.webp"))
            last = QImage(str(Path(temp) / "route-1.webp"))
            self.assertEqual(first.pixelColor(16, 8).alpha(), 100)
            self.assertEqual(last.pixelColor(0, 0).alpha(), 120)
            self.assertEqual(last.pixelColor(8, 0).alpha(), 0)

    def test_only_uploaded_installers_get_direct_links(self):
        base = "https://github.com/s0d3s/Positioner/releases"
        html = (f'<a id="installer" href="{base}/latest">Installer</a>'
                f'<a id="portable" href="{base}/latest">ZIP</a>')
        release = dict(tag_name="v1.2", published_at="2026-01-01T00:00:00Z", assets=[
            dict(name="positioner_installer_x64.exe", state="uploaded"),
            dict(name="positioner_installer_x64.zip", state="open"),
        ])
        result = release_links(html, release)
        self.assertIn(f'{base}/download/v1.2/positioner_installer_x64.exe', result)
        self.assertIn(f'id="portable" href="{base}/latest"', result)
        with self.assertRaises(ValueError):
            release_links(html, dict(release, tag_name='"><script>'))

    def test_release_page_and_search_metadata_agree(self):
        template = Path("website/index.html").read_text(encoding="utf-8")
        release = dict(tag_name="v1.2", published_at="2026-01-01T00:00:00Z",
                       assets=[dict(name="positioner_installer_x64.zip", state="uploaded")])
        html = release_links(template, release)
        app = json.loads(html.split('<script type="application/ld+json">')[1].split("</script>")[0])
        self.assertEqual(app["softwareVersion"], release["tag_name"])
        self.assertEqual(app["datePublished"], "2026-01-01T00:00:00+00:00")
        self.assertIn(f'href="{app["downloadUrl"]}">v1.2', html)
        self.assertIn('download/v1.2/positioner_installer_x64.zip">Portable ZIP', html)
        self.assertIn('releases/latest">Find installer', html)
        for invalid in (dict(draft=True), dict(prerelease=True), dict(published_at="invalid")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                release_links(template, dict(release, **invalid))
