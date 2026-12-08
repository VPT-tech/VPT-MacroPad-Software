"""Стандартні профілі "з коробки" та профіль для роботи без програми."""
import os
import re

import pytest

from board_sync import profile_to_board_specs
from config import (BUILTIN_PRESETS, action_to_hid_spec, profile_to_hw_specs, profile_button_triggers,
                    HW_BUTTON_IDS)
from conftest import ROOT

FW = os.path.join(ROOT, "firmware", "VPT_MacroPad", "VPT_MacroPad.ino")


def test_three_basic_profiles_without_app_specific_ones():
    names = [p["name"] for p in BUILTIN_PRESETS.values()]
    assert names == ["Медіа", "NumPad", "Офіс і браузер"]
    for p in BUILTIN_PRESETS.values():
        assert p["app_bind"] == ""


@pytest.mark.parametrize("name", list(BUILTIN_PRESETS))
def test_every_button_is_assigned_and_profile_switch_is_reachable(name):
    prof = BUILTIN_PRESETS[name]
    for bid in HW_BUTTON_IDS:
        assert profile_button_triggers(prof, bid)["tap"] != "NONE", (name, bid)
    # з кожного профілю можна перейти на наступний (утримання нижньої крутилки)
    assert profile_button_triggers(prof, "ENC_3_SW")["hold"] == "SYS:PROFILE_NEXT"
    # нижня крутилка — гучність у всіх профілях
    assert prof["actions"]["ENC_3"] == "ENC:VOL"


@pytest.mark.parametrize("name", list(BUILTIN_PRESETS))
def test_profiles_work_without_the_app_as_much_as_possible(name):
    prof = BUILTIN_PRESETS[name]
    specs = profile_to_hw_specs(prof, standalone=True)
    assert "SERIAL" not in specs.values()
    # усі кнопки (крім тих, кому потрібна програма) та обидва напрямки всіх крутилок працюють самі
    for i in (1, 2, 3):
        assert specs[f"ENC_{i}_L"].startswith("HID_") and specs[f"ENC_{i}_R"].startswith("HID_"), (name, i)
    needs_app = [b for b in HW_BUTTON_IDS if specs[f"{b}:TAP"] == "NONE"]
    assert needs_app in ([], ["BTN_5"]), needs_app        # у «Медіа» BTN_5 — мут мікрофона


def test_numpad_layout_matches_a_real_numpad():
    prof = BUILTIN_PRESETS["NumPad"]
    taps = [profile_button_triggers(prof, f"BTN_{i}")["tap"] for i in range(1, 10)]
    assert taps == [f"HOTKEY:num {d}" for d in (7, 8, 9, 4, 5, 6, 1, 2, 3)]
    specs = profile_to_hw_specs(prof)
    # цифри — "швидкий шлях" (лише tap): натискання йде на хост одразу, працює автоповтор
    for i in range(1, 10):
        assert specs[f"BTN_{i}:TAP"].startswith("HID_KEY:0:")
        assert specs[f"BTN_{i}:DTAP"] == specs[f"BTN_{i}:HOLD"] == "NONE"
    assert action_to_hid_spec("HOTKEY:num 0") == specs["ENC_1_SW:TAP"]


def _firmware_default_tables():
    """Таблиці профілів "з коробки" з прошивки: [{"BTN_1:TAP": spec, ..., "ENC_1:0:L": spec}, ...]."""
    src = open(FW, encoding="utf-8").read()
    btn = re.search(r"DEFAULT_BUTTON_SPECS\[DEFAULT_PROFILE_COUNT\]\[NUM_BTNS\]\[3\] = \{(.*?)\n\};", src, re.S).group(1)
    enc = re.search(r"DEFAULT_ENCODER_SPECS\[DEFAULT_PROFILE_COUNT\]\[NUM_ENC\]\[2\] = \{(.*?)\n\};", src, re.S).group(1)
    btn_specs = re.findall(r'"([^"]+)"', btn)
    enc_specs = re.findall(r'"([^"]+)"', enc)
    n = len(btn_specs) // 36
    assert len(btn_specs) == 36 * n and len(enc_specs) == 6 * n
    tables = []
    for p in range(n):
        t = {}
        rows = btn_specs[p * 36:(p + 1) * 36]
        for k, bid in enumerate(HW_BUTTON_IDS):
            t.update({f"{bid}:TAP": rows[3 * k], f"{bid}:DTAP": rows[3 * k + 1], f"{bid}:HOLD": rows[3 * k + 2]})
        erows = enc_specs[p * 6:(p + 1) * 6]
        for i in range(3):
            t.update({f"ENC_{i + 1}:0:L": erows[2 * i], f"ENC_{i + 1}:0:R": erows[2 * i + 1]})
        tables.append(t)
    return tables


def test_firmware_built_in_profiles_equal_app_profiles():
    """Нова плата з коробки має ті самі 3 профілі, що й програма, — і без програми поводиться так само."""
    tables = _firmware_default_tables()
    assert len(tables) == len(BUILTIN_PRESETS) == 3
    for fw, prof in zip(tables, BUILTIN_PRESETS.values()):
        specs, counts = profile_to_board_specs(prof)
        # кнопки ("BTN_1:TAP") і режим 0 крутилок ("ENC_1:0:L"); решта режимів Smart Dial порожні
        app = {k: v for k, v in specs.items() if k.count(":") == 1 or k.split(":")[1] == "0"}
        assert all(v == "NONE" for k, v in specs.items() if k not in app)
        assert fw == app, prof["name"]
        assert counts == {"ENC_1": 1, "ENC_2": 1, "ENC_3": 1}
