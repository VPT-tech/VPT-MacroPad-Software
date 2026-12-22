"""Скасування призначень (Ctrl+Z / Ctrl+Y), Del і список профілів з назвами."""
import json
import time

import pytest
from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

import threads as th
import updater
from history import History

CTRL, SHIFT, NOMOD = (Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier,
                      Qt.KeyboardModifier.NoModifier)
WAIT = 130          # трохи довше за MacroPadPro.KEY_GUARD_MS


@pytest.fixture
def window(qapp, monkeypatch, fresh_config):
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    import main_window
    w = main_window.MacroPadPro()
    w.resize(1200, 750)
    w.show()
    QTest.qWait(80)
    yield w
    w.cleanup_threads()
    w.deleteLater()


def assign(w, bid, val, slot="tap"):
    w.select_pad(bid)
    w.set_trigger_mode(slot)
    w.stage_action(w.get_fname(val), val)
    w.commit_assignment()


def press(w, key, mods=NOMOD):
    QTest.keyClick(w, key, mods)
    QTest.qWait(WAIT)


# ---------------------------------------------------------------- історія
def test_history_steps_back_and_forth():
    prof, h = {"actions": {}}, History()
    for v in ("A", "B"):
        with h.change(prof, lambda: v):
            prof["actions"]["BTN_1"] = v
    with h.change(prof, lambda: "нічого не змінилось"):
        pass
    assert h.undo([prof]) and prof["actions"] == {"BTN_1": "A"}
    assert h.undo([prof]) and prof["actions"] == {}
    assert h.undo([prof]) is None
    assert h.redo([prof]) and prof["actions"] == {"BTN_1": "A"}
    with h.change(prof, lambda: "C"):          # нова зміна — повертати вже нічого
        prof["actions"]["BTN_1"] = "C"
    assert h.redo([prof]) is None


def test_history_is_limited_and_skips_deleted_profiles():
    a, b, h = {"actions": {}}, {"actions": {}}, History(limit=3)
    for i in range(6):
        with h.change(a, lambda: ""):
            a["actions"]["BTN_1"] = str(i)
    assert len(h._done) == 3
    with h.change(b, lambda: ""):
        b["actions"]["BTN_1"] = "x"
    assert h.undo([a]).prof is a               # профілю b більше немає — його зміну пропущено


# ---------------------------------------------------------------- клавіші
def test_ctrl_z_undoes_and_ctrl_y_repeats(window):
    w = window
    before = w.get_action("BTN_2")
    assign(w, "BTN_2", "HOTKEY:ctrl+c")
    press(w, Qt.Key.Key_Z, CTRL)
    assert w.get_action("BTN_2") == before
    press(w, Qt.Key.Key_Y, CTRL)
    assert w.get_action("BTN_2") == "HOTKEY:ctrl+c"
    press(w, Qt.Key.Key_Z, CTRL)
    press(w, Qt.Key.Key_Z, CTRL | SHIFT)
    assert w.get_action("BTN_2") == "HOTKEY:ctrl+c"


def test_shortcuts_work_with_the_ukrainian_layout(window):
    """З українською розкладкою Qt повідомляє «Я», а не Z — впізнаємо за кодом клавіші Windows."""
    w = window
    before = w.get_action("BTN_2")
    assign(w, "BTN_2", "HOTKEY:ctrl+c")
    w.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, 0x042F, CTRL, 0, 0x5A, 0, "я"))
    QTest.qWait(WAIT)
    assert w.get_action("BTN_2") == before


def test_del_clears_the_selected_button_and_can_be_undone(window):
    w = window
    assign(w, "BTN_2", "HOTKEY:ctrl+c")
    assign(w, "BTN_2", "SYS:LOCK", "hold")
    press(w, Qt.Key.Key_Delete)
    assert set(w.get_button_triggers("BTN_2").values()) == {"NONE"}
    assert w.toast.isVisible() and w.toast.btn.text() == "Скасувати"
    w.toast.btn.click()
    assert w.get_button_triggers("BTN_2") == {"tap": "HOTKEY:ctrl+c", "dtap": "NONE", "hold": "SYS:LOCK"}
    assert w.toast.btn.text() == "Повернути"


