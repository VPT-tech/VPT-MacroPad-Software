# macro_editor.py
# Редактор макросу — окрема сторінка на місці макета.
#
#   ← Готово   [Назва макросу            ]                       ↶  ↷  ⋯
#   Як спрацьовує:  [Один раз | Поки тримаю | Увімк / вимк]
#                   пояснення режиму          Пауза між колами [100 мс]
#   [● Записати ▾] | [+ Клавіші] [+ Текст] [+ Пауза ▾] [+ Миша ▾]      [▶ Перевірити]
#   ┌──────────────────────────────────────────────────────────────┐
#   │ 1  ⌨  Натиснути  [Ctrl] + [C]                               │
#   │       ⏱ 120 мс                                               │
#   │ 2  T  Ввести текст  «Добрий день!»                           │
#   └──────────────────────────────────────────────────────────────┘
#   5 кроків · ≈ 0,6 с                        ✓ Працює і без програми
#
# Кожен крок — один рядок (пауза — тонкий рядок). Кроки перетягуються мишею, змінюються
# подвійним кліком, Ctrl+Z / Ctrl+Y скасовують зміни. Формат у конфігурації — як і раніше:
# {"mode": ..., "cycle_delay": мс, "events": [{"type": "tap"|"press"|"release"|"hotkey"|"text"|
#  "delay"|"move", ...}]}, тож старі макроси відкриваються без змін, а плата отримує той самий байткод.
import copy
import ctypes
import json
import threading
import time

from PySide6.QtCore import (Qt, Signal, QTimer, QSize, QRect, QRectF, QPoint, QPointF, QEvent, QVariantAnimation,
                            QEasingCurve, QItemSelectionModel)
from PySide6.QtGui import QColor, QPainter, QFont, QFontMetrics, QCursor, QKeySequence, QShortcut, QPen
from PySide6.QtWidgets import (QFrame, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
                               QListWidget, QListWidgetItem, QAbstractItemView, QStyledItemDelegate, QStyle,
                               QSpinBox, QMenu, QDialog, QPlainTextEdit, QButtonGroup, QSizePolicy, QInputDialog,
                               QGraphicsOpacityEffect, QApplication)

import icons
import board_sync
from i18n import tr, N_, plural, decimal
from icons import ICON_COLOR, ICON_MUTED, ICON_DANGER
from config import ACCENT, BTN_DANGER
from widgets import StatusDot
from keyboard_view import (KeyboardView, KeyChips, ComboCatcher, key_label, combo_keys,
                           combo_string, combo_label, paint_keycap, key_kind, canon_key, key_id_from_event,
                           MODIFIERS)

MODE_KEYS = ("One Shot", "Repeat while held", "Toggle")
MODE_SHORT = {"One Shot": N_("Один раз"), "Repeat while held": N_("Поки тримаю"), "Toggle": N_("Увімк / вимк")}
MODE_HELP = {
    "One Shot": N_("Кожне натискання кнопки виконує макрос один раз."),
    "Repeat while held": N_("Поки кнопку тримаєте, макрос повторюється по колу. Відпустили — зупиняється."),
    "Toggle": N_("Перше натискання запускає повтор по колу, друге — зупиняє."),
}
PAUSE_PRESETS = (50, 100, 250, 500, 1000)
REC_DEFAULTS = {"countdown": True, "delays": True, "mouse_buttons": True, "mouse_move": False}
MOUSE_BUTTONS = ("mouse_left", "mouse_right", "mouse_middle", "mouse_x1", "mouse_x2")
MOUSE_WHEEL = ("mouse_wheel_up", "mouse_wheel_down")


# =================================================================== дані
def load_macro(raw):
    """Макрос з конфігурації -> {"mode", "cycle_delay", "events"} (порожні кроки старого редактора відкидаються)."""
    data = board_sync.macro_data(raw)
    mode = data.get("mode", "One Shot")
    if mode not in MODE_KEYS:
        mode = "One Shot"
    try:
        cycle = int(data.get("cycle_delay", 100))
    except (TypeError, ValueError):
        cycle = 100
    events = []
    for e in data.get("events") or []:
        if not isinstance(e, dict):
            continue
        t = e.get("type")
        if t == "empty":
            continue
        if t in ("tap", "press", "release", "hotkey") and not str(e.get("val", "")).strip():
            continue
        if t == "text" and not str(e.get("val", "")):
            continue
        if t not in ("tap", "press", "release", "hotkey", "text", "delay", "move"):
            continue
        events.append(dict(e))
    return {"mode": mode, "cycle_delay": max(1, cycle), "events": events}


def dump_macro(data):
    return json.dumps({"mode": data["mode"], "cycle_delay": int(data.get("cycle_delay", 100)),
                       "events": data["events"]}, ensure_ascii=False)


def delay_ms(e):
    try:
        val = float(e.get("val", 100))
    except (TypeError, ValueError):
        val = 100.0
    return val if e.get("unit", "мс") == "мс" else val * 1000.0


def make_delay(ms):
    return {"type": "delay", "val": max(1, int(round(ms))), "unit": "мс"}


def fmt_ms(ms):
    ms = float(ms)
    if ms < 1000:
        return tr("{ms} мс", ms=int(round(ms)))
    s = f"{ms / 1000.0:.2f}".rstrip("0").rstrip(".")
    return tr("{s} с", s=decimal(s))


def total_ms(events):
    return sum(delay_ms(e) for e in events if e.get("type") == "delay")


def action_count(events):
    return sum(1 for e in events if e.get("type") != "delay")


def plural_steps(n):
    return plural("steps", n)


def step_parts(e):
    """Крок -> (іконка, дієслово, клавіші або None, текст-деталь)."""
    t = e.get("type")
    v = str(e.get("val", ""))
    if t == "delay":
        return "clock", tr("Пауза"), None, fmt_ms(delay_ms(e))
    if t == "text":
        txt = v.replace("\n", " ↵ ")
        return "type", tr("Ввести текст"), None, f"«{txt}»"
    if t == "move":
        return "cursor", tr("Курсор у точку"), None, f"X {int(e.get('x', 0))}, Y {int(e.get('y', 0))}"
    if t == "hotkey":
        keys = combo_keys(v)
        icon = "mouse" if keys and all(k.startswith("mouse_") for k in keys[-1:]) else "keyboard"
        return icon, tr("Натиснути"), keys, ""
    k = canon_key(v)
    if t == "press":
        return "key-down", tr("Затиснути"), [k], ""
    if t == "release":
        return "key-up", tr("Відпустити"), [k], ""
    if k in MOUSE_WHEEL:
        return "mouse", tr("Прокрутити"), [k], ""
    if k.startswith("mouse_"):
        return "mouse", tr("Клік"), [k], ""
    return "keyboard", tr("Натиснути"), [k], ""


def describe_step(e):
    _icon, verb, keys, detail = step_parts(e)
    if keys:
        return f"{verb} {' + '.join(key_label(k, chip=True) for k in keys)}"
    return f"{verb} {detail}".strip()


def board_issue(data):
    """Чому плата не виконає макрос сама (None — виконає або макрос порожній)."""
    events = data.get("events") or []
    if not any(e.get("type") != "delay" for e in events):
        return None
    reasons = []
    for e in events:
        t = e.get("type")
        v = str(e.get("val", ""))
        if t == "text":
            reasons.append(tr("введення тексту"))
        elif t == "move":
            reasons.append(tr("рух курсора"))
        elif t in ("tap", "press", "release"):
            if board_sync._key_binding(v) is None:
                reasons.append(tr("клавіша {key}", key=key_label(v, chip=True)))
        elif t == "hotkey":
            if not board_sync.is_hid(board_sync.combo_to_board_spec(v.lower())):
                reasons.append(tr("комбінація {keys}", keys=combo_label(v)))
    out = []
    for r in reasons:
        if r not in out:
            out.append(r)
    if out:
        return ", ".join(out[:3]) + ("…" if len(out) > 3 else "")
    if board_sync.compile_macro(data) is None:
        return tr("задовгий для пам'яті плати")
    return None


# =================================================================== запис
def raw_to_events(raw):
    """Сирі події хуків [(час, вид, a, b)] -> кроки з паузами між ними.
    вид: 'key' (a=id, b=натиснуто), 'btn' (a=id миші, b=натиснуто), 'wheel' (a=id), 'move' (a=x, b=y)."""
    events, last_t, held = [], None, set()
    for t, kind, a, b in raw:
        if kind in ("key", "btn"):
            if b:
                if a in held:
                    continue            # автоповтор затиснутої клавіші
                held.add(a)
                ev = {"type": "press", "val": a}
            else:
                if a not in held:
                    continue            # клавішу затиснули ще до початку запису
                held.discard(a)
                ev = {"type": "release", "val": a}
        elif kind == "wheel":
            ev = {"type": "tap", "val": a}
        elif kind == "move":
            ev = {"type": "move", "x": int(a), "y": int(b)}
        else:
            continue
        if last_t is not None:
            d = int(round((t - last_t) * 1000))
            if d >= 5:
                events.append(make_delay(d))
        last_t = t
        events.append(ev)
    return events


def strip_stop_click(events):
    """Прибирає з кінця запису клік по кнопці «Зупинити» (та рух курсора до неї)."""
    ev = list(events)

    def trim():
        while ev and ev[-1].get("type") in ("delay", "move"):
            ev.pop()
    trim()
    if ev and ev[-1].get("type") == "release" and ev[-1].get("val") == "mouse_left":
        ev.pop()
        trim()
    if ev and ev[-1].get("type") == "press" and ev[-1].get("val") == "mouse_left":
        ev.pop()
        trim()
    return ev


def _merge_delays(events):
    out = []
    for e in events:
        if e.get("type") == "delay" and out and out[-1].get("type") == "delay":
            out[-1] = make_delay(delay_ms(out[-1]) + delay_ms(e))
        else:
            out.append(e)
    return out


def _to_taps(events, hold_ms):
    """Натиснув-відпустив ту саму клавішу (коротко) -> один крок «Натиснути»."""
    out, i, n = [], 0, len(events)
    while i < n:
        e = events[i]
        if e.get("type") == "press":
            v = e.get("val")
            j = i + 1
            if j < n and events[j].get("type") == "delay" and delay_ms(events[j]) <= hold_ms:
                j += 1
            if j < n and events[j].get("type") == "release" and events[j].get("val") == v:
                out.append({"type": "tap", "val": v})
                i = j + 1
                continue
        out.append(e)
        i += 1
    return out


