# config.py
import os

from i18n import N_

APPDATA_DIR = os.getenv('APPDATA', os.path.expanduser("~"))
CONFIG_FILE = os.path.join(APPDATA_DIR, "macropad_config.json")
APP_PATH_CACHE = {}

BG_MAIN = "#0a0a0a"
BG_PANEL = "#111111"
BG_HOVER = "#1f1f1f"
ACCENT = "#00e5ff"
TEXT_MAIN = "#ffffff"
TEXT_SUB = "#888888"
BTN_DANGER = "#ff3366"

# Режими макросу: внутрішні значення (у конфігу та прошивці) -> назви в інтерфейсі
MACRO_MODE_LABELS = {
    "One Shot": N_("Один раз"),
    "Repeat while held": N_("Повторювати, поки тримаю"),
    "Toggle": N_("Увімк / вимк повтор"),
}
MACRO_MODE_KEYS = list(MACRO_MODE_LABELS)

FRIENDLY_NAMES = {
    "NONE": N_("НЕ ПРИЗНАЧЕНО"),
    "ENC:VOL": N_("Гучність системи"),
    "ENC:SCROLL": N_("Прокрутка"),
    "ENC:BRIGHTNESS": N_("Яскравість монітора"),
    "ENC:ZOOM": N_("Масштаб"),
    "ENC:TIMELINE": N_("Таймлайн (← / →)"),      # прибрано зі списку, лишилось для старих конфігів
    "ENC:BRUSH": N_("Розмір пензля ([ / ])"),    # прибрано зі списку, лишилось для старих конфігів
    "ENC:UNDO_REDO": N_("Скасувати / повторити"),
    "ENC:MODE_TOGGLE": N_("Перемкнути режим крутилки"),
    "SYS:SLEEP": N_("Режим сну"),
    "SYS:SNIP": N_("Знімок екрана"),
    "SYS:TASK": N_("Диспетчер завдань"),
    "SYS:DESKTOP": N_("Згорнути всі вікна"),
    "SYS:LOCK": N_("Заблокувати ПК"),
    "SYS:PROFILE_NEXT": N_("Наступний профіль"),
    "SYS:PROFILE_PREV": N_("Попередній профіль"),
    "MED:PLAY": N_("Пауза / відтворення"),
    "MED:NEXT": N_("Наступний трек"),
    "MED:PREV": N_("Попередній трек"),
    "MED:MUTE": N_("Вимкнути звук"),
    "MED:MIC_MUTE": N_("Вимкнути мікрофон"),
    "MED:VOL_UP": N_("Гучність +"),
    "MED:VOL_DOWN": N_("Гучність −"),
    "HOTKEY:ctrl+c": N_("Копіювати"),
    "HOTKEY:ctrl+v": N_("Вставити"),
    "HOTKEY:ctrl+x": N_("Вирізати"),
    "HOTKEY:ctrl+z": N_("undo::Скасувати"),
    "HOTKEY:ctrl+a": N_("Виділити все"),
    "HOTKEY:ctrl+s": N_("Зберегти"),
    "HOTKEY:alt+f4": N_("Закрити вікно"),
    "HOTKEY:ctrl+y": N_("Повторити"),
    "HOTKEY:ctrl+f": N_("Пошук"),
    "HOTKEY:alt+tab": N_("Перемкнути вікно"),
    "HOTKEY:win+e": N_("Провідник"),
    "HOTKEY:ctrl+0": N_("Масштаб 100%"),
    "HOTKEY:ctrl+t": N_("Нова вкладка"),
    "HOTKEY:ctrl+w": N_("Закрити вкладку"),
    "HOTKEY:ctrl+tab": N_("Наступна вкладка"),
    "HOTKEY:ctrl+shift+tab": N_("Попередня вкладка"),
    "HOTKEY:mouse_middle": N_("Середня кнопка миші"),
    "HOTKEY:backspace": "Backspace",
    "HOTKEY:left": N_("Стрілка ←"),
    "HOTKEY:right": N_("Стрілка →"),
    "HOTKEY:up": N_("Стрілка ↑"),
    "HOTKEY:down": N_("Стрілка ↓"),
    "HOTKEY:num enter": "Num Enter",
    "CMD:start spotify:": "Spotify",
    "EXT:YT_FWD": N_("YouTube: вперед"),
    "EXT:YT_BACK": N_("YouTube: назад"),
    "EXT:YT_PLAYPAUSE": N_("YouTube: пауза / відтворення"),
    "EXT:YT_NEXT": N_("YouTube: наступне відео"),
    "EXT:YT_PREV": N_("YouTube: попереднє відео"),
    "EXT:YT_RESTART": N_("YouTube: на початок"),
    "EXT:YT_VOL_UP": N_("YouTube: гучність +"),
    "EXT:YT_VOL_DOWN": N_("YouTube: гучність −"),
    "EXT:YT_MUTE": N_("YouTube: звук вкл / викл"),
    "EXT:YT_SPEED_UP": N_("YouTube: швидкість +"),
    "EXT:YT_SPEED_DOWN": N_("YouTube: швидкість −"),
    "EXT:YT_SPEED_RESET": N_("YouTube: швидкість 1×"),
    "EXT:YT_CAPTIONS": N_("YouTube: субтитри"),
    "EXT:YT_THEATER": N_("YouTube: режим кінотеатру"),
    "EXT:YT_LIKE": N_("YouTube: лайк"),
    "ENC:YT_SEEK": N_("YouTube: перемотка"),
    "ENC:YT_VOL": N_("YouTube: гучність плеєра"),
    "ENC:YT_SPEED": N_("YouTube: швидкість")
}