def test_del_without_a_selected_button_does_nothing(window):
    w = window
    w.deselect_pad()
    before = json.dumps(w.config["PROFILES"])
    press(w, Qt.Key.Key_Delete)
    assert json.dumps(w.config["PROFILES"]) == before and not w.toast.isVisible()


def test_macropad_own_keystrokes_do_not_undo(window):
    """Кнопка макропада «Скасувати» надсилає Ctrl+Z у це ж вікно: це перевірка кнопки, а не скасування."""
    w = window
    assign(w, "BTN_4", "HOTKEY:ctrl+z")
    # клавіша може прийти раніше за повідомлення плати
    QTest.keyClick(w, Qt.Key.Key_Z, CTRL)
    w.executor.execute("BTN_4_PRESSED:HW", 3)
    w.executor.execute("BTN_4_RELEASED:HW", 3)
    QTest.qWait(WAIT)
    assert w.get_action("BTN_4") == "HOTKEY:ctrl+z"
    # подвійний клік та утримання спрацьовують пізніше — теж не чіпаємо
    press(w, Qt.Key.Key_Z, CTRL)
    assert w.get_action("BTN_4") == "HOTKEY:ctrl+z"
    w.executor.execute("ENC_1_LEFT:HW", 3)
    press(w, Qt.Key.Key_Z, CTRL)
    assert w.get_action("BTN_4") == "HOTKEY:ctrl+z"
    # а коли макропад мовчить — звичайна клавіатура працює
    w.executor._active_until = 0
    press(w, Qt.Key.Key_Z, CTRL)
    assert w.get_action("BTN_4") != "HOTKEY:ctrl+z"


def test_macropad_counts_as_active_while_held_and_during_its_macro(window):
    w = window
    ex = w.executor
    ex.execute("BTN_1_PRESSED:HW", 3)
    ex._active_until = 0
    assert ex.macropad_active()
    ex._held["BTN_1"] -= 60                    # подія відпускання загубилась — не назавжди
    assert not ex.macropad_active()
    ex.execute("BTN_1_RELEASED:HW", 3)
    w.config["MACROS"]["M"] = json.dumps({"mode": "One Shot", "events": [
        {"type": "delay", "val": 5, "unit": "с"}, {"type": "hotkey", "val": "ctrl+z"}]})
    w.set_action("BTN_1", "MACRO:M", "tap")
    ex.execute("BTN_1_PRESSED:HW", 3)
    ex.execute("BTN_1_RELEASED:HW", 3)
    assert ex._active_until - time.monotonic() > 4.5


def test_keys_belong_to_text_fields_and_macro_editor(window):
    from PySide6.QtWidgets import QLineEdit
    w = window
    assign(w, "BTN_2", "HOTKEY:ctrl+c")
    w.switch_tab("launch")
    field = next(f for f in w.findChildren(QLineEdit) if f.isVisible())
    field.setFocus()
    field.setText("abc")
    field.setCursorPosition(0)
    QTest.keyClick(field, Qt.Key.Key_Delete)
    QTest.keyClick(field, Qt.Key.Key_Z, CTRL)
    QTest.qWait(WAIT)
    assert w.get_action("BTN_2") == "HOTKEY:ctrl+c"
    w.config["MACROS"]["M"] = json.dumps({"mode": "One Shot", "events": [{"type": "tap", "val": "a"}]})
    w.open_macro_editor("M")
    QTest.qWait(250)
    press(w, Qt.Key.Key_Delete)
    press(w, Qt.Key.Key_Z, CTRL)
    assert w.get_action("BTN_2") == "HOTKEY:ctrl+c"