def _to_hotkeys(events):
    """Затиснуті Ctrl/Shift/Alt/Win + натискання -> кроки-комбінації («Ctrl + C»)."""
    def is_mod(e, kind):
        return e.get("type") == kind and canon_key(e.get("val")) in MODIFIERS

    out, i, n = [], 0, len(events)
    while i < n:
        e = events[i]
        if is_mod(e, "press"):
            j, mods = i, []
            while j < n and (events[j].get("type") == "delay" or
                             (is_mod(events[j], "press") and canon_key(events[j]["val"]) not in mods)):
                if events[j].get("type") == "press":
                    mods.append(canon_key(events[j]["val"]))
                j += 1
            body, k = [], j
            while k < n and (events[k].get("type") == "delay" or
                             (events[k].get("type") == "tap" and canon_key(events[k].get("val")) not in MODIFIERS)):
                body.append(events[k])
                k += 1
            rel, m = set(), k
            while m < n and len(rel) < len(mods) and (events[m].get("type") == "delay" or
                                                     (is_mod(events[m], "release") and canon_key(events[m]["val"]) in mods)):
                if events[m].get("type") == "release":
                    rel.add(canon_key(events[m]["val"]))
                m += 1
            taps = [b for b in body if b.get("type") == "tap"]
            if taps and rel == set(mods):
                while body and body[-1].get("type") == "delay":
                    body.pop()
                for b in body:
                    if b.get("type") == "tap":
                        out.append({"type": "hotkey", "val": combo_string(mods + [b["val"]])})
                    else:
                        out.append(b)
                i = m
                continue
        out.append(e)
        i += 1
    return out


def simplify_recording(events, keep_delays=True, hold_ms=250):
    """Робить запис читабельним: натиснув+відпустив -> «Натиснути», модифікатор+клавіша ->
    комбінація, сусідні паузи зливаються й округлюються до 10 мс."""
    ev = _merge_delays([dict(e) for e in events])
    ev = _to_taps(ev, hold_ms)
    ev = _to_hotkeys(ev)
    ev = _merge_delays(ev)
    out = []
    for e in ev:
        if e.get("type") == "delay":
            if not keep_delays:
                continue
            e = make_delay(max(10, int(round(delay_ms(e) / 10.0)) * 10))
        out.append(e)
    while out and out[0].get("type") == "delay":
        out.pop(0)
    while out and out[-1].get("type") == "delay":
        out.pop()
    return out


def cursor_pos():
    """Позиція курсора у фізичних пікселях екрана (саме їх використовує відтворення)."""
    try:
        pt = (ctypes.c_long * 2)()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt[0]), int(pt[1])
    except Exception:
        pass
    p = QCursor.pos()
    return p.x(), p.y()


# =================================================================== спільні стилі
EDITOR_QSS = f"""
QFrame#macroEditor {{ background: #0a0a0a; }}
QLabel {{ background: transparent; border: none; }}
QLabel#edMuted {{ color: #7c858b; font-size: 12px; }}
QLabel#edHint {{ color: #5f686e; font-size: 11px; }}
QLabel#edCaption {{ color: #9aa3a8; font-size: 12px; font-weight: bold; }}
QLineEdit#edName {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 4px 8px;
                    font-size: 19px; font-weight: bold; color: #ffffff; }}
QLineEdit#edName:hover {{ border: 1px solid #2a2a2a; }}
QLineEdit#edName:focus {{ border: 1px solid {ACCENT}; background: #0f0f0f; }}
QPushButton#edBack {{ background: transparent; border: 1px solid #2c2c2c; border-radius: 8px; padding: 0 12px;
                      color: #e6e6e6; font-size: 13px; font-weight: bold; }}
QPushButton#edBack:hover {{ border: 1px solid {ACCENT}; color: #ffffff; background: #141414; }}
QPushButton#edIcon {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 0; }}
QPushButton#edIcon:hover {{ background: #161616; border: 1px solid #2c2c2c; }}
QPushButton#edIcon:disabled {{ background: transparent; border: 1px solid transparent; }}
QPushButton#edTool {{ background: #121212; border: 1px solid #2a2a2a; border-radius: 8px; padding: 0 12px;
                      color: #dfe4e7; font-size: 13px; font-weight: normal; text-align: center; }}
QPushButton#edTool:hover {{ border: 1px solid {ACCENT}; background: #171717; color: #ffffff; }}
QPushButton#edTool:disabled {{ color: #4a4a4a; border: 1px solid #1d1d1d; background: #0f0f0f; }}
QPushButton#edTool::menu-indicator {{ image: none; width: 0px; }}
QPushButton#recBtn {{ background: rgba(255,51,102,0.10); border: 1px solid rgba(255,51,102,0.55); border-radius: 8px;
                      padding: 0 14px; color: #ff6b8e; font-size: 13px; font-weight: bold; }}
QPushButton#recBtn:hover {{ background: rgba(255,51,102,0.18); border: 1px solid {BTN_DANGER}; color: #ff8aa6; }}
QPushButton#recBtn[recording="true"] {{ background: {BTN_DANGER}; border: 1px solid {BTN_DANGER}; color: #ffffff; }}
QPushButton#recBtn:disabled {{ color: #4a4a4a; border: 1px solid #1d1d1d; background: #0f0f0f; }}
QPushButton#recOpts {{ background: rgba(255,51,102,0.06); border: 1px solid rgba(255,51,102,0.35); border-radius: 8px;
                       padding: 0; }}
QPushButton#recOpts:hover {{ border: 1px solid {BTN_DANGER}; }}
QPushButton#recOpts::menu-indicator {{ image: none; width: 0px; }}
QFrame#segBox {{ background: #121212; border: 1px solid #262626; border-radius: 9px; }}
QPushButton#segBtn {{ background: transparent; border: none; border-radius: 7px; padding: 0 12px; color: #8f989d;
                      font-size: 13px; font-weight: normal; }}
QPushButton#segBtn:hover {{ color: #ffffff; background: transparent; border: none; }}
QPushButton#segBtn:checked {{ background: rgba(0,229,255,0.13); color: {ACCENT}; font-weight: bold; }}
QSpinBox {{ background: #0f0f0f; border: 1px solid #2c2c2c; border-radius: 6px; padding: 3px 6px; color: #ffffff;
            font-size: 13px; }}
QSpinBox:focus {{ border: 1px solid {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0px; border: none; }}
QListWidget#stepList {{ background: #0e0e0e; border: 1px solid #1d1d1d; border-radius: 10px; padding: 4px; outline: none; }}
QFrame#recBanner {{ background: rgba(255,51,102,0.10); border: 1px solid rgba(255,51,102,0.45); border-radius: 8px; }}
QLabel#recText {{ color: #ff8aa6; font-size: 12px; }}
QLabel#statusOk {{ color: #4fd1a5; font-size: 12px; }}
QLabel#statusPc {{ color: #f0b45a; font-size: 12px; }}
"""

DIALOG_QSS = EDITOR_QSS + f"""
QDialog {{ background: #0d0d0d; }}
QPushButton#dlgPrimary {{ background: {ACCENT}; color: #001417; border: none; border-radius: 8px; padding: 0 18px;
                          font-size: 13px; font-weight: bold; }}
QPushButton#dlgPrimary:hover {{ background: #5cefff; }}
QPushButton#dlgPrimary:disabled {{ background: #1c2a2c; color: #3d5558; }}
QPushButton#dlgSecondary {{ background: transparent; color: #cfd6da; border: 1px solid #2c2c2c; border-radius: 8px;
                            padding: 0 16px; font-size: 13px; font-weight: normal; }}
QPushButton#dlgSecondary:hover {{ border: 1px solid #555; background: #151515; }}
QPlainTextEdit {{ background: #0f0f0f; border: 1px solid #2c2c2c; border-radius: 8px; padding: 6px; color: #ffffff;
                  font-size: 14px; }}
QPlainTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QFrame#listenBox {{ background: #101010; border: 1px solid #242424; border-radius: 10px; }}
QFrame#listenBox[armed="true"] {{ border: 1px solid rgba(0,229,255,0.55); }}
"""


def _btn(text, obj, icon=None, color=ICON_COLOR, h=34, tip=None):
    b = QPushButton(text)
    b.setObjectName(obj)
    if icon:
        b.setIcon(icons.icon(icon, color))
        b.setIconSize(QSize(16, 16))
    b.setFixedHeight(h)
    b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
    if tip:
        b.setToolTip(tip)
    return b


def _dialog_buttons(dlg, ok_text):
    row = QHBoxLayout()
    row.addStretch()
    cancel = _btn(tr("Скасувати"), "dlgSecondary", h=36)
    cancel.clicked.connect(dlg.reject)
    ok = _btn(ok_text, "dlgPrimary", h=36)
    ok.setDefault(False)
    ok.setAutoDefault(False)
    ok.clicked.connect(dlg.accept)
    row.addWidget(cancel)
    row.addWidget(ok)
    return row, ok


