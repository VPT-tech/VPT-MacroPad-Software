"""Локалізація: кожен текст інтерфейсу загорнуто в tr()/N_() і має англійський переклад; мова за
замовчуванням — англійська і перемикається без перезапуску; тексти вміщаються обома мовами."""
import ast
import glob
import json
import os
import re
import string
import subprocess
import sys

import pytest

import i18n
import threads as th
import updater
from conftest import ROOT, process_events_for
from lang_en import EN

CYR = re.compile("[А-Яа-яЇїІіЄєҐґ]")
SOURCES = [f for f in sorted(glob.glob(os.path.join(ROOT, "*.py")))
           if os.path.basename(f) not in ("i18n.py", "lang_en.py")]

# Кирилиця, яка не є текстом інтерфейсу: формат даних макросів, таблиці клавіш, фільтр ярликів
NOT_UI = {"мс", "Мова"}
NOT_UI_LINES = {"config.py": ("'й': 0x51", "'х': 0xDB", "'о': 0x4A", "'и': 0x42"),
                "keyboard_view.py": ("ЙЦУКЕН",), "app_catalog.py": ("_JUNK", "uninstall")}


@pytest.fixture
def english():
    before = i18n.language()
    i18n.set_language("en")
    yield
    i18n.set_language(before)


@pytest.fixture
def window(qapp, monkeypatch, fresh_config):
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    before = i18n.language()
    import main_window
    w = main_window.MacroPadPro()
    w.config["tour_done"] = True
    w.confirm = lambda title, text: True
    w.resize(1200, 750)
    w.show()
    process_events_for(qapp, 60)
    yield w
    w.cleanup_threads()
    w.hide()
    i18n.set_language(before)


def _scan(path):
    """-> ({тексти в tr()/N_()}, [(рядок, текст) поза ними])."""
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    lines = src.splitlines()
    skip = NOT_UI_LINES.get(os.path.basename(path), ())
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    marked, loose = set(), []

    def visit(node, inside):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("tr", "N_"):
            for i, arg in enumerate(node.args):
                visit(arg, inside or i == 0)
            for kw in node.keywords:
                visit(kw.value, False)
            return
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and CYR.search(node.value) \
                and id(node) not in docs:
            if inside:
                marked.add(node.value)
            elif node.value not in NOT_UI and not any(s in lines[node.lineno - 1] for s in skip):
                loose.append((node.lineno, node.value))
        for child in ast.iter_child_nodes(node):
            visit(child, inside)
    visit(tree, False)
    return marked, loose


def test_every_interface_text_is_translatable():
    loose = {os.path.basename(p): _scan(p)[1] for p in SOURCES}
    assert {k: v for k, v in loose.items() if v} == {}


def test_every_text_has_an_english_translation():
    marked = set().union(*(_scan(p)[0] for p in SOURCES)) | {"Профіль {n}"}
    assert sorted(marked - set(EN)) == []
    assert sorted(set(EN) - marked) == []               # і немає перекладів видалених текстів
    assert [v for v in EN.values() if CYR.search(v)] == []


def test_placeholders_match():
    def names(s):
        return sorted(f for _t, f, _s, _c in string.Formatter().parse(s) if f is not None)
    assert [k for k, v in EN.items() if names(k) != names(v)] == []


def test_plurals_decimals_and_context():
    before = i18n.language()
    try:
        i18n.set_language("uk")
        assert [i18n.plural("steps", n) for n in (1, 3, 12)] == ["1 крок", "3 кроки", "12 кроків"]
        assert i18n.decimal("1.5") == "1,5" and i18n.tr("undo::Скасувати") == "Скасувати"
        i18n.set_language("en")
        assert [i18n.plural("steps", n) for n in (1, 3)] == ["1 step", "3 steps"]
        assert i18n.decimal("1.5") == "1.5"
        assert i18n.tr("undo::Скасувати") == "Undo" and i18n.tr("Скасувати") == "Cancel"
        assert i18n.set_language("xx") == i18n.DEFAULT_LANGUAGE     # невідома мова в конфігу
    finally:
        i18n.set_language(before)


def test_english_is_the_default():
    env = {k: v for k, v in os.environ.items() if k != "VPT_PAD_LANG"}
    out = subprocess.run([sys.executable, "-c", "import i18n; print(i18n.language(), i18n.tr('Зберегти'))"],
                         cwd=ROOT, env=env, capture_output=True, text=True)
    assert out.stdout.split() == ["en", "Save"]


def test_default_profile_names_follow_the_language(english):
    assert i18n.localized_profile_name("Медіа") == "Media"
    assert i18n.localized_profile_name("Профіль 4") == "Profile 4"
    assert i18n.localized_profile_name("Мої ігри") == "Мої ігри"
    i18n.set_language("uk")
    assert i18n.localized_profile_name("Office & browser") == "Офіс і браузер"


