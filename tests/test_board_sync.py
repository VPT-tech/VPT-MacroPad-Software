"""Пам'ять плати (прошивка 1.3, протокол v3): перетворення профілів і макросів програми
у формат прошивки та команди синхронізації."""
import copy

import pytest

import threads as th
import updater
from board_sync import (PROFILE_BYTES, action_to_board_spec, board_image_commands, board_spec_to_binding,
                        build_board_image, build_board_macros, combo_to_board_spec, compile_macro,
                        encode_profile, profile_to_board_hex, profile_to_board_specs, rotation_to_board_spec)
from config import BUILTIN_PRESETS
from conftest import process_events_for


def _btn(tap="NONE", dtap="NONE", hold="NONE"):
    return {"tap": tap, "dtap": dtap, "hold": hold}


# ------------------------------------------------------------------ дії -> прив'язки
@pytest.mark.parametrize("act, spec", [
    ("NONE", "NONE"),
    ("MED:PLAY", "HID_MEDIA:1"),
    ("MED:MUTE", "HID_MEDIA:4"),
    ("SYS:LOCK", "HID_KEY:8:108"),
    ("HOTKEY:ctrl+shift+esc", "HID_KEY:3:177"),
    ("HOTKEY:ctrl+с", "HID_KEY:1:99"),          # кирилична "с" = клавіша C
    ("HOTKEY:ctrl+ш", "HID_KEY:1:105"),         # "ш" = I
    ("HOTKEY:alt+х", "HID_KEY:4:91"),           # "х" = [
    ("HOTKEY:mouse_x1", "HID_MOUSE:6"),
    ("HOTKEY:mouse_x2", "HID_MOUSE:7"),
    ("HOTKEY:num +", "HID_KEY:0:223"),
    ("HOTKEY:a+b", "SERIAL"),                   # дві звичайні клавіші одночасно
    ("SYS:PROFILE_NEXT", "PROFILE:1:0+PC"),
    ("SYS:PROFILE_PREV", "PROFILE:2:0+PC"),
    ("SYS:PROFILE_GOTO:7", "PROFILE:3:7+PC"),
    ("SYS:PROFILE_GOTO:8", "SERIAL"),           # 9-й профіль у плату не вміщається
    ("SYS:PROFILE_HOLD:2", "PROFILE:4:2+PC"),
    ("MED:MIC_MUTE", "SERIAL"),
    ("SYS:SLEEP", "SERIAL"),
    ("TEXT:привіт", "SERIAL"),
    ("URL:example.com", "SERIAL"),
    ("EXT:YT_PLAYPAUSE", "SERIAL"),
    ("MACRO:невідомий", "SERIAL"),
])
def test_action_to_board_spec(act, spec):
    assert action_to_board_spec(act) == spec


def test_mode_toggle_targets_the_same_encoder_as_the_app():
    prof = {"actions": {"ENC_2_SW": _btn("ENC:MODE_TOGGLE"), "BTN_4": _btn("ENC:MODE_TOGGLE")}}
    specs, _ = profile_to_board_specs(prof)
    assert specs["ENC_2_SW:TAP"] == "ENC_MODE:1+PC"
    assert specs["BTN_4:TAP"] == "ENC_MODE:0+PC"       # як ActionExecutor: не крутилка -> ENC_1


@pytest.mark.parametrize("act, right, left", [
    ("ENC:VOL", "HID_MEDIA:5", "HID_MEDIA:6"),
    ("ENC:SCROLL", "HID_MOUSE:5", "HID_MOUSE:4"),
    ("ENC:BRIGHTNESS", "HID_MEDIA:7+PC", "HID_MEDIA:8+PC"),   # з програмою — DDC усіх моніторів
    ("ENC:ZOOM", "HID_KEY:1:61", "HID_KEY:1:45"),
    ("ENC:UNDO_REDO", "HID_KEY:1:121", "HID_KEY:1:122"),
    ("ENC:APP:chrome.exe", "SERIAL", "SERIAL"),
    ("ENC:YT_SEEK", "SERIAL", "SERIAL"),
    ("HOTKEY:right", "HID_KEY:0:215", "HID_KEY:0:215"),
    ("MACRO:x", "SERIAL", "SERIAL"),                      # на обертанні плата виконує лише HID
])
def test_rotation_to_board_spec(act, right, left):
    assert rotation_to_board_spec(act, True) == right
    assert rotation_to_board_spec(act, False) == left