# =================================================================== діалоги кроків
class KeyStepDialog(QDialog):
    """Клавіша або комбінація. Можна натиснути її на своїй клавіатурі або клацнути на екранній.
    Для однієї клавіші — ще й що з нею зробити: натиснути, затиснути чи відпустити."""

    KINDS = (("tap", N_("Натиснути")), ("press", N_("Затиснути")), ("release", N_("Відпустити")))

    def __init__(self, parent=None, keys=(), kind="tap", editing=False):
        super().__init__(parent)
        self.setWindowTitle(tr("Клавіші — крок макросу"))
        self.setStyleSheet(DIALOG_QSS)
        self.setMinimumSize(720, 440)
        self.resize(860, 500)
        self._keys = [canon_key(k) for k in keys]
        self._kind = kind if kind in ("tap", "press", "release") else "tap"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)

        title = QLabel(tr("Яку клавішу чи комбінацію натиснути?"))
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        lay.addWidget(title)

        self.listen_box = QFrame()
        self.listen_box.setObjectName("listenBox")
        lb = QHBoxLayout(self.listen_box)
        lb.setContentsMargins(14, 10, 10, 10)
        lb.setSpacing(10)
        self.listen_dot = StatusDot(ACCENT, 8)
        self.lbl_listen = QLabel()
        self.lbl_listen.setObjectName("edMuted")
        self.chips = KeyChips(height=30)
        self.chips.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lb.addWidget(self.chips, stretch=1)
        lb.addWidget(self.listen_dot)
        lb.addWidget(self.lbl_listen)
        self.btn_clear = _btn(tr("Очистити"), "dlgSecondary", "eraser", h=32)
        self.btn_clear.clicked.connect(lambda: self.set_keys([]))
        lb.addWidget(self.btn_clear)
        lay.addWidget(self.listen_box)

        self.kbd = KeyboardView(self)
        self.kbd.setMinimumHeight(170)
        self.kbd.keyClicked.connect(self._toggle_key)
        lay.addWidget(self.kbd, stretch=1)

        self.page_row = QHBoxLayout()
        self.page_btns = []
        grp = QButtonGroup(self)
        seg = QFrame()
        seg.setObjectName("segBox")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        for i, t in enumerate((tr("Основні"), tr("Ще клавіші: Num, F13–F24, миша"))):
            b = _btn(t, "segBtn", h=28)
            b.setCheckable(True)
            grp.addButton(b, i)
            sl.addWidget(b)
            self.page_btns.append(b)
        self.page_btns[0].setChecked(True)
        grp.idClicked.connect(self.kbd.set_page)
        self.page_seg = seg
        self.page_row.addWidget(seg)
        self.page_row.addStretch()
        lay.addLayout(self.page_row)
        self.kbd.modeChanged.connect(lambda paged: (seg.setVisible(paged),
                                                    self.page_btns[self.kbd.page()].setChecked(True)))
        seg.hide()

        # що зробити з однією клавішею
        kind_row = QHBoxLayout()
        kind_row.setSpacing(10)
        self.lbl_kind = QLabel(tr("Що зробити:"))
        self.lbl_kind.setObjectName("edCaption")
        kind_row.addWidget(self.lbl_kind)
        kseg = QFrame()
        kseg.setObjectName("segBox")
        kl = QHBoxLayout(kseg)
        kl.setContentsMargins(2, 2, 2, 2)
        kl.setSpacing(2)
        self.kind_group = QButtonGroup(self)
        self.kind_btns = {}
        tips = {"tap": tr("Натиснути й одразу відпустити"),
                "press": tr("Затиснути й тримати — до кроку «Відпустити» (напр. Shift під час кліків)"),
                "release": tr("Відпустити затиснуту раніше клавішу")}
        for i, (k, t) in enumerate(self.KINDS):
            b = _btn(tr(t), "segBtn", h=28, tip=tips[k])
            b.setCheckable(True)
            self.kind_group.addButton(b, i)
            kl.addWidget(b)
            self.kind_btns[k] = b
        self.kind_btns[self._kind].setChecked(True)
        self.kind_group.idClicked.connect(lambda i: setattr(self, "_kind", self.KINDS[i][0]))
        self.kind_seg = kseg
        kind_row.addWidget(kseg)
        self.lbl_combo_note = QLabel(tr("Кілька клавіш натискаються разом як комбінація — модифікатори першими."))
        self.lbl_combo_note.setObjectName("edMuted")
        kind_row.addWidget(self.lbl_combo_note)
        kind_row.addStretch()
        lay.addLayout(kind_row)

        row, self.btn_ok = _dialog_buttons(self, tr("Зберегти") if editing else tr("Додати крок"))
        lay.addLayout(row)

        self._closed = False
        # 45 с без натискань — віддаємо клавіатуру системі (слухати знову — клік по рамці комбінації)
        self.catcher = ComboCatcher(self, timeout_ms=45000)
        self.catcher.timed_out.connect(self._disarm)
        self.listen_box.installEventFilter(self)
        self.catcher.progress.connect(self._on_progress)
        self.catcher.caught.connect(self._on_caught)
        self.catcher.cancelled.connect(self.reject)
        self._listening = False
        self.set_keys(self._keys)
        QTimer.singleShot(0, self._arm)

    # --------------------------------------------------------------
    def _arm(self):
        # після закриття діалогу — нізащо: інакше клавіатура лишилась би перехопленою для всієї системи
        if self._closed:
            return
        self._listening = self.catcher.start()
        self._show_listening()

    def _disarm(self):
        self.catcher.stop()
        self._listening = False
        self._show_listening()

    def _show_listening(self):
        self.listen_box.setProperty("armed", "true" if self._listening else "false")
        self.listen_box.style().unpolish(self.listen_box)
        self.listen_box.style().polish(self.listen_box)
        self._update_listen_label()

    def eventFilter(self, obj, event):
        if obj is self.listen_box and event.type() == QEvent.Type.MouseButtonPress and not self._listening:
            self._arm()
        return super().eventFilter(obj, event)

    def _update_listen_label(self):
        self.listen_dot.setVisible(self._listening)
        if self._listening:
            self.lbl_listen.setText(tr("натисніть на клавіатурі  ·  Esc — закрити"))
            self.lbl_listen.setStyleSheet("color: #00e5ff; font-size: 12px;")
        else:
            self.lbl_listen.setText(tr("клацніть клавіші нижче"))
            self.lbl_listen.setStyleSheet("color: #7c858b; font-size: 12px;")

    def _on_progress(self, keys):
        self.set_keys(keys)

    def _on_caught(self, keys):
        self.set_keys(keys)
        QTimer.singleShot(0, self._arm)       # можна одразу натиснути іншу

    def _toggle_key(self, kid):
        keys = list(self._keys)
        if kid in keys:
            keys.remove(kid)
        else:
            keys.append(kid)
        from utils import order_hotkey_tokens
        self.set_keys(order_hotkey_tokens(keys))

    def set_keys(self, keys):
        self._keys = [canon_key(k) for k in keys]
        self.chips.set_keys(self._keys)
        self.kbd.set_selected(self._keys, badges=False)
        single = len(self._keys) == 1
        self.kind_seg.setVisible(single)
        self.lbl_kind.setVisible(single)
        self.lbl_combo_note.setVisible(len(self._keys) > 1)
        self.btn_ok.setEnabled(bool(self._keys))
        self.btn_clear.setVisible(bool(self._keys))
        if not self._keys:
            self.chips.set_keys([])
            self.chips._placeholder = tr("Натисніть клавішу чи комбінацію — або клацніть на клавіатурі нижче")

    def keys(self):
        return list(self._keys)

    def result_event(self):
        if not self._keys:
            return None
        if len(self._keys) == 1:
            return {"type": self._kind, "val": self._keys[0]}
        return {"type": "hotkey", "val": combo_string(self._keys)}

    def changeEvent(self, e):
        # перехоплюємо клавіатуру лише поки діалог активний: перейшли в інше вікно — клавіші знову
        # працюють як звичайно; повернулись — діалог знову слухає
        if e.type() == QEvent.Type.ActivationChange:
            if self.isActiveWindow():
                if not self.catcher.active and self.isVisible():
                    QTimer.singleShot(0, self._arm)
            elif self.catcher.active:
                self._disarm()
        super().changeEvent(e)

    def done(self, r):
        self._closed = True
        self.catcher.stop()
        super().done(r)


class TextStepDialog(QDialog):
    def __init__(self, parent=None, text="", editing=False, saved=False):
        """saved — редагується збережений текст із вкладки «Клавіатура», а не крок макросу."""
        super().__init__(parent)
        self.setWindowTitle(tr("Збережений текст") if saved else tr("Текст — крок макросу"))
        self.setStyleSheet(DIALOG_QSS)
        self.resize(520, 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)
        title = QLabel(tr("Який текст ввести?"))
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        lay.addWidget(title)
        note = QLabel(tr("Програма введе його туди, де стоїть курсор — будь-якою мовою, з емодзі та новими рядками."))
        note.setObjectName("edMuted")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.edit = QPlainTextEdit()
        self.edit.setPlainText(text)
        self.edit.setPlaceholderText(tr("Напр.: Дякую, гарного дня!"))
        lay.addWidget(self.edit, stretch=1)
        hint = QLabel(tr("Enter — новий рядок · Ctrl+Enter — зберегти"))
        hint.setObjectName("edHint")
        lay.addWidget(hint)
        row, self.btn_ok = _dialog_buttons(self, tr("Зберегти") if editing else tr("Додати крок"))
        lay.addLayout(row)
        self.edit.textChanged.connect(lambda: self.btn_ok.setEnabled(bool(self.edit.toPlainText())))
        self.btn_ok.setEnabled(bool(text))
        for seq in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(seq), self).activated.connect(self._try_accept)
        self.edit.setFocus()

    def _try_accept(self):
        if self.edit.toPlainText():
            self.accept()

    def text(self):
        return self.edit.toPlainText()


class MoveStepDialog(QDialog):
    def __init__(self, parent=None, x=0, y=0, editing=False):
        super().__init__(parent)
        self.setWindowTitle(tr("Курсор у точку — крок макросу"))
        self.setStyleSheet(DIALOG_QSS)
        self.resize(460, 230)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(12)
        title = QLabel(tr("Куди перемістити курсор?"))
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        lay.addWidget(title)
        note = QLabel(tr("Координати на екрані в пікселях (0, 0 — лівий верхній кут основного монітора)."))
        note.setObjectName("edMuted")
        note.setWordWrap(True)
        lay.addWidget(note)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.sx, self.sy = QSpinBox(), QSpinBox()
        for cap, sb, v in (("X", self.sx, x), ("Y", self.sy, y)):
            l = QLabel(cap)
            l.setObjectName("edCaption")
            row.addWidget(l)
            sb.setRange(-20000, 20000)
            sb.setValue(int(v))
            sb.setFixedWidth(90)
            sb.setFixedHeight(34)
            row.addWidget(sb)
            row.addSpacing(6)
        self.btn_pick = _btn(tr("Взяти позицію курсора"), "dlgSecondary", "cursor", h=34,
                             tip=tr("Через 3 секунди запам'ятає, де стоїть курсор — встигніть навести його"))
        self.btn_pick.clicked.connect(self._start_pick)
        row.addWidget(self.btn_pick)
        row.addStretch()
        lay.addLayout(row)
        lay.addStretch()
        btns, self.btn_ok = _dialog_buttons(self, tr("Зберегти") if editing else tr("Додати крок"))
        lay.addLayout(btns)
        self._count = 0
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

    def _start_pick(self):
        self._count = 3
        self.btn_pick.setEnabled(False)
        self.btn_pick.setText(tr("Наведіть курсор… {n}", n=3))
        self._timer.start()

    def _tick(self):
        self._count -= 1
        if self._count > 0:
            self.btn_pick.setText(tr("Наведіть курсор… {n}", n=self._count))
            return
        self._timer.stop()
        x, y = cursor_pos()
        self.sx.setValue(x)
        self.sy.setValue(y)
        self.btn_pick.setText(tr("Взяти позицію курсора"))
        self.btn_pick.setEnabled(True)

    def result_event(self):
        return {"type": "move", "x": self.sx.value(), "y": self.sy.value()}


