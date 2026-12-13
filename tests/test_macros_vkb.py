"""Нова віртуальна клавіатура (масштабується, без прокрутки) і новий редактор макросів."""
import json

import pytest
from PySide6.QtWidgets import QScrollArea

import threads as th
import updater
import keyboard_view as kv
import macro_editor as me
from conftest import process_events_for


@pytest.fixture
def window(qapp, monkeypatch, fresh_config):
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    import main_window
    w = main_window.MacroPadPro()
    w.confirm = lambda title, text: True
    w.config["tour_done"] = True
    w.resize(1200, 750)
    w.show()
    process_events_for(qapp, 100)
    yield w
    w.macro_editor.close_editor()
    w.cleanup_threads()
    w.hide()


# ====================================================================== назви клавіш
def test_key_labels_and_canonical_ids():
    assert kv.canon_key("Left Ctrl") == "ctrl" and kv.canon_key("right windows") == "win"
    assert kv.key_label("page up") == "PgUp" and kv.key_label("f13") == "F13"
    assert kv.key_label("num 7") == "7" and kv.key_label("num 7", chip=True) == "Num 7"
    assert kv.key_label("mouse_left") == "ЛКМ" and kv.key_label("q") == "Q"
    assert kv.combo_label("s+ctrl+shift") == "Ctrl + Shift + S"
    assert kv.combo_string(["s", "right ctrl"]) == "ctrl+s"
    assert kv.combo_keys("ctrl++") == ["ctrl", "+"]


def test_physical_keys_map_by_position_not_layout():
    # українська розкладка: подія з назвою «й», але це клавіша Q (scan code 16)
    assert kv.key_id_from_event("й", 16) == "q"
    assert kv.key_id_from_event("!", 2) == "1"          # Shift+1 дає «!», але клавіша — «1»
    assert kv.key_id_from_event("right shift", 54) == "shift"
    assert kv.key_id_from_event("7", 71, is_keypad=True) == "num 7"
    assert kv.key_id_from_event("home", 71, is_keypad=True) == "num 7"
    assert kv.key_id_from_event("home", 71) == "home"
    assert kv.key_id_from_event("f17", 104) == "f17"


# ====================================================================== розкладка
def _check_layout(keys, size):
    w, h = size
    rects = []
    for k in keys:
        assert 0 <= k.x and k.x + k.w <= w + 1e-6, k
        assert 0 <= k.y and k.y + k.h <= h + 1e-6, k
        rects.append((k.x, k.y, k.x + k.w, k.y + k.h, k.kid))
    for i, a in enumerate(rects):           # клавіші не накладаються
        for b in rects[i + 1:]:
            overlap = min(a[2], b[2]) - max(a[0], b[0]) > 1e-6 and min(a[3], b[3]) - max(a[1], b[1]) > 1e-6
            assert not overlap, (a, b)


def test_layouts_fit_and_pages_cover_the_whole_keyboard():
    keys, _caps, size = kv.full_layout()
    _check_layout(keys, size)
    pages = kv.page_layouts()
    for pk, _c, psize in pages:
        _check_layout(pk, psize)
    full_ids = {k.kid for k in keys}
    page_ids = {k.kid for p in pages for k in p[0]}
    assert full_ids == page_ids
    for kid in ("f24", "num enter", "mouse_x2", "mouse_wheel_down", "print screen", "menu", "\\"):
        assert kid in full_ids


def test_keyboard_scales_instead_of_scrolling(qapp):
    view = kv.KeyboardView()
    for w, h, paged in ((1100, 400, False), (680, 260, False), (480, 160, True)):
        view.resize(w, h)
        view._relayout()
        assert view.is_paged() == paged
        for r, _k in view._rects:          # усе видно в межах віджета
            assert r.left() >= -0.5 and r.right() <= w + 0.5 and r.top() >= -0.5 and r.bottom() <= h + 0.5
    view.resize(480, 160)
    view._relayout()
    assert "q" in view.visible_keys() and "num 5" not in view.visible_keys()
    view.set_page(1)
    assert "num 5" in view.visible_keys() and "mouse_left" in view.visible_keys()


