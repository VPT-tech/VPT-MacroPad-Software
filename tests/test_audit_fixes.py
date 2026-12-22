"""Виправлення за підсумками повного аналізу програми: меню кнопок, перетягування, прив'язка профілів,
імпорт / експорт разом з макросами, оновлення, стан зв'язку, вікно, збережені елементи."""
import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

import config
import threads as th
import updater
from conftest import process_events_for


@pytest.fixture
def window(qapp, monkeypatch, fresh_config):
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    import main_window
    w = main_window.MacroPadPro()
    w.config["tour_done"] = True
    w.asked = []
    w.confirm = lambda title, text: w.asked.append(text) or True
    w.resize(1200, 750)
    w.show()
    process_events_for(qapp, 60)
    yield w
    w.macro_editor.close_editor()
    w.cleanup_threads()
    w.hide()


def _menu(w, bid):
    m = QMenu()
    acts = w.fill_clear_actions(m, bid)
    return m, {a.text(): (slot, a.isEnabled()) for a, slot in acts.items()}


# ------------------------------------------------------------------ меню кнопки
def test_single_press_can_be_removed_separately(window):
    w = window
    w.set_action("BTN_1", "HOTKEY:ctrl+c", "tap")
    w.set_action("BTN_1", "SYS:LOCK", "hold")
    _m, items = _menu(w, "BTN_1")
    assert {s for s, _e in items.values()} == {"tap", "hold", "all"}
    w.set_action("BTN_1", "NONE", "hold")
    assert w.get_action("BTN_1", "tap") == "HOTKEY:ctrl+c" and w.get_action("BTN_1", "hold") == "NONE"
    _m, items = _menu(w, "BTN_1")
    assert list(items.values()) == [("all", True)]
    w.clear_btn_assignment("BTN_1")
    _m, items = _menu(w, "BTN_1")
    assert list(items.values()) == [("all", False)]           # нічого прибирати — пункт неактивний


def test_mode_switch_survives_clearing_the_press(window):
    w = window
    w.add_enc_smart_mode("ENC_1", "ENC:ZOOM")
    assert w.get_action("ENC_1_SW", "hold") == "ENC:MODE_TOGGLE"
    w.set_action("ENC_1_SW", "MED:PLAY", "tap")
    _m, items = _menu(w, "ENC_1_SW")
    assert [s for s, _e in items.values()] == ["all"]
    w.clear_btn_assignment("ENC_1_SW")
    assert w.get_action("ENC_1_SW", "tap") == "NONE"
    assert w.get_action("ENC_1_SW", "hold") == "ENC:MODE_TOGGLE"      # інакше режими не перемкнути


def test_replacing_the_mode_switch_asks_first(window):
    w = window
    w.add_enc_smart_mode("ENC_1", "ENC:ZOOM")
    w.confirm = lambda title, text: False
    w.select_pad("ENC_1_SW")
    w.set_trigger_mode("hold")
    w.stage_action("Lock", "SYS:LOCK")
    w.commit_assignment()
    assert w.get_action("ENC_1_SW", "hold") == "ENC:MODE_TOGGLE"
    w.confirm = lambda title, text: True
    w.commit_assignment()
    assert w.get_action("ENC_1_SW", "hold") == "SYS:LOCK"


def test_dropped_action_goes_to_click_of_another_button(window):
    w = window
    w.select_pad("BTN_1")
    w.set_trigger_mode("hold")
    w.drop_action("BTN_5", "SYS:LOCK")
    assert w.get_action("BTN_5", "tap") == "SYS:LOCK" and w.get_action("BTN_5", "hold") == "NONE"
    assert w.selected_btn == "BTN_5"
    w.set_trigger_mode("hold")            # для вже вибраної кнопки режим зберігається
    w.drop_action("BTN_5", "SYS:TASK")
    assert w.get_action("BTN_5", "hold") == "SYS:TASK"