# Дії YouTube для кнопок: значення дії -> команда розширенню браузера (WebSocket).
# YT_PLAYPAUSE / YT_FWD:n / YT_BACK:n розуміє і старе розширення; решта — розширення 2.0+.
YT_BUTTON_COMMANDS = {
    "EXT:YT_PLAYPAUSE": "YT_PLAYPAUSE",
    "EXT:YT_NEXT": "YT_NEXT",
    "EXT:YT_PREV": "YT_PREV",
    "EXT:YT_RESTART": "YT_RESTART",
    "EXT:YT_VOL_UP": "YT_VOL:5",
    "EXT:YT_VOL_DOWN": "YT_VOL:-5",
    "EXT:YT_MUTE": "YT_MUTE",
    "EXT:YT_SPEED_UP": "YT_SPEED:0.25",
    "EXT:YT_SPEED_DOWN": "YT_SPEED:-0.25",
    "EXT:YT_SPEED_RESET": "YT_SPEED:=1",
    "EXT:YT_CAPTIONS": "YT_CAPTIONS",
    "EXT:YT_THEATER": "YT_THEATER",
    "EXT:YT_LIKE": "YT_LIKE",
}
YT_ENCODER_ACTIONS = ("ENC:YT_SEEK", "ENC:YT_VOL", "ENC:YT_SPEED")


def yt_command_for_action(act):
    """Команда розширенню для дії кнопки (EXT:YT_...) або None."""
    if act in YT_BUTTON_COMMANDS:
        return YT_BUTTON_COMMANDS[act]
    for prefix, cmd in (("EXT:YT_FWD", "YT_FWD"), ("EXT:YT_BACK", "YT_BACK")):
        if act == prefix or act.startswith(prefix + ":"):
            arg = act[len(prefix) + 1:]
            try:
                secs = max(1, min(600, int(float(arg)))) if arg else 10
            except ValueError:
                secs = 10
            return f"{cmd}:{secs}"
    return None


def yt_command_for_rotation(act, is_right, accel=1):
    """Команда розширенню для обертання енкодера (ENC:YT_...) або None."""
    accel = max(1, min(5, int(accel)))
    if act == "ENC:YT_SEEK":
        return f"{'YT_FWD' if is_right else 'YT_BACK'}:{5 * accel}"
    if act == "ENC:YT_VOL":
        step = min(15, 5 * accel)
        return f"YT_VOL:{step if is_right else -step}"
    if act == "ENC:YT_SPEED":
        return f"YT_SPEED:{'0.25' if is_right else '-0.25'}"
    return None