def test_selecting_a_dial_takes_focus_from_the_text_field(window):
    from PySide6.QtWidgets import QLineEdit
    w = window
    w.activateWindow()
    w.switch_tab("launch")
    field = next(f for f in w.findChildren(QLineEdit) if f.isVisible())
    field.setFocus()
    w.select_pad("ENC_1")
    assert w.focusWidget() is not field


# ---------------------------------------------------------------- що саме скасовується
def test_menu_removes_one_press_and_undo_restores_it(window):
    w = window
    assign(w, "BTN_3", "HOTKEY:ctrl+c")
    assign(w, "BTN_3", "SYS:LOCK", "hold")
    menu = QMenu()
    acts = w.fill_clear_actions(menu, "BTN_3")
    assert "hold" in acts.values() and any(a.text().endswith("\tDel") for a in acts)
    w.clear_slot("BTN_3", "hold")
    assert w.get_action("BTN_3", "hold") == "NONE" and w.get_action("BTN_3") == "HOTKEY:ctrl+c"
    w.undo_assignment()
    assert w.get_action("BTN_3", "hold") == "SYS:LOCK"


def test_dial_modes_are_undone_together_with_the_switch(window, monkeypatch):
    w = window
    monkeypatch.setattr(w, "confirm", lambda *a: True)
    modes, hold = w.get_enc_modes("ENC_1"), w.get_action("ENC_1_SW", "hold")
    w.add_enc_smart_mode("ENC_1", "ENC:ZOOM")
    assert len(w.get_enc_modes("ENC_1")) == 2 and w.get_action("ENC_1_SW", "hold") == "ENC:MODE_TOGGLE"
    w.cycle_enc_mode("ENC_1")
    w.undo_assignment()
    assert w.get_enc_modes("ENC_1") == modes and w.get_action("ENC_1_SW", "hold") == hold
    assert w.get_enc_active_action("ENC_1") == modes[0]


def test_undo_opens_the_profile_it_changes(window):
    w = window
    w.switch_profile(1)
    before = w.get_action("BTN_1")
    assign(w, "BTN_1", "SYS:LOCK")
    w.switch_profile(0)
    w.undo_assignment()
    assert w.active_profile_idx == 1 and w.get_action("BTN_1") == before


def test_clearing_and_presets_can_be_undone(window):
    w = window
    w.rename_profile(0, "Профіль 1")
    before = json.dumps(w.config["PROFILES"][0], sort_keys=True)
    w.clear_profile(0)
    assert w.toast.isVisible()
    w.undo_assignment()
    assert json.dumps(w.config["PROFILES"][0], sort_keys=True) == before
    w.apply_preset_to_profile(0, "NumPad")
    assert w.config["PROFILES"][0]["name"] == "NumPad" and w.ui_profiles[0].name == "NumPad"
    w.undo_assignment()
    after = {k: v for k, v in w.config["PROFILES"][0].items() if k != "app_bind"}
    assert after == {k: v for k, v in json.loads(before).items() if k != "app_bind"}
    assert w.ui_profiles[0].name == "Профіль 1"


def test_undo_never_brings_back_a_deleted_macro_or_profile(window):
    w = window
    w.config["MACROS"]["M"] = json.dumps({"mode": "One Shot", "events": [{"type": "tap", "val": "a"}]})
    assign(w, "BTN_1", "MACRO:M")
    assign(w, "BTN_1", "HOTKEY:ctrl+c")
    w.delete_macro("MACRO:M")
    w.undo_assignment()
    assert w.get_action("BTN_1") == "NONE"
    # номери профілів зсуваються й у запам'ятаних станах
    assign(w, "BTN_2", "SYS:PROFILE_GOTO:2")
    assign(w, "BTN_2", "HOTKEY:ctrl+c")
    w.delete_profile(1)
    w.undo_assignment()
    assert w.get_action("BTN_2") == "SYS:PROFILE_GOTO:1"