def test_encoder_side_and_center_and_smart_dial_modes():
    prof = {"actions": {"ENC_1": "ENC:VOL", "ENC_1_L": "HOTKEY:left", "ENC_2": "ENC:VOL"},
            "enc_modes": {"ENC_2": ["ENC:VOL", "ENC:SCROLL", "ENC:ZOOM", "ENC:APP:x.exe", "ENC:TIMELINE"]}}
    specs, counts = profile_to_board_specs(prof)
    # бічна + центр: з програмою обидві (подія на ПК), без неї — бічна
    assert specs["ENC_1:0:L"] == "HID_KEY:0:216+PC"
    assert specs["ENC_1:0:R"] == "HID_MEDIA:5"
    # Smart Dial: до 4 режимів у пам'яті плати, п'ятий — лише з програмою
    assert counts == {"ENC_1": 1, "ENC_2": 4, "ENC_3": 1}
    assert [specs[f"ENC_2:{m}:R"] for m in range(4)] == ["HID_MEDIA:5", "HID_MOUSE:5", "HID_KEY:1:61", "SERIAL"]
    assert specs["ENC_3:0:L"] == specs["ENC_1:1:L"] == "NONE"


# ------------------------------------------------------------------ двійковий формат
def test_profile_binary_layout_matches_firmware_struct():
    prof = {"actions": {"BTN_1": _btn("HOTKEY:ctrl+c", hold="SYS:PROFILE_NEXT"),
                        "ENC_3_SW": _btn(dtap="MED:PLAY"), "ENC_1": "ENC:VOL"},
            "enc_modes": {"ENC_1": ["ENC:VOL", "ENC:SCROLL"]}}
    raw = encode_profile(*profile_to_board_specs(prof))
    assert len(raw) == PROFILE_BYTES == 244
    assert raw[0:4] == bytes((2, 1, 99, 0))            # BTN_1 TAP: HID_KEY Ctrl+c
    assert raw[4:8] == bytes((1, 0, 0, 0))             # BTN_1 DTAP: NONE
    assert raw[8:12] == bytes((5, 1, 0, 1))            # BTN_1 HOLD: PROFILE NEXT, FLAG_PC
    k = (11 * 3 + 1) * 4                               # ENC_3_SW DTAP
    assert raw[k:k + 4] == bytes((4, 1, 0, 0))
    enc = 12 * 3 * 4                                   # енкодери: [3][4 режими][L,R]
    assert raw[enc:enc + 8] == bytes((4, 6, 0, 0, 4, 5, 0, 0))          # ENC_1 режим 0
    assert raw[enc + 8:enc + 16] == bytes((3, 4, 0, 0, 3, 5, 0, 0))     # ENC_1 режим 1
    assert raw[240:244] == bytes((2, 1, 1, 0))         # к-сть режимів ENC_1..3 + резерв
    assert profile_to_board_hex(prof) == raw.hex().upper()


def test_empty_encoder_has_one_mode_of_none():
    raw = encode_profile(*profile_to_board_specs({"actions": {}}))
    assert raw[240:243] == bytes((1, 1, 1))
    assert all(raw[i:i + 4] == bytes((1, 0, 0, 0)) for i in range(0, 240, 4))


@pytest.mark.parametrize("spec, binding", [
    ("HID_KEY:0:0", (0, 0, 0, 0)),          # порожня клавіша -> SERIAL, як у прошивці
    ("HID_MOUSE:8", (0, 0, 0, 0)),
    ("HID_MEDIA:9", (0, 0, 0, 0)),
    ("PROFILE:4:8", (0, 0, 0, 0)),
    ("MACRO:32", (0, 0, 0, 0)),
    ("ENC_MODE:3", (0, 0, 0, 0)),
    ("bogus", (0, 0, 0, 0)),
    ("MACRO:31+PC", (6, 31, 0, 1)),
    ("HID_MEDIA:8", (4, 8, 0, 0)),
])
def test_spec_parser_mirrors_firmware(spec, binding):
    assert board_spec_to_binding(spec) == binding


# ------------------------------------------------------------------ макроси
def test_compile_macro_bytecode():
    m = {"mode": "Repeat while held", "cycle_delay": 250, "events": [
        {"type": "press", "val": "ctrl"}, {"type": "tap", "val": "c"},
        {"type": "release", "val": "ctrl"}, {"type": "delay", "val": 1.5, "unit": "с"},
        {"type": "hotkey", "val": "win+e"}, {"type": "tap", "val": "mouse_wheel_down"},
        {"type": "tap", "val": "mouse_x2"}]}
    mode, cycle, code = compile_macro(m)
    assert (mode, cycle) == (1, 250)
    assert code == bytes([1, 2, 1, 0,  3, 2, 0, 99,  2, 2, 1, 0,  4, 0xDC, 0x05,
                          3, 2, 8, 101,  3, 3, 5, 0,  3, 3, 7, 0])