# =================================================================== список кроків
ROLE_EVENT = Qt.ItemDataRole.UserRole + 1
ROLE_INDEX = Qt.ItemDataRole.UserRole + 2
ROLE_NUM = Qt.ItemDataRole.UserRole + 3
ROLE_LIVE = Qt.ItemDataRole.UserRole + 4
ROLE_HOLD = Qt.ItemDataRole.UserRole + 5     # (у межах «Затиснути…Відпустити», початок, кінець)


def hold_spans(events):
    """Для кожного кроку: чи він між «Затиснути X» і «Відпустити X» -> [(inside, start, end)]."""
    marks = [[False, False, False] for _ in events]
    open_at = {}
    for i, e in enumerate(events):
        t, k = e.get("type"), canon_key(str(e.get("val", "")))
        if t == "press":
            open_at.setdefault(k, i)
        elif t == "release" and k in open_at:
            a = open_at.pop(k)
            for j in range(a, i + 1):
                marks[j][0] = True
            marks[a][1] = True
            marks[i][2] = True
    return [tuple(m) for m in marks]


class StepDelegate(QStyledItemDelegate):
    ROW_H = 36
    PAUSE_H = 24

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def sizeHint(self, option, index):
        e = index.data(ROLE_EVENT) or {}
        return QSize(max(100, option.rect.width()), self.PAUSE_H if e.get("type") == "delay" else self.ROW_H)

    def paint(self, p, option, index):
        e = index.data(ROLE_EVENT) or {}
        num = index.data(ROLE_NUM)
        live = bool(index.data(ROLE_LIVE))
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 1, -2, -1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 229, 255, 24))
            p.drawRoundedRect(r, 6, 6)
        elif hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#161616"))
            p.drawRoundedRect(r, 6, 6)
        if selected or live:
            p.setBrush(QColor(ACCENT) if selected else QColor(BTN_DANGER))
            p.drawRoundedRect(QRectF(r.left(), r.top() + 4, 3, r.height() - 8), 1.5, 1.5)

        hold = index.data(ROLE_HOLD)
        if hold and hold[0]:
            x0 = r.left() + 29.5
            top = r.center().y() if hold[1] else option.rect.top()
            bot = r.center().y() if hold[2] else option.rect.bottom() + 1
            p.setPen(QPen(QColor(0, 229, 255, 90), 2))
            p.drawLine(QPointF(x0, top), QPointF(x0, bot))
            for flag in (hold[1], hold[2]):
                if flag:
                    p.drawLine(QPointF(x0, r.center().y()), QPointF(x0 + 4, r.center().y()))

        f = QFont("Arial")
        if e.get("type") == "delay":
            icon_r = QRectF(r.left() + 40, r.center().y() - 6.5, 13, 13)
            icons.paint_icon(p, "clock", icon_r, "#5f696f" if not selected else "#7fdfee")
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor("#7d878d") if not selected else QColor("#bdf6ff"))
            text = tr("пауза {ms}", ms=fmt_ms(delay_ms(e)))
            text_r = QRectF(icon_r.right() + 7, r.top(), r.width(), r.height())
            p.drawText(text_r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            if hover and not live:
                tw = QFontMetrics(f).horizontalAdvance(text)
                f2 = QFont("Arial")
                f2.setPixelSize(11)
                p.setFont(f2)
                p.setPen(QColor("#4c555a"))
                p.drawText(QRectF(text_r.left() + tw + 12, r.top(), r.width(), r.height()),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, tr("подвійний клік — змінити"))
            p.restore()
            return

        if num:
            f.setPixelSize(11)
            p.setFont(f)
            p.setPen(QColor("#596267"))
            p.drawText(QRectF(r.left(), r.top(), 21, r.height()),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(num))
        icon, verb, keys, detail = step_parts(e)
        icons.paint_icon(p, icon, QRectF(r.left() + 38, r.center().y() - 8, 16, 16),
                         ACCENT if selected else "#9aa4aa")
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor("#d7dde0"))
        x = r.left() + 64
        vw = QFontMetrics(f).horizontalAdvance(verb)
        p.drawText(QRectF(x, r.top(), vw + 2, r.height()), Qt.AlignmentFlag.AlignVCenter, verb)
        x += vw + 10
        if keys:
            ch = 24.0
            y = r.center().y() - ch / 2
            fk = QFont("Arial")
            fk.setBold(True)
            fk.setPixelSize(12)
            fm = QFontMetrics(fk)
            for i, k in enumerate(keys):
                if i:
                    p.setPen(QColor("#5f686e"))
                    p.setFont(f)
                    p.drawText(QRectF(x, r.top(), 14, r.height()), Qt.AlignmentFlag.AlignCenter, "+")
                    x += 14
                lab = key_label(k, chip=True)
                w = max(ch * 1.15, fm.horizontalAdvance(lab) + 18)
                if x + w > r.right() - 6:
                    break
                paint_keycap(p, QRectF(x, y, w, ch), lab, "normal", key_kind(k), font_px=12, radius=5)
                x += w
        elif detail:
            fd = QFont("Arial")
            fd.setPixelSize(13)
            p.setFont(fd)
            p.setPen(QColor("#f2f2f2") if e.get("type") == "text" else QColor("#aeb7bc"))
            avail = int(r.right() - x - 8)
            p.drawText(QRectF(x, r.top(), avail, r.height()), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetrics(fd).elidedText(detail, Qt.TextElideMode.ElideRight, max(10, avail)))
        p.restore()

    # ------------------------------------------------- редагування паузи прямо в рядку
    def createEditor(self, parent, option, index):
        e = index.data(ROLE_EVENT) or {}
        if e.get("type") != "delay":
            return None
        sb = QSpinBox(parent)
        sb.setRange(1, 600000)
        sb.setSingleStep(10)
        sb.setSuffix(tr(" мс"))
        sb.setStyleSheet(f"QSpinBox {{ background: #0f0f0f; border: 1px solid {ACCENT}; border-radius: 5px;"
                         " color: #fff; font-size: 12px; padding: 0 4px; }"
                         " QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: none; }")
        return sb

    def updateEditorGeometry(self, editor, option, index):
        r = option.rect
        editor.setGeometry(QRect(r.left() + 38, r.top() + 1, 120, r.height() - 2))

    def setEditorData(self, editor, index):
        e = index.data(ROLE_EVENT) or {}
        editor.setValue(int(round(delay_ms(e))))
        editor.selectAll()

    def setModelData(self, editor, model, index):
        editor.interpretText()
        row = index.data(ROLE_INDEX)
        QTimer.singleShot(0, lambda r=row, v=editor.value(): self.panel.set_pause(r, v))


class StepList(QListWidget):
    """Список кроків: перетягування мишею, кілька виділених, клавіші Delete/Ctrl+↑↓."""
    reordered = Signal(list)          # новий порядок старих індексів
    deletePressed = Signal()
    enterPressed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("stepList")
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setMouseTracking(True)
        self.setUniformItemSizes(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.model().rowsMoved.connect(lambda *a: QTimer.singleShot(0, self._emit_order))
        self._order_pending = False
        self.empty_widget = None

    def _emit_order(self):
        order = [self.item(i).data(ROLE_INDEX) for i in range(self.count())]
        if order != sorted(order):
            self.reordered.emit(order)

    def dropEvent(self, event):
        super().dropEvent(event)
        QTimer.singleShot(0, self._emit_order)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.state() != QAbstractItemView.State.EditingState:
            self.deletePressed.emit()
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2) and \
                self.state() != QAbstractItemView.State.EditingState:
            self.enterPressed.emit()
            return
        super().keyPressEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.empty_widget is not None:
            self.empty_widget.setGeometry(self.viewport().rect())


