"""Start-at-logon settings for the AdjutantVoice scheduled tasks.

AV_START_SERVER_AT_LOGON and AV_START_TRAY_AT_LOGON in ~/.adjutantvoice/.env turn
the logon trigger of the "AdjutantVoice MCP" and "AdjutantVoice Tray" tasks on or
off. The tasks themselves stay registered, so starting them by hand (tray menu,
shortcut, schtasks /Run) still works.

Applied by install.ps1 and on every watchdog run, so an .env change takes effect
within a few minutes (and always before the next logon), with no reinstall.

    python autostart.py sync     # apply now; prints what changed
"""
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import psutil

AV_HOME = Path.home() / ".adjutantvoice"
SERVER_TASK = "AdjutantVoice MCP"
TRAY_TASK = "AdjutantVoice Tray"
# Touched by the launchers each time they start (see run_mcp_server.pyw, run_tray.pyw).
SERVER_STARTED = AV_HOME / "server.started"
TRAY_STARTED = AV_HOME / "tray.started"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


def load_settings():
    """The AdjutantVoice settings plus this setup's own keys (same .env, AV_ prefix)."""
    from adjutantvoice.config import Settings

    class SetupSettings(Settings):
        start_server_at_logon: bool = True
        start_tray_at_logon: bool = True

    return SetupSettings()


def wanted(settings) -> dict:
    return {SERVER_TASK: settings.start_server_at_logon, TRAY_TASK: settings.start_tray_at_logon}


def logon_trigger_enabled(task: str):
    """True/False for the task's logon trigger, or None if the task or trigger doesn't exist."""
    result = subprocess.run(["schtasks", "/Query", "/TN", task, "/XML"], capture_output=True,
                            creationflags=NO_WINDOW)
    if result.returncode != 0:
        return None
    # schtasks claims UTF-16 but writes the console code page; the XML itself is ASCII here.
    text = result.stdout.decode("mbcs" if sys.platform == "win32" else "utf-8", errors="replace")
    text = re.sub(r"^<\?xml[^>]*\?>", "", text.strip())
    trigger = ET.fromstring(text).find("t:Triggers/t:LogonTrigger", _NS)
    if trigger is None:
        return None
    enabled = trigger.find("t:Enabled", _NS)
    return enabled is None or enabled.text.strip().lower() == "true"


def set_logon_trigger(task: str, enabled: bool) -> bool:
    script = (
        f"$t = Get-ScheduledTask -TaskName '{task}'; "
        "foreach ($tr in $t.Triggers) { if ($tr.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger') "
        f"{{ $tr.Enabled = ${str(enabled).lower()} }} }}; "
        "Set-ScheduledTask -InputObject $t | Out-Null"
    )
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, creationflags=NO_WINDOW)
    return result.returncode == 0


def sync(settings=None) -> list[str]:
    """Make the tasks' logon triggers match the settings; returns a line per change."""
    settings = settings or load_settings()
    changes = []
    for task, want in wanted(settings).items():
        current = logon_trigger_enabled(task)
        if current is None or current == want:
            continue
        ok = set_logon_trigger(task, want)
        verb = "on" if want else "off"
        changes.append(f"start at logon {verb} for task '{task}'" + ("" if ok else ": FAILED"))
    return changes


def session_start() -> float:
    """When the current user signed in (falls back to boot time)."""
    user = os.environ.get("USERNAME", "").lower()
    times = [u.started for u in psutil.users() if u.name.lower() == user and u.started]
    return max(times) if times else psutil.boot_time()


def started_this_session(marker: Path) -> bool:
    """True if a launcher touched *marker* since the user signed in."""
    try:
        return marker.stat().st_mtime >= session_start()
    except OSError:
        return False


def touch(marker: Path) -> None:
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except OSError:
        pass


if __name__ == "__main__":
    if sys.argv[1:] != ["sync"]:
        sys.exit("usage: python autostart.py sync")
    for line in sync() or ["start-at-logon settings already applied"]:
        print(line)