VK_MAP = {
    'a': 0x41, 'b': 0x42, 'c': 0x43, 'd': 0x44, 'e': 0x45, 'f': 0x46, 'g': 0x47, 'h': 0x48,
    'i': 0x49, 'j': 0x4A, 'k': 0x4B, 'l': 0x4C, 'm': 0x4D, 'n': 0x4E, 'o': 0x4F, 'p': 0x50,
    'q': 0x51, 'r': 0x52, 's': 0x53, 't': 0x54, 'u': 0x55, 'v': 0x56, 'w': 0x57, 'x': 0x58,
    'y': 0x59, 'z': 0x5A, '0': 0x30, '1': 0x31, '2': 0x32, '3': 0x33, '4': 0x34, '5': 0x35,
    '6': 0x36, '7': 0x37, '8': 0x38, '9': 0x39,
    'ctrl': 0x11, 'alt': 0x12, 'shift': 0x10, 'win': 0x5B, 'windows': 0x5B,
    'left ctrl': 0xA2, 'right ctrl': 0xA3, 'left alt': 0xA4, 'right alt': 0xA5,
    'left shift': 0xA0, 'right shift': 0xA1, 'left windows': 0x5B, 'right windows': 0x5C,
    'f1': 0x70, 'f2': 0x71, 'f3': 0x72, 'f4': 0x73, 'f5': 0x74, 'f6': 0x75,
    'f7': 0x76, 'f8': 0x77, 'f9': 0x78, 'f10': 0x79, 'f11': 0x7A, 'f12': 0x7B,
    'f13': 0x7C, 'f14': 0x7D, 'f15': 0x7E, 'f16': 0x7F, 'f17': 0x80, 'f18': 0x81,
    'f19': 0x82, 'f20': 0x83, 'f21': 0x84, 'f22': 0x85, 'f23': 0x86, 'f24': 0x87,
    'esc': 0x1B, 'tab': 0x09, 'space': 0x20, 'enter': 0x0D, 'num enter': 0x0D, 'backspace': 0x08,
    'delete': 0x2E, 'insert': 0x2D, 'home': 0x24, 'end': 0x23, 'page up': 0x21, 'page down': 0x22,
    'up': 0x26, 'down': 0x28, 'left': 0x25, 'right': 0x27,
    '`': 0xC0, '-': 0xBD, '=': 0xBB, '[': 0xDB, ']': 0xDD, '\\': 0xDC,
    ';': 0xBA, "'": 0xDE, ',': 0xBC, '.': 0xBE, '/': 0xBF,
    'print screen': 0x2C, 'caps lock': 0x14, 'num lock': 0x90, 'scroll lock': 0x91,
    'pause': 0x13, 'menu': 0x5D, 'playpause': 0xB3, 'nexttrack': 0xB0, 'prevtrack': 0xB1,
    'volumemute': 0xAD, 'volumeup': 0xAF, 'volumedown': 0xAE, '*': 0x6A, '+': 0x6B,
    'num 0': 0x60, 'num 1': 0x61, 'num 2': 0x62, 'num 3': 0x63,
    'num 4': 0x64, 'num 5': 0x65, 'num 6': 0x66, 'num 7': 0x67,
    'num 8': 0x68, 'num 9': 0x69, 'num /': 0x6F, 'num *': 0x6A,
    'num -': 0x6D, 'num +': 0x6B, 'num .': 0x6E,
    'й': 0x51, 'ц': 0x57, 'у': 0x45, 'к': 0x52, 'е': 0x54, 'н': 0x59, 'г': 0x55, 'ш': 0x49, 'щ': 0x4F, 'з': 0x50,
    'х': 0xDB, 'ї': 0xDD, 'ъ': 0xDD, 'ф': 0x41, 'і': 0x53, 'ы': 0x53, 'в': 0x44, 'а': 0x46, 'п': 0x47, 'р': 0x48,
    'о': 0x4A, 'л': 0x4B, 'д': 0x4C, 'ж': 0xBA, 'є': 0xDE, 'э': 0xDE, 'я': 0x5A, 'ч': 0x58, 'с': 0x43, 'м': 0x56,
    'и': 0x42, 'т': 0x4E, 'ь': 0x4D, 'б': 0xBC, 'ю': 0xBE, 'ґ': 0xDC
}