def test_combo_catcher_collects_keys_until_all_released(qapp):
    c = kv.ComboCatcher()
    got = []
    c.caught.connect(got.append)
    assert c.start()
    c.feed("s", True)
    c.feed("ctrl", True)
    c.feed("s", False)
    assert got == []
    c.feed("ctrl", False)
    assert got == [["ctrl", "s"]] and not c.active
    cancelled = []
    c.cancelled.connect(lambda: cancelled.append(1))
    c.start()
    c.feed("esc", True)
    assert cancelled == [1] and not c.active


# ====================================================================== панель клавіатури у вікні
def test_vkb_panel_has_no_scroll_areas_and_fits_window(window, qapp):
    assert not window.vkb_panel.findChildren(QScrollArea)
    window.switch_tab("Клавіатура")
    for size in ((1000, 650), (1200, 750), (1920, 1040)):
        window.resize(*size)
        window.set_vkb_visible(True)
        process_events_for(qapp, 450)
        g = window.vkb_panel.geometry()
        rp = window.right_panel.rect()
        assert window.vkb_panel.isVisible()
        assert rp.contains(g), (size, g, rp)
        assert g.top() >= window.pad_frame.geometry().bottom()        # не налазить на макет
        assert window.vkb_panel.view._unit >= 18
    window.set_vkb_visible(False)
    process_events_for(qapp, 450)
    assert not window.vkb_panel.isVisible()


def test_vkb_keys_build_a_hotkey_with_modifiers_first(window):
    window.set_vkb_visible(True)
    window.vkb_panel.view.click_key("s")
    window.vkb_panel.view.click_key("shift")
    window.vkb_panel.view.click_key("ctrl")
    assert window.staged_val == "HOTKEY:ctrl+shift+s"
    assert window.staged_name == "Комбінація: Ctrl + Shift + S"
    assert window.vkb_panel.view.selected() == ["ctrl", "shift", "s"]
    window.vkb_panel.view.click_key("shift")              # повторний клік знімає клавішу
    assert window.staged_val == "HOTKEY:ctrl+s"
    window.vkb_panel.caught.emit(["win", "e"])            # комбінація з фізичної клавіатури
    assert window.staged_val == "HOTKEY:win+e"
    window.vkb_panel.clearRequested.emit()
    assert window.staged_val is None and window.vkb_panel.chips.keys() == []


def test_hotkey_names_use_key_labels(window):
    assert window.get_fname("HOTKEY:ctrl+shift+page up") == "Ctrl + Shift + PgUp"
    import pad_labels
    assert pad_labels.caption("HOTKEY:ctrl+k", window.get_fname) == "Ctrl+K"
    assert pad_labels.caption("HOTKEY:ctrl+page down", window.get_fname) == "Ctrl+PgDn"


# ====================================================================== обробка запису
def _d(ms):
    return {"type": "delay", "val": ms, "unit": "мс"}


def test_recording_is_simplified_to_readable_steps():
    raw = [(0.00, "key", "ctrl", True), (0.05, "key", "c", True), (0.10, "key", "c", False),
           (0.12, "key", "ctrl", False),
           (0.50, "key", "h", True), (0.51, "key", "h", True),        # автоповтор
           (0.58, "key", "h", False), (0.60, "key", "x", False)]     # x затиснули до запису
    ev = me.simplify_recording(me.raw_to_events(raw))
    assert ev == [{"type": "hotkey", "val": "ctrl+c"}, _d(380), {"type": "tap", "val": "h"}]


def test_held_modifier_with_several_keys_becomes_several_combos():
    ev = [{"type": "press", "val": "ctrl"}, _d(40), {"type": "press", "val": "c"}, _d(30),
          {"type": "release", "val": "c"}, _d(200), {"type": "press", "val": "v"},
          {"type": "release", "val": "v"}, _d(20), {"type": "release", "val": "ctrl"}]
    assert me.simplify_recording(ev) == [{"type": "hotkey", "val": "ctrl+c"}, _d(200),
                                         {"type": "hotkey", "val": "ctrl+v"}]


