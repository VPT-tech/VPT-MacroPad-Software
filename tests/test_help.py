"""Підказки й довідка: бульбашка зі стрілкою не виходить за екран і вказує на елемент,
стандартні setToolTip показуються нею ж, пояснення до дій кажуть, чи працює дія без
програми, покрокові підказки показують кожен крок у межах вікна, інструкція на місці."""
import os

import pytest

import hints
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
    process_events_for(qapp, 200)
    yield w
    if w.tour is not None:
        w.tour.finish(False)
    w.cleanup_threads()
    w.hide()


def _screen(qapp):
    return qapp.primaryScreen().availableGeometry()


def _tail_tip(b):
    """Глобальні координати кінчика стрілки бульбашки."""
    body = b.body
    x0, y0 = b.geometry().x(), b.geometry().y()
    if b.side == "top":
        return x0 + body.left() + b.tail_at, y0 + body.bottom() + b.TAIL
    if b.side == "bottom":
        return x0 + body.left() + b.tail_at, y0 + body.top() - b.TAIL
    if b.side == "right":
        return x0 + body.left() - b.TAIL, y0 + body.top() + b.tail_at
    return x0 + body.right() + b.TAIL, y0 + body.top() + b.tail_at


@pytest.mark.parametrize("anchor_xy, prefer, expect_side", [
    ((300, 250), "top", "top"),        # місця вистачає — бажана сторона
    ((300, 2), "top", "bottom"),       # біля верхнього краю — перевертається вниз
    ((40, 300), "left", "right"),      # біля лівого краю — праворуч
])
def test_bubble_stays_on_screen_and_points_at_anchor(qapp, anchor_xy, prefer, expect_side):
    from PySide6.QtCore import QRect
    b = hints.HintBubble()
    scr = _screen(qapp)
    anchor = QRect(scr.left() + anchor_xy[0], scr.top() + anchor_xy[1], 60, 30)
    b.show_for(anchor, hints.hint_html("Кнопка 5", ["Клік: <b>Копіювати</b>"], "Клік — вибрати"), prefer)
    process_events_for(qapp, 50)
    assert b.side == expect_side
    body_global = b.body.translated(b.geometry().x(), b.geometry().y())
    assert scr.contains(body_global.toRect())
    tx, ty = _tail_tip(b)
    # стрілка дотягується до елемента (з відступом GAP) і стоїть навпроти його центру
    if b.side in ("top", "bottom"):
        assert abs(tx - anchor.center().x()) <= 1
        assert abs(ty - (anchor.top() if b.side == "top" else anchor.bottom())) <= b.GAP + 2
    else:
        assert abs(ty - anchor.center().y()) <= 1
    b.hide()


def test_bubble_clamped_at_screen_corner_keeps_arrow_on_anchor(qapp):
    from PySide6.QtCore import QRect
    b = hints.HintBubble()
    scr = _screen(qapp)
    anchor = QRect(scr.right() - 20, scr.top() + 200, 18, 18)     # елемент біля правого краю
    b.show_for(anchor, "Довгий текст підказки, що не вміщається праворуч від елемента", "top")
    process_events_for(qapp, 50)
    body_global = b.body.translated(b.geometry().x(), b.geometry().y())
    assert scr.contains(body_global.toRect())
    tx, _ = _tail_tip(b)
    assert anchor.left() - 2 <= tx <= anchor.right() + 2
    b.hide()


def test_plain_tooltips_use_the_bubble(window, qapp):
    from PySide6.QtCore import QEvent, QPoint
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QApplication, QPushButton
    btn = QPushButton("x", window.centralWidget())
    btn.setToolTip("Пересканувати програми\nзі звуком")
    btn.setGeometry(600, 300, 60, 30)
    btn.show()
    process_events_for(qapp, 30)
    ev = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), btn.mapToGlobal(QPoint(5, 5)))
    QApplication.sendEvent(btn, ev)
    process_events_for(qapp, 50)
    assert window.tooltip.isVisible()
    assert "Пересканувати програми<br>зі звуком" in window.tooltip.label.text()


def test_action_hints_can_be_switched_off(window, qapp):
    from PySide6.QtCore import QEvent, QPoint
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QApplication
    btn = next(b for b in window.all_action_btns if b.val == "SYS:PROFILE_NEXT")
    text = btn.vpt_hint()
    assert "Наступний профіль" in text and "без програми" in text

    window.tooltip.hide()
    window.config["show_hints"] = False
    ev = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), btn.mapToGlobal(QPoint(5, 5)))
    assert QApplication.sendEvent(btn, ev)          # подію поглинуто — і системної підказки теж немає
    process_events_for(qapp, 50)
    assert not window.tooltip.isVisible()


@pytest.mark.parametrize("act, offline", [
    ("HOTKEY:ctrl+c", True), ("MED:PLAY", True), ("SYS:PROFILE_NEXT", True), ("ENC:VOL", True),
    ("ENC:SCROLL", True), ("ENC:MODE_TOGGLE", True), ("SYS:LOCK", True),
    ("URL:https://example.com", False), ("TEXT:привіт", False), ("ENC:APP:chrome.exe", False),
    ("EXT:YT_PLAYPAUSE", False), ("MED:MIC_MUTE", False), ("MULTI:Робота", False),
])
def test_availability_matches_board_sync(act, offline):
    assert hints.works_without_app(act) is offline
    line = hints.availability_line(act)
    assert ("без програми" in line) is offline


