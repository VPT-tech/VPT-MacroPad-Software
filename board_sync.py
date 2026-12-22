# board_sync.py
"""Конфігурація пам'яті плати (прошивка ≥ 1.3, протокол v3).

Плата зберігає у своєму флеші до 8 профілів, бібліотеку макросів, режими Smart Dial
і стартовий профіль. Тут профілі й макроси програми перетворюються на двійковий формат
прошивки (ProfileConfig, 244 байти; байткод макросів) і на команди CFG_*.

Правило відповідності дій: те, що плата може виконати сама (клавіші, комбінації, кнопки
миші, медіаклавіші, перемикання профілів, макроси з клавіш і пауз, режими Smart Dial),
записується в її пам'ять і працює без програми. Якщо програма вміє ту саму дію краще
(OSD, профілі понад 8, DDC-яскравість зовнішніх моніторів), прив'язка має позначку "+PC":
поки програма підключена, подію обробляє вона, без програми — плата. Дії, які фізично
потребують ПК (запуск програм/сайтів, мікшер, мут мікрофона, YouTube, введення тексту),
позначаються SERIAL — без програми вони нічого не роблять.
"""
import json

from config import (ARDUINO_HID_KEY_MAP, HW_BUTTON_IDS, HW_SLOTS, MEDIA_HID_MAP, SYS_TO_HOTKEY_MAP,
                    VK_MAP, profile_action, profile_button_triggers, split_hotkey_tokens)

BOARD_MAX_PROFILES = 8
BOARD_MAX_ENC_MODES = 4
BOARD_MAX_MACROS = 32
BOARD_MACRO_POOL = 1600
BOARD_MACRO_MAX_LEN = 240
PROFILE_BYTES = 244
TEMP_PROFILE = 255

# Типи прив'язок (enum ActionType у прошивці)
ACT_SERIAL, ACT_NONE, ACT_HID_KEY, ACT_HID_MOUSE, ACT_HID_MEDIA, ACT_PROFILE, ACT_MACRO, ACT_ENC_MODE = range(8)
FLAG_PC = 0x01
PROF_NEXT, PROF_PREV, PROF_GOTO, PROF_HOLD = 1, 2, 3, 4
MOP_END, MOP_PRESS, MOP_RELEASE, MOP_TAP, MOP_DELAY = range(5)
MACRO_MODES = {"One Shot": 0, "Repeat while held": 1, "Toggle": 2}

_MODIFIERS = {
    "ctrl": 1, "left ctrl": 1, "right ctrl": 1,
    "shift": 2, "left shift": 2, "right shift": 2,
    "alt": 4, "left alt": 4, "right alt": 4,
    "win": 8, "windows": 8, "left windows": 8, "right windows": 8,
}
_MOUSE = {
    "mouse_left": 1, "mouse_right": 2, "mouse_middle": 3,
    "mouse_wheel_up": 4, "mouse_scroll_up": 4, "mouse_wheel_down": 5, "mouse_scroll_down": 5,
    "mouse_x1": 6, "mouse_x2": 7,   # "Назад" / "Вперед" (прошивка ≥ 1.3)
}

# Українські/російські літери в комбінаціях -> клавіша на тому самому місці (Ctrl+С = Ctrl+C):
# комбінації працюють за фізичними клавішами, незалежно від розкладки.
_VK_TO_ASCII = {0x41 + i: chr(ord("a") + i) for i in range(26)}
_VK_TO_ASCII.update({0xDB: "[", 0xDD: "]", 0xBA: ";", 0xDE: "'", 0xBC: ",", 0xBE: ".", 0xDC: "\\", 0xC0: "`"})
CYRILLIC_TO_KEY = {k: _VK_TO_ASCII[v] for k, v in VK_MAP.items()
                   if len(k) == 1 and ord(k) > 127 and v in _VK_TO_ASCII}

_ROTATION_HOTKEYS = {
    "ENC:ZOOM": ("ctrl+-", "ctrl+="),
    "ENC:TIMELINE": ("left", "right"),
    "ENC:BRUSH": ("[", "]"),
    "ENC:UNDO_REDO": ("ctrl+z", "ctrl+y"),
}


def is_hid(spec):
    return spec.startswith("HID_")


def with_pc(spec):
    return spec if spec.endswith("+PC") else spec + "+PC"