def test_long_hold_is_kept_and_delays_optional():
    ev = [{"type": "press", "val": "w"}, _d(900), {"type": "release", "val": "w"}]
    assert me.simplify_recording(ev) == ev
    assert me.simplify_recording(ev, keep_delays=False) == [{"type": "press", "val": "w"},
                                                             {"type": "release", "val": "w"}]


def test_stop_click_is_removed_from_recording():
    ev = [{"type": "tap", "val": "a"}, _d(300), {"type": "move", "x": 1, "y": 2},
          {"type": "press", "val": "mouse_left"}, _d(60), {"type": "release", "val": "mouse_left"}, _d(10)]
    assert me.strip_stop_click(ev) == [{"type": "tap", "val": "a"}]


def test_board_issue_explains_pc_only_steps():
    assert me.board_issue({"mode": "One Shot", "events": [{"type": "hotkey", "val": "ctrl+c"}]}) is None
    assert "тексту" in me.board_issue({"mode": "One Shot", "events": [{"type": "text", "val": "hi"}]})
    assert "курсора" in me.board_issue({"mode": "One Shot", "events": [{"type": "move", "x": 1, "y": 1}]})
    long = {"mode": "One Shot", "events": [{"type": "tap", "val": "a"}] * 80}
    assert "задовгий" in me.board_issue(long)


def test_old_macros_load_without_empty_steps():
    raw = json.dumps({"mode": "Toggle", "events": [{"type": "empty"}, {"type": "tap", "val": ""},
                                                    {"type": "tap", "val": "a"}]})
    data = me.load_macro(raw)
    assert data["mode"] == "Toggle" and data["events"] == [{"type": "tap", "val": "a"}]
    assert me.load_macro([{"type": "tap", "val": "b"}])["mode"] == "One Shot"   # дуже старий формат


def test_small_helpers():
    assert me.fmt_ms(80) == "80 мс" and me.fmt_ms(1500) == "1,5 с" and me.fmt_ms(2000) == "2 с"
    assert [me.plural_steps(n) for n in (1, 2, 5, 11, 22)] == ["1 крок", "2 кроки", "5 кроків", "11 кроків",
                                                               "22 кроки"]
    spans = me.hold_spans([{"type": "press", "val": "shift"}, {"type": "tap", "val": "a"},
                           {"type": "release", "val": "shift"}, {"type": "tap", "val": "b"}])
    assert spans == [(True, True, False), (True, False, False), (True, False, True), (False, False, False)]
    assert me.describe_step({"type": "hotkey", "val": "ctrl+shift+s"}) == "Натиснути Ctrl + Shift + S"


# ====================================================================== редактор у вікні
def _events(w, name):
    return json.loads(w.config["MACROS"][name])["events"]


def test_new_macro_opens_editor_ready_to_name(window):
    name = window.create_new_macro()
    assert name == "Макрос 1"
    ed = window.macro_editor
    assert ed.is_open() and ed.name == name
    assert ed.inp_name.hasFocus() or ed.inp_name.selectedText() == name
    assert window.create_new_macro(open_editor=False) == "Макрос 2"
    assert ed.list.count() == 0 and ed.list.empty_widget.isVisible()


