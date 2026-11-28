"""Inicio opcional de la aplicación con la sesión del usuario en Windows."""
import subprocess
import sys
from pathlib import Path

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Seven707DesktopAI"


def enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            winreg.QueryValueEx(key, NAME)
    except FileNotFoundError:
        return False
    return True


def configure(enabled):
    import winreg
    if enabled:
        executable = Path(sys.executable)
        if getattr(sys, "frozen", False):
            command = subprocess.list2cmdline([str(executable)])
        else:
            pythonw = executable.with_name("pythonw.exe")
            command = subprocess.list2cmdline([
                str(pythonw if pythonw.exists() else executable), str(Path(__file__).resolve().parents[1] / "run_seven.py")
            ])
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command)
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, NAME)
        except FileNotFoundError:
            pass