# ------------------------------------------------------------------ дія -> прив'язка плати
def combo_to_board_spec(combo):
    """Комбінація клавіш ("ctrl+shift+s", "mouse_x1", "ctrl+с") -> HID-прив'язка або SERIAL."""
    combo = (combo or "").lower().strip()
    if combo in _MOUSE:
        return f"HID_MOUSE:{_MOUSE[combo]}"
    mods = key = 0
    tokens = split_hotkey_tokens(combo)
    for tok in tokens:
        tok = CYRILLIC_TO_KEY.get(tok, tok)
        if tok in _MODIFIERS:
            mods |= _MODIFIERS[tok]
        elif tok in ARDUINO_HID_KEY_MAP or (len(tok) == 1 and 32 <= ord(tok) <= 126):
            if key:
                return "SERIAL"   # дві звичайні клавіші одночасно — лише ПК
            key = ARDUINO_HID_KEY_MAP.get(tok) or ord(tok)
        else:
            return "SERIAL"
    if mods or key:
        return f"HID_KEY:{mods}:{key}"
    return "SERIAL"


def action_to_board_spec(act, macro_ids=None, enc_index=0):
    """Дія кнопки -> прив'язка плати. enc_index — енкодер, режим якого перемикає ENC:MODE_TOGGLE
    (як у програмі: натискання крутилки — її режим, інша кнопка — режим першої крутилки)."""
    if not act or act == "NONE":
        return "NONE"
    if act in MEDIA_HID_MAP:
        return MEDIA_HID_MAP[act]
    act = SYS_TO_HOTKEY_MAP.get(act, act)
    if act.startswith("HOTKEY:"):
        return combo_to_board_spec(act.split(":", 1)[1])
    if act == "SYS:PROFILE_NEXT":
        return f"PROFILE:{PROF_NEXT}:0+PC"
    if act == "SYS:PROFILE_PREV":
        return f"PROFILE:{PROF_PREV}:0+PC"
    for prefix, op in (("SYS:PROFILE_GOTO:", PROF_GOTO), ("SYS:PROFILE_HOLD:", PROF_HOLD)):
        if act.startswith(prefix):
            try:
                idx = int(act[len(prefix):])
            except ValueError:
                return "SERIAL"
            return f"PROFILE:{op}:{idx}+PC" if 0 <= idx < BOARD_MAX_PROFILES else "SERIAL"
    if act == "ENC:MODE_TOGGLE":
        return f"ENC_MODE:{enc_index}+PC"
    if act.startswith("MACRO:"):
        mid = (macro_ids or {}).get(act.split(":", 1)[1])
        return f"MACRO:{mid}+PC" if mid is not None else "SERIAL"
    return "SERIAL"


def rotation_to_board_spec(act, is_right):
    """Дія обертання енкодера (один крок) -> прив'язка плати."""
    if not act or act == "NONE":
        return "NONE"
    if act == "ENC:VOL":
        return "HID_MEDIA:5" if is_right else "HID_MEDIA:6"
    if act == "ENC:SCROLL":
        return "HID_MOUSE:5" if is_right else "HID_MOUSE:4"
    if act == "ENC:BRIGHTNESS":
        # без програми — клавіші яскравості (екран ноутбука); з програмою — DDC/CI усіх моніторів
        return "HID_MEDIA:7+PC" if is_right else "HID_MEDIA:8+PC"
    if act in _ROTATION_HOTKEYS:
        return combo_to_board_spec(_ROTATION_HOTKEYS[act][1 if is_right else 0])
    if act.startswith("ENC:"):
        return "SERIAL"   # гучність програм, YouTube — лише з програмою
    spec = action_to_board_spec(act)
    return spec if is_hid(spec) else "SERIAL"   # на обертанні плата виконує лише HID


def profile_enc_modes(prof, base_enc):
    modes = (prof.get("enc_modes") or {}).get(base_enc) or []
    if not modes:
        act = profile_action(prof, base_enc)
        return [act] if act != "NONE" else []
    return list(modes)


def _enc_dir_spec(prof, base_enc, center, is_right):
    side = profile_action(prof, f"{base_enc}_{'R' if is_right else 'L'}")
    if side != "NONE" and center != "NONE":
        # Обидві дії разом виконує програма; без неї — бічна (явна для цього напрямку)
        spec = rotation_to_board_spec(side, is_right)
        return with_pc(spec) if is_hid(spec) else "SERIAL"
    if side != "NONE":
        return rotation_to_board_spec(side, is_right)
    return rotation_to_board_spec(center, is_right)


