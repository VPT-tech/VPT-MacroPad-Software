# autostart.py
"""Автозапуск програми разом з Windows.

Основний спосіб — завдання Планувальника (запуск без запиту UAC і без затримки). Створити його може
лише адміністратор, тож без прав адміністратора галочка в налаштуваннях раніше мовчки знімалась.
Тепер у такому разі програма записує себе в автозавантаження користувача (реєстр HKCU\\...\\Run),
для якого права не потрібні.
"""
import os
import subprocess
import sys

TASK_NAME = "VPT_MacroPad_AutoStart"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "VPT_MacroPad"
NO_WINDOW = 0x08000000


def command():
    """Команда запуску: .exe програми або pythonw зі скриптом, згорнутою в трей."""
    if getattr(sys, "frozen", False):
        return f'"{os.path.abspath(sys.executable)}" --tray'
    argv0 = os.path.abspath(sys.argv[0])
    if argv0.lower().endswith(".exe"):
        return f'"{argv0}" --tray'
    py = os.path.abspath(sys.executable)
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.path.exists(pyw):
        py = pyw
    return f'"{py}" "{argv0}" --tray'


def _schtasks(*args):
    try:
        r = subprocess.run(["schtasks", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=NO_WINDOW, timeout=8)
        return r.returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _run_key(value=None, delete=False):
    """Читає (без аргументів), записує або видаляє запис автозавантаження користувача."""
    try:
        import winreg
    except ImportError:
        return False
    try:
        if value is None and not delete:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                return bool(winreg.QueryValueEx(k, RUN_VALUE)[0])
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            if delete:
                winreg.DeleteValue(k, RUN_VALUE)
            else:
                winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, value)
        return True
    except OSError:
        return False


def is_enabled():
    return _run_key() or _schtasks("/Query", "/TN", TASK_NAME)


def set_enabled(enable):
    if enable:
        if _schtasks("/Create", "/F", "/TN", TASK_NAME, "/TR", command(), "/SC", "ONLOGON", "/RL", "HIGHEST"):
            _run_key(delete=True)       # не запускати двічі
            return True
        return _run_key(command())
    _schtasks("/Delete", "/TN", TASK_NAME, "/F")
    _run_key(delete=True)
    return not is_enabled()