# Повна таблиця кодів клавіш Arduino Keyboard.h (включно з Numpad та F13-F24)
ARDUINO_HID_KEY_MAP = {
    'esc': 0xB1, 'tab': 0xB3, 'caps lock': 0xC1, 'enter': 0xB0, 'backspace': 0xB2,
    'insert': 0xD1, 'delete': 0xD4, 'home': 0xD2, 'end': 0xD5, 'page up': 0xD3, 'page down': 0xD6,
    'up': 0xDA, 'down': 0xD9, 'left': 0xD8, 'right': 0xD7, 'print screen': 0xCE, 'space': 0x20,
    'menu': 0xED, 'scroll lock': 0xCF, 'pause': 0xD0,
    'f1': 0xC2, 'f2': 0xC3, 'f3': 0xC4, 'f4': 0xC5, 'f5': 0xC6, 'f6': 0xC7,
    'f7': 0xC8, 'f8': 0xC9, 'f9': 0xCA, 'f10': 0xCB, 'f11': 0xCC, 'f12': 0xCD,
    'f13': 0xF0, 'f14': 0xF1, 'f15': 0xF2, 'f16': 0xF3, 'f17': 0xF4, 'f18': 0xF5,
    'f19': 0xF6, 'f20': 0xF7, 'f21': 0xF8, 'f22': 0xF9, 'f23': 0xFA, 'f24': 0xFB,
    'num lock': 0xDB, 'num /': 0xDC, 'num *': 0xDD, 'num -': 0xDE, 'num +': 0xDF,
    'num enter': 0xE0, 'num 1': 0xE1, 'num 2': 0xE2, 'num 3': 0xE3, 'num 4': 0xE4,
    'num 5': 0xE5, 'num 6': 0xE6, 'num 7': 0xE7, 'num 8': 0xE8, 'num 9': 0xE9,
    'num 0': 0xEA, 'num .': 0xEB
}

MEDIA_HID_MAP = {
    "MED:PLAY": "HID_MEDIA:1",
    "MED:NEXT": "HID_MEDIA:2",
    "MED:PREV": "HID_MEDIA:3",
    "MED:MUTE": "HID_MEDIA:4",
    "MED:VOL_UP": "HID_MEDIA:5",
    "MED:VOL_DOWN": "HID_MEDIA:6",
}

SYS_TO_HOTKEY_MAP = {
    "SYS:TASK": "HOTKEY:ctrl+shift+esc",
    "SYS:DESKTOP": "HOTKEY:win+d",
    "SYS:SNIP": "HOTKEY:win+shift+s",
    "SYS:LOCK": "HOTKEY:win+l",
}

def split_hotkey_tokens(combo: str) -> list[str]:
    """Безпечно розбиває рядок гарячих клавіш, зберігаючи 'num +' та '+'."""
    s = combo.lower().strip()
    if not s:
        return []
    # Плейсхолдери мають бути в нижньому регістрі: рядок уже переведено в lower(),
    # і порівняння нижче теж іде в нижньому регістрі (раніше "num +" і "ctrl++" не працювали).
    placeholder_num_plus = "\x00num_plus\x00"
    placeholder_plus = "\x00plus_key\x00"
    s = s.replace("num +", placeholder_num_plus)
    while "++" in s:
        s = s.replace("++", "+" + placeholder_plus, 1)
    if s == "+":
        s = placeholder_plus
    tokens = []
    for p in s.split("+"):
        p = p.strip()
        if not p:
            continue
        if p == placeholder_num_plus:
            tokens.append("num +")
        elif p == placeholder_plus:
            tokens.append("+")
        else:
            tokens.append(p)
    return tokens

def action_to_hid_spec(act: str) -> str:
    """Конвертує дію кнопки у специфікацію для автономної прошивки RP2040 або SERIAL."""
    if not act or act == "NONE":
        return "NONE"
    if act in MEDIA_HID_MAP:
        return MEDIA_HID_MAP[act]
    if act in SYS_TO_HOTKEY_MAP:
        act = SYS_TO_HOTKEY_MAP[act]

    if act.startswith("HOTKEY:"):
        combo = act.split(":", 1)[1].lower().strip()
        if combo == "mouse_left": return "HID_MOUSE:1"
        if combo == "mouse_right": return "HID_MOUSE:2"
        if combo == "mouse_middle": return "HID_MOUSE:3"
        if combo in ("mouse_wheel_up", "mouse_scroll_up"): return "HID_MOUSE:4"
        if combo in ("mouse_wheel_down", "mouse_scroll_down"): return "HID_MOUSE:5"

        parts = split_hotkey_tokens(combo)
        mod_mask = 0
        main_key = 0
        for p in parts:
            if p in ("ctrl", "left ctrl", "right ctrl"): mod_mask |= 1
            elif p in ("shift", "left shift", "right shift"): mod_mask |= 2
            elif p in ("alt", "left alt", "right alt"): mod_mask |= 4
            elif p in ("win", "windows", "left windows", "right windows"): mod_mask |= 8
            elif p in ARDUINO_HID_KEY_MAP:
                if main_key != 0: return "SERIAL"
                main_key = ARDUINO_HID_KEY_MAP[p]
            elif len(p) == 1 and 32 <= ord(p) <= 126:
                if main_key != 0: return "SERIAL"
                main_key = ord(p)
            else:
                return "SERIAL"
        if mod_mask != 0 or main_key != 0:
            return f"HID_KEY:{mod_mask}:{main_key}"
    return "SERIAL"

