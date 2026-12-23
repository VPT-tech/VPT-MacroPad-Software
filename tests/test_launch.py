"""Розділ «Запуск»: каталог встановлених програм, вибір програм, запуск програм / сайтів / груп."""
import json
import os
import time

import pytest

import app_catalog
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
    process_events_for(qapp, 150)
    yield w
    w.cleanup_threads()
    w.hide()


@pytest.fixture
def launched(monkeypatch):
    """Перехоплює все, що запускається: os.startfile і subprocess.Popen."""
    calls = []
    monkeypatch.setattr(os, "startfile", lambda target, *a, **kw: calls.append(("startfile", target, kw)),
                        raising=False)
    monkeypatch.setattr(app_catalog.subprocess, "Popen", lambda args, **kw: calls.append(("popen", args, kw)))
    return calls


def _wait(cond, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


# ------------------------------------------------------------------ каталог
def _make_start_menu(tmp_path):
    root = tmp_path / "Programs"
    for rel in ("Discord Inc/Discord.lnk", "Anthropic/Claude.lnk", "Steam/Steam.lnk", "Steam/Uninstall Steam.lnk",
                "7-Zip/7-Zip Help.lnk", "Google Chrome.lnk", "readme.txt", "Telegram.lnk"):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
    user = tmp_path / "UserPrograms"
    (user / "Telegram.lnk").parent.mkdir(parents=True, exist_ok=True)
    (user / "Telegram.lnk").write_bytes(b"")          # дубль з іншої теки
    return [str(root), str(user)]


def test_start_menu_scan_skips_uninstallers_help_and_duplicates(tmp_path):
    names = sorted(e.name for e in app_catalog.scan_start_menu(_make_start_menu(tmp_path)))
    assert names == ["Claude", "Discord", "Google Chrome", "Steam", "Telegram"]
    claude = next(e for e in app_catalog.scan_start_menu(_make_start_menu(tmp_path)) if e.name == "Claude")
    assert claude.action == "EXE:" + claude.path and claude.path.endswith("Claude.lnk")


def test_get_start_apps_output_parsing():
    one = json.dumps({"Name": "Spotify", "AppID": "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"})
    assert app_catalog.parse_start_apps(one) == [("Spotify", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")]
    many = json.dumps([{"Name": "Калькулятор", "AppID": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"},
                       {"Name": "", "AppID": "x"}, "garbage"])
    assert app_catalog.parse_start_apps(many) == [("Калькулятор", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App")]
    assert app_catalog.parse_start_apps("not json") == []
    assert app_catalog.parse_start_apps("") == []


def test_catalog_merge_prefers_shortcuts_and_adds_store_apps(tmp_path):
    menu = app_catalog.scan_start_menu(_make_start_menu(tmp_path))
    store = [("Claude", "com.squirrel.AnthropicClaude.claude"),          # уже є ярлик
             ("Spotify", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"),
             ("Сайт", "https://example.com"),
             ("Uninstall Foo", "Foo!Uninstall")]
    merged = app_catalog.merge_catalog(menu, store)
    names = [e.name for e in merged]
    assert names == sorted(names, key=str.lower)
    assert names.count("Claude") == 1
    assert next(e for e in merged if e.name == "Claude").action.startswith("EXE:")
    assert next(e for e in merged if e.name == "Spotify").action == "APP:SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"
    assert "Сайт" not in names and "Uninstall Foo" not in names


@pytest.mark.parametrize("action, name", [
    ("EXE:C:\\Games\\Witcher\\witcher3.exe", "witcher3"),
    ("EXE:C:\\Users\\a\\Start Menu\\Programs\\Claude.lnk", "Claude"),
    ("EXE:D:\\Фото", "Фото"),
    ("APP:Microsoft.WindowsCalculator_8wekyb3d8bbwe!App", "App"),
])
def test_display_names(action, name):
    assert app_catalog.display_name(action) == name
    assert app_catalog.display_name(action, {action: "Моя назва"}) == "Моя назва"


@pytest.mark.parametrize("raw, url", [
    ("youtube.com", "https://youtube.com"),
    ("  https://site.ua/x ", "https://site.ua/x"),
    ("steam://rungameid/730", "steam://rungameid/730"),
    ("mailto:hi@example.com", "mailto:hi@example.com"),
    ("spotify:", "spotify:"),
    ("localhost:8080", "https://localhost:8080"),
    ("site.ua:8443/path", "https://site.ua:8443/path"),
])
def test_url_normalization_keeps_protocol_links(raw, url):
    assert app_catalog.normalize_url(raw) == url


# ------------------------------------------------------------------ запуск
def test_spotify_quick_launch_works_again(window, launched):
    """Раніше _launch(Popen, ..., shell=True) падав на shell=True і нічого не запускалось."""
    window.executor._execute_oneshot("CMD:start spotify:", "BTN_1")
    assert _wait(lambda: launched)
    assert launched[0][:2] == ("startfile", "spotify:")


def test_program_starts_in_its_own_folder(window, launched, tmp_path):
    exe = tmp_path / "Game" / "game.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    window.executor._execute_oneshot(f"EXE:{exe}", "BTN_1")
    assert _wait(lambda: launched)
    kind, target, kw = launched[0]
    assert target == str(exe) and kw.get("cwd") == str(exe.parent)


def test_missing_program_shows_warning_instead_of_silence(window, launched, monkeypatch):
    osd = []
    monkeypatch.setattr(window, "trigger_osd", lambda *a, **kw: osd.append((a, kw)))
    window.executor._execute_oneshot("EXE:C:\\Нема\\gone.exe", "BTN_1")
    assert _wait(lambda: osd)
    assert "gone" in osd[0][0][1] and osd[0][1].get("is_danger")
    assert not launched


def test_store_app_launches_via_apps_folder(window, launched):
    window.executor._execute_oneshot("APP:SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "BTN_1")
    assert _wait(lambda: launched)
    assert launched[0][1] == ["explorer.exe", "shell:AppsFolder\\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"]


def test_multi_launch_runs_every_item_in_order(window, launched, tmp_path):
    exe = tmp_path / "app.exe"
    exe.write_bytes(b"MZ")
    window.config["MULTI_LAUNCH"]["Ранок"] = [
        {"action": "URL:mail.google.com", "delay": 0},
        {"action": "APP:Microsoft.WindowsCalculator_8wekyb3d8bbwe!App", "delay": 0},
        {"action": f"EXE:{exe}", "delay": 0},
        "URL:steam://open/games"]
    window.executor._execute_oneshot("MULTI:Ранок", "BTN_1")
    assert _wait(lambda: len(launched) == 4)
    assert [c[1] for c in launched] == [
        "https://mail.google.com",
        ["explorer.exe", "shell:AppsFolder\\Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"],
        str(exe), "steam://open/games"]


# ------------------------------------------------------------------ інтерфейс
class _FakePicker:
    picked = []

    def __init__(self, *a, **kw):
        pass

    def exec(self):
        return 1

    def selected_entries(self):
        return list(self.picked)

    def deleteLater(self):
        pass


def test_launch_tab_has_program_picker_instead_of_spotify(window):
    assert not any(getattr(b, "val", "") == "CMD:start spotify:" for b in window.all_action_btns)
    assert window.btn_pick_programs.text() == "Вибрати програму…"


def test_picked_programs_are_saved_with_names(window, monkeypatch, tmp_path):
    lnk = tmp_path / "Claude.lnk"
    lnk.write_bytes(b"")
    _FakePicker.picked = [app_catalog.AppEntry("Claude", f"EXE:{lnk}", str(lnk)),
                          app_catalog.AppEntry("Spotify", "APP:SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")]
    monkeypatch.setattr(app_picker, "AppPickerDialog", _FakePicker)
    window.pick_programs()
    assert str(lnk) in window.config["RECENTS"]["EXE"]
    assert "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify" in window.config["RECENTS"]["APP"]
    texts = [b.text() for b in window.all_action_btns if getattr(b, "val", "").startswith(("EXE:", "APP:"))]
    assert texts == ["Claude", "Spotify"]                    # за абеткою, з людськими назвами
    assert window.get_fname("APP:SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") == "Spotify"

    window.delete_recent("APP:SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")
    assert "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify" not in window.config["RECENTS"]["APP"]
    assert "APP:SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify" not in window.config["LABELS"]


def test_single_picked_program_is_ready_to_assign(window, monkeypatch):
    _FakePicker.picked = [app_catalog.AppEntry("Калькулятор", "APP:Microsoft.WindowsCalculator_8wekyb3d8bbwe!App")]
    monkeypatch.setattr(app_picker, "AppPickerDialog", _FakePicker)
    window.pick_programs()
    assert window.staged_val == "APP:Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"
    assert window.staged_name == "Калькулятор"


def test_multi_launch_editor_adds_several_programs_at_once(window, monkeypatch, qapp):
    _FakePicker.picked = [app_catalog.AppEntry("Telegram", "APP:Telegram!App"),
                          app_catalog.AppEntry("Discord", "EXE:C:\\Users\\a\\Discord.lnk")]
    monkeypatch.setattr(app_picker, "AppPickerDialog", _FakePicker)
    window.inp_multi_name.setText("Зв'язок")
    window.create_multi_group()
    window.multi_editor.add_programs()
    process_events_for(qapp, 50)
    assert [i["action"] for i in window.config["MULTI_LAUNCH"]["Зв'язок"]] == ["APP:Telegram!App",
                                                                             "EXE:C:\\Users\\a\\Discord.lnk"]
    from PySide6.QtWidgets import QLabel
    shown = [lbl.text() for lbl in window.multi_editor.content.findChildren(QLabel)]
    assert "Telegram" in shown and "Discord" in shown


def test_enter_adds_url(window):
    window.inp_url.setText("  youtube.com  ")
    window.inp_url.returnPressed.emit()
    assert window.config["RECENTS"]["URL"][-1] == "youtube.com"
    assert window.inp_url.text() == ""


def test_refreshing_lists_does_not_leak_deleted_buttons(window):
    for i in range(5):
        window.add_recent("URL", f"site{i}.ua")
    before = len(window.all_action_btns)
    window.update_recents()
    window.update_recents()
    assert len(window.all_action_btns) == before


def test_picker_dialog_search_and_store_apps(qapp, tmp_path, monkeypatch):
    monkeypatch.setitem(app_picker._store_cache, "apps",
                        [("Spotify", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify")])
    dlg = app_picker.AppPickerDialog(None, multi=True, menu_dirs=_make_start_menu(tmp_path))
    process_events_for(qapp, 50)
    visible = lambda: [dlg.list.item(i).text() for i in range(dlg.list.count()) if not dlg.list.item(i).isHidden()]
    assert visible() == ["Claude", "Discord", "Google Chrome", "Spotify", "Steam", "Telegram"]
    assert not dlg.btn_ok.isEnabled()
    dlg.search.setText("spo")
    assert visible() == ["Spotify"]
    assert dlg.selected_entries() == []      # пошук не виділяє сам — Ctrl+клік не додасть зайвого
    dlg.search.setText("cl")
    dlg.list.item(0).setSelected(True)       # Claude
    dlg.search.setText("")
    assert [e.name for e in dlg.selected_entries()] == ["Claude"]
    dlg.list.clearSelection()
    dlg.search.setText("spo")
    dlg.search.returnPressed.emit()          # Enter у пошуку — перша знайдена програма
    assert [e.action for e in dlg.selected_entries()] == ["APP:SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"]


# ------------------------------------------------------------------ іконки
def test_shell_icon_pixels_become_a_proper_icon(qapp):
    import win_icons
    w = h = 4
    red_opaque = bytes([0, 0, 255, 255]) * (w * h)            # BGRA
    ic = win_icons.pixels_to_icon((w, h, red_opaque))
    img = ic.pixmap(4, 4).toImage()
    assert not ic.isNull() and img.pixelColor(1, 1).red() == 255 and img.pixelColor(1, 1).alpha() == 255
    no_alpha = bytes([0, 255, 0, 0]) * (w * h)                # старі іконки без альфа-каналу — непрозорі
    img2 = win_icons.pixels_to_icon((w, h, no_alpha)).pixmap(4, 4).toImage()
    assert img2.pixelColor(2, 2).green() == 255 and img2.pixelColor(2, 2).alpha() == 255
    assert win_icons.pixels_to_icon(None).isNull()


def test_store_app_icon_falls_back_to_generic_and_is_cached(window, monkeypatch):
    import win_icons
    calls = []
    monkeypatch.setattr(win_icons, "shell_icon_pixels", lambda name, size=48: calls.append(name) or None)
    win_icons._icon_cache.pop("APP:Test.App!App", None)
    assert not window.launch_icon("APP:Test.App!App").isNull()     # загальна іконка, а не порожньо
    window.launch_icon("APP:Test.App!App")
    assert calls == ["shell:AppsFolder\\Test.App!App"]             # оболонку питаємо один раз


def test_store_icons_from_background_loader_are_used(window, monkeypatch, qapp):
    import win_icons
    px = (2, 2, bytes([255, 0, 0, 255]) * 4)
    win_icons._icon_cache.pop("APP:Spotify!App", None)
    win_icons.remember_pixels("APP:Spotify!App", px)
    monkeypatch.setattr(win_icons, "shell_icon_pixels", lambda *a, **k: None)
    img = window.launch_icon("APP:Spotify!App").pixmap(2, 2).toImage()
    assert img.pixelColor(0, 0).blue() == 255