def _cyrillic_on_screen(root):
    from PySide6.QtWidgets import QLabel, QPushButton, QCheckBox, QLineEdit, QComboBox, QPlainTextEdit, QWidget
    out = set()
    for w in [root] + root.findChildren(QWidget):
        texts = [w.toolTip()]
        if isinstance(w, (QLabel, QPushButton, QCheckBox)):
            texts.append(w.text())
        if isinstance(w, (QLineEdit, QPlainTextEdit)):
            texts.append(w.placeholderText())
        if isinstance(w, QComboBox):
            texts += [w.itemText(i) for i in range(w.count())]
        hint = getattr(w, "vpt_hint", None)
        if callable(hint):
            texts.append(hint())
        out |= {t for t in texts if t and CYR.search(t)}
    return out


def test_switching_language_rebuilds_everything(window, qapp):
    w = window
    w.config["PROFILES"].append({"name": "Мої ігри", "actions": {}})
    w.switch_tab("media")
    w.select_pad("BTN_3")
    w.create_new_macro("Demo", open_editor=False)
    w.set_language("en")
    process_events_for(qapp, 60)
    assert w.tab_btns["system"].text() == "System" and w.btn_assign.text() == "ASSIGN"
    assert w.tab_btns["media"].property("active") == "true" and w.selected_btn == "BTN_3"   # стан зберігся
    assert [p["name"] for p in w.config["PROFILES"]] == ["Media", "NumPad", "Office & browser", "Мої ігри"]
    assert _cyrillic_on_screen(w.centralWidget()) - {"Мої ігри"} == set() or all(
        "Мої ігри" in t for t in _cyrillic_on_screen(w.centralWidget()))
    assert [a.text() for a in w.tray_icon.contextMenu().actions() if a.text()][0] == "Open VPT | Pad"
    for bid in ("BTN_1", "ENC_1_SW", "ENC_1_L"):
        assert not CYR.search(w.get_btn_tooltip(bid))
    assert not CYR.search(w.get_enc_tooltip("ENC_1"))
    from widgets import SettingsDialog
    d = SettingsDialog(w)
    assert _cyrillic_on_screen(d) == {"Language / Мова", "Українська", "4. Мої ігри"}
    d.close()
    # макет працює й після перебудови
    w.stage_action("Copy", "HOTKEY:ctrl+c")
    w.commit_assignment()
    assert w.get_action("BTN_3") == "HOTKEY:ctrl+c"
    saved = json.load(open(__import__("config").CONFIG_FILE, encoding="utf-8"))
    assert saved["language"] == "en"
    w.set_language("uk")
    assert w.tab_btns["system"].text() == "Система"
    assert w.config["PROFILES"][0]["name"] == "Медіа"


def test_old_config_opens_in_english(qapp, monkeypatch, fresh_config):
    """Конфіг версії без вибору мови: інтерфейс — мовою за замовчуванням, стандартні назви теж."""
    import config
    import main_window
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [])
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    monkeypatch.setattr(i18n, "DEFAULT_LANGUAGE", "en")
    before = i18n.language()
    with open(config.CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump({"PROFILES": [{"name": "Медіа", "actions": {}}, {"name": "Монтаж", "actions": {}}]}, f)
    w = main_window.MacroPadPro()
    try:
        assert i18n.language() == "en"
        assert [p["name"] for p in w.config["PROFILES"]] == ["Media", "Монтаж"]
    finally:
        w.cleanup_threads()
        i18n.set_language(before)


@pytest.mark.parametrize("lang", ["en", "uk"])
def test_texts_fit_at_minimum_size(window, qapp, lang):
    """На мінімальному вікні жодна кнопка чи підпис не обрізаються — обома мовами."""
    from PySide6.QtWidgets import QLabel, QPushButton
    w = window
    w.set_language(lang)
    w.resize(w.minimumSize())
    w.action_groups["youtube"].set_expanded(True)
    bad = []
    for tab in w.tab_btns:
        w.switch_tab(tab)
        process_events_for(qapp, 30)
        for x in w.left_panel.findChildren(QPushButton) + w.left_panel.findChildren(QLabel):
            if not x.isVisible() or not x.text() or "<" in x.text() or (isinstance(x, QLabel) and x.wordWrap()):
                continue
            need = max(x.fontMetrics().horizontalAdvance(t) for t in x.text().split("\n"))
            if isinstance(x, QPushButton):
                need += 30 if x.property("dial") == "true" else 0
                need += x.iconSize().width() if not x.icon().isNull() and x.objectName() != "groupHeader" else 0
            if need > x.width():
                bad.append((tab, x.text(), need, x.width()))
    assert bad == []