def encoder_action_to_hid_spec(act: str, is_right: bool) -> str:
    """Конвертує дію обертання енкодера у специфікацію автономного HID для RP2040."""
    if not act or act == "NONE":
        return "NONE"
    if act == "ENC:VOL":
        return "HID_MEDIA:5" if is_right else "HID_MEDIA:6"
    if act == "ENC:SCROLL":
        return "HID_MOUSE:5" if is_right else "HID_MOUSE:4"
    if act == "ENC:ZOOM":
        return action_to_hid_spec("HOTKEY:ctrl+=" if is_right else "HOTKEY:ctrl+-")
    if act == "ENC:TIMELINE":
        return action_to_hid_spec("HOTKEY:right" if is_right else "HOTKEY:left")
    if act == "ENC:BRUSH":
        return action_to_hid_spec("HOTKEY:]" if is_right else "HOTKEY:[")
    if act == "ENC:UNDO_REDO":
        return action_to_hid_spec("HOTKEY:ctrl+y" if is_right else "HOTKEY:ctrl+z")
    return action_to_hid_spec(act)

def _btn(tap="NONE", dtap="NONE", hold="NONE"):
    return {"tap": tap, "dtap": dtap, "hold": hold}


# Стандартні профілі "з коробки". Спільні правила для всіх профілів:
#   * нижня крутилка (ENC_3) — гучність системи; натискання — дія профілю,
#     утримання — наступний профіль (і з програмою, і без неї — прошивка 1.3);
#   * без програми плата виконує все, що можна зробити клавіатурою/мишею/медіаклавішами
#     (усі три профілі вбудовані у прошивку, тож нова плата працює ще до встановлення програми;
#     tests/test_profiles.py перевіряє, що таблиці у прошивці збігаються з цими профілями).
BUILTIN_PRESETS = {
    N_("Медіа"): {
        "name": N_("Медіа"),
        "app_bind": "",
        "actions": {
            "BTN_1": _btn("MED:PREV"),
            "BTN_2": _btn("MED:PLAY"),
            "BTN_3": _btn("MED:NEXT"),
            "BTN_4": _btn("HOTKEY:win+e"),
            "BTN_5": _btn("MED:MIC_MUTE"),
            "BTN_6": _btn("SYS:SNIP"),
            "BTN_7": _btn("SYS:DESKTOP"),
            "BTN_8": _btn("SYS:TASK"),
            "BTN_9": _btn("SYS:LOCK"),
            "ENC_1": "ENC:SCROLL",
            "ENC_1_SW": _btn("HOTKEY:mouse_middle"),
            "ENC_2": "ENC:ZOOM",
            "ENC_2_SW": _btn("HOTKEY:ctrl+0"),
            "ENC_3": "ENC:VOL",
            "ENC_3_SW": _btn("MED:MUTE", hold="SYS:PROFILE_NEXT"),
        },
    },
    "NumPad": {
        "name": "NumPad",
        "app_bind": "",
        "actions": {
            # розкладка як на цифровому блоці клавіатури: 7-8-9 зверху
            "BTN_1": _btn("HOTKEY:num 7"),
            "BTN_2": _btn("HOTKEY:num 8"),
            "BTN_3": _btn("HOTKEY:num 9"),
            "BTN_4": _btn("HOTKEY:num 4"),
            "BTN_5": _btn("HOTKEY:num 5"),
            "BTN_6": _btn("HOTKEY:num 6"),
            "BTN_7": _btn("HOTKEY:num 1"),
            "BTN_8": _btn("HOTKEY:num 2"),
            "BTN_9": _btn("HOTKEY:num 3"),
            "ENC_1_L": "HOTKEY:left",
            "ENC_1_R": "HOTKEY:right",
            "ENC_1_SW": _btn("HOTKEY:num 0", hold="HOTKEY:num ."),
            "ENC_2_L": "HOTKEY:up",
            "ENC_2_R": "HOTKEY:down",
            "ENC_2_SW": _btn("HOTKEY:num enter", hold="HOTKEY:num +"),
            "ENC_3": "ENC:VOL",
            "ENC_3_SW": _btn("HOTKEY:backspace", hold="SYS:PROFILE_NEXT"),
        },
    },
    N_("Офіс і браузер"): {
        "name": N_("Офіс і браузер"),
        "app_bind": "",
        "actions": {
            "BTN_1": _btn("HOTKEY:ctrl+c"),
            "BTN_2": _btn("HOTKEY:ctrl+v"),
            "BTN_3": _btn("HOTKEY:ctrl+x"),
            "BTN_4": _btn("HOTKEY:ctrl+z"),
            "BTN_5": _btn("HOTKEY:ctrl+y"),
            "BTN_6": _btn("HOTKEY:ctrl+s"),
            "BTN_7": _btn("HOTKEY:ctrl+a"),
            "BTN_8": _btn("HOTKEY:ctrl+f"),
            "BTN_9": _btn("HOTKEY:alt+tab"),
            "ENC_1": "ENC:SCROLL",
            "ENC_1_SW": _btn("HOTKEY:mouse_middle"),
            "ENC_2_L": "HOTKEY:ctrl+shift+tab",
            "ENC_2_R": "HOTKEY:ctrl+tab",
            "ENC_2_SW": _btn("HOTKEY:ctrl+t", hold="HOTKEY:ctrl+w"),
            "ENC_3": "ENC:VOL",
            "ENC_3_SW": _btn("MED:MUTE", hold="SYS:PROFILE_NEXT"),
        },
    },
}

