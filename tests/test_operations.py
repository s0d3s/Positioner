import copy
import json
import tempfile
import unittest
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

from src.data_manager import DataManager, write_json
from src.desktop import AUTO, HIDDEN, LABELS, SNAP, DesktopError, IconViewNotReady, MovementStopped
from src.layouts import plan, positions
from src.operations import Operations
from src.preview import BUDGETS, Viewport
from src.qml_connections.preview import render_frame
from src.qml_connections.state import view_state
from src.qml_connections.worker import Worker
from src.startup import arguments, autorun_command, configure, execute
from src.transitions import PRESETS


VIRTUAL = "0054006800690073002000500043"
FILE = "d83dde00002e007400780074"
LEFT = dict(id="left", primary=False, bounds=[-800, 0, 0, 600], work=[-800, 0, 0, 560],
            scale=1, cell=[80, 80], origin=[-780, 20], size=[48, 48])
RIGHT = dict(id="right", primary=True, bounds=[0, 0, 1280, 800], work=[0, 0, 1280, 760],
             scale=1.5, cell=[100, 100], origin=[20, 20], size=[72, 72])


class Fake:
    def __init__(self):
        self.data = {
            VIRTUAL: dict(display_name="This PC", is_virtual=True, path="", x=-780, y=20),
            FILE: dict(display_name="\U0001f600.txt", is_virtual=False, path="D:\\Desktop\\\U0001f600.txt",
                       x=220, y=120),
        }
        self.displays = [LEFT, RIGHT]
        self.bits = SNAP | 0x80000000
        self.moves = []
        self.missing = set()
        self.fail = False

    def icons(self):
        return copy.deepcopy(self.data)

    def monitors(self):
        return self.displays

    def flags(self):
        return self.bits

    def apply_flags(self, mask, values):
        self.bits = self.bits & ~mask | values & mask

    def move(self, targets, preset, progress, stop):
        self.moves.append((targets, preset["id"]))
        if self.fail:
            raise DesktopError("Explorer disconnected")
        for key, (x, y) in targets.items():
            if key not in self.missing:
                self.data[key].update(x=x, y=y)
        progress(1)
        return self.missing

    def preview_curve(self, name, settings):
        return lambda value: value

    def preview(self, scene, fraction):
        return bytes(scene.width * scene.height * 4)

    def close_preview(self):
        pass


class OperationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.desktop = Fake()
        self.reload()

    def reload(self):
        self.store = DataManager(self.root)
        self.ops = Operations(self.store, self.desktop)

    def legacy(self):
        return dict(snapshot_hash="1234", snapshot_name="Work", snapshot_date=1234,
                    desktop_flags=0, icons_snapshot=self.desktop.icons())

    def test_legacy_slots_survive_insert_and_cli_restore_with_zero_saved_flags(self):
        write_json(self.store.config_path, {"slots_bindings": [None, "1234"]})
        write_json(self.store.rows_path, [self.legacy()])
        self.reload()
        self.ops.save()
        self.store.rename("1234", "Office")
        self.reload()
        self.desktop.data[VIRTUAL]["x"] = 10
        self.desktop.data["new"] = dict(self.desktop.data[FILE])
        result = execute(self.ops, arguments(["-r", "1", "-rt", "instant", "--exit"]))
        self.assertFalse(result.partial)
        self.assertEqual(len(result.details), 1)
        self.assertEqual(self.desktop.moves, [({VIRTUAL: (-780, 20)}, "instant")])
        self.assertEqual(self.desktop.flags(), 0x80000000)
        self.assertEqual(view_state(self.ops)["slots"][1]["name"], "Office")
        self.assertTrue(self.store.rows_path.with_suffix(".json.bak").exists())
        self.reload()
        self.ops.undo()
        self.assertEqual(self.desktop.data[VIRTUAL]["x"], 10)
        self.assertEqual(self.desktop.flags(), SNAP | 0x80000000)

    def test_legacy_locked_pair_survives_failure_partial_and_restart(self):
        row = self.legacy()
        write_json(self.store.rows_path, [dict(row, snapshot_name=name, snapshot_locked=True)
                                          for name in ("HiddenPoint", "RestorePoint")])
        self.desktop.bits |= HIDDEN
        self.desktop.data[FILE]["x"] = 500
        self.reload()
        self.assertEqual(view_state(self.ops)["layouts"], [])
        self.desktop.fail = True
        with self.assertRaises(DesktopError):
            self.ops.recover()
        self.reload()
        self.assertEqual(len(self.store.rows), 2)
        self.desktop.fail = False
        self.desktop.missing.add(FILE)
        self.assertTrue(self.ops.toggle().partial)
        self.reload()
        self.assertEqual(len(self.store.rows), 2)
        self.desktop.missing.clear()
        self.assertFalse(self.ops.recover().partial)
        self.reload()
        self.assertEqual(self.store.rows, [])
        self.assertFalse(self.desktop.flags() & HIDDEN)

    def test_no_mutation_if_journal_write_fails(self):
        before = self.desktop.flags()
        with patch("src.data_manager.write_json", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.ops.toggle({"hide_mode": "gather"})
        self.assertEqual(self.desktop.moves, [])
        self.assertEqual(self.desktop.flags(), before)

    def test_archive_gather_restores_only_temporary_flags_and_protects_on_failure(self):
        self.desktop.bits |= AUTO
        original = self.desktop.icons()
        self.ops.toggle({"hide_mode": "gather"})
        gathered = self.desktop.icons()
        self.desktop.bits |= 0x40
        with patch.object(self.desktop, "apply_flags", side_effect=DesktopError("offline")):
            with self.assertRaises(DesktopError):
                self.ops.archive()
        self.reload()
        self.assertEqual(self.store.recovery["snapshot"]["icons_snapshot"], original)
        Worker(self.ops).dispatch("archive", {})
        self.assertTrue(self.desktop.bits & HIDDEN)
        self.ops.toggle()
        self.assertEqual(self.desktop.bits, AUTO | SNAP | 0x40 | 0x80000000)
        self.assertFalse(self.desktop.bits & LABELS)
        self.assertEqual(self.desktop.icons(), gathered)
        self.reload()
        self.assertIsNone(self.store.recovery)
        self.assertEqual(self.store.layouts[0]["icons_snapshot"], original)

    def test_instant_and_per_monitor_hide_recovery(self):
        self.ops.toggle()
        self.assertTrue(self.desktop.flags() & HIDDEN)
        self.reload()
        self.ops.toggle()
        self.assertFalse(self.desktop.moves)
        original = self.desktop.icons()
        self.ops.toggle({"hide_mode": "gather", "gather": "each"})
        self.assertEqual(self.desktop.moves[0][0], {VIRTUAL: (-400, 280), FILE: (640, 380)})
        self.reload()
        self.assertFalse(self.ops.toggle().partial)
        self.assertEqual(self.desktop.icons(), original)
        self.assertIsNone(self.store.recovery)

    def test_gather_waits_for_explorer_and_does_not_replay_moves_on_verification(self):
        original = self.desktop.icons()
        flags = self.desktop.flags()
        self.ops.toggle({"hide_mode": "gather"})
        gathered = self.desktop.icons()
        self.reload()
        read = self.desktop.icons
        responses = iter([IconViewNotReady("0x80070490"), {}, {FILE: gathered[FILE]}, gathered,
                          IconViewNotReady("0x80070490")])

        def enumerate_icons():
            self.assertFalse(self.desktop.flags() & HIDDEN)
            response = next(responses, None)
            if isinstance(response, IconViewNotReady):
                raise response
            return read() if response is None else response

        with patch.object(self.desktop, "icons", side_effect=enumerate_icons):
            result = self.ops.toggle()
        self.assertFalse(result.partial)
        self.assertEqual(len(self.desktop.moves), 2)
        self.assertEqual(self.desktop.icons(), original)
        self.assertEqual(self.desktop.flags(), flags)
        self.reload()
        self.assertIsNone(self.store.recovery)

    def test_gather_timeout_preserves_recovery_for_another_attempt(self):
        original = self.desktop.icons()
        self.ops.toggle({"hide_mode": "gather"})
        with patch.object(self.ops.stop, "wait", return_value=False) as wait, \
                patch.object(self.desktop, "icons", side_effect=IconViewNotReady("0x80070490")):
            with self.assertRaisesRegex(IconViewNotReady, "0x80070490"):
                self.ops.recover()
        self.assertGreater(wait.call_count, 1)
        self.assertLessEqual(sum(call.args[0] for call in wait.call_args_list), 2.1)
        self.assertEqual(len(self.desktop.moves), 1)
        self.reload()
        self.assertEqual(self.store.recovery["snapshot"]["icons_snapshot"], original)
        self.assertFalse(self.ops.recover().partial)
        self.assertEqual(self.desktop.icons(), original)

    def test_gather_recovery_restores_flags_even_when_saved_icons_were_removed(self):
        flags = self.desktop.flags()
        self.ops.toggle({"hide_mode": "gather"})
        self.desktop.data.clear()
        self.reload()
        with patch.object(self.ops.stop, "wait", return_value=False):
            result = self.ops.recover()
        self.assertFalse(result.partial)
        self.assertEqual(result.missing_count, 2)
        self.assertEqual(self.desktop.flags(), flags)
        self.reload()
        self.assertIsNone(self.store.recovery)

    def test_deletion_during_gather_does_not_prevent_hiding_or_showing(self):
        original = self.desktop.icons()
        move = self.desktop.move

        def gather(targets, preset, progress, stop):
            del self.desktop.data[FILE]
            move({VIRTUAL: targets[VIRTUAL]}, preset, progress, stop)
            return {FILE}

        with patch.object(self.desktop, "move", side_effect=gather):
            self.assertFalse(self.ops.toggle({"hide_mode": "gather"}).partial)
        self.assertTrue(self.desktop.flags() & HIDDEN)
        with patch.object(self.ops.stop, "wait", return_value=False):
            result = self.ops.toggle()
        self.assertFalse(result.partial)
        self.assertEqual(result.missing_count, 1)
        self.assertEqual(self.desktop.data[VIRTUAL], original[VIRTUAL])
        self.assertIsNone(self.store.recovery)

    def test_failed_restore_keeps_original_and_can_be_archived(self):
        self.ops.save(0)
        self.desktop.data[FILE]["y"] = 750
        self.desktop.bits |= AUTO
        self.desktop.fail = True
        with self.assertRaises(DesktopError):
            self.ops.restore(self.store.slot_id(0))
        self.assertEqual(self.desktop.bits, SNAP | AUTO | 0x80000000)
        self.reload()
        with self.assertRaises(ValueError):
            self.ops.save(0)
        self.store.finish(archive=True)
        self.reload()
        self.assertEqual(self.store.layouts[0]["icons_snapshot"][FILE]["y"], 750)
        self.assertIsNone(self.store.recovery)

    def test_shell_acknowledgment_without_correct_coordinates_is_partial(self):
        self.ops.save(0)
        self.desktop.data[FILE]["x"] = 250
        del self.desktop.data[VIRTUAL]
        with patch.object(self.desktop, "move", return_value=set()), patch("src.operations.time.sleep"):
            result = self.ops.restore(self.store.slot_id(0))
        self.assertTrue(result.partial)
        self.assertEqual(result.missing_count, 1)
        self.assertTrue(any("Not at target" in detail for detail in result.details))
        self.reload()
        self.assertIsNotNone(self.store.recovery)

    def test_cancelled_restore_refreshes_positions_and_retains_recovery_without_error(self):
        self.ops.save(0)
        self.desktop.data[FILE]["x"] = 300
        worker = Worker(self.ops)
        results = []
        worker.completed.connect(lambda state, result, frame: results.append((state, result)))

        def stop_midway(*args):
            self.desktop.data[FILE]["x"] = 260
            self.ops.stop.set()
            raise MovementStopped("Movement stopped")

        with patch.object(self.desktop, "move", side_effect=stop_midway), \
                patch("src.qml_connections.worker.logger") as logger:
            worker.execute("restore", {"id": self.store.slot_id(0)})
            logger.exception.assert_not_called()
        state, result = results[0]
        self.assertFalse(result.partial)
        self.assertIn("stopped", result.message)
        self.assertTrue(state["recovery"])
        self.assertEqual(self.ops.icons[FILE]["x"], 260)
        self.assertTrue(self.desktop.flags() & SNAP)
        self.reload()
        self.assertEqual(self.store.recovery["snapshot"]["icons_snapshot"][FILE]["x"], 300)

    def test_noop_or_missing_only_restore_does_not_replace_undo_or_block_saves(self):
        self.ops.save(0)
        key = self.store.slot_id(0)
        self.desktop.data[FILE]["x"] = 350
        self.ops.restore(key)
        self.assertFalse(self.ops.restore(key).partial)
        removed = self.desktop.data.pop(VIRTUAL)
        result = self.ops.restore(key)
        self.assertFalse(result.partial)
        self.assertEqual(result.missing_count, 1)
        self.assertIn("Missing: This PC", result.details)
        self.assertNotIn("recovery retained", result.message)
        self.reload()
        self.assertIsNone(self.store.recovery)
        self.desktop.data[VIRTUAL] = removed
        self.ops.save(1)
        self.ops.undo()
        self.assertEqual(self.desktop.data[FILE]["x"], 350)

    def test_deleted_icon_does_not_block_restore_undo_or_reuse_of_snapshot(self):
        self.ops.save(0)
        key = self.store.slot_id(0)
        removed = self.desktop.data.pop(VIRTUAL)
        self.desktop.data[FILE]["x"] = 600
        self.desktop.data["new"] = dict(removed, x=400)
        result = self.ops.restore(key)
        self.assertFalse(result.partial)
        self.assertEqual(result.missing_count, 1)
        self.assertEqual(self.desktop.data[FILE]["x"], 220)
        self.assertEqual(self.desktop.data["new"]["x"], 400)
        self.assertTrue(view_state(self.ops)["slots"][0]["active"])
        self.reload()
        self.assertIsNone(self.store.recovery)
        self.ops.save(1)
        del self.desktop.data["new"]
        self.assertFalse(self.ops.undo().partial)
        self.assertEqual(self.desktop.data[FILE]["x"], 600)
        self.desktop.data[VIRTUAL] = dict(removed, x=0)
        self.assertEqual(self.ops.restore(key).missing_count, 0)
        self.assertEqual(self.desktop.data[VIRTUAL], removed)

    def test_icon_removed_during_move_is_skipped_after_verification(self):
        self.ops.save(0)
        self.desktop.data[FILE]["x"] = 600

        def remove(*args):
            del self.desktop.data[FILE]
            return {FILE}

        with patch.object(self.desktop, "move", side_effect=remove), patch("src.operations.time.sleep"):
            result = self.ops.restore(self.store.slot_id(0))
        self.assertEqual(result.missing_count, 1)
        self.assertFalse(result.partial)
        self.assertIsNone(self.store.recovery)

    def test_active_status_uses_placement_and_managed_flag_changes(self):
        self.ops.save(0)
        key = self.store.slot_id(0)
        self.store.update({"placement": "primary"})
        self.assertFalse(view_state(self.ops)["slots"][0]["active"])
        self.ops.restore(key)
        self.assertTrue(view_state(self.ops)["slots"][0]["active"])
        self.desktop.bits ^= SNAP
        self.ops.refresh()
        self.assertFalse(self.ops.matches(self.store.layout(key)))
        self.store.update({"restore_flags": False})
        self.assertTrue(self.ops.matches(self.store.layout(key)))
        self.store.update({"restore_flags": True})
        self.ops.restore(key)
        self.assertTrue(self.desktop.bits & SNAP)
        self.ops.undo()
        self.assertFalse(self.desktop.bits & SNAP)
        self.store.update({"placement": "monitor", "monitor": "unplugged"})
        self.assertFalse(view_state(self.ops)["slots"][0]["active"])

    def test_fit_preserves_unchanged_displays_and_scales_usable_icon_range(self):
        self.desktop.data[FILE].update(x=1208, y=688)
        self.ops.save(0)
        self.store.update({"placement": "fit"})
        row = self.store.layout(self.store.slot_id(0))
        self.assertEqual(self.ops.restore_plan(row).expected, positions(self.desktop.icons()))
        self.desktop.displays = [LEFT, dict(RIGHT, work=[10, 20, 990, 600], size=[50, 50])]
        self.ops.refresh()
        self.assertEqual(self.ops.restore_plan(row).expected[FILE], (940, 550))

    def test_reject_invalid_saved_metadata_before_rendering(self):
        for invalid in ({"monitor_layout": [dict(RIGHT, bounds=[0, 0])]},
                        {"monitor_layout": [dict(RIGHT, scale=float("inf"))]},
                        {"snapshot_date": 10**25}, {"preset_override": "gone"},
                        {"transition_preset": []}, {"automatic": True}):
            with self.subTest(invalid=invalid):
                row = dict(self.legacy(), **invalid)
                self.store.rows_path.write_text(json.dumps([row]), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.reload()

    def test_view_error_completes_worker_request(self):
        worker = Worker(self.ops)
        results = []
        worker.completed.connect(lambda state, result, action: results.append((state, result, action)))
        with patch("src.qml_connections.worker.view_state", side_effect=ValueError("bad display")), \
                patch("src.qml_connections.worker.logger"):
            worker.execute("refresh", {})
        self.assertEqual(len(results), 1)
        self.assertIsNone(results[0][0])
        self.assertTrue(results[0][1].partial)
        self.assertIn("bad display", results[0][1].message)

    def test_grid_preview_restore_and_match_share_reserved_cells(self):
        self.ops.save(0)
        key = self.store.slot_id(0)
        self.desktop.data["new"] = dict(self.desktop.data[VIRTUAL])
        self.store.update({"placement": "grid"})
        scene = self.ops.preview_scene(key, PRESETS["instant"], Viewport())
        self.assertNotEqual(scene.origins[VIRTUAL], scene.targets[VIRTUAL])
        self.assertFalse(view_state(self.ops)["slots"][0]["active"])
        result = self.ops.restore(key, "instant")
        self.assertFalse(result.partial)
        self.assertTrue(view_state(self.ops)["slots"][0]["active"])
        self.assertEqual(self.desktop.data["new"]["x"], -780)
        self.assertEqual(self.desktop.data["new"]["y"], 20)
        scene = self.ops.preview_scene(key, PRESETS["instant"], Viewport())
        self.assertEqual(scene.origins, scene.targets)

    def test_grid_avoids_new_icons_and_selected_display_honors_negative_coordinates(self):
        row = self.legacy()
        self.desktop.data["new"] = dict(self.desktop.data[VIRTUAL])
        targets = plan(row, self.desktop.icons(), self.desktop.monitors(), {"placement": "grid"})
        self.assertNotEqual(targets[VIRTUAL], (-780, 20))
        self.assertLess(targets[VIRTUAL][0], 0)
        left = plan(row, self.desktop.icons(), self.desktop.monitors(), {"placement": "monitor", "monitor": "left"})
        self.assertEqual(left, {VIRTUAL: (-780, 20)})
        primary = plan(row, self.desktop.icons(), self.desktop.monitors(), {"placement": "primary"})
        self.assertTrue(all(0 <= x < 1280 and 0 <= y < 760 for x, y in primary.values()))

    def test_layout_map_uses_saved_bounds_after_display_changes(self):
        self.desktop.data["boundary"] = dict(self.desktop.data[FILE], x=0, y=0)
        self.ops.save()
        self.desktop.displays = [dict(RIGHT, bounds=[0, 0, 1920, 1080])]
        self.ops.refresh()
        layout = view_state(self.ops)["layouts"][0]
        left, right = layout["displays"]
        self.assertTrue(layout["mismatch"])
        self.assertTrue(left["missing"])
        self.assertEqual(left["bounds"], LEFT["bounds"])
        self.assertEqual(left["points"], [[20 / 800, 20 / 600]])
        self.assertFalse(right["missing"])
        self.assertEqual(right["bounds"], RIGHT["bounds"])
        self.assertEqual(right["points"], [[220 / 1280, 120 / 800], [0, 0]])

    def test_preview_missing_icon_does_not_write_desktop(self):
        self.ops.save(0)
        del self.desktop.data[VIRTUAL]
        frame, meta = render_frame(self.ops, {"id": self.store.slot_id(0), "preset": PRESETS["smooth"],
                                              "fraction": 0.5, "detail": "icons"})
        self.assertFalse(frame.isNull())
        self.assertEqual(meta["count"], 2)
        self.assertFalse(self.desktop.moves)
        self.assertIsNone(self.store.recovery)

    def test_dense_preview_preserves_aspect_and_spacing_at_both_endpoints(self):
        for count, columns in ((50, 10), (84, 12), (100, 10), (200, 20)):
            self.desktop.data = {str(i): dict(x=-750 + 100 * (i % columns), y=10 + 100 * (i // columns),
                                               display_name="Long file name " * 5) for i in range(count)}
            self.ops.save(0)
            for icon in self.desktop.data.values():
                icon["x"] += 25
            for quality, budget in BUDGETS.items():
                with self.subTest(count=count, quality=quality):
                    scene = self.ops.preview_scene(self.store.slot_id(0), PRESETS["vortex"],
                                                   Viewport(width=610, height=380, dpr=2.5, quality=quality))
                    self.assertLessEqual(scene.width * scene.height, budget)
                    for points in (scene.origins, scene.targets):
                        dx = points["1"][0] - points["0"][0]
                        dy = points[str(columns)][1] - points["0"][1]
                        self.assertLessEqual(abs(dx - dy), 1)
                        self.assertTrue(all(max(abs(x - a), abs(y - b)) >= scene.size
                                            for (x, y), (a, b) in combinations(points.values(), 2)))
                        self.assertTrue(all(0 <= x <= scene.width - scene.size and
                                            0 <= y <= scene.height - scene.size for x, y in points.values()))

    def test_preview_reuses_source_and_resolves_physical_distance_before_scaling(self):
        self.ops.save(0)
        self.desktop.data[FILE].update(x=520, y=520)
        preset = dict(PRESETS["smooth"], duration="distance", speed=1000)
        key = self.store.slot_id(0)
        with patch.object(self.desktop, "icons", wraps=self.desktop.icons) as icons:
            first = self.ops.preview_scene(key, preset, Viewport(detail="icons"))
            self.assertIs(first, self.ops.preview_scene(key, preset, Viewport(detail="icons")))
            second = self.ops.preview_scene(key, preset, Viewport(width=1200, height=800, detail="full"))
            self.assertEqual(icons.call_count, 1)
            self.assertEqual(first.duration, 0.5)
            self.assertEqual(second.duration, first.duration)
            self.assertNotEqual(first.width, second.width)
            self.assertFalse(first.preset["labels"])
            self.assertTrue(second.preset["labels"] and preset["labels"])
            self.ops.invalidate_preview()
            self.ops.preview_scene(key, preset, Viewport())
            self.assertEqual(icons.call_count, 2)
        self.assertFalse(self.desktop.moves)

    def test_desktop_and_showcase_previews_do_not_change_saved_coordinates(self):
        self.ops.save(0)
        key = self.store.slot_id(0)
        original = self.desktop.icons()
        scene = self.ops.preview_scene(key, PRESETS["smooth"], Viewport(mode="desktop", monitor="left"))
        self.assertEqual(len(scene.monitors), 1)
        self.assertEqual(set(scene.targets), {VIRTUAL})
        for pattern in ("slide", "circle", "cross", "wave", "gather", "spiral"):
            scene = self.ops.preview_scene(key, PRESETS["smooth"], Viewport(mode="showcase", pattern=pattern))
            self.assertNotEqual(scene.origins, scene.targets)
        self.assertEqual(self.store.layout(key)["icons_snapshot"], original)
        self.assertEqual(self.desktop.icons(), original)
        self.assertFalse(self.desktop.moves)

    def test_import_does_not_overwrite_existing_presets_or_execute_code(self):
        self.store.save_preset(PRESETS["smooth"])
        self.reload()
        key = self.store.settings["preset"]
        self.assertNotEqual(key, "smooth")
        self.assertEqual(self.store.presets[key]["curve"], "ease_in_out")
        with self.assertRaises(ValueError):
            self.store.save_preset(dict(PRESETS["smooth"], shader="untrusted"))
        self.reload()
        self.assertEqual(self.store.settings["preset"], key)

    def test_named_slot_thumbnail_preset_and_detach_survive_reload(self):
        self.ops.save(0, "Studio")
        key = self.store.slot_id(0)
        self.store.assign_preset(key, "digital")
        configure(self.store, {"first_slot_main_color": "#ffbd66", "show_waves": False})
        self.reload()
        slot = view_state(self.ops)["slots"][0]
        self.assertEqual((slot["name"], slot["color"], slot["override"]), ("Studio", "#ffbd66", "digital"))
        self.assertEqual(len(slot["points"]), 2)
        self.assertAlmostEqual(slot["points"][0][0], 20 / 2080)
        self.assertFalse(self.store.settings["show_waves"])
        for transition, expected in ((None, "digital"), ("instant", "instant")):
            self.desktop.data[FILE]["x"] = 300
            self.ops.restore(key, transition)
            self.assertEqual(self.desktop.moves[-1][1], expected)
        self.store.detach(key, 0)
        self.reload()
        self.assertIsNone(self.store.slots[0])
        self.assertEqual(self.store.layout(key)["snapshot_name"], "Studio")

    def test_empty_startup_slot_warns_without_changing_registration_or_accessing_desktop(self):
        self.ops.save(0)
        with patch("src.startup.register") as register:
            configure(self.store, {"restore_from_snapshot_on_system_startup": 0})
            command = autorun_command(self.store.settings)
            self.store.detach(self.store.slot_id(0), 0)
            self.reload()
            self.assertEqual(autorun_command(self.store.settings), command)
            with patch("src.startup.logger") as logger, patch.object(self.desktop, "icons") as icons:
                for argv in (["--startup", "-r", "0", "--exit"], ["-r", "0", "--restore-transition=STUB"]):
                    self.assertIsNone(execute(self.ops, arguments(argv)))
                self.assertEqual(logger.warning.call_count, 2)
                icons.assert_not_called()
            with self.assertRaises(ValueError):
                execute(self.ops, arguments(["-r", "0", "--exit"]))
            with self.assertRaises(ValueError):
                execute(self.ops, arguments(["--startup", "-r", "9"]))
            self.ops.save(0)
            self.desktop.data[FILE]["x"] = 400
            execute(self.ops, arguments(["--startup", "-r", "0"]))
            self.assertEqual(self.desktop.data[FILE]["x"], 220)
            register.assert_called_once_with(command)

    def test_legacy_launch_and_incremental_logon_enumeration(self):
        launch = arguments(["--min", "--restore-transition=STUB"])
        self.assertTrue(launch.min)
        self.assertIsNone(execute(self.ops, launch))
        self.ops.save(0)
        self.desktop.data[FILE]["x"] = 300
        self.desktop.data[VIRTUAL]["x"] = 400
        before = self.desktop.icons()
        responses = iter([DesktopError("not ready"), {}, {FILE: before[FILE]}])
        enumerate_icons = self.desktop.icons

        def read():
            value = next(responses, None)
            if isinstance(value, DesktopError):
                raise value
            return enumerate_icons() if value is None else value

        with patch.object(self.desktop, "icons", side_effect=read), \
                patch.object(self.ops.stop, "wait", return_value=False):
            result = execute(self.ops, arguments(["--restore-transition=STUB", "-r", "0"]))
        self.assertFalse(result.partial)
        self.assertEqual(self.desktop.moves, [({VIRTUAL: (-780, 20), FILE: (220, 120)}, "instant")])
        self.assertEqual(self.store.undo["icons_snapshot"], before)

    def test_startup_wait_is_bounded_for_permanently_missing_items(self):
        self.ops.save(0)
        del self.desktop.data[FILE]
        with patch.object(self.ops.stop, "wait", return_value=False) as wait:
            result = execute(self.ops, arguments(["--startup", "-r", "0"]))
        self.assertFalse(result.partial)
        self.assertEqual(result.missing_count, 1)
        self.assertGreater(wait.call_count, 1)
        self.assertLessEqual(sum(call.args[0] for call in wait.call_args_list), 5)
        self.assertIsNone(self.store.recovery)

    def test_all_missing_skips_cli_restore_including_flag_changes(self):
        self.ops.save(0)
        self.desktop.data.clear()
        self.desktop.bits = AUTO
        with patch.object(self.ops.stop, "wait", return_value=False):
            result = execute(self.ops, arguments(["--startup", "-r", "0", "--exit"]))
        self.assertFalse(result.partial)
        self.assertEqual(result.missing_count, 2)
        self.assertFalse(view_state(self.ops)["slots"][0]["active"])
        self.assertEqual(self.desktop.flags(), AUTO)
        self.assertFalse(self.desktop.moves)
        self.assertIsNone(self.store.undo)
        self.assertIsNone(self.store.recovery)

    def test_missing_icon_allows_follow_up_cli_save_and_keeps_restore_details(self):
        self.ops.save(0)
        del self.desktop.data[VIRTUAL]
        result = execute(self.ops, arguments(["-r", "0", "-s", "1"]))
        self.assertFalse(result.partial)
        self.assertEqual(result.missing_count, 1)
        self.assertIn("Missing: This PC", result.details)
        self.assertIn(VIRTUAL, self.store.layout(self.store.slot_id(0))["icons_snapshot"])
        self.assertNotIn(VIRTUAL, self.store.layout(self.store.slot_id(1))["icons_snapshot"])

    def test_startup_command_and_opt_in_reconnect(self):
        self.ops.save(0)
        with patch("src.startup.register") as register:
            configure(self.store, {"restore_from_snapshot_on_system_startup": 0})
            command = autorun_command(self.store.settings)
            register.assert_called_once_with(command)
            self.assertIn("--restore-transition instant", command)
            self.assertIn("--exit", command)
        worker = Worker(self.ops)
        self.ops.automatic(self.store.slot_id(0), True)
        self.desktop.displays = [RIGHT]
        worker.dispatch("refresh", {})
        self.desktop.data[FILE]["x"] = 10
        self.desktop.displays = [RIGHT, dict(LEFT, id="different-session")]
        worker.dispatch("displays", {})
        self.assertFalse(self.desktop.moves)
        self.assertTrue(view_state(self.ops)["layouts"][0]["mismatch"])
        self.desktop.displays = [RIGHT, LEFT]
        worker.dispatch("displays", {})
        self.assertEqual(self.desktop.data[FILE]["x"], 220)
        self.assertEqual(len(self.desktop.moves), 1)