def test_editing_steps_saves_immediately_with_undo(window):
    name = window.create_new_macro("Тест")
    ed = window.macro_editor
    ed.insert_events([{"type": "hotkey", "val": "ctrl+c"}])
    ed.add_pause(100)
    ed.insert_events([{"type": "text", "val": "привіт"}])
    assert [e["type"] for e in _events(window, name)] == ["hotkey", "delay", "text"]
    ed.list.clearSelection()
    ed.list.item(0).setSelected(True)
    ed.insert_events([{"type": "tap", "val": "enter"}])          # вставка після виділеного
    assert _events(window, name)[1] == {"type": "tap", "val": "enter"}
    ed.set_pause(2, 250)
    assert _events(window, name)[2] == {"type": "delay", "val": 250, "unit": "мс"}
    ed.list.clearSelection()
    ed.list.item(3).setSelected(True)
    ed.move_selected(-1)
    assert _events(window, name)[2]["type"] == "text"
    ed.duplicate_selected()
    assert [e["type"] for e in _events(window, name)].count("text") == 2
    ed.delete_selected()
    assert [e["type"] for e in _events(window, name)].count("text") == 1
    before = _events(window, name)
    ed.remove_all_pauses()
    assert not any(e["type"] == "delay" for e in _events(window, name))
    ed.undo()
    assert _events(window, name) == before
    ed.redo()
    assert not any(e["type"] == "delay" for e in _events(window, name))
    ed._on_reordered([1, 0, 2])
    assert _events(window, name)[0] == {"type": "tap", "val": "enter"}


def test_mode_and_cycle_pause(window):
    name = window.create_new_macro("Цикл")
    ed = window.macro_editor
    assert not ed.cycle_box.isVisibleTo(ed)
    ed.mode_btns["Toggle"].click()
    assert json.loads(window.config["MACROS"][name])["mode"] == "Toggle"
    assert ed.cycle_box.isVisibleTo(ed)
    ed.spin_cycle.setValue(40)
    ed._cycle_edited()
    assert json.loads(window.config["MACROS"][name])["cycle_delay"] == 40
    assert "Увімк / вимк повтор" in next(b.text() for b in window.all_action_btns if b.val == f"MACRO:{name}")


def test_rename_updates_buttons_and_dial_modes(window):
    name = window.create_new_macro("Старий", open_editor=False)
    prof = window.config["PROFILES"][0]
    prof.setdefault("actions", {})["BTN_1"] = {"tap": f"MACRO:{name}", "dtap": "NONE", "hold": "NONE"}
    prof.setdefault("enc_modes", {})["ENC_1"] = ["ENC:VOL", f"MACRO:{name}"]
    window.open_macro_editor(name)
    ed = window.macro_editor
    ed.inp_name.setText("Новий")
    ed._rename_from_field()
    assert "Новий" in window.config["MACROS"] and "Старий" not in window.config["MACROS"]
    assert prof["actions"]["BTN_1"]["tap"] == "MACRO:Новий"
    assert prof["enc_modes"]["ENC_1"] == ["ENC:VOL", "MACRO:Новий"]
    window.create_new_macro("Інший", open_editor=False)
    window.open_macro_editor("Новий")
    ed.inp_name.setText("Інший")                               # зайнята назва — не перейменовує
    ed._rename_from_field()
    assert ed.name == "Новий" and ed.inp_name.text() == "Новий"
    ed.inp_name.setText("   ")
    ed._rename_from_field()
    assert ed.name == "Новий"


def test_done_selects_macro_for_assignment_and_assign_closes_editor(window):
    name = window.create_new_macro("Готовий")
    window.macro_editor.btn_back.click()
    assert not window.macro_editor.isVisible()
    assert window.staged_val == f"MACRO:{name}"
    window.open_macro_editor(name)
    window.stage_action("Копіювати", "HOTKEY:ctrl+c")
    assert not window.macro_editor.isVisible()


def test_delete_from_editor_closes_it_and_cleans_links(window):
    name = window.create_new_macro("Видалити")
    window.config["PROFILES"][0].setdefault("actions", {})["BTN_2"] = f"MACRO:{name}"
    window.ask_delete_macro(f"MACRO:{name}")
    assert name not in window.config["MACROS"]
    assert not window.macro_editor.isVisible()
    assert window.config["PROFILES"][0]["actions"].get("BTN_2") is None


