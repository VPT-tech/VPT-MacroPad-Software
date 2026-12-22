"""Баги, знайдені під час повного огляду програми."""
import json

import pytest

import board_sync
import threads as th
import updater
import utils
from conftest import process_events_for


@pytest.fixture
def window(qapp, monkeypatch, fresh_config):
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    import main_window
    w = main_window.MacroPadPro()
    w.resize(1200, 750)
    w.show()
    process_events_for(qapp, 100)
    yield w
    w.cleanup_threads()
    w.hide()


def test_preset_keeps_app_binding_and_own_name(window):
    profs = window.config["PROFILES"]
    profs[1]["name"] = "Photoshop"
    profs[1]["app_bind"] = "photoshop.exe"
    window.apply_preset_to_profile(1, "Офіс і браузер")
    assert profs[1]["name"] == "Photoshop" and profs[1]["app_bind"] == "photoshop.exe"
    assert profs[1]["actions"]["BTN_1"]["tap"] == "HOTKEY:ctrl+c"
    window.add_profile()                                    # «Профіль 4» — назва за замовчуванням
    window.apply_preset_to_profile(3, "NumPad")
    assert window.config["PROFILES"][3]["name"] == "NumPad"


@pytest.mark.parametrize("typed, stored", [
    ("photoshop", "photoshop.exe"),
    ("Photoshop.EXE", "photoshop.exe"),
    (r'"C:\Program Files\Adobe\Photoshop.exe"', "photoshop.exe"),
    ("C:/Games/cs2.exe", "cs2.exe"),
    ("", ""),
])
def test_app_binding_name_is_normalized(qapp, monkeypatch, typed, stored):
    import widgets
    monkeypatch.setattr(widgets.AppBindDialog, "get_running_apps", lambda self: [])
    d = widgets.AppBindDialog("", None)
    d.inp_exe.setText(typed)
    assert d.get_exe_name() == stored


def test_unconfigured_macro_step_does_not_disable_board_macro():
    raw = {"mode": "One Shot", "events": [{"type": "tap", "val": "a"}, {"type": "delay", "val": 50},
                                          {"type": "empty", "val": ""}, {"type": "tap", "val": ""}]}
    assert board_sync.compile_macro(raw) is not None
    assert board_sync.macro_runs_on_board(raw)
    assert board_sync.compile_macro({"events": [{"type": "empty", "val": ""}]}) is None


def test_modifiers_are_pressed_first(monkeypatch):
    assert utils.order_hotkey_tokens(["s", "ctrl", "shift"]) == ["ctrl", "shift", "s"]
    assert utils.order_hotkey_tokens(["win", "e"]) == ["win", "e"]
    presses = []
    monkeypatch.setattr(utils, "win_key_event", lambda k, t="tap": presses.append((k, t)))
    utils.win_hotkey("s+ctrl")
    assert presses[0] == ("ctrl", "press") and presses[-1] == ("ctrl", "release")


def test_virtual_keyboard_click_order_does_not_matter(window):
    window.handle_vkb_key("s")
    window.handle_vkb_key("ctrl")
    assert window.staged_val == "HOTKEY:ctrl+s"
    assert window.vkb_panel.chips.keys() == ["ctrl", "s"]
    assert window.staged_name == "Комбінація: Ctrl + S"


def test_broken_config_file_does_not_block_startup(qapp, monkeypatch, fresh_config):
    import config
    with open(config.CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump([1, 2, 3], f)
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    import main_window
    w = main_window.MacroPadPro()
    try:
        assert [p["name"] for p in w.config["PROFILES"]] == ["Медіа", "NumPad", "Офіс і браузер"]
    finally:
        w.cleanup_threads()


def test_mixer_action_needs_a_selected_app(window):
    window.combo_apps.clear()
    window.combo_apps.addItem("Сканування…")
    btn = next(b for b in window.all_action_btns if b.text() == "Зміна гучності")
    window.select_pad("ENC_2")
    btn.click()
    assert window.staged_val is None                      # раніше: "ENC:APP:None"
    window.combo_apps.clear()
    window.combo_apps.addItem("Discord", "discord.exe")
    btn.click()
    assert window.staged_val == "ENC:APP:discord.exe"


def test_short_text_name_is_not_marked_as_cut(window):
    assert window.get_fname("TEXT:Привіт") == "Текст: Привіт"
    assert window.get_fname("TEXT:З повагою, Олена") == "Текст: З повагою, Олена"
    assert window.get_fname("TEXT:" + "а" * 60) == "Текст: " + "а" * 24 + "…"