class ElidedLabel(QLabel):
    """Підпис, що обрізається «…», коли не вміщується (а не розсуває сусідів)."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setToolTip(text)
        super().setText(text)

    def setText(self, text):
        self._full = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        super().setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(10, self.width())))


# =================================================================== плаваюча панель запису
class RecordingBar(QWidget):
    """Маленька панель поверх усіх вікон, поки йде запис: таймер, лічильник і «Зупинити»."""
    stopClicked = Signal()

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        box = QFrame(self)
        box.setObjectName("recBar")
        box.setStyleSheet(f"QFrame#recBar {{ background: #141414; border: 1px solid {BTN_DANGER}; border-radius: 12px; }}"
                          "QLabel { background: transparent; border: none; color: #f0f0f0; font-size: 13px; }"
                          f"QPushButton {{ background: {BTN_DANGER}; color: white; border: none; border-radius: 7px;"
                          " padding: 0 14px; font-size: 12px; font-weight: bold; }"
                          "QPushButton:hover { background: #ff5c85; }")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)
        lay = QHBoxLayout(box)
        lay.setContentsMargins(14, 8, 8, 8)
        lay.setSpacing(12)
        self.dot = StatusDot(BTN_DANGER, 10)
        lay.addWidget(self.dot)
        self.lbl = QLabel(tr("Запис"))
        lay.addWidget(self.lbl)
        self.btn = QPushButton(tr("Зупинити"))
        self.btn.setIcon(icons.icon("stop", "#ffffff"))
        self.btn.setFixedHeight(30)
        self.btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn.clicked.connect(self.stopClicked.emit)
        lay.addWidget(self.btn)
        self._blink = QTimer(self)
        self._blink.setInterval(600)
        self._blink.timeout.connect(self.dot.toggle)

    def show_text(self, text, blink=True):
        self.lbl.setText(text)
        self.adjustSize()
        scr = QApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.move(g.center().x() - self.width() // 2, g.top() + 18)
        if blink and not self._blink.isActive():
            self._blink.start()
        if not blink:
            self._blink.stop()
            self.dot.set_on(True)
        if not self.isVisible():
            self.show()

    def hide_bar(self):
        self._blink.stop()
        self.hide()


# =================================================================== редактор
class MacroEditorPanel(QFrame):
    """Сторінка редагування макросу (поверх макета у правій частині вікна)."""
    closed = Signal(str, bool)       # назва, закрито кнопкою «Готово»
    _stop_sig = Signal(bool)
    _esc_sig = Signal()
    _play_done = Signal()

    COMPACT_W = 700

    def __init__(self, main_app, parent=None):
        super().__init__(parent)
        self.main_app = main_app
        self.setObjectName("macroEditor")
        self.setStyleSheet(EDITOR_QSS)
        self.setAutoFillBackground(True)
        self.name = None
        self.data = {"mode": "One Shot", "cycle_delay": 100, "events": []}
        self._undo, self._redo = [], []
        self.is_recording = False
        self._raw = []
        self._raw_lock = threading.Lock()
        self._live_events = []
        self._live_at = 0
        self._play_stop = None
        self._compact = None

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 18)
        root.setSpacing(12)

        # ---------------- заголовок
        head = QHBoxLayout()
        head.setSpacing(8)
        self.btn_back = _btn(tr("Готово"), "edBack", "arrow-left", "#e6e6e6", h=36,
                             tip=tr("Закрити редактор — усі зміни вже збережено"))
        self.btn_back.clicked.connect(lambda: self.close_editor(done=True))
        head.addWidget(self.btn_back)
        head.addSpacing(4)
        self.inp_name = QLineEdit()
        self.inp_name.setObjectName("edName")
        self.inp_name.setMaxLength(40)
        self.inp_name.setToolTip(tr("Назва макросу — клацніть, щоб змінити"))
        self.inp_name.editingFinished.connect(self._rename_from_field)
        head.addWidget(self.inp_name, stretch=1)
        self.btn_undo = _btn("", "edIcon", "undo", ICON_COLOR, h=34, tip=tr("Скасувати зміну (Ctrl+Z)"))
        self.btn_redo = _btn("", "edIcon", "redo", ICON_COLOR, h=34, tip=tr("Повернути зміну (Ctrl+Y)"))
        self.btn_more = _btn("", "edIcon", "more", ICON_COLOR, h=34, tip=tr("Інші дії з макросом"))
        for b in (self.btn_undo, self.btn_redo, self.btn_more):
            b.setFixedWidth(36)
            head.addWidget(b)
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo.clicked.connect(self.redo)
        self.btn_more.clicked.connect(self._show_more_menu)
        root.addLayout(head)

        # ---------------- режим
        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        cap = QLabel(tr("Як спрацьовує:"))
        cap.setObjectName("edCaption")
        mode_row.addWidget(cap)
        seg = QFrame()
        seg.setObjectName("segBox")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        self.mode_group = QButtonGroup(self)
        self.mode_btns = {}
        for i, m in enumerate(MODE_KEYS):
            b = _btn(tr(MODE_SHORT[m]), "segBtn", h=30, tip=tr(MODE_HELP[m]))
            b.setCheckable(True)
            self.mode_group.addButton(b, i)
            sl.addWidget(b)
            self.mode_btns[m] = b
        self.mode_group.idClicked.connect(lambda i: self.set_mode(MODE_KEYS[i]))
        mode_row.addWidget(seg)
        mode_row.addStretch()
        root.addLayout(mode_row)

        help_row = QHBoxLayout()
        help_row.setSpacing(8)
        self.lbl_mode_help = QLabel()
        self.lbl_mode_help.setObjectName("edMuted")
        self.lbl_mode_help.setWordWrap(True)
        help_row.addWidget(self.lbl_mode_help, stretch=1)
        self.cycle_box = QWidget()
        cb = QHBoxLayout(self.cycle_box)
        cb.setContentsMargins(0, 0, 0, 0)
        cb.setSpacing(6)
        lc = QLabel(tr("Пауза між колами"))
        lc.setObjectName("edMuted")
        cb.addWidget(lc)
        self.spin_cycle = QSpinBox()
        self.spin_cycle.setRange(1, 60000)
        self.spin_cycle.setSingleStep(10)
        self.spin_cycle.setSuffix(tr(" мс"))
        self.spin_cycle.setFixedSize(92, 28)
        self.spin_cycle.setToolTip(tr("Скільки чекати після останнього кроку, перш ніж почати макрос знову"))
        self.spin_cycle.editingFinished.connect(self._cycle_edited)
        cb.addWidget(self.spin_cycle)
        help_row.addWidget(self.cycle_box)
        root.addLayout(help_row)

        # ---------------- інструменти
        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.btn_rec = _btn(tr("Записати"), "recBtn", "record", ICON_DANGER, h=36,
                            tip=tr("Записати дії: натискайте клавіші й кнопки миші — кроки з'являться в списку. "
                                "Esc — зупинити"))
        self.btn_rec.clicked.connect(self.toggle_recording)
        tools.addWidget(self.btn_rec)
        self.btn_rec_opts = _btn("", "recOpts", "chevron-down", "#ff6b8e", h=36, tip=tr("Налаштування запису"))
        self.btn_rec_opts.setFixedWidth(28)
        self.btn_rec_opts.clicked.connect(self._show_rec_menu)
        tools.addWidget(self.btn_rec_opts)
        sep = QFrame()
        sep.setFixedSize(1, 24)
        sep.setStyleSheet("background: #262626;")
        tools.addSpacing(6)
        tools.addWidget(sep)
        tools.addSpacing(6)
        self.btn_add_keys = _btn(tr("Клавіші"), "edTool", "keyboard", h=36,
                                 tip=tr("Додати натискання клавіші чи комбінації (напр. Ctrl+C)"))
        self.btn_add_text = _btn(tr("Текст"), "edTool", "type", h=36, tip=tr("Додати введення тексту"))
        self.btn_add_pause = _btn(tr("Пауза"), "edTool", "clock", h=36, tip=tr("Додати паузу між кроками"))
        self.btn_add_mouse = _btn(tr("Миша"), "edTool", "mouse", h=36,
                                  tip=tr("Клік кнопкою миші, прокрутка коліщатком або курсор у точку"))
        self.btn_add_keys.clicked.connect(self.add_keys_step)
        self.btn_add_text.clicked.connect(self.add_text_step)
        self.btn_add_pause.clicked.connect(self._show_pause_menu)
        self.btn_add_mouse.clicked.connect(self._show_mouse_menu)
        self.add_btns = (self.btn_add_keys, self.btn_add_text, self.btn_add_pause, self.btn_add_mouse)
        for b in self.add_btns:
            tools.addWidget(b)
        tools.addStretch()
        self.btn_test = _btn(tr("Перевірити"), "edTool", "play", ACCENT, h=36,
                             tip=tr("Виконати макрос один раз через 3 секунди — встигніть перейти у потрібне вікно"))
        self.btn_test.clicked.connect(self.toggle_test_run)
        tools.addWidget(self.btn_test)
        root.addLayout(tools)

        # ---------------- банер запису
        self.rec_banner = QFrame()
        self.rec_banner.setObjectName("recBanner")
        rb = QHBoxLayout(self.rec_banner)
        rb.setContentsMargins(12, 7, 12, 7)
        rb.setSpacing(9)
        rb.addWidget(StatusDot(BTN_DANGER, 9))
        self.lbl_rec = QLabel()
        self.lbl_rec.setObjectName("recText")
        self.lbl_rec.setWordWrap(True)
        rb.addWidget(self.lbl_rec, stretch=1)
        self.rec_banner.hide()
        root.addWidget(self.rec_banner)

        # ---------------- кроки
        self.list = StepList()
        self.delegate = StepDelegate(self)
        self.list.setItemDelegate(self.delegate)
        self.list.reordered.connect(self._on_reordered)
        self.list.deletePressed.connect(self.delete_selected)
        self.list.enterPressed.connect(self.edit_current)
        self.list.doubleClicked.connect(lambda idx: self.edit_row(idx.row()))
        self.list.customContextMenuRequested.connect(self._show_step_menu)
        self.list.itemSelectionChanged.connect(self._update_buttons)
        self._build_empty_state()
        root.addWidget(self.list, stretch=1)

        foot = QHBoxLayout()
        foot.setSpacing(10)
        self.lbl_count = QLabel()
        self.lbl_count.setObjectName("edMuted")
        foot.addWidget(self.lbl_count)
        self.lbl_hint = ElidedLabel(tr("Перетягуйте кроки мишею · подвійний клік — змінити · Del — видалити · "
                                    "правий клік — ще"))
        self.lbl_hint.setObjectName("edHint")
        foot.addWidget(self.lbl_hint, stretch=1)
        self.lbl_status = QLabel()
        self.lbl_status.setObjectName("statusOk")
        foot.addWidget(self.lbl_status)
        root.addLayout(foot)

        # ---------------- гарячі клавіші редактора
        ctx = Qt.ShortcutContext.WidgetWithChildrenShortcut
        for seq, fn in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo),
                        ("Ctrl+D", self.duplicate_selected), ("Ctrl+Up", lambda: self.move_selected(-1)),
                        ("Ctrl+Down", lambda: self.move_selected(1))):
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(fn)
            sc.setContext(ctx)
        sc = QShortcut(QKeySequence("Escape"), self)
        sc.activated.connect(self._on_escape)
        sc.setContext(ctx)

        # ---------------- запис / перевірка
        self._stop_sig.connect(self.stop_recording)
        self._esc_sig.connect(self._cancel_countdown)
        self._play_done.connect(self._on_play_done)
        self.rec_bar = None
        self._rec_timer = QTimer(self)
        self._rec_timer.setInterval(120)
        self._rec_timer.timeout.connect(self._rec_tick)
        self._countdown = 0
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._countdown_tick)
        self._countdown_action = None
        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.setInterval(900)
        self._sync_timer.timeout.connect(self._sync_board)

        self.anim = QVariantAnimation(self)
        self.anim.setDuration(170)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._anim_step)
        self.anim.finished.connect(self._anim_done)
        self.hide()

    # ================================================================ відкриття / закриття
    def is_open(self):
        return self.isVisible() and self.name is not None

    def open(self, name):
        if self.is_recording:
            self.stop_recording(True)
        self.name = name
        self.data = load_macro(self.main_app.config.get("MACROS", {}).get(name, "{}"))
        self._undo, self._redo = [], []
        self.inp_name.setText(name)
        self._refresh_mode()
        self.render()
        if not self.isVisible():
            self.show()
            self.raise_()
            self._effect = QGraphicsOpacityEffect(self)
            self._effect.setOpacity(0.0)
            self.setGraphicsEffect(self._effect)
            self.anim.stop()
            self.anim.setStartValue(0.0)
            self.anim.setEndValue(1.0)
            self.anim.start()
        self.raise_()
        self.list.setFocus()

    def _anim_step(self, v):
        eff = self.graphicsEffect()
        if eff is not None:
            eff.setOpacity(float(v))

    def _anim_done(self):
        self.setGraphicsEffect(None)

    def close_editor(self, done=False):
        if self.is_recording:
            self.stop_recording(True)
        self._stop_test()
        self._cancel_countdown()
        if self.rec_bar is not None:
            self.rec_bar.hide_bar()
        self._rename_from_field()
        if self._sync_timer.isActive():
            self._sync_timer.stop()
            self._sync_board()
        was = self.isVisible()
        name = self.name or ""
        self.hide()
        self.name = None
        if was:
            self.closed.emit(name, bool(done))

    def _on_escape(self):
        if self.is_recording:
            self.stop_recording(True)
        elif self._countdown_timer.isActive():
            self._cancel_countdown()
        elif self.list.state() == QAbstractItemView.State.EditingState:
            return
        elif self.inp_name.hasFocus():
            self.inp_name.setText(self.name or "")
            self.list.setFocus()
        else:
            self.close_editor(done=True)

    # ================================================================ збереження
    def _snapshot(self):
        return json.dumps(self.data, ensure_ascii=False, sort_keys=True)

    def _save(self):
        if self.name is None:
            return
        self.main_app.config.setdefault("MACROS", {})[self.name] = dump_macro(self.data)
        self.main_app.save_config()
        if hasattr(self.main_app, "update_macros_list"):
            self.main_app.update_macros_list()
        if self.main_app.count_assignments(f"MACRO:{self.name}"):
            self._sync_timer.start()

    def _sync_board(self):
        try:
            self.main_app.sync_hardware_bindings(save_eeprom=True)
        except Exception:
            pass

    def commit(self, new_events=None, select=None, mode=None, cycle=None):
        """Будь-яка зміна макросу: знімок для «Скасувати», збереження, оновлення списку."""
        before = self._snapshot()
        if new_events is not None:
            self.data["events"] = new_events
        if mode is not None:
            self.data["mode"] = mode
        if cycle is not None:
            self.data["cycle_delay"] = int(cycle)
        if self._snapshot() == before:
            return
        self._undo.append(before)
        del self._undo[:-100]
        self._redo.clear()
        self._save()
        self._refresh_mode()
        self.render(select)

    def undo(self):
        if not self._undo or self.is_recording:
            return
        self._redo.append(self._snapshot())
        self.data = json.loads(self._undo.pop())
        self._save()
        self._refresh_mode()
        self.render()

    def redo(self):
        if not self._redo or self.is_recording:
            return
        self._undo.append(self._snapshot())
        self.data = json.loads(self._redo.pop())
        self._save()
        self._refresh_mode()
        self.render()

    # ================================================================ назва
    def _rename_from_field(self):
        if self.name is None:
            return
        new = self.inp_name.text().strip()
        if new == self.name:
            return
        ok, msg = self.main_app.rename_macro(self.name, new)
        if ok:
            self.name = new
        else:
            self.inp_name.setText(self.name)
            if msg and hasattr(self.main_app, "tooltip"):
                self.main_app.tooltip.show_for(self.inp_name, msg, "bottom")
                QTimer.singleShot(2600, self.main_app.tooltip.hide_tip)

    # ================================================================ режим
    def set_mode(self, mode):
        if mode in MODE_KEYS:
            self.commit(mode=mode)

    def _cycle_edited(self):
        self.commit(cycle=self.spin_cycle.value())

    def _refresh_mode(self):
        m = self.data.get("mode", "One Shot")
        self.mode_btns[m].setChecked(True)
        self.lbl_mode_help.setText(tr(MODE_HELP[m]))
        self.cycle_box.setVisible(m != "One Shot")
        self.spin_cycle.blockSignals(True)
        self.spin_cycle.setValue(int(self.data.get("cycle_delay", 100)))
        self.spin_cycle.blockSignals(False)

    # ================================================================ показ кроків
    def _build_empty_state(self):
        w = QWidget(self.list.viewport())
        w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(30, 20, 30, 20)
        lay.addStretch()
        ic = QLabel()
        ic.setPixmap(icons.pixmap("sparkles", 34, "#3c4549"))
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ic)
        t = QLabel(tr("Макрос поки порожній"))
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet("color: #c9d0d4; font-size: 15px; font-weight: bold;")
        lay.addWidget(t)
        s = QLabel(tr("Натисніть «Записати» й виконайте дії на клавіатурі та миші — кроки з'являться тут.\n"
                   "Або додавайте кроки по одному кнопками «Клавіші», «Текст», «Пауза», «Миша»."))
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setWordWrap(True)
        s.setStyleSheet("color: #6c757a; font-size: 12px;")
        lay.addWidget(s)
        lay.addStretch()
        self.list.empty_widget = w

    def _display_events(self):
        """Кроки для показу: під час запису — з уже записаними (ще не збереженими) у місці вставки."""
        ev = list(self.data["events"])
        if self.is_recording and self._live_events:
            ev[self._live_at:self._live_at] = self._live_events
        return ev

    def render(self, select=None):
        sel_rows = select
        if sel_rows is None:
            sel_rows = sorted(i.row() for i in self.list.selectedIndexes())
        vbar = self.list.verticalScrollBar().value()
        self.list.blockSignals(True)
        self.list.clear()
        live = set()
        if self.is_recording and self._live_events:
            live = set(range(self._live_at, self._live_at + len(self._live_events)))
        num = 0
        shown = self._display_events()
        spans = hold_spans(shown)
        for i, e in enumerate(shown):
            it = QListWidgetItem()
            it.setData(ROLE_EVENT, e)
            it.setData(ROLE_INDEX, i)
            if e.get("type") != "delay":
                num += 1
                it.setData(ROLE_NUM, num)
            it.setData(ROLE_LIVE, i in live)
            it.setData(ROLE_HOLD, spans[i])
            it.setToolTip("")
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled
            if e.get("type") == "delay":
                flags |= Qt.ItemFlag.ItemIsEditable
            it.setFlags(flags)
            self.list.addItem(it)
        self.list.blockSignals(False)
        n = self.list.count()
        for r in sel_rows or []:
            if 0 <= r < n:
                self.list.item(r).setSelected(True)
        if sel_rows:
            last = max(r for r in sel_rows) if sel_rows else None
            if last is not None and 0 <= last < n:
                self.list.setCurrentRow(last, QItemSelectionModel.SelectionFlag.NoUpdate)
                self.list.scrollToItem(self.list.item(last))
        else:
            self.list.verticalScrollBar().setValue(vbar)
        if self.is_recording and live:
            self.list.scrollToItem(self.list.item(max(live)))
        self.list.empty_widget.setVisible(n == 0)
        self.list.empty_widget.setGeometry(self.list.viewport().rect())
        self._update_footer()
        self._update_buttons()

    def _update_footer(self):
        ev = self._display_events()
        n = action_count(ev)
        ms = total_ms(ev)
        self.lbl_count.setText(plural_steps(n) + (f" · ≈ {fmt_ms(ms)}" if ms else "") if n else tr("Кроків ще немає"))
        self.lbl_hint.setVisible(n > 0)
        issue = board_issue(self.data)
        if not n:
            self.lbl_status.setText("")
            self.lbl_status.setToolTip("")
        elif issue is None:
            self.lbl_status.setObjectName("statusOk")
            self.lbl_status.setText(tr("✓ Працює і без програми"))
            self.lbl_status.setToolTip(tr("Якщо макрос призначено на кнопку, плата виконає його сама — "
                                       "навіть коли програму закрито або комп'ютер інший."))
        else:
            self.lbl_status.setObjectName("statusPc")
            self.lbl_status.setText(tr("Лише з програмою"))
            self.lbl_status.setToolTip(tr("Плата не може виконати це сама: {issue}.\n"
                                       "Макрос спрацює, поки програма запущена на цьому комп'ютері.", issue=issue))
        self.lbl_status.style().unpolish(self.lbl_status)
        self.lbl_status.style().polish(self.lbl_status)

    def _update_buttons(self):
        busy = self.is_recording or self._countdown_timer.isActive()
        playing = self._play_stop is not None
        for b in self.add_btns:
            b.setEnabled(not busy and not playing)
        self.btn_undo.setEnabled(bool(self._undo) and not busy)
        self.btn_redo.setEnabled(bool(self._redo) and not busy)
        self.btn_more.setEnabled(not busy)
        self.btn_rec_opts.setEnabled(not busy and not playing)
        self.btn_rec.setEnabled(not playing)
        self.btn_test.setEnabled(not self.is_recording and (playing or action_count(self.data["events"]) > 0))
        self.inp_name.setEnabled(not busy)
        for b in self.mode_btns.values():
            b.setEnabled(not busy)

    # ================================================================ вибір / вставка
    def selected_rows(self):
        return sorted(i.row() for i in self.list.selectedIndexes())

    def insert_pos(self):
        rows = self.selected_rows()
        return (rows[-1] + 1) if rows else len(self.data["events"])

    def insert_events(self, new, at=None):
        if not new:
            return
        at = self.insert_pos() if at is None else at
        ev = list(self.data["events"])
        ev[at:at] = [dict(e) for e in new]
        self.commit(ev, select=list(range(at, at + len(new))))

    # ================================================================ додавання кроків
    def _key_dialog(self, *args, **kw):
        dlg = KeyStepDialog(self, *args, **kw)
        dlg.kbd.bubble = getattr(self.main_app, "tooltip", None)
        return dlg

    def add_keys_step(self):
        dlg = self._key_dialog()
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_event():
            self.insert_events([dlg.result_event()])

    def add_text_step(self):
        dlg = TextStepDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.text():
            self.insert_events([{"type": "text", "val": dlg.text()}])

    def add_pause(self, ms):
        self.insert_events([make_delay(ms)])

    def add_mouse(self, kid):
        self.insert_events([{"type": "tap", "val": kid}])

    def add_move_step(self):
        x, y = cursor_pos()
        dlg = MoveStepDialog(self, x, y)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.insert_events([dlg.result_event()])

    def _menu(self):
        m = QMenu(self)
        return m

    def _show_pause_menu(self):
        m = self._menu()
        for ms in PAUSE_PRESETS:
            m.addAction(fmt_ms(ms), lambda v=ms: self.add_pause(v))
        m.addSeparator()
        m.addAction(tr("Інша…"), self._ask_pause)
        m.exec(self.btn_add_pause.mapToGlobal(QPoint(0, self.btn_add_pause.height() + 4)))

    def _ask_pause(self):
        v, ok = QInputDialog.getInt(self, tr("Пауза"), tr("Тривалість паузи, мс:"), 300, 1, 600000, 10)
        if ok:
            self.add_pause(v)

    def _show_mouse_menu(self):
        m = self._menu()
        for kid, text in (("mouse_left", tr("Клік лівою кнопкою")), ("mouse_right", tr("Клік правою кнопкою")),
                          ("mouse_middle", tr("Клік середньою (коліщатком)")), ("mouse_x1", tr("Бокова «Назад»")),
                          ("mouse_x2", tr("Бокова «Вперед»"))):
            m.addAction(icons.icon("mouse", ICON_MUTED), text, lambda k=kid: self.add_mouse(k))
        m.addSeparator()
        m.addAction(tr("Прокрутити вгору"), lambda: self.add_mouse("mouse_wheel_up"))
        m.addAction(tr("Прокрутити вниз"), lambda: self.add_mouse("mouse_wheel_down"))
        m.addSeparator()
        m.addAction(icons.icon("cursor", ICON_MUTED), tr("Перемістити курсор у точку…"), self.add_move_step)
        m.exec(self.btn_add_mouse.mapToGlobal(QPoint(0, self.btn_add_mouse.height() + 4)))

    # ================================================================ зміна кроків
    def edit_current(self):
        rows = self.selected_rows()
        if rows:
            self.edit_row(rows[-1])

    def edit_row(self, row):
        if self.is_recording or not (0 <= row < len(self.data["events"])):
            return
        e = self.data["events"][row]
        t = e.get("type")
        new = None
        if t == "delay":
            self.list.editItem(self.list.item(row))
            return
        if t in ("tap", "press", "release", "hotkey"):
            keys = combo_keys(e.get("val", "")) if t == "hotkey" else [e.get("val", "")]
            dlg = self._key_dialog(keys, t if t != "hotkey" else "tap", editing=True)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                new = dlg.result_event()
        elif t == "text":
            dlg = TextStepDialog(self, e.get("val", ""), editing=True)
            if dlg.exec() == QDialog.DialogCode.Accepted and dlg.text():
                new = {"type": "text", "val": dlg.text()}
        elif t == "move":
            dlg = MoveStepDialog(self, e.get("x", 0), e.get("y", 0), editing=True)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                new = dlg.result_event()
        if new:
            ev = list(self.data["events"])
            ev[row] = new
            self.commit(ev, select=[row])

    def set_pause(self, row, ms):
        if row is None or not (0 <= row < len(self.data["events"])):
            return
        ev = list(self.data["events"])
        if ev[row].get("type") != "delay":
            return
        ev[row] = make_delay(ms)
        self.commit(ev, select=[row])

    def set_step_kind(self, row, kind):
        ev = list(self.data["events"])
        e = ev[row]
        if e.get("type") in ("tap", "press", "release") and kind in ("tap", "press", "release"):
            ev[row] = {"type": kind, "val": e.get("val")}
            self.commit(ev, select=[row])

    def delete_selected(self):
        rows = self.selected_rows()
        if not rows or self.is_recording:
            return
        ev = [e for i, e in enumerate(self.data["events"]) if i not in set(rows)]
        nxt = min(rows[0], len(ev) - 1)
        self.commit(ev, select=[nxt] if nxt >= 0 else [])

    def duplicate_selected(self):
        rows = self.selected_rows()
        if not rows or self.is_recording:
            return
        ev = list(self.data["events"])
        block = [copy.deepcopy(ev[r]) for r in rows]
        at = rows[-1] + 1
        ev[at:at] = block
        self.commit(ev, select=list(range(at, at + len(block))))

    def move_selected(self, delta):
        rows = self.selected_rows()
        if not rows or self.is_recording:
            return
        ev = list(self.data["events"])
        lo, hi = rows[0], rows[-1]
        if rows != list(range(lo, hi + 1)):
            return
        if delta < 0 and lo == 0 or delta > 0 and hi >= len(ev) - 1:
            return
        block = ev[lo:hi + 1]
        del ev[lo:hi + 1]
        at = lo + delta
        ev[at:at] = block
        self.commit(ev, select=list(range(at, at + len(block))))

    def _on_reordered(self, order):
        if self.is_recording:
            self.render()
            return
        old = self.data["events"]
        if sorted(order) != list(range(len(old))):
            self.render()
            return
        ev = [old[i] for i in order]
        moved = set(self.selected_rows())
        self.commit(ev, select=sorted(moved))

    def remove_all_pauses(self):
        self.commit([e for e in self.data["events"] if e.get("type") != "delay"])

    def set_all_pauses(self, ms):
        self.commit([make_delay(ms) if e.get("type") == "delay" else e for e in self.data["events"]])

    def _ask_all_pauses(self):
        v, ok = QInputDialog.getInt(self, tr("Усі паузи"), tr("Зробити всі паузи такими, мс:"), 100, 1, 600000, 10)
        if ok:
            self.set_all_pauses(v)

    def clear_steps(self):
        if self.data["events"] and self.main_app.confirm(tr("Очистити макрос"), tr("Прибрати всі кроки макросу?\n\n"
                                                         "Це можна скасувати (Ctrl+Z).")):
            self.commit([])

    # ================================================================ меню
    def _show_step_menu(self, pos):
        if self.is_recording:
            return
        item = self.list.itemAt(pos)
        m = self._menu()
        if item is not None:
            row = self.list.row(item)
            if not item.isSelected():
                self.list.clearSelection()
                item.setSelected(True)
            e = self.data["events"][row]
            m.addAction(tr("Змінити…"), lambda r=row: self.edit_row(r))
            if e.get("type") in ("tap", "press", "release"):
                for kind, text in (("tap", tr("Натиснути (і відпустити)")), ("press", tr("Затиснути")),
                                   ("release", tr("Відпустити"))):
                    a = m.addAction(text, lambda r=row, k=kind: self.set_step_kind(r, k))
                    a.setCheckable(True)
                    a.setChecked(e.get("type") == kind)
            m.addSeparator()
            m.addAction(tr("Додати паузу після"), lambda: self.add_pause(100))
            m.addAction(tr("Дублювати\tCtrl+D"), self.duplicate_selected)
            m.addAction(tr("Вище\tCtrl+↑"), lambda: self.move_selected(-1))
            m.addAction(tr("Нижче\tCtrl+↓"), lambda: self.move_selected(1))
            m.addSeparator()
            m.addAction(icons.icon("trash", ICON_DANGER), tr("Видалити\tDel"), self.delete_selected)
        else:
            m.addAction(icons.icon("keyboard", ICON_MUTED), tr("Додати клавіші…"), self.add_keys_step)
            m.addAction(icons.icon("type", ICON_MUTED), tr("Додати текст…"), self.add_text_step)
            m.addAction(icons.icon("clock", ICON_MUTED), tr("Додати паузу 100 мс"), lambda: self.add_pause(100))
        m.exec(self.list.viewport().mapToGlobal(pos))

    def _show_more_menu(self):
        m = self._menu()
        has_pauses = any(e.get("type") == "delay" for e in self.data["events"])
        a = m.addAction(icons.icon("clock", ICON_MUTED), tr("Усі паузи однакові…"), self._ask_all_pauses)
        a.setEnabled(has_pauses)
        a = m.addAction(tr("Прибрати всі паузи"), self.remove_all_pauses)
        a.setEnabled(has_pauses)
        m.addSeparator()
        m.addAction(icons.icon("copy", ICON_MUTED), tr("Дублювати макрос"),
                    lambda: self.main_app.duplicate_macro(self.name))
        a = m.addAction(icons.icon("eraser", ICON_MUTED), tr("Очистити всі кроки"), self.clear_steps)
        a.setEnabled(bool(self.data["events"]))
        m.addSeparator()
        m.addAction(icons.icon("trash", ICON_DANGER), tr("Видалити макрос"),
                    lambda: self.main_app.ask_delete_macro(f"MACRO:{self.name}"))
        m.exec(self.btn_more.mapToGlobal(QPoint(self.btn_more.width() - 220, self.btn_more.height() + 4)))

    # ================================================================ налаштування запису
    def rec_options(self):
        opts = dict(REC_DEFAULTS)
        saved = self.main_app.config.get("macro_rec")
        if isinstance(saved, dict):
            opts.update({k: bool(v) for k, v in saved.items() if k in REC_DEFAULTS})
        return opts

    def set_rec_option(self, key, value):
        opts = self.rec_options()
        opts[key] = bool(value)
        self.main_app.config["macro_rec"] = opts
        self.main_app.save_config()

    def _show_rec_menu(self):
        m = self._menu()
        opts = self.rec_options()
        for key, text in (("countdown", tr("Відлік 3 с перед записом")),
                          ("delays", tr("Зберігати паузи між діями")),
                          ("mouse_buttons", tr("Записувати кнопки й коліщатко миші")),
                          ("mouse_move", tr("Записувати рух курсора"))):
            a = m.addAction(text)
            a.setCheckable(True)
            a.setChecked(opts[key])
            a.toggled.connect(lambda v, k=key: self.set_rec_option(k, v))
        m.exec(self.btn_rec_opts.mapToGlobal(QPoint(0, self.btn_rec_opts.height() + 4)))

    # ================================================================ запис
    def toggle_recording(self):
        if self._countdown_timer.isActive():
            self._cancel_countdown()
        elif self.is_recording:
            self.stop_recording(False)
        else:
            if self.rec_options()["countdown"]:
                self._start_countdown("rec")
            else:
                self.start_recording()

    def _bar(self):
        if self.rec_bar is None:
            self.rec_bar = RecordingBar()
            self.rec_bar.stopClicked.connect(self._bar_stop)
        return self.rec_bar

    def _bar_stop(self):
        if self._countdown_timer.isActive():
            self._cancel_countdown()
        elif self.is_recording:
            self.stop_recording(False)
        elif self._play_stop is not None:
            self._stop_test()

    def _start_countdown(self, action):
        self._countdown_action = action
        self._countdown = 3
        self._countdown_timer.start()
        self._watch_esc(True)
        self._show_countdown()
        self._style_rec_btn(countdown=(action == "rec"))
        self._update_buttons()

    def _show_countdown(self):
        n = self._countdown
        if self._countdown_action == "rec":
            banner = tr("Запис почнеться через {n} с — перейдіть у потрібне вікно.  Esc — скасувати", n=n)
            bar = tr("Запис через {n}…", n=n)
        else:
            banner = tr("Макрос виконається через {n} с — перейдіть у потрібне вікно.  Esc — скасувати", n=n)
            bar = tr("Виконання через {n}…", n=n)
        self._set_banner(banner)
        self._bar().show_text(bar, blink=False)

    def _watch_esc(self, on):
        """Esc під час відліку скасовує його і тоді, коли активне вже інше вікно."""
        if on == getattr(self, "_esc_watched", False):
            return
        self._esc_watched = on
        try:
            import keyboard
            (keyboard.hook if on else keyboard.unhook)(self._esc_hook)
        except Exception:
            pass

    def _esc_hook(self, event):
        try:
            import keyboard
            if event.event_type == keyboard.KEY_DOWN and canon_key(event.name) == "esc":
                self._esc_sig.emit()
        except Exception:
            pass

    def _countdown_tick(self):
        self._countdown -= 1
        if self._countdown > 0:
            self._show_countdown()
            return
        self._countdown_timer.stop()
        self._watch_esc(False)
        if self._countdown_action == "rec":
            self.start_recording()
        else:
            self._begin_test()

    def _cancel_countdown(self):
        if not self._countdown_timer.isActive():
            return
        self._countdown_timer.stop()
        self._watch_esc(False)
        self.rec_banner.hide()
        if self._play_stop is None:
            self.btn_test.setText(tr("Перевірити"))
        if self.rec_bar is not None:
            self.rec_bar.hide_bar()
        self._style_rec_btn()
        self._update_buttons()

    def _set_banner(self, text):
        self.lbl_rec.setText(text)
        self.rec_banner.show()

    def _style_rec_btn(self, recording=False, countdown=False):
        if recording or countdown:
            self.btn_rec.setText(tr("Скасувати") if countdown else tr("Зупинити"))
            self.btn_rec.setIcon(icons.icon("stop", "#ffffff"))
            self.btn_rec.setProperty("recording", "true")
        else:
            self.btn_rec.setText(tr("Записати"))
            self.btn_rec.setIcon(icons.icon("record", ICON_DANGER))
            self.btn_rec.setProperty("recording", "false")
        self.btn_rec.style().unpolish(self.btn_rec)
        self.btn_rec.style().polish(self.btn_rec)

    def start_recording(self):
        if self.is_recording or self.name is None:
            return
        self.is_recording = True
        self._rec_opts = self.rec_options()
        with self._raw_lock:
            self._raw = []
        self._raw_seen = 0
        self._live_events = []
        self._live_at = self.insert_pos()
        self._rec_started = time.time()
        self._last_move = (0.0, -9999, -9999)
        try:
            import keyboard
            keyboard.hook(self._kbd_hook)
        except Exception:
            pass
        if self._rec_opts["mouse_buttons"] or self._rec_opts["mouse_move"]:
            try:
                import mouse
                mouse.hook(self._mouse_hook)
            except Exception:
                pass
        self._style_rec_btn(recording=True)
        self._rec_timer.start()
        self._rec_tick(force=True)
        self._update_buttons()

    def _kbd_hook(self, event):
        """Потік хука клавіатури."""
        if not self.is_recording:
            return
        try:
            import keyboard
            down = event.event_type == keyboard.KEY_DOWN
            kid = key_id_from_event(event.name, getattr(event, "scan_code", None),
                                    bool(getattr(event, "is_keypad", False)))
        except Exception:
            return
        if not kid:
            return
        if kid == "esc":
            if not down:
                self._stop_sig.emit(True)
            return
        self.record_raw("key", kid, down)

    def _mouse_hook(self, event):
        """Потік хука миші."""
        if not self.is_recording:
            return
        try:
            import mouse
            now = time.time()
            if isinstance(event, mouse.MoveEvent):
                if not self._rec_opts["mouse_move"]:
                    return
                lt, lx, ly = self._last_move
                if now - lt < 0.03 or (abs(event.x - lx) < 4 and abs(event.y - ly) < 4):
                    return
                self._last_move = (now, event.x, event.y)
                self.record_raw("move", int(event.x), int(event.y), now)
            elif isinstance(event, mouse.ButtonEvent):
                if not self._rec_opts["mouse_buttons"]:
                    return
                if event.event_type == mouse.DOUBLE:
                    return
                kid = {"left": "mouse_left", "right": "mouse_right", "middle": "mouse_middle",
                       "x": "mouse_x1", "x1": "mouse_x1", "x2": "mouse_x2"}.get(str(event.button))
                if kid:
                    self.record_raw("btn", kid, event.event_type == mouse.DOWN, now)
            elif isinstance(event, mouse.WheelEvent):
                if not self._rec_opts["mouse_buttons"]:
                    return
                self.record_raw("wheel", "mouse_wheel_up" if event.delta > 0 else "mouse_wheel_down", None, now)
        except Exception:
            pass

    def record_raw(self, kind, a, b=None, t=None):
        with self._raw_lock:
            self._raw.append((t if t is not None else time.time(), kind, a, b))

    def _processed(self, final=False):
        with self._raw_lock:
            raw = list(self._raw)
        ev = raw_to_events(raw)
        if final:
            ev = strip_stop_click(ev) if not self._stopped_by_esc else ev
        return simplify_recording(ev, keep_delays=self._rec_opts["delays"])

    def _rec_tick(self, force=False):
        if not self.is_recording:
            return
        with self._raw_lock:
            n = len(self._raw)
        secs = int(time.time() - self._rec_started)
        if force or n != self._raw_seen:
            self._raw_seen = n
            self._stopped_by_esc = True
            self._live_events = self._processed()
            self.render(select=[])
        cnt = action_count(self._live_events)
        clock = f"{secs // 60}:{secs % 60:02d}"
        self._set_banner(tr("Іде запис  {clock}  ·  {steps}.  Виконуйте дії — вони з'являються нижче.  "
                         "Esc або «Зупинити» — завершити.", clock=clock, steps=plural_steps(cnt)))
        self._bar().show_text(tr("Запис  {clock}  ·  {steps}   ·   Esc — зупинити", clock=clock, steps=plural_steps(cnt)))

    def stop_recording(self, stopped_by_esc=False):
        if not self.is_recording:
            return
        try:
            import keyboard
            keyboard.unhook(self._kbd_hook)
        except Exception:
            pass
        try:
            import mouse
            mouse.unhook(self._mouse_hook)
        except Exception:
            pass
        self._rec_timer.stop()
        self._stopped_by_esc = stopped_by_esc
        new = self._processed(final=True)
        self.is_recording = False
        self._live_events = []
        self.rec_banner.hide()
        if self.rec_bar is not None:
            self.rec_bar.hide_bar()
        self._style_rec_btn()
        if new:
            at = min(self._live_at, len(self.data["events"]))
            self.insert_events(new, at)
        else:
            self.render()
        self._update_buttons()
        try:
            self.main_app.raise_()
            self.main_app.activateWindow()
        except Exception:
            pass

    # ================================================================ перевірка
    def toggle_test_run(self):
        if self._play_stop is not None:
            self._stop_test()
        elif self._countdown_timer.isActive():
            self._cancel_countdown()
        elif action_count(self.data["events"]):
            self._start_countdown("play")
            self.btn_test.setText(tr("Скасувати"))

    def _begin_test(self):
        self.rec_banner.hide()
        self._play_stop = threading.Event()
        events = copy.deepcopy(self.data["events"])
        stop = self._play_stop
        self.btn_test.setText(tr("Зупинити"))
        self.btn_test.setIcon(icons.icon("stop", ACCENT))
        self._bar().show_text(tr("Відтворення макросу…"), blink=True)
        self._update_buttons()

        def run():
            try:
                self.main_app.executor.play_macro(events, "__macro_test__", stop, loop=False)
            except Exception:
                pass
            self._play_done.emit()
        threading.Thread(target=run, daemon=True).start()

    def _stop_test(self):
        if self._play_stop is not None:
            self._play_stop.set()

    def _on_play_done(self):
        self._play_stop = None
        self.btn_test.setText(tr("Перевірити"))
        self.btn_test.setIcon(icons.icon("play", ACCENT))
        if self.rec_bar is not None:
            self.rec_bar.hide_bar()
        self._update_buttons()

    # ================================================================ компонування
    def resizeEvent(self, e):
        super().resizeEvent(e)
        compact = self.width() < self.COMPACT_W
        if compact != self._compact:
            self._compact = compact
            labels = {self.btn_add_keys: tr("Клавіші"), self.btn_add_text: tr("Текст"), self.btn_add_pause: tr("Пауза"),
                      self.btn_add_mouse: tr("Миша")}
            for b, t in labels.items():
                b.setText("" if compact else t)
                b.setFixedWidth(40 if compact else b.sizeHint().width() + 4)
                if compact:
                    b.setFixedWidth(40)
                else:
                    b.setMinimumWidth(0)
                    b.setMaximumWidth(16777215)

    def hideEvent(self, e):
        # згорнули вікно (spontaneous) — запис триває: саме так його й записують в інших програмах
        if self.is_recording and not e.spontaneous():
            self.stop_recording(True)
        super().hideEvent(e)
