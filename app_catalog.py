# app_catalog.py
"""Встановлені програми Windows і запуск дій «Запуск».

Каталог програм збирається так само, як їх бачить меню «Пуск»:
  * ярлики з тек меню «Пуск» (усіх користувачів і поточного) — звичайні програми, зокрема
    ті, що ставляться у %LOCALAPPDATA% (Claude, Discord, Spotify з сайту тощо). Запускаються
    через сам ярлик, тож зберігаються його параметри (напр. Update.exe --processStart ...);
  * Get-StartApps (PowerShell) — додатково програми з Microsoft Store (Spotify, Калькулятор…),
    у яких немає ярлика-файла. Запускаються через shell:AppsFolder\\<AppID>.

Дії:
  EXE:<шлях>   — програма, ярлик (.lnk), файл або папка (відкривається у Провіднику);
  APP:<AppID>  — програма з меню «Пуск» без файла (Microsoft Store);
  URL:<адреса> — сайт або посилання протоколу (steam://, spotify:, mailto: …);
  CMD:<команда>— стара дія «Швидкий запуск» (напр. "start spotify:"), лишається сумісною.
"""
import json
import os
import re
import subprocess
import sys
import threading

from i18n import tr

CREATE_NO_WINDOW = 0x08000000

# Ярлики, які не є програмами: видалення, довідка, сайти, ліцензії
_JUNK = re.compile(
    r"uninstall|unins\d|deinstall|видалити|видалення|деінстал|удалить|удаление|"
    r"read ?me|readme|help|довідк|справк|manual|documentation|документац|"
    r"license|ліценз|лиценз|release notes|changelog|what'?s new|website|web site|"
    r"\bfaq\b|support|підтримк|поддержк|eula", re.IGNORECASE)
_LINK_EXT = (".lnk", ".appref-ms")


class AppEntry:
    __slots__ = ("name", "action", "path", "source")

    def __init__(self, name, action, path="", source="menu"):
        self.name = name
        self.action = action
        self.path = path            # файл ярлика / програми (для іконки); "" для Store
        self.source = source        # "menu" — ярлик меню «Пуск», "store" — Get-StartApps

    def __repr__(self):
        return f"AppEntry({self.name!r}, {self.action!r})"


def is_junk(name):
    return bool(_JUNK.search(name or ""))


def start_menu_dirs():
    dirs = []
    for base in (os.environ.get("PROGRAMDATA"), os.environ.get("APPDATA")):
        if base:
            d = os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs")
            if os.path.isdir(d):
                dirs.append(d)
    return dirs


def scan_start_menu(dirs=None):
    """Ярлики програм з тек меню «Пуск». Однакові назви (є в обох теках) — один раз."""
    seen, out = set(), []
    for root_dir in (start_menu_dirs() if dirs is None else dirs):
        for root, _subdirs, files in os.walk(root_dir):
            for fn in sorted(files):
                stem, ext = os.path.splitext(fn)
                if ext.lower() not in _LINK_EXT or is_junk(stem):
                    continue
                key = stem.strip().lower()
                if key in seen:
                    continue
                seen.add(key)
                path = os.path.join(root, fn)
                out.append(AppEntry(stem.strip(), f"EXE:{path}", path, "menu"))
    return out


def parse_start_apps(text):
    """Вивід `Get-StartApps | ConvertTo-Json` -> [(назва, AppID)]. Один запис — об'єкт, кілька — список."""
    try:
        data = json.loads(text or "[]")
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        name, app_id = (item.get("Name") or "").strip(), (item.get("AppID") or "").strip()
        if name and app_id:
            out.append((name, app_id))
    return out


def query_start_apps(timeout=20):
    """Список програм меню «Пуск» з PowerShell (Windows 10/11). Порожній — якщо недоступно."""
    if sys.platform != "win32":
        return []
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
           "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
           "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return parse_start_apps(r.stdout.decode("utf-8", "replace"))
    except Exception:
        return []


def merge_catalog(menu_entries, start_apps):
    """Ярлики + програми з Get-StartApps, яких немає серед ярликів (Microsoft Store), за абеткою."""
    names = {e.name.lower() for e in menu_entries}
    out = list(menu_entries)
    for name, app_id in start_apps:
        key = name.lower()
        if key in names or is_junk(name) or app_id.lower().startswith(("http://", "https://")):
            continue
        names.add(key)
        out.append(AppEntry(name, f"APP:{app_id}", "", "store"))
    out.sort(key=lambda e: e.name.lower())
    return out


