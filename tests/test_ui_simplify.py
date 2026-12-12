"""Спрощений інтерфейс бібліотеки дій: групи-блоки, назви без технічних дужок, значок крутилки,
згортаний YouTube, профіль через меню, перемикач режимів натискання, підтвердження видалення."""
import json

import pytest

import threads as th
import updater
import widgets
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


def _btn(w, val):
    return next(b for b in w.all_action_btns if b.val == val)


def _menu_returns(monkeypatch, text_part):
    """Наступне меню (QMenu.exec) «вибирає» пункт, у назві якого є text_part: таймер знаходить
    відкрите меню, робить пункт активним і натискає Enter (exec у PySide не підмінити)."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    def pick():
        menu = QApplication.activePopupWidget()
        if menu is None:
            QTimer.singleShot(20, pick)
            return
        act = next((a for a in menu.actions() if text_part in a.text()), None)
        if act is None:
            menu.close()
            return
        menu.setActiveAction(act)
        QTest.keyClick(menu, Qt.Key.Key_Return)
    QTimer.singleShot(50, pick)


def test_library_is_grouped_into_blocks(window):
    for title in ("Профілі", "Крутилка", "Windows", "Звук і плеєр", "youtube", "Гучність окремих програм",
                  "Гарячі клавіші", "Швидке введення тексту", "Програми та сайти", "Мульти-запуск (групи)",
                  "Новий макрос", "Мої макроси"):
        assert title in window.action_groups, title


def test_action_names_have_no_technical_brackets(window):
    for i in range(3):          # Система, Медіа, Клавіатура — вбудовані дії
        page = window.stacked.widget(i)
        for b in page.findChildren(widgets.DraggableActionButton):
            assert "(" not in b.text(), b.text()


def test_brush_and_timeline_removed_microphone_merged(window):
    vals = {b.val for b in window.all_action_btns}
    assert "ENC:BRUSH" not in vals and "ENC:TIMELINE" not in vals
    sound = window.action_groups["Звук і плеєр"]
    assert any(b.val == "MED:MIC_MUTE" for b in sound.findChildren(widgets.DraggableActionButton))


def test_dial_actions_are_marked(window):
    assert _btn(window, "ENC:VOL").property("dial") == "true"
    assert _btn(window, "ENC:YT_SEEK").property("dial") == "true"
    assert _btn(window, "MED:PLAY").property("dial") == "false"
    assert not any(b.val == "ENC:MODE_TOGGLE" for b in window.all_action_btns)   # тепер — сама, на утриманні
    assert "центр крутилки" in _btn(window, "ENC:SCROLL").vpt_hint()


def test_shortcut_is_shown_in_hint_not_in_name(window):
    b = _btn(window, "HOTKEY:ctrl+c")
    assert b.text() == "Копіювати" and "CTRL+C" in b.vpt_hint()
    assert "Win+L" in _btn(window, "SYS:LOCK").vpt_hint()


def test_youtube_group_collapsed_by_default_and_remembered(window):
    yt = window.action_groups["youtube"]
    assert not yt.body.isVisibleTo(yt)
    yt.header.click()
    assert yt.body.isVisibleTo(yt)
    assert "youtube" in window.config["expanded_groups"]


def test_youtube_seek_step_is_part_of_the_buttons(window):
    window.set_yt_seek_step(3)
    assert window.btn_yt_back.text() == "Назад 3 с" and window.btn_yt_back.val == "EXT:YT_BACK:3"
    assert window.btn_yt_fwd.val == "EXT:YT_FWD:3" and window.yt_step_btns[3].isChecked()
    assert not window.yt_step_btns[10].isChecked()


def test_go_to_profile_asks_which_profile(window, monkeypatch):
    monkeypatch.setattr(window, "ask_profile", lambda pos, title="": 2)
    window.select_pad("BTN_1")
    window.btn_prof_goto.click()
    assert window.staged_val == "SYS:PROFILE_GOTO:2"
    assert window.staged_name == "Перейти: Офіс і браузер"
    window.btn_prof_hold.click()
    assert window.staged_val == "SYS:PROFILE_HOLD:2"
    assert window.resolve_action_value("SYS:PROFILE_GOTO:?") == "SYS:PROFILE_GOTO:2"
    monkeypatch.setattr(window, "ask_profile", lambda pos, title="": None)
    assert window.resolve_action_value("SYS:PROFILE_HOLD:?") is None     # меню закрили — нічого
    assert window.resolve_action_value("MED:PLAY") == "MED:PLAY"


def test_trigger_switch_only_for_presses_and_resets(window):
    window.select_pad("BTN_1")
    window.on_trigger_clicked("hold")
    window.select_pad("BTN_2")
    assert window.current_trigger_type == "tap"            # нова кнопка — знову «Клік»
    window.select_pad("ENC_1_L")
    assert window.trigger_area.currentIndex() == 1          # повороту режим натискання не потрібен
    window.select_pad("ENC_1_SW")
    assert window.trigger_area.currentIndex() == 0
    window.deselect_pad()
    window.on_trigger_clicked("dtap")                        # вибрали режим ще до кнопки
    window.select_pad("BTN_3")
    assert window.current_trigger_type == "dtap"


def test_assign_label_uses_plain_terms(window):
    window.select_pad("ENC_2_SW")
    window.on_trigger_clicked("dtap")
    _btn(window, "MED:PLAY").click()
    assert window.lbl_assign_info.text() == "Крутилка 2 · натискання · подвійний ➔ Пауза / відтворення"


def test_deleting_an_assigned_item_asks_first(window, monkeypatch):
    asked = []
    window.add_recent("TEXT", "Привіт")
    window.set_action("BTN_4", "TEXT:Привіт", "tap")
    monkeypatch.setattr(window, "confirm", lambda title, text: asked.append(text) or False)
    window.ask_delete_recent("TEXT:Привіт")
    assert asked and "Привіт" in window.config["RECENTS"]["TEXT"]             # відмовились — лишилось
    monkeypatch.setattr(window, "confirm", lambda title, text: True)
    window.ask_delete_recent("TEXT:Привіт")
    assert "Привіт" not in window.config["RECENTS"]["TEXT"]
    assert window.get_action("BTN_4", "tap") == "NONE"
    asked.clear()
    window.add_recent("URL", "site.ua")
    monkeypatch.setattr(window, "confirm", lambda title, text: asked.append(text) or True)
    window.ask_delete_recent("URL:site.ua")                                   # ніде не призначено
    assert not asked


def test_macro_and_group_deletion_ask(window, monkeypatch):
    window.config["MACROS"]["М"] = json.dumps({"mode": "One Shot", "events": []})
    window.config["MULTI_LAUNCH"]["Г"] = []
    monkeypatch.setattr(window, "confirm", lambda title, text: False)
    window.ask_delete_macro("MACRO:М")
    window.ask_delete_multi_group("Г")
    assert "М" in window.config["MACROS"] and "Г" in window.config["MULTI_LAUNCH"]


def test_profile_menu_delete_and_clear_ask(window, monkeypatch, qapp):
    asked = []
    monkeypatch.setattr(window, "confirm", lambda title, text: asked.append(title) or False)
    pw = window.ui_profiles[1]
    _menu_returns(monkeypatch, "Видалити профіль")
    pw.show_menu(pw.mapToGlobal(pw.rect().center()))
    _menu_returns(monkeypatch, "Очистити призначення")
    pw.show_menu(pw.mapToGlobal(pw.rect().center()))
    assert asked == ["Видалити профіль", "Очистити профіль"]
    assert len(window.config["PROFILES"]) == 3 and window.config["PROFILES"][1]["actions"]


def test_plus_menu_offers_import(window, monkeypatch):
    called = []
    monkeypatch.setattr(window, "import_profile", lambda: called.append("import"))
    _menu_returns(monkeypatch, "Імпорт профілю")
    window.show_add_profile_menu()
    assert called == ["import"]
    _menu_returns(monkeypatch, "Новий профіль")
    window.show_add_profile_menu()
    assert len(window.config["PROFILES"]) == 4


def test_macro_modes_in_ukrainian(window):
    window.inp_macro_name.setText("Тест")
    window.combo_macro_type.setCurrentIndex(1)
    window.create_new_macro()
    data = json.loads(window.config["MACROS"]["Тест"])
    assert data["mode"] == "Repeat while held"                 # у конфігу й прошивці — як було
    assert any("Повторювати, поки тримаю" in b.text() for b in window.all_action_btns
               if b.val == "MACRO:Тест")


def test_tray_item_opens_the_app(window):
    texts = [a.text() for a in window.tray_icon.contextMenu().actions()]
    assert "Відкрити VPT | Pad" in texts