def profile_to_board_specs(prof, macro_ids=None):
    """Профіль -> ({"BTN_1:TAP": spec, ..., "ENC_1:<режим>:L": spec, ...}, {"ENC_1": к-сть режимів, ...})."""
    specs = {}
    for bid in HW_BUTTON_IDS:
        enc_index = int(bid[4]) - 1 if bid.startswith("ENC_") else 0
        trig = profile_button_triggers(prof, bid)
        for slot_key, slot_name in HW_SLOTS:
            specs[f"{bid}:{slot_name}"] = action_to_board_spec(trig[slot_key], macro_ids, enc_index)
    counts = {}
    for i in range(1, 4):
        base = f"ENC_{i}"
        modes = profile_enc_modes(prof, base)[:BOARD_MAX_ENC_MODES] or ["NONE"]
        counts[base] = len(modes)
        for m in range(BOARD_MAX_ENC_MODES):
            for sfx, is_r in (("L", False), ("R", True)):
                specs[f"{base}:{m}:{sfx}"] = _enc_dir_spec(prof, base, modes[m], is_r) if m < len(modes) else "NONE"
    return specs, counts


# ------------------------------------------------------------------ двійковий формат
_MEDIA_IDS = range(1, 9)


def board_spec_to_binding(spec):
    """Те саме, що parseBindingSpec у прошивці: spec -> (type, param1, param2, flags).
    Невідома специфікація -> SERIAL (подія піде на ПК)."""
    spec = (spec or "").strip()
    flags = 0
    if spec.endswith("+PC"):
        flags, spec = FLAG_PC, spec[:-3]
    serial = (ACT_SERIAL, 0, 0, 0)
    if spec == "NONE":
        return (ACT_NONE, 0, 0, 0)
    parts = spec.split(":")
    try:
        nums = [int(p) for p in parts[1:]]
    except ValueError:
        return serial
    kind = parts[0]
    if kind == "HID_KEY" and len(nums) == 2 and 0 <= nums[0] <= 15 and 0 <= nums[1] <= 255 and any(nums):
        return (ACT_HID_KEY, nums[0], nums[1], flags)
    if kind == "HID_MOUSE" and len(nums) == 1 and 1 <= nums[0] <= 7:
        return (ACT_HID_MOUSE, nums[0], 0, flags)
    if kind == "HID_MEDIA" and len(nums) == 1 and nums[0] in _MEDIA_IDS:
        return (ACT_HID_MEDIA, nums[0], 0, flags)
    if kind == "PROFILE" and len(nums) == 2 and PROF_NEXT <= nums[0] <= PROF_HOLD and 0 <= nums[1] < BOARD_MAX_PROFILES:
        return (ACT_PROFILE, nums[0], nums[1], flags)
    if kind == "MACRO" and len(nums) == 1 and 0 <= nums[0] < BOARD_MAX_MACROS:
        return (ACT_MACRO, nums[0], 0, flags)
    if kind == "ENC_MODE" and len(nums) == 1 and 0 <= nums[0] < 3:
        return (ACT_ENC_MODE, nums[0], 0, flags)
    return serial


def encode_profile(specs, counts):
    """ProfileConfig прошивки: кнопки (12 x TAP/DTAP/HOLD), енкодери (3 x 4 режими x L/R),
    кількість режимів Smart Dial і байт резерву — 244 байти."""
    out = bytearray()
    for bid in HW_BUTTON_IDS:
        for _, slot_name in HW_SLOTS:
            out += bytes(board_spec_to_binding(specs[f"{bid}:{slot_name}"]))
    for i in range(1, 4):
        for m in range(BOARD_MAX_ENC_MODES):
            for sfx in ("L", "R"):
                out += bytes(board_spec_to_binding(specs[f"ENC_{i}:{m}:{sfx}"]))
    out += bytes(counts[f"ENC_{i}"] for i in range(1, 4)) + b"\x00"
    assert len(out) == PROFILE_BYTES
    return bytes(out)


def profile_to_board_hex(prof, macro_ids=None):
    return encode_profile(*profile_to_board_specs(prof, macro_ids)).hex().upper()


# ------------------------------------------------------------------ макроси
def macro_data(raw):
    """Нормалізує макрос з конфігурації (старі формати: JSON-рядок, список подій)."""
    data = raw
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            data = []
    if isinstance(data, list):
        data = {"mode": "One Shot", "events": data}
    if not isinstance(data, dict):
        data = {"mode": "One Shot", "events": []}
    return data


def _key_binding(name):
    name = (name or "").lower().strip()
    if name in ("windows", "left windows", "right windows"):
        name = "win"
    spec = combo_to_board_spec(name) if name else "SERIAL"
    return board_spec_to_binding(spec) if is_hid(spec) else None


