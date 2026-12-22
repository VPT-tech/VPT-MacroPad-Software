"""Режими крутилки перемикаються утриманням її натискання; звичайне натискання лишається для
своєї дії. Плюс: звичайний провідник Windows для «Інший файл…», поле тексту, що росте."""
import pytest

import app_picker
import threads as th
import updater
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
    w.switch_profile(1)          # NumPad: на натисканні крутилки 1 — «0», на утриманні — «.»
    monkeypatch.setattr(w, "confirm", lambda title, text: True)     # без модальних вікон у тестах
    yield w
    w.cleanup_threads()
    w.hide()


def test_second_mode_goes_to_hold_and_keeps_the_press(window, monkeypatch):
    window.set_action("ENC_2", "ENC:SCROLL")
    window.set_action("ENC_2_SW", "HOTKEY:num enter", "tap")
    window.set_action("ENC_2_SW", "NONE", "hold")
    window.add_enc_smart_mode("ENC_2", "ENC:ZOOM")
    assert window.get_enc_modes("ENC_2") == ["ENC:SCROLL", "ENC:ZOOM"]
    assert window.get_action("ENC_2_SW", "tap") == "HOTKEY:num enter"      # натискання працює далі
    assert window.get_action("ENC_2_SW", "hold") == "ENC:MODE_TOGGLE"
    assert window.tooltip.isVisible() and "утриманням" in window.tooltip.label.text()


def test_busy_hold_is_replaced_only_after_confirmation(window, monkeypatch):
    window.set_action("ENC_1", "ENC:SCROLL")
    assert window.get_action("ENC_1_SW", "hold") == "HOTKEY:num ."
    monkeypatch.setattr(window, "confirm", lambda title, text: False)
    window.add_enc_smart_mode("ENC_1", "ENC:ZOOM")
    assert window.get_enc_modes("ENC_1") == ["ENC:SCROLL"]                 # відмовились — нічого
    assert window.get_action("ENC_1_SW", "hold") == "HOTKEY:num ."
    monkeypatch.setattr(window, "confirm", lambda title, text: True)
    window.add_enc_smart_mode("ENC_1", "ENC:ZOOM")
    assert window.get_action("ENC_1_SW", "hold") == "ENC:MODE_TOGGLE"
    assert window.get_action("ENC_1_SW", "tap") == "HOTKEY:num 0"


def test_hover_on_any_zone_explains_mode_switching(window):
    window.set_action("ENC_2", "ENC:SCROLL")
    window.add_enc_smart_mode("ENC_2", "ENC:ZOOM")
    for tip in (window.get_enc_tooltip("ENC_2"), window.get_btn_tooltip("ENC_2_SW"),
                window.get_btn_tooltip("ENC_2_L")):
        assert "утриманням" in tip
    assert "утриманням" not in window.get_enc_tooltip("ENC_3")             # один режим — без примітки


def test_single_mode_again_frees_the_hold(window):
    window.set_action("ENC_2", "ENC:SCROLL")
    window.add_enc_smart_mode("ENC_2", "ENC:ZOOM")
    window.clear_enc_smart_modes("ENC_2")
    assert window.get_action("ENC_2_SW", "hold") == "NONE"
    window.add_enc_smart_mode("ENC_2", "ENC:VOL")
    window.set_action("ENC_2", "ENC:BRIGHTNESS")                            # пряме призначення = один режим
    assert window.get_action("ENC_2_SW", "hold") == "NONE"


def test_short_press_runs_action_and_hold_switches_mode(window, qapp, monkeypatch):
    window.set_action("ENC_2", "ENC:SCROLL")
    window.set_action("ENC_2_SW", "MED:PLAY", "tap")
    window.set_action("ENC_2_SW", "NONE", "hold")
    window.add_enc_smart_mode("ENC_2", "ENC:ZOOM")
    ran = []
    monkeypatch.setattr(window.executor, "_execute_oneshot",
                        lambda act, key, _orig=window.executor._execute_oneshot: (ran.append(act), _orig(act, key)))
    ex = window.executor
    ex.execute("ENC_2_SW_PRESSED", 3)
    process_events_for(qapp, 60)
    ex.execute("ENC_2_SW_RELEASED", 3)
    process_events_for(qapp, 400)
    assert ran == ["MED:PLAY"] and window.get_enc_active_action("ENC_2") == "ENC:SCROLL"
    ex.execute("ENC_2_SW_PRESSED", 3)
    process_events_for(qapp, 450)                                           # довше за 0,3 с — утримання
    ex.execute("ENC_2_SW_RELEASED", 3)
    process_events_for(qapp, 50)
    assert "ENC:MODE_TOGGLE" in ran and window.get_enc_active_action("ENC_2") == "ENC:ZOOM"