# ----------------------------------------------------------------- профіль -> прив'язки плати
HW_BUTTON_IDS = [f"BTN_{i}" for i in range(1, 10)] + [f"ENC_{i}_SW" for i in range(1, 4)]
HW_SLOTS = (("tap", "TAP"), ("dtap", "DTAP"), ("hold", "HOLD"))


def profile_button_triggers(prof, bid):
    raw = (prof.get("actions") or {}).get(bid, "NONE")
    if isinstance(raw, dict):
        return {s: (raw.get(s) or "NONE") for s in ("tap", "dtap", "hold")}
    return {"tap": raw or "NONE", "dtap": "NONE", "hold": "NONE"}


def profile_action(prof, bid):
    raw = (prof.get("actions") or {}).get(bid, "NONE")
    if isinstance(raw, dict):
        return raw.get("tap") or "NONE"
    return raw or "NONE"


def profile_enc_active_action(prof, base_enc, mode_idx=0):
    modes = (prof.get("enc_modes") or {}).get(base_enc, [])
    if not modes:
        return profile_action(prof, base_enc)
    return modes[mode_idx % len(modes)]


def profile_to_hw_specs(prof, standalone=False, enc_mode_indices=None):
    """Прив'язки плати для профілю: {ціль SET_KEY: spec}.

    standalone=False — профіль, поки працює програма: кнопку, якій хоч один слот потребує ПК,
    повністю обробляє ПК (прошивка не змішує HID і SERIAL в одній кнопці).
    standalone=True — профіль для роботи без програми (зберігається у флеші плати):
    усе, що плата вміє сама, лишається; дії, яким потрібна програма, стають порожніми.
    """
    enc_mode_indices = enc_mode_indices or {}
    specs = {}
    for bid in HW_BUTTON_IDS:
        trig = profile_button_triggers(prof, bid)
        slot_specs = {k: action_to_hid_spec(v) for k, v in trig.items()}
        any_serial = any(sp == "SERIAL" for sp in slot_specs.values())
        for slot_key, slot_name in HW_SLOTS:
            sp = slot_specs[slot_key]
            if standalone:
                if sp == "SERIAL":
                    sp = "NONE"
            elif any_serial and trig[slot_key] != "NONE":
                sp = "SERIAL"
            specs[f"{bid}:{slot_name}"] = sp
    for i in range(1, 4):
        base = f"ENC_{i}"
        center = profile_enc_active_action(prof, base, enc_mode_indices.get(base, 0))
        for sfx, is_r in (("_L", False), ("_R", True)):
            side = profile_action(prof, base + sfx)
            if side != "NONE" and center != "NONE":
                # обидві дії разом виконує лише програма; без неї — бічна (явна для напрямку)
                sp = encoder_action_to_hid_spec(side, is_r) if standalone else "SERIAL"
            elif side != "NONE":
                sp = encoder_action_to_hid_spec(side, is_r)
            elif center != "NONE":
                sp = encoder_action_to_hid_spec(center, is_r)
            else:
                sp = "NONE"
            if standalone and sp == "SERIAL":
                sp = "NONE"
            specs[f"{base}{sfx}"] = sp
    return specs

