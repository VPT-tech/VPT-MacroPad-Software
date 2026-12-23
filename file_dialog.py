# file_dialog.py
"""Системні вікна Windows «Відкрити», «Вибрати папку» і «Зберегти».

Саме вікно показує окремий процес (file_dialog_helper.py — там пояснено чому), а програма чекає
відповіді у звичайному циклі подій: макропад, таймери й індикатори працюють далі. Якщо провідник
аварійно закрився, програма це переживає, пропонує спробувати ще раз і пише в журнал, що сталося.
Поза Windows (тести, знімки екрана) — QFileDialog.
"""
import json
import logging
import os
import sys

from PySide6.QtCore import QEventLoop, QProcess, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from i18n import tr

log = logging.getLogger("vpt")
_active = None                       # поки одне вікно відкрито, друге не відкриваємо


def open_file(parent, title, filters, purpose, start_dir=""):
    """filters — [(назва, "*.exe;*.lnk"), …]. Повертає шлях або "" (скасовано)."""
    return _ask(parent, {"mode": "open", "title": title, "filters": filters, "purpose": purpose,
                         "start_dir": start_dir})


def open_folder(parent, title, purpose="folder", start_dir=""):
    return _ask(parent, {"mode": "folder", "title": title, "purpose": purpose, "start_dir": start_dir})


def save_file(parent, title, name, filters, purpose):
    return _ask(parent, {"mode": "save", "title": title, "name": name, "filters": filters, "purpose": purpose})


def helper_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--file-dialog"]          # зібрана програма: main.py передасть керування
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "file_dialog_helper.py")]


def _ask(parent, request):
    if _active is not None:
        return ""
    if sys.platform != "win32":
        path = _qt_dialog(parent, request)
    else:
        while True:
            path, failure = run_helper(parent, request)
            if failure is None or not _retry(parent, failure):
                break
    return os.path.normpath(path) if path else ""


def _retry(parent, failure):
    log.warning("file dialog process failed: %s", failure)
    import crash_report
    crash_report.log_last_crash_later()
    return QMessageBox.question(
        parent, tr("Провідник Windows"),
        tr("Провідник Windows несподівано закрився. Програма працює далі.\n\nВідкрити його ще раз?"),
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes


def run_helper(parent, request, command=None):
    """-> (шлях, None) або ("", причина збою)."""
    global _active
    owner = parent.window() if parent is not None else None
    hwnd = int(owner.winId()) if owner is not None else 0
    cmd = (command or helper_command()) + [json.dumps(dict(request, owner=hwnd, app_pid=os.getpid()))]

    proc = _active = QProcess()
    loop = QEventLoop()
    busy = [True]
    out = bytearray()

    def show_ready():
        if busy[0]:
            busy[0] = False
            QApplication.restoreOverrideCursor()

    def read():
        out.extend(bytes(proc.readAllStandardOutput()))
        if b"ready" in out:
            show_ready()
    proc.readyReadStandardOutput.connect(read)
    proc.finished.connect(lambda *_: loop.quit())
    proc.errorOccurred.connect(lambda err: loop.quit() if err == QProcess.ProcessError.FailedToStart else None)
    QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
    try:
        proc.start(cmd[0], cmd[1:])
        if proc.state() != QProcess.ProcessState.NotRunning:
            _allow_foreground(proc.processId())
            loop.exec()
        read()
        if proc.state() != QProcess.ProcessState.NotRunning:
            proc.kill()                        # програму закривають, а вікно ще відкрите
            proc.waitForFinished(1000)
            return "", None
        for line in out.decode("utf-8", "replace").splitlines():
            if line.startswith("{"):
                return json.loads(line).get("path") or "", None
        err = bytes(proc.readAllStandardError()).decode("utf-8", "replace").strip()
        return "", f"{proc.error().name}, exit code {proc.exitCode() & 0xFFFFFFFF:#x} {err[-600:]}".strip()
    finally:
        show_ready()
        _active = None
        if owner is not None:
            _restore_owner(owner, hwnd)


def _allow_foreground(pid):
    try:
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(int(pid))
    except Exception:
        pass


def _restore_owner(owner, hwnd):
    """Поки вікно відкрите, Windows тримає наше заблокованим. Після збою провідника розблокувати його нікому."""
    try:
        import ctypes
        from ctypes import wintypes
        enable = ctypes.WinDLL("user32").EnableWindow
        enable.argtypes = [wintypes.HWND, wintypes.BOOL]
        enable(hwnd, True)
    except Exception:
        pass
    try:
        owner.activateWindow()
    except RuntimeError:
        pass


def _qt_dialog(parent, request):
    title, start = request["title"], request.get("start_dir") or ""
    if request["mode"] == "folder":
        return QFileDialog.getExistingDirectory(
            parent, title, start, QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks)
    flt = ";;".join(f"{name} ({spec.replace(';', ' ')})" for name, spec in request["filters"])
    if request["mode"] == "save":
        return QFileDialog.getSaveFileName(parent, title, request["name"], flt)[0]
    return QFileDialog.getOpenFileName(parent, title, start, flt,
                                       options=QFileDialog.Option.DontResolveSymlinks)[0]
