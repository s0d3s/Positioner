import json
import sys
import unittest
from threading import Event
from types import SimpleNamespace as Record
from unittest.mock import MagicMock, Mock, call, patch

from src.desktop import HIDDEN, SNAP, DesktopError, IconViewNotReady, MovementStopped, RustDesktop, build_presets_check
from src.preview import Viewport, build_scene
from src.transitions import PRESETS, validate_preset

if sys.platform == "win32":
    import rusty_desktop_icons as rdi


class PresetTests(unittest.TestCase):
    def test_portable_presets_and_custom_motion(self):
        for preset in PRESETS.values():
            validate_preset(json.loads(json.dumps(preset, allow_nan=False)))
        validate_preset(PRESETS["silk"] | {
            "duration": "distance", "speed": 1500, "minMs": 100, "maxMs": 2000,
            "curve": "bezier", "bezier": [0.1, -0.1, 0.9, 1.2],
            "curveY": "keyframes", "keyframes": [[0, 0], [0.7, 1.1], [1, 1]],
            "overrides": {"opaque-id": {"curve": "bounce", "bounces": 2, "decay": 0.6}},
        })

    def test_reject_malformed_or_executable_settings_even_for_unused_icons(self):
        for change in (
            {"curve": "from_function"}, {"curveY": []}, {"effect": "custom"},
            {"shader": "source"}, {"labels": 1}, {"ms": True}, {"ms": -5},
            {"intensity": float("nan")}, {"intensity": 1.2}, {"mass": float("inf")},
            {"speed": 0}, {"minMs": 500, "maxMs": 100}, {"bezier": [2, 0, 1, 1]},
            {"seed": 65536}, {"keyframes": [[0, 0], [0.99999999999, 0], [1, 1]]},
            {"keyframes": [[0, 0], [0, 1], [1, 1]]}, {"envelope": [[0, 0], [1, 2]]},
            {"keyframes": [[0, 0], [0.5, 1]]}, {"overrides": {"absent": {"ms": -1}}},
            {"overrides": {"absent": {"pixel": "source"}}}, {"overrides": {"id": None}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_preset(PRESETS["classic"] | change)


@unittest.skipUnless(sys.platform == "win32", "Requires the Windows value types")
class DesktopTests(unittest.TestCase):
    def setUp(self):
        # Only use the extension's pure value types. Never create its COM worker.
        self.fake = Mock(spec=rdi.DesktopController)
        self.prepared = MagicMock()
        self.prepared.__enter__.return_value = self.prepared
        self.fake.prepare.return_value = self.prepared
        patcher = patch.object(rdi, "DesktopController", return_value=self.fake)
        self.factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.desktop = RustDesktop()
        self.targets = {"a": (-400, 0), "b": (30, 40)}
        self.stop = Event()
        self.progress = []

    def test_compile_catalog_without_controller(self):
        build_presets_check()
        self.factory.assert_not_called()

    def test_opaque_identity_virtual_paths_and_masked_flags(self):
        self.factory.assert_not_called()
        self.fake.list_icons.return_value = [
            Record(id="v", display_name="Bin", path=None, is_virtual=True, position=(-9, 4)),
            Record(id="p", display_name="Bin", path=r"D:\Bin", is_virtual=False, position=(1, 2)),
        ]
        self.fake.get_flags.return_value = SNAP | 0x80000000
        self.assertEqual(self.desktop.icons(), {
            "v": dict(display_name="Bin", path="", is_virtual=True, x=-9, y=4),
            "p": dict(display_name="Bin", path=r"D:\Bin", is_virtual=False, x=1, y=2),
        })
        self.assertEqual(self.desktop.flags(), SNAP | 0x80000000)
        self.desktop.apply_flags(SNAP | HIDDEN, HIDDEN)
        self.fake.apply_flags.assert_called_once_with(SNAP | HIDDEN, HIDDEN)
        self.factory.assert_called_once_with()

    def test_monitors_join_grids_by_id_not_row(self):
        left = Record(id="left", is_primary=False, scale_factor=1.5,
                      bounds=Record(as_tuple=lambda: (-900, 0, 0, 700)),
                      work_area=Record(as_tuple=lambda: (-900, 0, 0, 660)))
        grid = Record(monitor_id="left", cell_size=(90, 110), origin=None, icon_size=(72, 72))
        self.fake.desktop_info.return_value = Record(
            monitors=[left], grids=[Record(monitor_id="other"), grid])
        self.assertEqual(self.desktop.monitors(), [{
            "id": "left", "primary": False, "scale": 1.5,
            "bounds": [-900, 0, 0, 700], "work": [-900, 0, 0, 660],
            "cell": [90, 110], "origin": None, "size": [72, 72],
        }])

    def test_ambiguous_legacy_ids_are_not_silently_collapsed(self):
        item = Record(id="same", display_name="Bin", path=None, is_virtual=True, position=(1, 2))
        self.fake.list_icons.return_value = [item, item]
        with self.assertRaisesRegex(DesktopError, "duplicate"):
            self.desktop.icons()

    def test_only_missing_shell_enumerator_is_retryable(self):
        self.fake.list_icons.side_effect = rdi.BackendUnavailable(
            "desktop backend is unavailable: IFolderView2::Items(SVGIO_ALLVIEW) failed: "
            "Element not found. (0x80070490)")
        with self.assertRaises(IconViewNotReady):
            self.desktop.icons()
        for message in ("IFolderView2::GetFolder failed: (0x80070490)",
                        "IFolderView2::Items(SVGIO_ALLVIEW) failed: (0x80070005)"):
            self.fake.list_icons.side_effect = rdi.BackendUnavailable(message)
            with self.assertRaises(DesktopError) as error:
                self.desktop.icons()
            self.assertNotIsInstance(error.exception, IconViewNotReady)

    def move(self, preset):
        return self.desktop.move(self.targets, preset, self.progress.append, self.stop)

    def test_instant_uses_position_batch_and_animation_does_not_replan(self):
        self.fake.set_positions.return_value = ["a"]
        self.assertEqual(self.move(PRESETS["instant"]), {"a"})
        self.fake.set_positions.assert_called_once_with(list(self.targets.items()))
        self.assertEqual(self.progress, [0.0, 1.0])
        self.fake.prepare.assert_not_called()
        handle = self.prepared.start.return_value
        handle.wait_timeout.return_value = Record(kind="completed")
        handle.missing_icons.return_value = []
        handle.final_commit.return_value = Record(moved_ids=["a"], missing_ids=[])
        self.assertEqual(self.move(PRESETS["smooth"]), set())
        self.assertFalse(self.fake.prepare.call_args.args[1].snap_to_grid)

    def test_stop_during_preparation_does_not_start_playback(self):
        self.fake.prepare.side_effect = lambda *_: self.stop.set() or self.prepared
        with self.assertRaisesRegex(DesktopError, "Stopped"):
            self.move(PRESETS["classic"])
        self.prepared.start.assert_not_called()
        self.prepared.__exit__.assert_called_once()

    def test_animation_partial_results_and_per_icon_specs(self):
        handle = self.prepared.start.return_value
        handle.wait_timeout.side_effect = [None, Record(kind="completed")]
        handle.progress.return_value = 0.3
        handle.missing_icons.return_value = ["a"]
        handle.final_commit.return_value = Record(missing_ids=["b"])
        preset = PRESETS["classic"] | {
            "labels": False, "badges": False, "tickHz": 90, "tolerance": 2,
            "overrides": {"b": {"duration": "distance", "curve": "bezier",
                                "curveY": "keyframes", "effect": "glitch", "intensity": 0.7}},
        }
        with patch.object(rdi, "IconAnimationSpec", wraps=rdi.IconAnimationSpec) as spec:
            self.assertEqual(self.move(preset), {"a", "b"})
        self.assertEqual(self.progress, [0, 0.3, 1])
        specs, options = self.fake.prepare.call_args.args
        self.assertEqual({s.id: s.target for s in specs}, self.targets)
        self.assertFalse(options.draw_labels or options.draw_shortcut_overlay or options.draw_shield_overlay)
        self.assertEqual((options.tick_hz, options.position_tolerance_px), (90, 2))
        first, second = [entry.kwargs for entry in spec.call_args_list]
        self.assertEqual(first["duration"].kind, "fixed")
        self.assertEqual(second["duration"].kind, "distance")
        self.assertEqual(second["curve_y"].kind, "keyframe")
        self.assertIsNotNone(second["effect"])

    def test_stop_prevents_start_or_waits_for_cleanup(self):
        self.stop.set()
        with self.assertRaisesRegex(DesktopError, "stopped"):
            self.move(PRESETS["instant"])
        self.factory.assert_not_called()
        self.stop.clear()
        handle = self.prepared.start.return_value
        handle.wait_timeout.side_effect = lambda _: self.stop.set()
        handle.wait.return_value = Record(kind="stopped")
        with self.assertRaises(MovementStopped):
            self.move(PRESETS["smooth"])
        self.assertEqual(handle.method_calls[-2:], [call.stop(rdi.StopMode.LeaveInPlace), call.wait()])

    def test_late_stop_honors_completed_commit_and_missing_icons(self):
        handle = self.prepared.start.return_value
        handle.wait_timeout.side_effect = lambda _: self.stop.set()
        handle.wait.return_value = Record(kind="completed")
        handle.missing_icons.return_value = ["a"]
        handle.final_commit.return_value = Record(missing_ids=["b"])
        self.assertEqual(self.move(PRESETS["disintegration"]), {"a", "b"})
        self.assertEqual(self.progress[-1], 1)

    def test_late_stop_does_not_mask_commit_error(self):
        handle = self.prepared.start.return_value
        handle.wait_timeout.side_effect = lambda _: self.stop.set()
        handle.wait.return_value = Record(kind="error", message="Commit failed")
        with self.assertRaisesRegex(DesktopError, "Commit failed"):
            self.move(PRESETS["disintegration"])
        self.assertNotIn(1, self.progress)

    def test_poll_failure_stops_worker_before_raising(self):
        handle = self.prepared.start.return_value
        handle.wait_timeout.side_effect = rdi.WorkerCrashed("Worker failed")
        with self.assertRaisesRegex(DesktopError, "Worker failed"):
            self.move(PRESETS["smooth"])
        self.assertEqual(handle.method_calls[-2:], [call.stop(rdi.StopMode.LeaveInPlace), call.wait()])

    def test_errors_are_not_reported_as_success(self):
        handle = self.prepared.start.return_value
        handle.wait_timeout.return_value = Record(kind="error", message="Commit failed")
        with self.assertRaisesRegex(DesktopError, "Commit failed"):
            self.move(PRESETS["smooth"])
        self.assertNotIn(1, self.progress)
        self.fake.get_flags.side_effect = rdi.ComError("Disconnected")
        with self.assertRaisesRegex(DesktopError, "Disconnected"):
            self.desktop.flags()
        self.fake.get_flags.side_effect = TypeError("programming error")
        with self.assertRaises(TypeError):
            self.desktop.flags()

    def preview_scene(self):
        icons = {"a": dict(x=0, y=0, display_name="Test")}
        return build_scene(icons, icons, {"a": (300, 400)}, [], dict(PRESETS["smooth"],
                           duration="distance", speed=1000), Viewport(), self.desktop.preview_curve)

    def test_preview_samples_scene_then_closes_even_on_error(self):
        scene = MagicMock()
        scene.__enter__.return_value = scene
        scene.duration = 4
        scene.render_at.return_value = Record(pixels=b"\x10\x20\x30\x80")
        self.fake.prepare_scene.return_value = scene
        layout = self.preview_scene()
        self.assertEqual(self.desktop.preview(layout, 0.4), b"\x10\x20\x30\x80")
        scene.render_at.assert_called_once_with(1.6)
        canvas, specs, positions, options = self.fake.prepare_scene.call_args.args
        self.assertEqual((canvas.width, canvas.height), (layout.width, layout.height))
        self.assertAlmostEqual(canvas.icon_size * canvas.dpi_scale, layout.size)
        self.assertEqual(positions[0][1][1] + 5, layout.origins["a"][1])
        self.assertEqual(specs[0].target[1] + 5, layout.targets["a"][1])
        self.assertEqual(layout.duration, 4)
        self.assertFalse(options.draw_labels)
        scene.render_at.side_effect = rdi.IconNotFound("gone")
        with self.assertRaisesRegex(DesktopError, "gone"):
            self.desktop.preview(layout, 0.8)
        scene.close.assert_called_once()
        self.fake.prepare_scene.assert_called_once()

    def test_preview_reservation_is_released_before_writing_flags(self):
        scene = self.fake.prepare_scene.return_value
        scene.duration = 1
        scene.render_at.return_value = Record(pixels=bytes(4))
        self.desktop.preview(self.preview_scene(), 0.5)
        self.desktop.apply_flags(SNAP, 0)
        self.assertEqual(self.fake.mock_calls[-2:], [call.prepare_scene().close(), call.apply_flags(SNAP, 0)])

    def test_preview_bounds_include_overshooting_curve_and_shader_padding(self):
        icons = {"a": dict(x=-1000, y=0, display_name="Example")}
        preset = dict(PRESETS["digital"], curve="keyframes", keyframes=[[0, 0], [0.4, 1.35], [1, 1]],
                      curveY="spring", padding=32)
        scene = build_scene(icons, icons, {"a": (500, 500)}, [], preset, Viewport(), self.desktop.preview_curve)
        self.assertGreater(scene.sample(0.4)["a"][0], scene.targets["a"][0])
        for tick in range(101):
            x, y = scene.sample(tick / 100)["a"]
            self.assertTrue(32 <= x <= scene.width - scene.size - 32)
            self.assertTrue(32 <= y <= scene.height - scene.size - 32)


if __name__ == "__main__":
    unittest.main()