STYLESHEET = f"""
QMainWindow, QDialog, QInputDialog {{ background-color: {BG_MAIN}; color: {TEXT_MAIN}; }}
QFrame#leftPanel {{ background-color: {BG_PANEL}; border-right: 1px solid #222; }}
QLabel {{ color: {TEXT_MAIN}; }}
QPushButton {{ background-color: transparent; border: 1px solid #333; color: {TEXT_MAIN}; border-radius: 5px; padding: 10px; font-weight: bold; }}
QPushButton:hover {{ background-color: {BG_HOVER}; border: 1px solid {ACCENT}; }}
QPushButton:disabled {{ color: #444; border: 1px solid #222; }}
QPushButton#tabBtn {{ border: none; padding: 8px; border-radius: 5px; color: {TEXT_SUB}; }}
QPushButton#tabBtn:hover {{ background-color: {BG_HOVER}; }}
QPushButton#tabBtn[active="true"] {{ background-color: {ACCENT}; color: {BG_MAIN}; }}
QPushButton#padBtn {{ background-color: {BG_PANEL}; border-radius: 15px; font-size: 20px; }}
QPushButton#padBtn[active="true"] {{ border: 2px solid {ACCENT}; }}
QPushButton#encBtn {{ background-color: {BG_PANEL}; border-radius: 40px; font-size: 16px; }}
QPushButton#encBtn[active="true"] {{ border: 2px solid {ACCENT}; }}
QPushButton#swBtn {{ background-color: {BG_PANEL}; border-radius: 5px; font-size: 11px; padding: 0px; }}
QPushButton#swBtn[active="true"] {{ border: 2px solid {ACCENT}; }}
QPushButton#assignBtn {{ background-color: {BG_HOVER}; border: none; font-size: 14px; }}
QPushButton#assignBtn[ready="true"] {{ background-color: {ACCENT}; color: {BG_MAIN}; }}
QPushButton#rowEditBtn, QPushButton#rowDelBtn {{ background: transparent; border: 1px solid #2c2c2c; border-radius: 5px; padding: 0px; }}
QPushButton#rowEditBtn:hover {{ background-color: {BG_HOVER}; border: 1px solid {ACCENT}; }}
QPushButton#rowEditBtn[editing="true"] {{ background-color: rgba(0, 229, 255, 0.10); border: 1px solid {ACCENT}; }}
QPushButton#rowDelBtn:hover {{ background: rgba(255, 51, 102, 0.2); border: 1px solid {BTN_DANGER}; }}
QPushButton#actionBtn {{ background-color: transparent; border: 1px solid #2c2c2c; text-align: left; padding: 8px 12px;
                         font-weight: normal; font-size: 13px; }}
QPushButton#actionBtn[dial="true"] {{ padding-right: 32px; }}
QPushButton#actionBtn:hover {{ background-color: {BG_HOVER}; border: 1px solid {ACCENT}; }}
QPushButton#actionBtn[staged="true"] {{ background-color: #1a2a3a; border: 1px solid {ACCENT}; color: {ACCENT}; }}
QFrame#actionGroup {{ background-color: #141414; border: 1px solid #1e1e1e; border-radius: 10px; }}
QLabel#groupTitle {{ color: {ACCENT}; font-weight: bold; font-size: 12px; background: transparent; border: none; }}
QLabel#groupNote {{ color: {TEXT_SUB}; font-size: 12px; background: transparent; border: none; }}
QPushButton#groupHeader {{ border: none; background: transparent; color: {ACCENT}; font-weight: bold; font-size: 12px;
                           text-align: left; padding: 2px 0px; }}
QPushButton#groupHeader:hover {{ color: #66f0ff; background: transparent; border: none; }}
QPushButton#stepBtn {{ border: 1px solid #2c2c2c; border-radius: 5px; padding: 0px; font-size: 12px; font-weight: normal;
                       color: {TEXT_SUB}; background: transparent; }}
QPushButton#stepBtn:checked {{ border: 1px solid {ACCENT}; color: {ACCENT}; background: rgba(0, 229, 255, 0.10); }}
QPushButton#stepBtn:hover {{ border: 1px solid #555; }}
QPushButton#newMacroBtn {{ background-color: #0e1b1d; border: 1px dashed rgba(0, 229, 255, 0.55);
                           color: {ACCENT}; font-size: 14px; border-radius: 8px; }}
QPushButton#newMacroBtn:hover {{ background-color: #10292d; border: 1px solid {ACCENT}; }}

QComboBox {{ background-color: #1a1a1a; border: 1px solid #444; color: #ffffff; border-radius: 5px; padding: 8px; font-size: 14px; }}
QComboBox:hover {{ border: 1px solid #666; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox QAbstractItemView {{ background-color: #222222; color: #ffffff; selection-background-color: #444444; selection-color: #ffffff; outline: none; border: 1px solid #444; border-radius: 5px; }}

QLineEdit {{ background-color: {BG_MAIN}; border: 1px solid #333; color: {TEXT_MAIN}; border-radius: 5px; padding: 8px; font-size: 14px; }}
QLineEdit:focus {{ border: 1px solid {ACCENT}; }}
QPlainTextEdit#growText {{ background-color: {BG_MAIN}; border: 1px solid #333; color: {TEXT_MAIN}; border-radius: 5px;
                           padding: 4px 4px; font-size: 14px; }}
QPlainTextEdit#growText:focus {{ border: 1px solid {ACCENT}; }}
QScrollArea {{ border: none; background-color: transparent; }}
QScrollArea > QWidget > QWidget {{ background-color: transparent; }}

QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0px; }}
QScrollBar::handle:vertical {{ background: #333; border-radius: 4px; min-height: 20px; }}
QScrollBar::handle:vertical:hover {{ background: #555; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 0px; }}
QScrollBar::handle:horizontal {{ background: #333; border-radius: 4px; min-width: 20px; }}
QScrollBar::handle:horizontal:hover {{ background: #555; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0px; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

QMenu {{ background-color: #151515; color: #fff; border: 1px solid #333; border-radius: 8px; font-size: 13px; padding: 5px; }}
QMenu::item {{ padding: 8px 25px 8px 12px; border-radius: 4px; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::item:selected {{ background-color: #333333; color: #ffffff; }}
QMenu::item:selected#danger {{ background-color: {BTN_DANGER}; color: white; }}

"""