def test_macro_availability_depends_on_steps():
    macros = {"keys": {"mode": "One Shot", "events": [{"type": "tap", "val": "a"}]},
              "typing": {"mode": "One Shot", "events": [{"type": "text", "val": "Добрий день"}]}}
    assert hints.works_without_app("MACRO:keys", macros)
    assert not hints.works_without_app("MACRO:typing", macros)


def test_every_library_action_has_an_explanation(window):
    """Кожна дія у вкладках має пояснення — інакше підказка лише повторює назву."""
    missing = sorted({b.val for b in window.all_action_btns
                      if b.val and not b.val.endswith(":None") and not hints._hint_for(b.val)})
    assert not missing


def test_pad_tooltips_name_the_part_and_its_actions(window):
    assert "Кнопка 5" in window.get_btn_tooltip("BTN_5")
    window.set_action("BTN_5", "HOTKEY:ctrl+c")
    assert "Копіювати" in window.get_btn_tooltip("BTN_5")
    assert "Крутилка 2 · натискання" in window.get_btn_tooltip("ENC_2_SW")
    assert "поворот ліворуч" in window.get_btn_tooltip("ENC_3_L")
    assert "Крутилка 1 · обертання" in window.get_enc_tooltip("ENC_1")


@pytest.mark.parametrize("size", [(1000, 650), (1200, 750), (1600, 900)])
def test_tour_every_step_fits_the_window(window, qapp, size):
    window.resize(*size)
    process_events_for(qapp, 80)
    window.start_tour()
    tour = window.tour
    assert tour is not None and tour.isVisible()
    for i, step in enumerate(tour.steps):
        tour.go(i)
        process_events_for(qapp, 20)
        assert tour.rect().contains(tour.card.geometry().adjusted(8, 8, -8, -8)), (i, step.title)
        if step.targets is not None:
            assert tour.spot is not None, step.title
            # картка не закриває підсвічений елемент
            body = tour.card.body.translated(tour.card.x(), tour.card.y()).toRect()
            if tour.card.side is not None:
                assert not body.intersects(tour.spot), step.title
    tour.next()     # «Готово»
    process_events_for(qapp, 20)
    assert window.tour is None
    assert window.config.get("tour_done") is True


def test_first_run_tour_only_once(window, qapp):
    window.config.pop("tour_done", None)
    window.maybe_start_first_run_tour()
    process_events_for(qapp, 900)
    assert window.tour is not None
    window.tour.finish(False)          # «Пропустити» теж рахується — більше не нав'язуємо
    process_events_for(qapp, 20)
    assert window.config.get("tour_done") is True
    window.maybe_start_first_run_tour()
    process_events_for(qapp, 900)
    assert window.tour is None


def test_tour_keyboard_navigation(window, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    window.start_tour()
    tour = window.tour
    QTest.keyClick(tour, Qt.Key.Key_Right)
    assert tour.index == 1
    QTest.keyClick(tour, Qt.Key.Key_Left)
    assert tour.index == 0
    QTest.keyClick(tour, Qt.Key.Key_Escape)
    process_events_for(qapp, 20)
    assert window.tour is None


@pytest.mark.parametrize("lang, name", [("uk", "manual.pdf"), ("en", "manual_en.pdf")])
def test_manual_pdf_is_a_real_manual(window, monkeypatch, lang, name):
    import i18n
    monkeypatch.setattr(i18n, "language", lambda: lang)
    path = window.manual_path()
    assert os.path.basename(path) == name
    assert os.path.isfile(path)
    data = open(path, "rb").read()
    assert data.startswith(b"%PDF")
    assert len(data) > 300_000          # зі знімками екрана, а не заглушка
    assert data.count(b"/Type /Page") - data.count(b"/Type /Pages") >= 8


# Рядки таблиць інструкції, які не є назвами елементів інтерфейсу
_NOT_UI = {"З програмою", "Без програми", "Поворот ліворуч / праворуч", "Обертання", "Language / Мова",
           "With the app", "Without the app", "Turn left / right", "Rotation"}


@pytest.mark.parametrize("name", ["manual.html", "manual_en.html"])
def test_manual_names_match_the_interface(name):
    """Кнопки й пункти меню в інструкції названо точно так, як у програмі цією мовою."""
    import html
    import re
    from lang_en import EN

    def plain(s):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(s))).strip().replace("’", "'")
    ui = EN.values() if name.endswith("_en.html") else (k.split("::", 1)[-1] for k in EN)
    ui = [plain(s).lower() for s in ui]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "docs", "manual", name), encoding="utf-8") as f:
        text = f.read()
    names = [part.strip() for m in re.findall(r'<span class="ui">(.*?)</span>', text, re.S)
             for part in plain(m).split("→")]
    names += [plain(m) for m in re.findall(r'<td class="k">(.*?)(?:<br>.*?)?</td>', text, re.S)]
    unknown = []
    for n in names:
        start = re.split("[…“«]", n)[0].strip().lower()      # «Доступна версія …» — змінна частина
        if len(n) > 1 and n not in _NOT_UI and not any(s.startswith(start) for s in ui):
            unknown.append(n)
    assert not unknown


def test_both_manuals_have_the_same_chapters():
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ids = []
    for name in ("manual.html", "manual_en.html"):
        with open(os.path.join(root, "docs", "manual", name), encoding="utf-8") as f:
            text = f.read()
        ids.append(re.findall(r'<h[23] id="([^"]+)"', text))
        for img in re.findall(r'src="(img[^"]*)"', text):
            assert os.path.isfile(os.path.join(root, "docs", "manual", img)), img
    assert ids[0] == ids[1] and len(ids[0]) == 20