def test_old_toggle_on_press_moves_to_hold():
    import main_window
    prof = {"name": "P", "actions": {"ENC_1_SW": {"tap": "ENC:MODE_TOGGLE", "dtap": "NONE", "hold": "NONE"},
                                     "ENC_2_SW": "ENC:MODE_TOGGLE",
                                     "ENC_3_SW": {"tap": "ENC:MODE_TOGGLE", "dtap": "NONE", "hold": "MED:MUTE"}},
            "enc_modes": {"ENC_1": ["ENC:VOL", "ENC:ZOOM"], "ENC_2": ["ENC:VOL", "ENC:SCROLL"],
                          "ENC_3": ["ENC:VOL", "ENC:ZOOM"]}}
    main_window.migrate_mode_toggle(prof)
    a = prof["actions"]
    assert a["ENC_1_SW"]["tap"] == "NONE" and a["ENC_1_SW"]["hold"] == "ENC:MODE_TOGGLE"
    assert a["ENC_2_SW"]["hold"] == "ENC:MODE_TOGGLE"
    assert a["ENC_3_SW"]["tap"] == "ENC:MODE_TOGGLE"                         # утримання зайняте — не чіпаємо


def test_board_gets_mode_switch_on_hold():
    import board_sync
    prof = {"name": "P", "actions": {"ENC_2": "ENC:VOL",
                                     "ENC_2_SW": {"tap": "MED:PLAY", "dtap": "NONE", "hold": "ENC:MODE_TOGGLE"}},
            "enc_modes": {"ENC_2": ["ENC:VOL", "ENC:ZOOM"]}}
    specs, counts = board_sync.profile_to_board_specs(prof)
    assert specs["ENC_2_SW:HOLD"] == "ENC_MODE:1+PC" and specs["ENC_2_SW:TAP"].startswith("HID_MEDIA")
    assert counts["ENC_2"] == 2


def test_other_file_uses_native_windows_dialog(qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    seen = {}

    def fake_open(parent, title, start, filters, options=None, **kw):
        seen["opts"] = options
        return ("C:/Users/a/Desktop/Claude.lnk", "")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(fake_open))
    path = app_picker.pick_file(None, "Виберіть")
    assert path.endswith("Claude.lnk")
    assert seen["opts"] & QFileDialog.Option.DontResolveSymlinks                 # ярлик лишається ярликом
    assert not (seen["opts"] & QFileDialog.Option.DontUseNativeDialog)


def test_quick_text_field_grows_then_scrolls(window, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    window.switch_tab("keyboard")
    e = window.inp_quick_text
    process_events_for(qapp, 50)
    h1 = e.height()
    e.setPlainText("рядок 1\nрядок 2\nрядок 3")
    process_events_for(qapp, 50)
    h3 = e.height()
    e.setPlainText("\n".join(f"рядок {i}" for i in range(9)))
    process_events_for(qapp, 50)
    h9 = e.height()
    assert h1 < h3 < h9
    assert e.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded
    e.setPlainText("\n".join(f"рядок {i}" for i in range(12)))
    process_events_for(qapp, 50)
    assert e.height() == h9                                                 # після 5 рядків — прокрутка
    e.setPlainText("Привіт")
    e.moveCursor(e.textCursor().MoveOperation.End)
    QTest.keyClick(e, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)  # новий рядок
    e.insertPlainText("світ")       # QTest.keyClicks з кирилицею в offscreen зависає
    QTest.keyClick(e, Qt.Key.Key_Return)                                    # Enter — додати
    assert window.config["RECENTS"]["TEXT"][-1] == "Привіт\nсвіт"
    assert e.toPlainText() == ""
    assert window.get_fname("TEXT:Привіт\nсвіт") == "Текст: Привіт ↵ світ"