def test_compile_macro_old_formats_and_limits():
    assert compile_macro('[{"type": "tap", "val": "a"}]') == (0, 100, bytes([3, 2, 0, 97]))
    assert compile_macro([{"type": "tap", "val": "a"}]) == (0, 100, bytes([3, 2, 0, 97]))
    long_delay = compile_macro({"mode": "Toggle", "events": [{"type": "delay", "val": 100, "unit": "с"}]})
    assert long_delay[0] == 2 and long_delay[2] == bytes([4, 0xFF, 0xFF, 4, 0xA1, 0x86])   # 65535 + 34465 мс
    assert compile_macro({"events": [{"type": "text", "val": "hi"}]}) is None             # текст — лише ПК
    assert compile_macro({"events": [{"type": "move", "x": 1, "y": 2}]}) is None
    assert compile_macro({"events": [{"type": "tap", "val": "unknown key"}]}) is None
    assert compile_macro({"events": []}) is None
    assert compile_macro({"events": [{"type": "tap", "val": "a"}] * 60}) is not None       # 240 байт
    assert compile_macro({"events": [{"type": "tap", "val": "a"}] * 61}) is None


def test_board_macro_library_only_what_the_board_can_run():
    macros = {
        "Не призначений": {"events": [{"type": "tap", "val": "a"}]},
        "Текст": {"events": [{"type": "text", "val": "привіт"}]},
        "Копія": {"events": [{"type": "hotkey", "val": "ctrl+c"}]},
    }
    profiles = [{"actions": {"BTN_1": _btn("MACRO:Текст"), "BTN_2": _btn(hold="MACRO:Копія")}}]
    ids, lines = build_board_macros(macros, profiles)
    assert ids == {"Копія": 0}
    assert lines == ["CFG_MACRO:0:0:100:03020163"]
    specs, _ = profile_to_board_specs(profiles[0], ids)
    assert specs["BTN_1:TAP"] == "SERIAL"            # текст набирає лише програма
    assert specs["BTN_2:HOLD"] == "MACRO:0+PC"       # з програмою — програма, без неї — плата