def test_recording_inserts_simplified_steps(window, qapp):
    name = window.create_new_macro("Запис")
    ed = window.macro_editor
    ed.set_rec_option("countdown", False)
    ed.toggle_recording()
    assert ed.is_recording and ed.rec_banner.isVisibleTo(ed)
    for t, kind, a, b in ((1.0, "key", "ctrl", True), (1.05, "key", "v", True), (1.1, "key", "v", False),
                          (1.12, "key", "ctrl", False), (1.6, "btn", "mouse_left", True),
                          (1.65, "btn", "mouse_left", False)):
        ed.record_raw(kind, a, b, t)
    ed._rec_tick(force=True)
    assert ed.list.count() >= 3                                   # видно наживо
    ed.stop_recording(stopped_by_esc=False)                       # клік «Зупинити» не потрапляє в макрос
    assert not ed.is_recording
    assert _events(window, name) == [{"type": "hotkey", "val": "ctrl+v"}]
    ed.undo()
    assert _events(window, name) == []


def test_recording_options_are_remembered(window):
    window.create_new_macro("Опції")
    ed = window.macro_editor
    assert ed.rec_options() == me.REC_DEFAULTS
    ed.set_rec_option("delays", False)
    assert window.config["macro_rec"]["delays"] is False


def test_test_run_plays_macro_once(window, monkeypatch, qapp):
    name = window.create_new_macro("Перевірка")
    ed = window.macro_editor
    ed.insert_events([{"type": "tap", "val": "a"}])
    played = []
    monkeypatch.setattr(window.executor, "play_macro",
                        lambda events, key_id, stop, loop=False, cycle_delay=100: played.append((events, loop)))
    ed._begin_test()
    process_events_for(qapp, 200)
    assert played == [([{"type": "tap", "val": "a"}], False)]
    assert ed._play_stop is None and ed.btn_test.text() == "Перевірити"


def test_key_step_dialog(qapp):
    d = me.KeyStepDialog(None, ["ctrl", "shift", "s"])
    assert d.result_event() == {"type": "hotkey", "val": "ctrl+shift+s"}
    assert not d.kind_seg.isVisibleTo(d)
    d.set_keys(["shift"])
    d.kind_btns["press"].click()
    assert d.result_event() == {"type": "press", "val": "shift"}
    qapp.processEvents()                       # діалог одразу слухає фізичну клавіатуру
    assert d.catcher.active
    d.catcher.feed("f5", True)
    d.catcher.feed("f5", False)
    assert d.keys() == ["f5"]
    d.kbd.click_key("alt")
    assert d.result_event() == {"type": "hotkey", "val": "alt+f5"}
    d.reject()
    assert not d.catcher.active


def test_board_status_in_footer(window):
    window.create_new_macro("Статус")
    ed = window.macro_editor
    ed.insert_events([{"type": "hotkey", "val": "ctrl+c"}])
    assert "без програми" in ed.lbl_status.text()
    ed.insert_events([{"type": "text", "val": "Привіт"}])
    assert ed.lbl_status.text() == "Лише з програмою" and "тексту" in ed.lbl_status.toolTip()


def test_macro_hint_previews_steps(window):
    name = window.create_new_macro("Підказка", open_editor=False)
    b = next(x for x in window.all_action_btns if x.val == f"MACRO:{name}")
    assert "порожній" in b.vpt_hint()
    window.config["MACROS"][name] = json.dumps({"mode": "Toggle", "events": [
        {"type": "hotkey", "val": "ctrl+a"}, {"type": "delay", "val": 50, "unit": "мс"},
        {"type": "text", "val": "Привіт"}]})
    hint = b.vpt_hint()
    assert "Натиснути Ctrl + A → Ввести текст «Привіт»" in hint and "Режим:" in hint
    assert "Потрібна запущена програма" in hint


def test_double_click_on_macro_opens_editor(window):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    name = window.create_new_macro("Двічі", open_editor=False)
    b = next(x for x in window.all_action_btns if x.val == f"MACRO:{name}")
    QTest.mouseDClick(b, Qt.MouseButton.LeftButton)
    assert window.macro_editor.is_open() and window.macro_editor.name == name