def compile_macro(raw):
    """Макрос -> (режим, пауза між повторами мс, байткод) або None, якщо плата не може його виконати
    (введення тексту, переміщення курсора, задовгий)."""
    data = macro_data(raw)
    events = data.get("events") or []
    code = bytearray()
    for e in events:
        if not isinstance(e, dict):
            continue
        etype = e.get("type")
        if etype == "empty" or (etype in ("tap", "press", "release", "hotkey") and not str(e.get("val", "")).strip()):
            continue    # ненастроєний крок (+ без вибору клавіші) — пропускаємо, як і програма
        if etype == "delay":
            try:
                val = float(e.get("val", 100))
            except (TypeError, ValueError):
                val = 100.0
            ms = val if e.get("unit", "мс") == "мс" else val * 1000.0
            ms = max(1, int(round(ms)))
            while ms > 0:
                chunk = min(ms, 0xFFFF)
                code += bytes((MOP_DELAY, chunk & 0xFF, chunk >> 8))
                ms -= chunk
        elif etype in ("tap", "press", "release"):
            b = _key_binding(e.get("val", ""))
            if b is None:
                return None
            op = {"tap": MOP_TAP, "press": MOP_PRESS, "release": MOP_RELEASE}[etype]
            code += bytes((op, b[0], b[1], b[2]))
        elif etype == "hotkey":
            spec = combo_to_board_spec(e.get("val", ""))
            if not is_hid(spec):
                return None
            b = board_spec_to_binding(spec)
            code += bytes((MOP_TAP, b[0], b[1], b[2]))
        else:
            return None   # text / move — лише з програмою
        if len(code) > BOARD_MACRO_MAX_LEN:
            return None
    if not code:
        return None
    mode = MACRO_MODES.get(data.get("mode", "One Shot"), 0)
    try:
        cycle = int(data.get("cycle_delay", 100))
    except (TypeError, ValueError):
        cycle = 100
    return mode, max(1, min(0xFFFF, cycle)), bytes(code)


def _referenced_macros(profiles):
    names = set()
    for prof in profiles:
        for bid in HW_BUTTON_IDS:
            for act in profile_button_triggers(prof, bid).values():
                if isinstance(act, str) and act.startswith("MACRO:"):
                    names.add(act.split(":", 1)[1])
    return names


def build_board_macros(macros_cfg, profiles):
    """Бібліотека макросів плати: лише ті, що призначені на кнопки збережених профілів і
    які плата може виконати. -> ({назва: id}, [рядки CFG_MACRO])."""
    used = _referenced_macros(profiles)
    ids, lines, pool = {}, [], 0
    for name, raw in (macros_cfg or {}).items():
        if name not in used or len(ids) >= BOARD_MAX_MACROS:
            continue
        compiled = compile_macro(raw)
        if compiled is None:
            continue
        mode, cycle, code = compiled
        if pool + len(code) > BOARD_MACRO_POOL:
            continue
        mid = len(ids)
        ids[name] = mid
        pool += len(code)
        lines.append(f"CFG_MACRO:{mid}:{mode}:{cycle}:{code.hex().upper()}")
    return ids, lines


def macro_runs_on_board(raw):
    return compile_macro(raw) is not None


# ------------------------------------------------------------------ образ пам'яті плати
def build_board_image(profiles, macros_cfg, start_profile=0, fixed_start=False):
    """Усе, що зберігається у флеші плати. Профілі понад 8 у флеш не потрапляють
    (працюють, поки запущена програма)."""
    stored = list(profiles[:BOARD_MAX_PROFILES]) or [{}]
    ids, macro_lines = build_board_macros(macros_cfg, stored)
    count = len(stored)
    try:
        active = int(start_profile)
    except (TypeError, ValueError):
        active = 0
    active = active if 0 <= active < count else 0
    return {
        "count": count,
        "macros": macro_lines,
        "profiles": [profile_to_board_hex(p, ids) for p in stored],
        "active": active,
        "fixed": bool(fixed_start),
        "macro_ids": ids,
    }


def board_image_commands(img, old=None):
    """Команди, що переводять пам'ять плати зі стану old (None — невідомо) у img.
    Без CFG_SAVE — його додає той, хто відправляє."""
    old = old or {}
    cmds = []
    if old.get("count") != img["count"]:
        cmds.append(f"CFG_COUNT:{img['count']}")
    if old.get("macros") != img["macros"]:
        cmds.append("CFG_MACROS_BEGIN")
        cmds += img["macros"]
    old_profiles = old.get("profiles") or []
    for i, h in enumerate(img["profiles"]):
        if i >= len(old_profiles) or old_profiles[i] != h:
            cmds.append(f"CFG_PROFILE:{i}:{h}")
    if old.get("active") != img["active"] or old.get("fixed") != img["fixed"]:
        cmds.append(f"CFG_ACTIVE:{img['active']}:{1 if img['fixed'] else 0}")
    return cmds
