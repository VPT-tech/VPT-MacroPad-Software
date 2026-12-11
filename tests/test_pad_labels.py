"""Підписи на кнопках макета: іконка й коротка назва дії."""
import pytest

import pad_labels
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
    yield w
    w.cleanup_threads()
    w.hide()


@pytest.mark.parametrize("act, icon", [
    ("MED:PLAY", "play-pause"), ("MED:MIC_MUTE", "mic-off"), ("HOTKEY:ctrl+v", "keyboard"),
    ("HOTKEY:mouse_middle", "mouse"), ("HOTKEY:win+e", "folder"), ("EXT:YT_NEXT", "youtube"),
    ("ENC:YT_SEEK", "youtube"), ("ENC:APP:discord.exe", "mixer"), ("SYS:PROFILE_GOTO:2", "profile-goto"),
    ("URL:site.ua", "globe"), ("TEXT:x", "type"), ("NONE", None),
])
def test_icons(act, icon):
    assert pad_labels.icon_name(act) == icon


def test_captions(window):
    cap = lambda a: pad_labels.caption(a, window.get_fname, window.launch_label,
                                       lambda i: window.config["PROFILES"][i]["name"])
    assert cap("MED:PLAY") == "Пауза / пуск"
    assert cap("HOTKEY:ctrl+c") == "Копіювати"                    # відома дія — назвою
    assert cap("HOTKEY:num 7") == "Num 7"
    assert cap("HOTKEY:ctrl+shift+alt+f13") == "Ctrl + Shift + Alt + F13"
    assert cap("URL:https://www.youtube.com/watch?v=1") == "youtube.com"
    assert cap("SYS:PROFILE_GOTO:1") == "→ NumPad"
    assert cap("SYS:PROFILE_HOLD:2") == "Офіс і браузер"
    assert cap("EXT:YT_FWD:10") == "Вперед 10 с"
    window.config["LABELS"]["APP:Spotify!App"] = "Spotify"
    assert cap("APP:Spotify!App") == "Spotify"


def test_primary_action_prefers_click():
    assert pad_labels.primary_action({"tap": "A", "dtap": "B", "hold": "C"}) == "A"
    assert pad_labels.primary_action({"tap": "NONE", "dtap": "B", "hold": "C"}) == "C"
    assert pad_labels.primary_action({"tap": "NONE", "dtap": "NONE", "hold": "NONE"}) == "NONE"


def test_long_caption_wraps_into_two_lines(qapp):
    from PySide6.QtGui import QFont, QFontMetrics
    f = QFont()
    f.setPixelSize(11)
    fm = QFontMetrics(f)
    lines = pad_labels.wrap_lines("Дуже довга назва програми для кнопки", fm, 76, 2)
    assert len(lines) == 2 and all(fm.horizontalAdvance(ln) <= 76 for ln in lines)
    assert lines[-1].endswith("…")


def test_pad_buttons_render_labels(window, qapp):
    """Кнопка з дією малює щось у центрі (іконка/текст), порожня — ні."""
    window.set_action("BTN_1", "MED:PLAY", "tap")
    window.clear_btn_assignment("BTN_2")
    process_events_for(qapp, 50)
    img1 = window.ui_pad_btns["BTN_1"].grab().toImage()
    img2 = window.ui_pad_btns["BTN_2"].grab().toImage()

    def bright_pixels(img):
        return sum(1 for x in range(20, 70, 2) for y in range(15, 60, 2) if img.pixelColor(x, y).lightness() > 120)
    assert bright_pixels(img1) > 5 and bright_pixels(img2) == 0