def display_name(action, labels=None):
    """Назва дії запуску для списків і підказок."""
    if labels and action in labels:
        return labels[action]
    if action.startswith("EXE:"):
        path = action.split(":", 1)[1].rstrip("\\/")
        base = os.path.basename(path.replace("\\", "/").rstrip("/")) or path
        stem, ext = os.path.splitext(base)
        return stem if ext.lower() in (".exe", ".lnk", ".appref-ms", ".bat", ".cmd", ".url") else base
    if action.startswith("APP:"):
        app_id = action.split(":", 1)[1]
        return re.split(r"[!\\/]", app_id)[-1] or app_id
    return action.split(":", 1)[-1]


# ------------------------------------------------------------------ запуск
_SCHEME = re.compile(r"^([a-z][a-z0-9+.\-]*):(.*)$", re.IGNORECASE)


def normalize_url(url):
    """Сайт без схеми -> https://…; посилання протоколів (steam://, spotify:, mailto:) — як є."""
    url = (url or "").strip()
    m = _SCHEME.match(url)
    if m and not (m.group(2)[:1].isdigit() or "." in m.group(1)):
        return url          # уже має схему (а не «сайт:порт»)
    return "https://" + url


_LOCAL_PATH = re.compile(r"^(?:[a-z]:[\\/]|\\\\[^\\/])", re.IGNORECASE)


def action_from_text(text):
    """Введене в поле «Сайт» -> дія. Шлях до папки чи файла (скопійований з Провідника, можна в лапках)
    відкривається як папка / файл, а не як сайт."""
    text = (text or "").strip()
    path = text.strip('"').strip()
    if _LOCAL_PATH.match(path):
        return f"EXE:{path}"
    return f"URL:{text}" if text else ""


def is_folder(action):
    return action.startswith("EXE:") and os.path.isdir(action.split(":", 1)[1])


def _com_init():
    """ShellExecute (відкриття файлів, сайтів, протоколів) потребує COM у потоці, що його викликає."""
    if sys.platform != "win32":
        return False
    try:
        # COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE
        return ctypes_ole32().CoInitializeEx(None, 0x2 | 0x4) in (0, 1)
    except Exception:
        return False


def ctypes_ole32():
    import ctypes
    return ctypes.windll.ole32


def _com_uninit(inited):
    if inited:
        try:
            ctypes_ole32().CoUninitialize()
        except Exception:
            pass


def _startfile(target, cwd=None):
    try:
        os.startfile(target, cwd=cwd) if cwd else os.startfile(target)
    except TypeError:       # Python < 3.10: без cwd
        os.startfile(target)


def launch_target(action):
    """Виконує одну дію запуску (у поточному потоці). Повертає None або текст помилки."""
    kind, _, value = action.partition(":")
    value = value.strip()
    if kind == "EXE":
        path = os.path.normpath(value)
        if not os.path.exists(path):
            return tr("Не знайдено: {name}", name=display_name(action))
        if os.path.isdir(path):
            _startfile(path)
        else:
            # Робоча тека — тека програми: багато програм (ігри, портативні) інакше не стартують
            _startfile(path, cwd=os.path.dirname(path) or None)
    elif kind == "APP":
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{value}"])
    elif kind == "URL":
        _startfile(normalize_url(value))
    elif kind == "CMD":
        m = re.match(r"^start\s+(\"[^\"]*\"\s+)?(\S+)\s*$", value, re.IGNORECASE)
        if m:                       # "start spotify:" -> відкрити протокол напряму, без консолі
            _startfile(m.group(2))
        else:
            subprocess.Popen(value, shell=True, creationflags=CREATE_NO_WINDOW)
    else:
        return tr("Невідома дія: {action}", action=action)
    return None


def launch_in_background(actions_with_delays, on_error=None):
    """Запускає послідовність [(дія, пауза_після_с)] в окремому потоці з ініціалізованим COM."""
    def run():
        inited = _com_init()
        try:
            for i, (act, delay) in enumerate(actions_with_delays):
                try:
                    err = launch_target(act)
                except Exception as e:      # noqa: BLE001 — програма не має падати через одну дію
                    err = f"{display_name(act)}: {e}"
                if err and on_error:
                    on_error(err)
                if i < len(actions_with_delays) - 1:
                    try:
                        threading.Event().wait(max(0.0, min(60.0, float(delay))))
                    except (TypeError, ValueError):
                        threading.Event().wait(0.5)
        finally:
            _com_uninit(inited)
    t = threading.Thread(target=run, daemon=True, name="launch")
    t.start()
    return t
