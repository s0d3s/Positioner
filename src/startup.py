"""Windows logon command and command line actions. No GUI/event loop required."""

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Optional

from loguru import logger

import version

from .data_manager import DataManager
from .domain import AppSettings
from .operations import Operations, Result


def autorun_command(settings: AppSettings) -> Optional[str]:
    slot = settings["restore_from_snapshot_on_system_startup"]
    if not settings["launch_on_system_startup"] and slot < 0:
        return None
    args = [sys.executable]
    if not getattr(sys, "frozen", False):
        args.append(str(Path(version.ENTRY_POINT_DIR) / "main.py"))
    if not settings["launch_on_system_startup"]:
        args.append("--exit")
    if settings["start_minimized"]:
        args.append("--min")
    if slot >= 0:
        args += ["--startup", "--restore-slot", str(slot), "--restore-transition", settings["startup_preset"]]
    return subprocess.list2cmdline(args)


def register(command: Optional[str]) -> None:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                        0, winreg.KEY_SET_VALUE) as key:
        if command is None:
            try:
                winreg.DeleteValue(key, version.exe_target_name)
            except FileNotFoundError:
                return
        else:
            winreg.SetValueEx(key, version.exe_target_name, 0, winreg.REG_SZ, command)


def configure(store: DataManager, changes: dict) -> None:
    store.validate_settings(changes)
    previous = autorun_command(store.settings)
    command = autorun_command({**store.settings, **changes})
    if previous != command:
        register(command)
    try:
        store.update(changes)
    except (OSError, ValueError, TypeError):
        if previous != command:
            register(previous)
        raise


def arguments(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Save and restore desktop layouts")
    parser.add_argument("--exit", action="store_true", help="Execute actions without the GUI")
    parser.add_argument("--min", action="store_true", help="Start minimized")
    parser.add_argument("--startup", action="store_true", help="Wait for Explorer at logon")
    parser.add_argument("--restore-slot", "-r", type=int, help="Restore a zero-based slot")
    parser.add_argument("--restore-transition", "-rt", help="Override the transition preset ID")
    parser.add_argument("--save-slot", "-s", type=int, help="Capture and bind a zero-based slot")
    parser.add_argument("--list-transitions", action="store_true", help="List presets and exit")
    parser.add_argument("--delete-autorun", action="store_true")
    args = parser.parse_args(argv)
    # Old logon commands always included the placeholder, even for launch-only.
    if args.restore_transition == "STUB":
        args.startup = True
        args.restore_transition = None
    if args.restore_transition and args.restore_slot is None:
        parser.error("--restore-transition requires --restore-slot")
    return args


def execute(ops: Operations, args: argparse.Namespace) -> Optional[Result]:
    result = None
    slot = args.restore_slot
    if slot is not None:
        if args.startup and 0 <= slot < len(ops.store.slots) and not ops.store.slots[slot]:
            logger.warning("Skipping startup restore: quick slot {} is empty", slot)
        else:
            transition = args.restore_transition or ("instant" if args.startup else None)
            result = ops.restore(ops.store.slot_id(slot), transition, startup=args.startup)
            if result.partial:
                return result
    if args.save_slot is not None:
        saved = ops.save(args.save_slot)
        if result and result.missing_count:
            return Result(f"{result.message}. {saved.message}", details=result.details,
                          missing_count=result.missing_count)
        result = saved
    return result
