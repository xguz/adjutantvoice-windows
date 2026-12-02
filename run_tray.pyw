"""Windowless launcher for the AdjutantVoice tray icon (run with the venv's pythonw.exe).

Started at logon by the "AdjutantVoice Tray" scheduled task, and by the
"AdjutantVoice Tray" shortcuts. If the tray is already running, this opens its
panel instead of adding a second icon. Output goes to ~/.adjutantvoice/tray.log.
"""
import logging
import sys
from pathlib import Path

if __name__ == "__main__":
    home = Path.home() / ".adjutantvoice"
    log_path = home / "tray.log"
    try:  # append (a second launch must not wipe the running tray's log), rotated when big
        if log_path.exists() and log_path.stat().st_size > 256 * 1024:
            log_path.replace(log_path.with_name("tray.log.1"))
    except OSError:
        pass  # still open by the running tray
    log = open(log_path, "a", buffering=1, encoding="utf-8")
    sys.stdout = sys.stderr = log
    logging.basicConfig(level=logging.INFO, stream=log, format="%(asctime)s %(levelname)s %(message)s")

    # Tells the watchdog the tray was wanted this session (see autostart.py).
    (home / "tray.started").touch()

    from adjutantvoice.tray import main

    main()