# ------------------------------------------------------------------ профілі
def test_one_app_is_bound_to_one_profile(window):
    w = window
    assert w.bind_profile(0, "photoshop.exe") and not w.asked
    assert w.bind_profile(1, "photoshop.exe") and len(w.asked) == 1
    assert [p.get("app_bind", "") for p in w.config["PROFILES"][:2]] == ["", "photoshop.exe"]
    assert "photoshop.exe" in w.ui_profiles[1].toolTip() and "photoshop.exe" not in w.ui_profiles[0].toolTip()
    w.confirm = lambda title, text: False
    assert not w.bind_profile(0, "photoshop.exe")
    assert w.config["PROFILES"][1]["app_bind"] == "photoshop.exe"


def test_profile_file_carries_its_macros_and_groups(window, tmp_path):
    w = window
    macro = json.dumps({"mode": "One Shot", "events": [{"type": "tap", "val": "a"}]})
    w.config["MACROS"] = {"Привіт": macro, "Зайвий": macro}
    w.config["MULTI_LAUNCH"] = {"Ранок": [{"action": "APP:Some!App", "delay": 1}]}
    w.config["LABELS"] = {"APP:Some!App": "Some"}
    w.set_action("BTN_1", "MACRO:Привіт", "tap")
    w.set_action("BTN_2", "MULTI:Ранок", "tap")
    data = w.profile_bundle(w.config["PROFILES"][0])
    assert data["bundle"] == {"MACROS": {"Привіт": macro}, "MULTI_LAUNCH": w.config["MULTI_LAUNCH"],
                              "LABELS": {"APP:Some!App": "Some"}}
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    # інший комп'ютер: під цією назвою вже є інший макрос
    w.config["MACROS"] = {"Привіт": "{}"}
    w.config["MULTI_LAUNCH"] = {}
    w.config["LABELS"] = {}
    n = len(w.config["PROFILES"])
    assert w.import_profile_file(str(path))
    prof = w.config["PROFILES"][n]
    assert "bundle" not in prof
    assert prof["actions"]["BTN_1"]["tap"] == "MACRO:Привіт (2)"
    assert w.config["MACROS"] == {"Привіт": "{}", "Привіт (2)": macro}
    assert w.config["MULTI_LAUNCH"]["Ранок"] and w.config["LABELS"] == {"APP:Some!App": "Some"}
    assert w.active_profile_idx == n


def test_wrong_import_file_is_explained(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: shown.append(a[2]))
    n = len(window.config["PROFILES"])
    for name, text in (("bad.json", "це не json"), ("other.json", '{"a": 1}'), ("list.json", "[1]")):
        (tmp_path / name).write_text(text, encoding="utf-8")
        assert not window.import_profile_file(str(tmp_path / name))
    assert len(shown) == 3 and len(window.config["PROFILES"]) == n


# ------------------------------------------------------------------ збережені тексти й групи
def test_saved_text_can_be_edited_in_place(window):
    w = window
    w.add_recent("TEXT", "перший")
    w.add_recent("TEXT", "другий")
    w.set_action("BTN_1", "TEXT:перший", "tap")
    w.replace_saved_text("перший", "перший, виправлений")
    assert w.config["RECENTS"]["TEXT"] == ["перший, виправлений", "другий"]
    assert w.get_action("BTN_1") == "TEXT:перший, виправлений"
    w.replace_saved_text("другий", "   ")                     # порожнє — без змін
    assert w.config["RECENTS"]["TEXT"][1] == "другий"


def test_launch_group_rename_and_order(window, qapp):
    w = window
    w.config["MULTI_LAUNCH"] = {"А": [{"action": "URL:1.com", "delay": 0.5}, {"action": "URL:2.com", "delay": 0.5}],
                                "Б": []}
    w.set_action("BTN_1", "MULTI:А", "hold")
    w.edit_multi_group("А")
    ed = w.multi_editor
    ed.move_item(0, 1)
    assert [i["action"] for i in w.config["MULTI_LAUNCH"]["А"]] == ["URL:2.com", "URL:1.com"]
    ed.inp_name.setText("Б")
    ed._rename_from_field()                                    # зайнята назва
    assert ed.current_group == "А"
    ed.inp_name.setText("Ранок")
    ed._rename_from_field()
    assert list(w.config["MULTI_LAUNCH"]) == ["Ранок", "Б"] and w.get_action("BTN_1", "hold") == "MULTI:Ранок"
    ed.hide_editor()
    w.edit_multi_group("Б")                                    # відкрили, поки закривалась
    process_events_for(qapp, 450)
    assert ed.maximumWidth() == 340 and ed.current_group == "Б"