# Те, що може лежати поверх макета, — власною таблицею: права панель має прозорий фон, і він
# переходить на всіх нащадків (крізь список профілів і повідомлення просвічували б кнопки).
OVERLAY_STYLE = f"""
QFrame#profileFrame {{ background-color: {BG_PANEL}; border: 1px solid #333; border-radius: 8px; }}
QFrame#profileFrame[active="true"] {{ background-color: #0b1518; border: 2px solid {ACCENT}; }}
QFrame#profileFrame:hover {{ border: 1px solid {ACCENT}; background-color: {BG_HOVER}; }}
QFrame#profileFrame[active="true"]:hover {{ background-color: #0e1d21; border: 2px solid {ACCENT}; }}
QLabel#profileNum {{ font-size: 16px; font-weight: bold; color: {TEXT_MAIN}; background: transparent; border: none; }}
QLabel#profileNum[active="true"] {{ color: {ACCENT}; }}
QLabel#profileName {{ font-size: 14px; font-weight: 600; color: #d5dbe1; background: transparent; border: none; }}
QLabel#profileName[active="true"] {{ color: {ACCENT}; }}
QPushButton#addProfileBtn {{
    background-color: transparent;
    border: 1px dashed #444;
    border-radius: 8px;
    color: #888;
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#addProfileBtn:hover {{
    border: 1px solid {ACCENT};
    color: {ACCENT};
    background-color: rgba(0, 229, 255, 0.1);
}}
QFrame#profilesDrawer {{ background-color: #101010; border: 1px solid #2a2a2a; border-radius: 12px; }}
QFrame#toast {{ background-color: #1b1d20; border: 1px solid #3a3f45; border-radius: 10px; }}
QLabel#toastText {{ color: {TEXT_MAIN}; font-size: 13px; background: transparent; border: none; }}
QFrame#toast QLabel {{ background: transparent; border: none; }}
QPushButton#toastBtn {{ color: {ACCENT}; background: transparent; border: none; border-radius: 6px; font-size: 13px; font-weight: 700; padding: 6px 10px; }}
QPushButton#toastBtn:hover {{ background-color: rgba(0, 229, 255, 0.12); }}
"""
