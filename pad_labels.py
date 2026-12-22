# pad_labels.py
"""Підписи на кнопках макета: невелика іконка + коротка назва призначеної дії.

Щоб із першого погляду було видно, що робить кожна кнопка (раніше — лише точки й підказка
при наведенні). Довгі назви скорочено, решта переноситься на другий рядок; для програм —
справжня іконка програми.
"""
from urllib.parse import urlsplit

from i18n import tr, N_

# Іконка за дією (точний збіг або префікс ...:)
_ICONS = {
    "MED:PLAY": "play-pause", "MED:NEXT": "next", "MED:PREV": "prev",
    "MED:MUTE": "volume-x", "MED:VOL_UP": "volume", "MED:VOL_DOWN": "volume", "MED:MIC_MUTE": "mic-off",
    "SYS:TASK": "activity", "SYS:DESKTOP": "monitor", "SYS:SNIP": "scissors", "SYS:LOCK": "lock",
    "SYS:SLEEP": "moon", "SYS:PROFILE_NEXT": "profile-goto", "SYS:PROFILE_PREV": "profile-goto",
    "SYS:PROFILE_GOTO:": "profile-goto", "SYS:PROFILE_HOLD:": "layers", "ENC:MODE_TOGGLE": "dial",
    "EXT:YT_": "youtube", "APP_MUTE:": "volume-x", "TEXT:": "type", "URL:": "globe",
    "MACRO:": "sparkles", "MULTI:": "layers", "HOTKEY:mouse_": "mouse", "HOTKEY:": "keyboard",
    "HOTKEY:win+e": "folder", "HOTKEY:ctrl+c": "copy",
    # центр крутилки
    "ENC:VOL": "volume", "ENC:SCROLL": "mouse", "ENC:ZOOM": "zoom", "ENC:BRIGHTNESS": "brightness",
    "ENC:UNDO_REDO": "undo", "ENC:APP:": "mixer", "ENC:YT_": "youtube", "ENC:TIMELINE": "timeline",
}

# Коротші назви, ніж у списках (кнопка — 90 px)
_SHORT = {
    "MED:PLAY": N_("Пауза / пуск"), "MED:MUTE": N_("Без звуку"), "MED:MIC_MUTE": N_("Мікрофон"),
    "SYS:DESKTOP": N_("Робочий стіл"), "SYS:LOCK": N_("Блокування"), "SYS:SLEEP": N_("Сон"),
    "SYS:TASK": N_("Диспетчер завдань"), "SYS:SNIP": N_("Знімок екрана"),
    "ENC:MODE_TOGGLE": N_("Режим крутилки"), "HOTKEY:mouse_middle": N_("Середня кнопка"),
    "HOTKEY:alt+tab": "Alt+Tab", "HOTKEY:win+e": N_("Провідник"),
}


def icon_name(act):
    if not act or act == "NONE":
        return None
    if act in _ICONS:
        return _ICONS[act]
    best = None
    for key, name in _ICONS.items():
        if key.endswith((":", "_")) and act.startswith(key) and (best is None or len(key) > len(best[0])):
            best = (key, name)
    return best[1] if best else None


def _pretty_combo(combo):
    from keyboard_view import key_label, combo_keys
    parts = [key_label(k, chip=True) for k in combo_keys(combo)]
    joined = "+".join(parts)
    # довгі комбінації — з пробілами, щоб переносились на другий рядок
    return (" + ".join(parts) if len(joined) > 10 else joined) or combo


def caption(act, get_fname, launch_label=None, profile_name=None):
    """Коротка назва дії для кнопки макета."""
    if not act or act == "NONE":
        return ""
    if act in _SHORT:
        return tr(_SHORT[act])
    kind = act.split(":", 1)[0]
    value = act.split(":", 1)[1] if ":" in act else ""
    if act.startswith(("SYS:PROFILE_GOTO:", "SYS:PROFILE_HOLD:")) and profile_name:
        try:
            name = profile_name(int(act.rsplit(":", 1)[1]))
        except ValueError:
            name = ""
        return f"→ {name}" if "GOTO" in act else name      # тимчасовий — іконка «шари», пояснення в підказці
    if kind == "HOTKEY":
        name = get_fname(act)
        from keyboard_view import combo_label
        return name if name not in (value.upper(), combo_label(value)) else _pretty_combo(value)
    if kind == "EXT":
        name = get_fname(act)
        name = name.split(": ", 1)[-1]          # «YouTube: вперед 10 с» — марка вже в іконці
        return name[:1].upper() + name[1:]
    if kind == "URL":
        try:
            host = urlsplit(value if "://" in value else "https://" + value).netloc or value
        except ValueError:
            host = value
        return host[4:] if host.startswith("www.") else host
    if kind == "TEXT":
        return f"«{value.strip()}»"
    if kind in ("EXE", "APP") and launch_label:
        return launch_label(act)
    if kind == "MACRO":
        return value
    if kind == "MULTI":
        return value
    return get_fname(act)


def primary_action(triggers):
    """Дія, яку показувати на кнопці: клік, а якщо його немає — утримання чи подвійний клік."""
    for slot in ("tap", "hold", "dtap"):
        a = triggers.get(slot, "NONE")
        if a and a != "NONE":
            return a
    return "NONE"


def wrap_lines(text, fm, width, max_lines=2):
    """Перенесення за словами в max_lines рядків; останній рядок обрізається «…»."""
    from PySide6.QtCore import Qt
    words = text.split()
    lines, cur = [], ""
    for i, w in enumerate(words):
        cand = f"{cur} {w}".strip()
        if fm.horizontalAdvance(cand) <= width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines - 1:
                cur = " ".join(words[i:])
                break
    if cur:
        lines.append(cur)
    lines = lines[:max_lines]
    return [fm.elidedText(ln, Qt.TextElideMode.ElideRight, width) for ln in lines]
