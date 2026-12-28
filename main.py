import sys
from pathlib import Path

from PySide6.QtCore import QLockFile

import version
from src.data_manager import DataManager
from src.desktop import DesktopError, RustDesktop
from src.logger import logger
from src.operations import Operations, Result
from src.startup import arguments, execute, register


def main() -> int:
    args = arguments()
    directory = Path(version.ENTRY_POINT_DIR) / "configs"
    if args.list_transitions:
        for key, preset in DataManager(directory).presets.items():
            print(f"{key}\t{preset['name']}")
        return 0
    if args.delete_autorun:
        register(None)
    directory.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(directory / "desktop.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise DesktopError("Positioner is already running or the configuration is locked")
    try:
        ops = Operations(DataManager(directory), RustDesktop())
        try:
            result = execute(ops, args)
        except (OSError, ValueError, DesktopError) as error:
            if args.exit:
                raise
            logger.exception("Startup action failed")
            result = Result(str(error), True)
        if result:
            logger.info("{}", result.message)
        if args.exit:
            return 2 if result and result.partial else 0
        from src.positioner import run_gui
        return run_gui(ops, args.min, result)
    finally:
        lock.unlock()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, DesktopError) as error:
        logger.exception("Positioner: {}", error)
        sys.exit(1)