# ------------------------------------------------------------------ стан зв'язку, оновлення, вікно
def test_status_explains_what_to_do(window):
    w = window
    w.update_status("busy")
    assert w.lbl_status.text() == "Порт зайнятий" and "Arduino" in w.lbl_status.toolTip()
    w.update_status("disconnected")
    assert "кабел" in w.lbl_status.toolTip()
    w.device_connected, w.fw_version, w.hw_proto = True, "1.3.0", 3
    w.update_status("connected")
    assert w.lbl_status.text() == "Підключено" and "1.3.0" in w.lbl_status.toolTip()
    w.device_connected = False


def test_status_dot_is_fully_painted(window, qapp):
    """Кругла позначка малюється повністю (раніше символ «●» зверху обрізався)."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QColor, QImage, QRegion
    from PySide6.QtWidgets import QWidget
    dot = window.lbl_status.dot
    dot.set_color("#00ff66")
    img = QImage(dot.size(), QImage.Format.Format_RGB32)
    img.fill(0)
    dot.render(img, QPoint(), QRegion(), QWidget.RenderFlag(0))
    lit = [(x, y) for x in range(img.width()) for y in range(img.height())
           if QColor(img.pixel(x, y)).green() > 200]
    xs, ys = [p[0] for p in lit], [p[1] for p in lit]
    assert (max(xs) - min(xs)) == (max(ys) - min(ys)) >= 8
    assert min(ys) >= 1 and max(ys) <= img.height() - 2 and min(xs) >= 1


def test_failed_update_does_not_lock_the_button(window, qapp, monkeypatch):
    w = window
    w.show_update_button("v9.9.9")
    w.btn_update.setDisabled(True)
    monkeypatch.setattr("main_window.QTimer.singleShot", lambda ms, fn: fn())
    w._on_update_failed("Сервер оновлень недоступний")
    assert w.btn_update.isEnabled() and "v9.9.9" in w.btn_update.text()


def test_update_button_never_covers_the_pad(window, qapp):
    w = window
    w.show_update_button("v9.9.9")
    for size in ((1000, 600), (1200, 750)):
        for kb in (False, True):
            w.resize(*size)
            w.set_vkb_visible(kb)
            process_events_for(qapp, 330)
            first_row = w.pad_frame.y() + w.PAD_BLANK
            assert first_row >= 0
            if w.btn_update.isVisible():
                assert w.btn_update.geometry().bottom() < first_row, (size, kb)
            if kb:
                assert w.vkb_panel.y() >= first_row + 330 and w.vkb_panel.geometry().bottom() <= w.right_panel.height()


def test_no_download_when_there_is_no_macropad(window, monkeypatch):
    """Прошивку без підключеної плати не чекаємо 30 с — оновлюється лише програма."""
    from PySide6.QtWidgets import QMessageBox
    seen = {}
    monkeypatch.setattr(QMessageBox, "exec", lambda self: seen.update(text=self.text()) or QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(window, "apply_update", lambda exe, uf2: seen.update(args=(exe, uf2)))
    window.prompt_update("a.exe", "b.uf2")
    assert seen["args"] == ("a.exe", "") and "не підключено" in seen["text"]


def test_minimized_window_is_restored_from_tray(window, qapp):
    window.showMinimized()
    process_events_for(qapp, 30)
    window.show_window()
    process_events_for(qapp, 30)
    assert not window.windowState() & Qt.WindowState.WindowMinimized


def test_window_size_is_remembered(window, qapp):
    import main_window
    window.resize(1111, 700)
    process_events_for(qapp, 30)
    window._remember_window_size()
    w2 = main_window.MacroPadPro()
    try:
        assert w2.height() == 700        # ширину Qt обмежує віртуальним екраном тестів
    finally:
        w2.cleanup_threads()


def test_tour_closes_what_covers_the_pad(window):
    window.create_new_macro("Тест")
    assert window.macro_editor.isVisible()
    window.start_tour()
    assert not window.macro_editor.isVisible() and not window.vkb_visible()
    window.tour.finish(False)


# ------------------------------------------------------------------ оптимізація
def test_config_is_not_rewritten_without_changes(window, monkeypatch):
    window.save_config()
    copies = []
    monkeypatch.setattr("main_window.shutil.copy", lambda *a: copies.append(a))
    window.save_config()
    assert copies == []
    window.config["show_osd"] = not window.config["show_osd"]
    window.save_config()
    assert len(copies) == 1
    assert json.load(open(config.CONFIG_FILE, encoding="utf-8"))["show_osd"] == window.config["show_osd"]


def test_app_mixer_is_polled_only_when_used(window):
    assert window.mute_poller.apps_needed is False
    window.set_action("ENC_1", "ENC:APP:discord.exe")
    assert window.mute_poller.apps_needed is True
    window.set_action("ENC_1", "NONE")
    assert window.mute_poller.apps_needed is False


def test_serial_reader_joins_split_lines(monkeypatch):
    """Рядок плати, що прийшов частинами, збирається цілком; команди йдуть між читаннями."""
    class Port:
        device, product, vid = "COM7", "VPT MacroPad", 0x2E8A

    class Conn:
        is_open = True
        timeout = 0.35

        def __init__(self):
            self.chunks = [b"BTN_1_PRE", b"SSED\nBTN_1_REL", b"EASED\n"]
            self.written = b""

        in_waiting = 0

        def read(self, n):
            if self.chunks:
                return self.chunks.pop(0)
            t.is_running = False
            return b""

        def write(self, data):
            self.written += data

        def flush(self):
            pass

        def close(self):
            self.is_open = False

    conn = Conn()
    t = th.SerialThread()
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [Port()])
    monkeypatch.setattr(t, "_handshake", lambda dev: (conn, 3, "1.3.0", "", {}, []))
    got = []
    t.macro_signal.connect(lambda line, proto: got.append(line), Qt.ConnectionType.DirectConnection)
    t.link_signal.connect(lambda *a: t.send_command("HELLO"), Qt.ConnectionType.DirectConnection)
    t.run()
    assert got == ["BTN_1_PRESSED", "BTN_1_RELEASED"] and conn.written == b"HELLO\n"
    assert conn.timeout == t.READ_TIMEOUT


def test_busy_port_is_reported(monkeypatch):
    class Port:
        device, product, vid = "COM7", "VPT MacroPad", 0x2E8A

    t = th.SerialThread()
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [Port()])

    def busy(dev):
        t.is_running = False
        raise th.serial.SerialException("could not open port 'COM7': PermissionError(13, 'Access is denied.')")
    monkeypatch.setattr(t, "_handshake", busy)
    states = []
    t.status_signal.connect(states.append, Qt.ConnectionType.DirectConnection)
    t.run()
    assert states == ["busy"]


# ------------------------------------------------------------------ автозапуск і клавіатура
def test_autostart_falls_back_to_user_run_key(monkeypatch):
    import autostart
    reg = {}
    monkeypatch.setattr(autostart, "_schtasks", lambda *a: False)       # без прав адміністратора

    def run_key(value=None, delete=False):
        if delete:
            return reg.pop("v", None) is not None
        if value is None:
            return bool(reg.get("v"))
        reg["v"] = value
        return True
    monkeypatch.setattr(autostart, "_run_key", run_key)
    assert autostart.set_enabled(True) and autostart.is_enabled() and "--tray" in reg["v"]
    assert autostart.set_enabled(False) and not autostart.is_enabled()


def test_key_dialog_never_keeps_the_keyboard_after_closing(qapp):
    import macro_editor as me
    d = me.KeyStepDialog(None, ["a"])
    d.reject()
    qapp.processEvents()          # відкладене «слухати» спрацьовує вже після закриття
    d._arm()
    assert not d.catcher.active
    d2 = me.KeyStepDialog(None, ["a"])
    qapp.processEvents()
    assert d2.catcher.active
    d2.catcher._on_timeout()      # довго нічого не натискали — клавіатуру повернуто
    assert not d2.catcher.active and d2.isHidden() and d2.keys() == ["a"]
    d2.reject()


def test_lock_and_pause_key(monkeypatch):
    import board_sync
    from config import VK_MAP
    assert VK_MAP["pause"] == 0x13
    assert board_sync.is_hid(board_sync.combo_to_board_spec("pause"))
