"""Configure Windows Startup shortcut pointing pythonw.exe to main.pyw."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
MAIN_SCRIPT = APP_DIR / "main.pyw"
SHORTCUT_NAME = "ScreenAnnotator.lnk"


def get_startup_folder() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def get_shortcut_path() -> Path:
    return get_startup_folder() / SHORTCUT_NAME


def get_pythonw_path() -> Path:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        return exe
    candidate = exe.with_name("pythonw.exe")
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"pythonw.exe not found alongside {exe}")


def is_autostart_enabled() -> bool:
    return get_shortcut_path().exists()


def enable_autostart() -> Path:
    """Create Startup .lnk shortcut pointing pythonw.exe to main.pyw."""
    startup_dir = get_startup_folder()
    startup_dir.mkdir(parents=True, exist_ok=True)
    shortcut_path = get_shortcut_path()
    pythonw = get_pythonw_path()

    def _ps_quote(s: str) -> str:
        return "'" + s.replace("'", "''") + "'"

    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut({_ps_quote(str(shortcut_path))}); "
        f"$sc.TargetPath = {_ps_quote(str(pythonw))}; "
        f"$sc.Arguments = {_ps_quote(chr(34) + str(MAIN_SCRIPT) + chr(34))}; "
        f"$sc.WorkingDirectory = {_ps_quote(str(APP_DIR))}; "
        "$sc.Description = 'ScreenAnnotator Background Study Overlay'; "
        "$sc.Save()"
    )

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        check=True,
        creationflags=creationflags,
        capture_output=True,
        text=True,
    )
    return shortcut_path


def disable_autostart() -> bool:
    """Remove Startup .lnk shortcut if it exists."""
    shortcut = get_shortcut_path()
    if shortcut.exists():
        shortcut.unlink()
        return True
    return False


def toggle_autostart() -> bool:
    """Toggle autostart and return the new enabled state."""
    if is_autostart_enabled():
        disable_autostart()
        return False
    enable_autostart()
    return True


if __name__ == "__main__":
    if "--remove" in sys.argv:
        removed = disable_autostart()
        print("Autostart removed." if removed else "Autostart shortcut not found.")
    elif "--status" in sys.argv:
        print("Enabled" if is_autostart_enabled() else "Disabled")
    else:
        path = enable_autostart()
        print(f"Autostart enabled: {path}")
