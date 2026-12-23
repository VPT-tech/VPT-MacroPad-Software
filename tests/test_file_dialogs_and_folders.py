"""Системні вікна вибору файлів в окремому процесі, папки в розділі «Запуск», записи про збої Windows."""
import json
import os
import sys
import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QWidget

import app_catalog
import crash_report
import file_dialog
import threads as th
import updater

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


def helper(tmp_path, body):
    """Підставний процес вікна: request — запит, reply(шлях) — відповідь."""
    script = tmp_path / "helper.py"
    script.write_text("import sys, json, os, time\nrequest = json.loads(sys.argv[1])\n"
                      "def reply(p): print(json.dumps({'path': p}), flush=True)\n"
                      "print('ready', flush=True)\n" + body, encoding="utf-8")
    return [sys.executable, str(script)]


REQ = {"mode": "open", "title": "Виберіть", "filters": [["Усі файли", "*.*"]], "purpose": "program"}


# ---------------------------------------------------------------- окремий процес
def test_answer_comes_back_while_the_app_keeps_running(qapp, tmp_path):
    ticks = []
    t = QTimer()
    t.timeout.connect(lambda: ticks.append(1))
    t.start(20)
    w = QWidget()
    path, failure = file_dialog.run_helper(
        w, REQ, helper(tmp_path, "time.sleep(0.5); reply('C:/Ігри/' + request['title'] + '.exe')"))
    assert (path, failure) == ("C:/Ігри/Виберіть.exe", None)
    assert len(ticks) >= 5                     # таймери програми весь цей час працювали
    assert file_dialog._active is None and qapp.overrideCursor() is None


def test_request_names_the_owner_window_and_the_app(qapp, tmp_path):
    w = QWidget()
    path, _ = file_dialog.run_helper(w, REQ, helper(
        tmp_path, "reply(f\"{request['owner']}/{request['app_pid']}\")"))
    assert path == f"{int(w.winId())}/{os.getpid()}"


def test_cancel_is_not_a_failure(qapp, tmp_path):
    assert file_dialog.run_helper(None, REQ, helper(tmp_path, "reply('')")) == ("", None)


@pytest.mark.parametrize("body", ["os._exit(5)", "os.kill(os.getpid(), 9)", "raise RuntimeError('shell extension')"])
def test_crash_of_the_dialog_does_not_touch_the_app(qapp, tmp_path, body):
    path, failure = file_dialog.run_helper(QWidget(), REQ, helper(tmp_path, body))
    assert path == "" and failure
    assert file_dialog._active is None and qapp.overrideCursor() is None


def test_missing_helper_is_reported(qapp):
    path, failure = file_dialog.run_helper(None, REQ, ["/no/such/program"])
    assert path == "" and "FailedToStart" in failure


def test_after_a_crash_the_user_may_open_it_again(qapp, monkeypatch):
    answers = [("", "Crashed"), ("", "Crashed"), ("C:/a.exe", None)]
    asked = []
    monkeypatch.setattr(file_dialog.sys, "platform", "win32")
    monkeypatch.setattr(file_dialog, "run_helper", lambda *a: answers.pop(0))
    monkeypatch.setattr(crash_report, "log_last_crash_later", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a: asked.append(a[2]) or QMessageBox.StandardButton.Yes))
    assert os.path.basename(file_dialog.open_file(None, "", [], "program")) == "a.exe"
    assert len(asked) == 2 and "Програма працює далі" in asked[0]


def test_only_one_dialog_at_a_time_and_quitting_closes_it(qapp, tmp_path):
    seen = []

    def second():
        seen.append(file_dialog._ask(None, REQ))
        file_dialog._active.setProperty("pid", file_dialog._active.processId())
        seen.append(file_dialog._active.processId())
        qapp.exit()                            # «Вихід» у треї, поки вікно відкрите
    QTimer.singleShot(400, second)
    QTimer.singleShot(0, lambda: seen.append(file_dialog.run_helper(None, REQ, helper(tmp_path, "time.sleep(30)"))))
    start = time.monotonic()
    qapp.exec()
    QTest.qWait(50)
    assert time.monotonic() - start < 10
    assert seen[0] == "" and seen[2] == ("", None)
    with pytest.raises(OSError):
        os.kill(seen[1], 0)                    # процесу вікна вже немає


def test_every_native_dialog_goes_through_the_separate_process():
    """QFileDialog у самій програмі знову впустив би розширення провідника в наш процес."""
    for name in os.listdir(ROOT):
        if name.endswith(".py") and name != "file_dialog.py":
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                assert "QFileDialog" not in f.read(), name