def test_board_macro_library_limits():
    macros = {f"m{i}": {"events": [{"type": "tap", "val": "a"}] * 60} for i in range(40)}
    profiles = [{"actions": {f"BTN_{b}": _btn(*(f"MACRO:m{3 * (b - 1) + k}" for k in range(3)))
                             for b in range(1, 10)}},
                {"actions": {"BTN_1": _btn(*(f"MACRO:m{27 + k}" for k in range(3)))}}]
    ids, lines = build_board_macros(macros, profiles)
    assert len(ids) == 6                             # 6 x 240 байт = 1440 <= 1600, сьомий не вміщається
    assert sum(len(l.split(":")[-1]) // 2 for l in lines) <= 1600


# ------------------------------------------------------------------ образ пам'яті і різниця
def test_board_image_and_diff_commands():
    profiles = [copy.deepcopy(p) for _ in range(4) for p in BUILTIN_PRESETS.values()]   # 12 профілів
    img = build_board_image(profiles, {}, start_profile=1)
    assert img["count"] == 8 and len(img["profiles"]) == 8 and img["active"] == 1 and not img["fixed"]
    full = board_image_commands(img)
    assert full[0] == "CFG_COUNT:8" and full[1] == "CFG_MACROS_BEGIN"
    assert sum(c.startswith("CFG_PROFILE:") for c in full) == 8
    assert full[-1] == "CFG_ACTIVE:1:0"
    assert board_image_commands(img, img) == []

    profiles[2]["actions"]["BTN_1"] = _btn("HOTKEY:f5")
    img2 = build_board_image(profiles, {}, start_profile=1)
    assert board_image_commands(img2, img) == [f"CFG_PROFILE:2:{img2['profiles'][2]}"]
    img3 = build_board_image(profiles, {}, start_profile=9, fixed_start=True)
    assert board_image_commands(img3, img2) == ["CFG_ACTIVE:0:1"]


# ------------------------------------------------------------------ головне вікно (без плати)
@pytest.fixture
def window(qapp, monkeypatch, fresh_config):
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    import main_window
    w = main_window.MacroPadPro()
    process_events_for(qapp, 50)
    w.hw_proto = 3
    yield w
    w.cleanup_threads()


def test_window_board_sync_commands(window):
    w = window
    full = w._board_sync_cmds()
    assert full[0] == "CFG_COUNT:3" and "CFG_SAVE" in full
    assert full[full.index("CFG_SAVE") + 1:] == ["PROFILE:0:0", "ENC_MODE:0:0", "ENC_MODE:1:0", "ENC_MODE:2:0"]
    assert w._board_sync_cmds() == []

    # ручне перемикання: стартовий профіль у флеш; автоперемикання — лише в пам'ять
    w.switch_profile(2)
    assert w._board_sync_cmds() == ["CFG_ACTIVE:2:0", "CFG_SAVE", "PROFILE:2:0"]
    w.switch_profile(1, persist=False)
    assert w._board_sync_cmds() == ["PROFILE:1:0"]

    # Режими крутилки: режим, вибраний у програмі, передається платі. На утриманні натискання
    # крутилки 3 у NumPad — «наступний профіль»: програма питає, чи замінити його перемиканням режимів
    w.confirm = lambda title, text: True
    w.add_enc_smart_mode("ENC_3", "ENC:SCROLL")
    cmds = w._board_sync_cmds()
    assert cmds == [f"CFG_PROFILE:1:{w._board_image['profiles'][1]}", "CFG_SAVE"]
    w.cycle_enc_mode("ENC_3")
    assert w._board_sync_cmds() == ["ENC_MODE:2:1"]
    w.switch_profile(0, persist=False)
    assert w._board_sync_cmds() == ["PROFILE:0:0"]
    w.switch_profile(1, persist=False)                 # плата скидає режими при зміні профілю — програма відновлює
    assert w._board_sync_cmds() == ["PROFILE:1:0", "ENC_MODE:2:1"]


def test_window_profiles_beyond_board_memory(window):
    w = window
    w._board_sync_cmds()
    for _ in range(7):
        w.add_profile()                                # 10 профілів
    w.switch_profile(0)
    w._board_sync_cmds()
    assert w._board_image["count"] == 8
    w.switch_profile(9)
    cmds = w._board_sync_cmds()
    assert cmds[0].startswith("CFG_TEMP:") and cmds[1] == "PROFILE:255:0"
    # профіль понад 8 не може бути стартовим — лишається попередній
    assert not any(c.startswith("CFG_ACTIVE") for c in cmds)
    w.switch_profile(3)
    assert w._board_sync_cmds() == ["CFG_ACTIVE:3:0", "CFG_SAVE", "PROFILE:3:0"]


def test_window_fixed_start_profile_and_adoption(window):
    w = window
    w._board_sync_cmds()
    w.set_standalone_profile(2)
    assert w._board_sync_cmds() == ["CFG_ACTIVE:2:1", "CFG_SAVE"]
    # закріплений стартовий профіль: профіль з плати не підхоплюється
    w._adopt_board_profile(1)
    assert w.active_profile_idx == 0
    w.set_standalone_profile(-1)
    w._adopt_board_profile(1)
    assert w.active_profile_idx == 1 and w.config["last_profile"] == 1
    # під час автоперемикання за програмою — теж ні
    w.is_in_auto_profile = True
    w._adopt_board_profile(2)
    assert w.active_profile_idx == 1
    w.is_in_auto_profile = False
    w._adopt_board_profile(7)                          # такого профілю немає
    w._adopt_board_profile(None)
    assert w.active_profile_idx == 1


def test_macro_edit_reuploads_library(window):
    w = window
    w._board_sync_cmds()
    w.config["MACROS"]["M"] = {"mode": "One Shot", "events": [{"type": "tap", "val": "a"}]}
    w.set_action("BTN_3", "MACRO:M", "tap")
    cmds = w._board_sync_cmds()
    assert cmds[:2] == ["CFG_MACROS_BEGIN", "CFG_MACRO:0:0:100:03020061"]
    assert cmds[2].startswith("CFG_PROFILE:0:") and cmds[3] == "CFG_SAVE"
    w.config["MACROS"]["M"]["events"].append({"type": "tap", "val": "b"})
    w.sync_hardware_bindings()
    assert w._board_sync_cmds() == ["CFG_MACROS_BEGIN", "CFG_MACRO:0:0:100:0302006103020062", "CFG_SAVE"]