def test_undo_follows_a_renamed_macro(window):
    w = window
    w.config["MACROS"]["M"] = json.dumps({"mode": "One Shot", "events": [{"type": "tap", "val": "a"}]})
    assign(w, "BTN_1", "MACRO:M")
    assign(w, "BTN_1", "HOTKEY:ctrl+c")
    w.replace_action_refs("MACRO:M", "MACRO:N")
    w.undo_assignment()
    assert w.get_action("BTN_1") == "MACRO:N"


def test_undo_reaches_the_board(window, monkeypatch):
    w = window
    assign(w, "BTN_1", "SYS:LOCK")
    sent = []
    monkeypatch.setattr(w, "sync_hardware_bindings", lambda **kw: sent.append(kw))
    w.undo_assignment()
    assert {"save_eeprom": True} in sent


def test_nothing_to_undo_is_said_aloud(window):
    window.undo_assignment()
    assert "Немає змін" in window.toast.lbl_text.text() and not window.toast.btn.isVisible()


# ---------------------------------------------------------------- назви профілів
def _pad_right(w):
    return w.pad_frame.x() + w.PAD_VISIBLE_W


def test_names_are_always_visible_when_there_is_room(window):
    w = window
    for p in w.ui_profiles:
        assert p.lbl_name.isVisible() and p.lbl_name.text() == p.display_name()        # не обрізано
    assert w.profiles_scroll.x() - _pad_right(w) >= w.NAMES_GAP - 1
    assert w.pad_frame.x() >= w.NAMES_GAP - 1


def test_small_window_shows_numbers_and_opens_the_list_on_hover(window):
    w = window
    w.resize(w.minimumSize())
    QTest.qWait(300)
    assert all(p.width() == p.SIZE and not p.lbl_name.isVisible() for p in w.ui_profiles)
    assert w.profiles_scroll.x() > _pad_right(w)
    pad = w.pad_frame.geometry()
    w._on_profiles_hover(True)
    QTest.qWait(300)
    assert all(p.lbl_name.isVisible() and p.lbl_name.text() == p.display_name() for p in w.ui_profiles)
    assert w.pad_frame.geometry() == pad and w.profiles_drawer.isVisible()             # макет не рухається
    w._on_profiles_hover(False)
    QTest.qWait(700)
    assert all(p.width() == p.SIZE for p in w.ui_profiles) and not w.profiles_drawer.isVisible()


def test_long_names_get_more_room_in_a_wide_window(window):
    w = window
    w.config["PROFILES"][0]["name"] = "Дуже довга назва профілю для монтажу відео"
    w.refresh_profiles_ui()
    QTest.qWait(250)
    narrow = w.ui_profiles[0].width()
    assert w.ui_profiles[0].lbl_name.text().endswith("…")
    assert "Дуже довга назва профілю для монтажу відео" in w.ui_profiles[0].toolTip()
    w.resize(1600, 800)
    QTest.qWait(250)
    assert w.ui_profiles[0].width() > narrow
    assert w.profiles_scroll.x() + w.ui_profiles[0].width() <= w.right_panel.width()


def test_renaming_and_linking_resize_the_list(window):
    w = window
    width = w.ui_profiles[0].width()
    w.ui_profiles[0].name = "Монтаж і відео"
    w.rename_profile(0, "Монтаж і відео")
    QTest.qWait(50)
    assert w.ui_profiles[0].width() > width and w.ui_profiles[0].lbl_name.text() == "Монтаж і відео"
    w.bind_profile(1, "photoshop.exe")
    assert w.ui_profiles[1].lbl_link.isVisible() and not w.ui_profiles[0].lbl_link.isVisible()


def test_many_profiles_fit_the_height_and_scroll_to_the_active_one(window):
    w = window
    w.resize(1200, 620)
    for _ in range(14):
        w.add_profile()
    QTest.qWait(300)
    area = w.profiles_scroll
    assert area.y() >= 0 and area.geometry().bottom() <= w.right_panel.height()
    active = w.ui_profiles[-1]
    top = active.mapTo(area.viewport(), active.rect().topLeft()).y()
    assert 0 <= top and top + active.height() <= area.viewport().height()