def test_packaged_app_starts_itself_as_the_helper(monkeypatch):
    assert file_dialog.helper_command()[1].endswith("file_dialog_helper.py")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert file_dialog.helper_command() == [sys.executable, "--file-dialog"]
    with open(os.path.join(ROOT, "main.py"), encoding="utf-8") as f:
        src = f.read()
    assert src.index("--file-dialog") < src.index("import comtypes")      # до важких імпортів і перевірки копії


# ---------------------------------------------------------------- хто впав
EVENT = """<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System>
<Provider Name='Application Error'/><EventID>1000</EventID><TimeCreated SystemTime='2026-12-23T14:00:00.0Z'/></System>
<EventData><Data Name='AppName'>python.exe</Data><Data Name='AppVersion'>3.12</Data><Data>1</Data>
<Data Name='ModuleName'>CloudShellExt.dll</Data><Data>1.0</Data><Data>2</Data><Data>c0000005</Data>
<Data>00000000000a1b2c</Data><Data>1234</Data></EventData></Event>"""


def test_windows_crash_record_names_the_module():
    e = crash_report.parse_events("<Events>" + EVENT + "</Events>")
    assert len(e) == 1
    assert (e[0]["app"], e[0]["module"], e[0]["code"]) == ("python.exe", "CloudShellExt.dll", "c0000005")
    assert crash_report.parse_events("") == [] and crash_report.parse_events("<Event>x</Event>") == []


# ---------------------------------------------------------------- папки
def test_folder_button_saves_and_selects_the_folder(window, monkeypatch, tmp_path):
    w = window
    folder = tmp_path / "Мої ігри"
    folder.mkdir()
    monkeypatch.setattr(file_dialog, "open_folder", lambda *a, **k: str(folder))
    w.switch_tab("launch")
    w.btn_pick_folder.click()
    act = f"EXE:{folder}"
    assert str(folder) in w.config["RECENTS"]["EXE"] and w.staged_val == act and w.staged_name == "Мої ігри"
    w.select_pad("BTN_2")
    w.commit_assignment()
    assert w.get_action("BTN_2") == act
    monkeypatch.setattr(file_dialog, "open_folder", lambda *a, **k: "")
    before = json.dumps(w.config["RECENTS"])
    w.btn_pick_folder.click()                  # скасували — нічого не змінилось
    assert json.dumps(w.config["RECENTS"]) == before


def test_folder_action_opens_the_folder(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(app_catalog, "_startfile", lambda target, cwd=None: opened.append((target, cwd)))
    assert app_catalog.launch_target(f"EXE:{tmp_path}") is None
    assert opened == [(str(tmp_path), None)]
    assert "Не знайдено" in app_catalog.launch_target(f"EXE:{tmp_path}/nope")


@pytest.mark.parametrize("text, action", [
    ("C:\\Games", "EXE:C:\\Games"), ('"D:\\Мої файли\\2025"', "EXE:D:\\Мої файли\\2025"), ("d:/x", "EXE:d:/x"),
    ("\\\\server\\share", "EXE:\\\\server\\share"), ("youtube.com", "URL:youtube.com"),
    ("steam://rungameid/730", "URL:steam://rungameid/730"), ("mailto:a@b.c", "URL:mailto:a@b.c"),
    ("localhost:8080", "URL:localhost:8080"), ("  ", "")])
def test_pasted_path_becomes_a_folder_not_a_website(text, action):
    assert app_catalog.action_from_text(text) == action


def test_path_in_the_website_field(window):
    w = window
    w.inp_url.setText('"C:\\Games"')
    w.add_url_from_field()
    assert "C:\\Games" in w.config["RECENTS"]["EXE"] and w.inp_url.text() == ""
    w.inp_url.setText("site.ua")
    w.add_url_from_field()
    assert "site.ua" in w.config["RECENTS"]["URL"]


def test_folder_hint_shows_where_it_leads(tmp_path):
    import hints
    html = hints.action_hint(f"EXE:{tmp_path}", "x")
    assert "Відкриває папку" in html and str(tmp_path) in html


def test_picker_windows_are_not_piling_up(window, qapp):
    import app_picker
    w = window
    QTimer.singleShot(200, lambda: qapp.activeModalWidget().reject())
    w.pick_programs()
    QTest.qWait(50)
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert not w.findChildren(app_picker.AppPickerDialog)
