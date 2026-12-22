# keyboard_view.py
# Віртуальна клавіатура, яка сама малює клавіші й масштабується під доступне місце.
# Розмітка задана в «юнітах» (1u — звичайна клавіша), тож вона пропорційна за будь-якого
# розміру вікна і ніколи не потребує прокрутки: на широкому місці — уся клавіатура одним
# блоком, на вузькому — дві сторінки («Основні» та «Навігація, Num, миша»).
#
# Тут же — спільні для програми підписи клавіш (key_label), «клавіші-фішки» для показу
# комбінацій (KeyChips) і ловець комбінацій із фізичної клавіатури (ComboCatcher).
import math
import re
from collections import namedtuple

from PySide6.QtCore import Qt, Signal, QObject, QRectF, QRect, QPointF, QSize, QEvent, QTimer
from PySide6.QtGui import (QPainter, QColor, QPen, QFont, QFontMetricsF, QLinearGradient, QCursor)
from PySide6.QtWidgets import (QWidget, QFrame, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QButtonGroup)

import icons
from i18n import tr, N_, language
from icons import ICON_MUTED
from hints import _ptr

ACCENT = "#00e5ff"

# ------------------------------------------------------------------ назви клавіш
MODIFIERS = ("ctrl", "shift", "alt", "win")

# Ліві/праві модифікатори для комбінацій рівноцінні (так само їх надсилає і плата)
_CANON = {
    "left ctrl": "ctrl", "right ctrl": "ctrl", "control": "ctrl", "ctrl": "ctrl",
    "left shift": "shift", "right shift": "shift", "shift": "shift",
    "left alt": "alt", "right alt": "alt", "alt gr": "alt", "alt": "alt",
    "left windows": "win", "right windows": "win", "windows": "win", "win": "win",
    "escape": "esc", "return": "enter", "spacebar": "space", "apps": "menu", "application": "menu",
    "del": "delete", "ins": "insert", "pgup": "page up", "pgdn": "page down", "break": "pause",
    "prtsc": "print screen", "printscreen": "print screen",
}


def canon_key(k):
    k = (k or "").strip().lower()
    return _CANON.get(k, k)


# id -> (підпис на клавіші / у фішці, повна назва для підказки)
_NAMES = {
    "ctrl": ("Ctrl", "Ctrl"), "shift": ("Shift", "Shift"), "alt": ("Alt", "Alt"), "win": ("Win", N_("Win (клавіша Windows)")),
    "esc": ("Esc", "Esc"), "tab": ("Tab", "Tab"), "caps lock": ("Caps Lock", "Caps Lock"),
    "space": (N_("Пробіл"), N_("Пробіл")), "enter": ("Enter", "Enter"), "backspace": ("Backspace", "Backspace"),
    "menu": ("Menu", N_("Menu (контекстне меню)")),
    "print screen": ("PrtSc", N_("Print Screen — знімок екрана")), "scroll lock": ("ScrLk", "Scroll Lock"),
    "pause": ("Pause", "Pause / Break"),
    "insert": ("Ins", "Insert"), "delete": ("Del", "Delete"), "home": ("Home", "Home"), "end": ("End", "End"),
    "page up": ("PgUp", "Page Up"), "page down": ("PgDn", "Page Down"),
    "up": ("↑", N_("Стрілка вгору")), "down": ("↓", N_("Стрілка вниз")), "left": ("←", N_("Стрілка ліворуч")),
    "right": ("→", N_("Стрілка праворуч")),
    "num lock": ("Num", "Num Lock"), "num /": ("/", "Num /"), "num *": ("*", "Num *"), "num -": ("−", "Num −"),
    "num +": ("+", "Num +"), "num enter": ("Enter", "Num Enter"), "num .": (".", "Num ."),
    "mouse_left": (N_("ЛКМ"), N_("Ліва кнопка миші")), "mouse_right": (N_("ПКМ"), N_("Права кнопка миші")),
    "mouse_middle": (N_("СКМ"), N_("Середня кнопка миші (натиснути коліщатко)")),
    "mouse_x1": (N_("Назад"), N_("Бокова кнопка миші «Назад» (X1)")),
    "mouse_x2": (N_("Вперед"), N_("Бокова кнопка миші «Вперед» (X2)")),
    "mouse_wheel_up": (N_("Кол. ↑"), N_("Коліщатко миші — прокрутка вгору")),
    "mouse_wheel_down": (N_("Кол. ↓"), N_("Коліщатко миші — прокрутка вниз")),
}
_CHIP_NAMES = {   # у фішках комбінацій — трохи повніше, ніж на маленькій клавіші
    "num lock": "Num Lock", "num /": "Num /", "num *": "Num *", "num -": "Num −", "num +": "Num +",
    "num enter": "Num Enter", "num .": "Num .", "mouse_wheel_up": N_("Коліщатко ↑"),
    "mouse_wheel_down": N_("Коліщатко ↓"),
}


def key_label(k, chip=False):
    """Короткий підпис клавіші: «Ctrl», «F5», «PgUp», «ЛКМ», «Num 7»."""
    k = canon_key(k)
    if chip and k in _CHIP_NAMES:
        return tr(_CHIP_NAMES[k])
    if k in _NAMES:
        return tr(_NAMES[k][0])
    if k.startswith("num ") and len(k) == 5 and k[4].isdigit():
        return f"Num {k[4]}" if chip else k[4]
    if re.fullmatch(r"f\d{1,2}", k):
        return k.upper()
    if len(k) == 1:
        return k.upper()
    return k[:1].upper() + k[1:]


def key_full_name(k):
    k = canon_key(k)
    if k in _NAMES:
        return tr(_NAMES[k][1])
    return key_label(k, chip=True)


def combo_keys(combo):
    """'ctrl+shift+s' -> ['ctrl', 'shift', 's'] (зокрема 'ctrl++' і 'num +')."""
    from utils import split_hotkey_tokens
    return [canon_key(t) for t in split_hotkey_tokens(combo or "")]


def combo_string(keys):
    """Список клавіш -> рядок гарячої клавіші з модифікаторами попереду."""
    from utils import order_hotkey_tokens
    return "+".join(order_hotkey_tokens([canon_key(k) for k in keys]))


def combo_label(keys_or_combo):
    keys = combo_keys(keys_or_combo) if isinstance(keys_or_combo, str) else list(keys_or_combo)
    from utils import order_hotkey_tokens
    return " + ".join(key_label(k, chip=True) for k in order_hotkey_tokens(keys))


# ------------------------------------------------------------------ фізична клавіатура -> id
_SCAN_US = {2: "1", 3: "2", 4: "3", 5: "4", 6: "5", 7: "6", 8: "7", 9: "8", 10: "9", 11: "0", 12: "-", 13: "=",
            16: "q", 17: "w", 18: "e", 19: "r", 20: "t", 21: "y", 22: "u", 23: "i", 24: "o", 25: "p", 26: "[",
            27: "]", 30: "a", 31: "s", 32: "d", 33: "f", 34: "g", 35: "h", 36: "j", 37: "k", 38: "l", 39: ";",
            40: "'", 41: "`", 43: "\\", 44: "z", 45: "x", 46: "c", 47: "v", 48: "b", 49: "n", 50: "m", 51: ",",
            52: ".", 53: "/"}
_KEYPAD = {"/": "num /", "*": "num *", "-": "num -", "+": "num +", ".": "num .", ",": "num .", "decimal": "num .",
           "delete": "num .", "insert": "num 0", "end": "num 1", "down": "num 2", "page down": "num 3",
           "left": "num 4", "clear": "num 5", "right": "num 6", "home": "num 7", "up": "num 8", "page up": "num 9"}
_NAMED = {"esc", "tab", "caps lock", "space", "enter", "backspace", "menu", "print screen", "scroll lock", "pause",
          "insert", "delete", "home", "end", "page up", "page down", "up", "down", "left", "right", "num lock"}


def key_id_from_event(name, scan_code=None, is_keypad=False):
    """Подія бібліотеки keyboard -> id клавіші програми. Літери й символи визначаються за
    фізичним положенням (scan code), тож українська розкладка дає 'q', а не 'й'."""
    n = canon_key(name)
    if is_keypad:
        if len(n) == 1 and n.isdigit():
            return f"num {n}"
        if n in _KEYPAD:
            return _KEYPAD[n]
    if n in MODIFIERS or n in _NAMED:
        return n
    if re.fullmatch(r"f([1-9]|1\d|2[0-4])", n):
        return n
    if scan_code in _SCAN_US:
        return _SCAN_US[scan_code]
    return n or None


class ComboCatcher(QObject):
    """Ловить комбінацію з фізичної клавіатури. Поки активний, натискання не доходять до інших
    програм (Alt+F4 не закриє вікно, Win не відкриє «Пуск»). Комбінація готова, коли всі клавіші
    відпущено; Esc — скасувати."""
    caught = Signal(list)
    progress = Signal(list)
    cancelled = Signal()
    timed_out = Signal()          # довго нічого не натискали — клавіатуру повернуто системі
    _evt = Signal(str, bool)

    def __init__(self, parent=None, timeout_ms=20000):
        super().__init__(parent)
        self.active = False
        self._keys = []
        self._held = set()
        self._seen = set()
        self._evt.connect(self._on_evt, Qt.ConnectionType.QueuedConnection)
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.setInterval(timeout_ms)
        self._timeout.timeout.connect(self._on_timeout)

    def start(self):
        if self.active:
            return True
        self._keys, self._held, self._seen = [], set(), set()
        try:
            import keyboard
            keyboard.hook(self._hook_cb, suppress=True)
        except Exception:
            return False
        self.active = True
        self._timeout.start()
        return True

    def stop(self):
        self._timeout.stop()
        if not self.active:
            return
        self.active = False
        try:
            import keyboard
            keyboard.unhook(self._hook_cb)
        except Exception:
            pass

    def cancel(self):
        if self.active:
            self.stop()
            self.cancelled.emit()

    def _on_timeout(self):
        if self.active:
            self.stop()
            self.timed_out.emit()

    def _hook_cb(self, event):
        """Потік хука: лише перекладаємо подію в GUI-потік. False — клавіша не йде далі."""
        if not self.active:
            return True
        try:
            import keyboard
            down = event.event_type == keyboard.KEY_DOWN
            kid = key_id_from_event(event.name, getattr(event, "scan_code", None),
                                    bool(getattr(event, "is_keypad", False)))
        except Exception:
            return True
        if not kid:
            return True
        if down:
            self._seen.add(kid)
        elif kid not in self._seen:
            return True     # клавішу затиснули ще до початку — її відпускання пропускаємо далі
        self._evt.emit(kid, down)
        return False

    def feed(self, kid, down):
        """Те саме, що подія з хука (для тестів і вбудованих полів)."""
        if down:
            self._seen.add(kid)
        self._on_evt(kid, down)

    def _on_evt(self, kid, down):
        if not self.active:
            return
        self._timeout.start()
        if down:
            if kid == "esc" and not self._keys:
                self.cancel()
                return
            if kid not in self._keys:
                self._keys.append(kid)
                from utils import order_hotkey_tokens
                self.progress.emit(order_hotkey_tokens(self._keys))
            self._held.add(kid)
        else:
            self._held.discard(kid)
            if not self._held and self._keys:
                from utils import order_hotkey_tokens
                keys = order_hotkey_tokens(self._keys)
                self.stop()
                self.caught.emit(keys)


# ------------------------------------------------------------------ малювання клавіш
def _fit_font(base_px, text, max_w, bold=False, min_px=7.0):
    f = QFont("Arial")
    f.setBold(bold)
    px = base_px
    while True:
        f.setPixelSize(max(1, int(round(px))))
        if px <= min_px or QFontMetricsF(f).horizontalAdvance(text) <= max_w:
            return f
        px -= 0.5


KIND_COLORS = {"char": "#ececec", "mod": "#a9b4bb", "fn": "#9aa4ab", "nav": "#b9c3c9",
               "num": "#d9d9d9", "mouse": "#c3b4ff"}


def paint_keycap(p, r, label, state="normal", kind="char", sub=None, badge=None, font_px=11.0, radius=None):
    """Одна клавіша: «спідниця» + верхня грань. state: normal / hover / selected / pressed."""
    r = QRectF(r)
    rad = radius if radius is not None else max(3.0, min(r.width(), r.height()) * 0.16)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    selected = state in ("selected", "selected_hover")
    hover = state in ("hover", "selected_hover")

    p.setPen(QPen(QColor("#2a2a2a") if not selected else QColor(0, 229, 255, 110), 1))
    p.setBrush(QColor("#0c0c0c") if not selected else QColor("#06262b"))
    p.drawRoundedRect(r, rad, rad)

    lip = max(2.0, r.height() * 0.09)
    face = r.adjusted(1.5, 1.5, -1.5, -lip)
    if state == "pressed":
        face.translate(0, lip * 0.55)
    g = QLinearGradient(face.topLeft(), face.bottomLeft())
    if selected:
        g.setColorAt(0, QColor(0, 229, 255, 70))
        g.setColorAt(1, QColor(0, 229, 255, 38))
        pen = QPen(QColor(ACCENT), 1.2)
    else:
        g.setColorAt(0, QColor("#232323") if hover else QColor("#1d1d1d"))
        g.setColorAt(1, QColor("#1c1c1c") if hover else QColor("#171717"))
        pen = QPen(QColor(0, 229, 255, 150) if hover else QColor("#303030"), 1)
    p.setPen(pen)
    p.setBrush(g)
    p.drawRoundedRect(face, rad * 0.8, rad * 0.8)

    color = QColor(ACCENT) if (selected or hover) else QColor(KIND_COLORS.get(kind, "#e0e0e0"))
    if selected:
        color = QColor("#d8fbff")
    pad = max(3.0, face.width() * 0.12)
    if sub:
        f = _fit_font(font_px, label, face.width() - pad * 2, bold=True)
        p.setFont(f)
        p.setPen(color)
        p.drawText(face.adjusted(pad * 0.8, pad * 0.45, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, label)
        fs = _fit_font(font_px * 0.72, sub, face.width() - pad * 2)
        p.setFont(fs)
        sc = QColor("#5e6a71") if not selected else QColor(0, 229, 255, 170)
        p.setPen(sc)
        p.drawText(face.adjusted(0, 0, -pad * 0.8, -pad * 0.25), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, sub)
    else:
        f = _fit_font(font_px, label, face.width() - pad * 2, bold=(kind in ("char", "num")))
        p.setFont(f)
        p.setPen(color)
        p.drawText(face, Qt.AlignmentFlag.AlignCenter, label)

    if badge:
        d = max(11.0, min(face.height() * 0.42, 17.0))
        br = QRectF(face.right() - d * 0.75, face.top() - d * 0.25, d, d)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawEllipse(br)
        bf = QFont("Arial")
        bf.setBold(True)
        bf.setPixelSize(max(7, int(d * 0.62)))
        p.setFont(bf)
        p.setPen(QColor("#001417"))
        p.drawText(br, Qt.AlignmentFlag.AlignCenter, str(badge))
    p.restore()


def key_kind(k):
    k = canon_key(k)
    if k in MODIFIERS or k in ("menu", "caps lock", "tab", "enter", "backspace", "esc", "space"):
        return "mod"
    if k.startswith("mouse_"):
        return "mouse"
    if re.fullmatch(r"f\d{1,2}", k):
        return "fn"
    if k.startswith("num "):
        return "num"
    if k in _NAMES:
        return "nav"
    return "char"


class KeyChips(QWidget):
    """Комбінація у вигляді клавіш: [Ctrl] + [Shift] + [S]. Порожня — показує placeholder."""

    def __init__(self, keys=(), placeholder="", parent=None, height=26):
        super().__init__(parent)
        self._keys = list(keys)
        self._placeholder = placeholder
        self._h = height
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(height)

    def set_keys(self, keys):
        self._keys = list(keys)
        self.updateGeometry()
        self.update()

    def keys(self):
        return list(self._keys)

    def _chip_font(self):
        f = QFont("Arial")
        f.setBold(True)
        f.setPixelSize(max(9, int(self._h * 0.46)))
        return f

    def _layout(self):
        fm = QFontMetricsF(self._chip_font())
        plus_w = self._h * 0.62
        x, out = 0.0, []
        for i, k in enumerate(self._keys):
            if i:
                out.append(("+", QRectF(x, 0, plus_w, self._h)))
                x += plus_w
            w = max(self._h * 1.1, fm.horizontalAdvance(key_label(k, chip=True)) + self._h * 0.75)
            out.append((k, QRectF(x, 0, w, self._h)))
            x += w
        return out, x

    def sizeHint(self):
        if not self._keys:
            fm = QFontMetricsF(self.font())
            return QSize(int(fm.horizontalAdvance(self._placeholder)) + 4, self._h)
        return QSize(int(math.ceil(self._layout()[1])) + 2, self._h)

    def minimumSizeHint(self):
        return QSize(min(self.sizeHint().width(), 60), self._h)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._keys:
            p.setPen(QColor("#6f777c"))
            f = QFont("Arial")
            f.setPixelSize(12)
            p.setFont(f)
            text = QFontMetricsF(f).elidedText(self._placeholder, Qt.TextElideMode.ElideRight, self.width())
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            return
        items, total = self._layout()
        scale = min(1.0, self.width() / total) if total > 0 else 1.0
        p.scale(scale, 1.0)
        for k, r in items:
            if k == "+":
                p.setPen(QColor("#6f777c"))
                f = QFont("Arial")
                f.setPixelSize(int(self._h * 0.5))
                p.setFont(f)
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, "+")
            else:
                paint_keycap(p, r, key_label(k, chip=True), "normal", key_kind(k), font_px=self._h * 0.46,
                             radius=5)


# ------------------------------------------------------------------ розмітка
Key = namedtuple("Key", "kid label x y w h sub kind")


def _k(kid, x, y, w=1.0, h=1.0, label=None, sub=None):
    return Key(kid, label if label is not None else key_label(kid), x, y, w, h, sub, key_kind(kid))


_UA = dict(zip("qwertyuiop[]asdfghjkl;'zxcvbnm,./`",
               "ЙЦУКЕНГШЩЗХЇФІВАПРОЛДЖЄЯЧСМИТЬБЮ.'"))


def _main_block(ox=0.0, oy=0.0, cyr=True):
    ks = []
    ks.append(_k("esc", ox, oy))
    for i in range(12):
        group = i // 4
        ks.append(_k(f"f{i + 1}", ox + 2 + i + group * 0.5, oy))
    y = oy + 1.25
    row = ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "="]
    for i, k in enumerate(row):
        ks.append(_k(k, ox + i, y, sub=(_UA.get(k) if cyr and k == "`" else None)))
    ks.append(_k("backspace", ox + 13, y, 2))
    y += 1
    ks.append(_k("tab", ox, y, 1.5, label="Tab"))
    for i, k in enumerate("qwertyuiop[]"):
        ks.append(_k(k, ox + 1.5 + i, y, sub=(_UA.get(k) if cyr else None)))
    ks.append(_k("\\", ox + 13.5, y, 1.5))
    y += 1
    ks.append(_k("caps lock", ox, y, 1.75))
    for i, k in enumerate("asdfghjkl;'"):
        ks.append(_k(k, ox + 1.75 + i, y, sub=(_UA.get(k) if cyr else None)))
    ks.append(_k("enter", ox + 12.75, y, 2.25))
    y += 1
    ks.append(_k("shift", ox, y, 2.25))
    for i, k in enumerate("zxcvbnm,./"):
        ks.append(_k(k, ox + 2.25 + i, y, sub=(_UA.get(k) if cyr and k != "/" else None)))
    ks.append(_k("shift", ox + 12.25, y, 2.75))
    y += 1
    ks.append(_k("ctrl", ox, y, 1.25))
    ks.append(_k("win", ox + 1.25, y, 1.25))
    ks.append(_k("alt", ox + 2.5, y, 1.25))
    ks.append(_k("space", ox + 3.75, y, 6.25, label=""))
    ks.append(_k("alt", ox + 10, y, 1.25))
    ks.append(_k("win", ox + 11.25, y, 1.25))
    ks.append(_k("menu", ox + 12.5, y, 1.25))
    ks.append(_k("ctrl", ox + 13.75, y, 1.25))
    return ks


def _nav_block(ox, oy):
    ks = [_k("print screen", ox, oy), _k("scroll lock", ox + 1, oy), _k("pause", ox + 2, oy)]
    for i, k in enumerate(("insert", "home", "page up")):
        ks.append(_k(k, ox + i, oy + 1.25))
    for i, k in enumerate(("delete", "end", "page down")):
        ks.append(_k(k, ox + i, oy + 2.25))
    ks.append(_k("up", ox + 1, oy + 4.25))
    for i, k in enumerate(("left", "down", "right")):
        ks.append(_k(k, ox + i, oy + 5.25))
    return ks


def _numpad_block(ox, oy):
    y = oy + 1.25
    ks = [_k("num lock", ox, y), _k("num /", ox + 1, y), _k("num *", ox + 2, y), _k("num -", ox + 3, y)]
    for r, row in enumerate((("7", "8", "9"), ("4", "5", "6"), ("1", "2", "3"))):
        for c, d in enumerate(row):
            ks.append(_k(f"num {d}", ox + c, y + 1 + r))
    ks.append(_k("num +", ox + 3, y + 1, 1, 2))
    ks.append(_k("num enter", ox + 3, y + 3, 1, 2))
    ks.append(_k("num 0", ox, y + 4, 2))
    ks.append(_k("num .", ox + 2, y + 4))
    return ks


MOUSE_KEYS = ("mouse_left", "mouse_middle", "mouse_right", "mouse_x1", "mouse_x2", "mouse_wheel_up",
              "mouse_wheel_down")


def full_layout(cyr=True, mouse=True):
    """Уся клавіатура одним блоком: F13–F24 і миша — тонким рядком угорі."""
    top_h = 0.8
    oy = top_h + 0.3
    ks = _main_block(0, oy, cyr) + _nav_block(15.25, oy) + _numpad_block(18.5, oy)
    for i in range(12):
        ks.append(_k(f"f{i + 13}", i, 0, 1, top_h))
    caps = []
    if mouse:
        step = 10.0 / len(MOUSE_KEYS)
        for i, k in enumerate(MOUSE_KEYS):
            ks.append(_k(k, 12.5 + i * step, 0, step, top_h))
    return ks, caps, (22.5, oy + 6.25)


def page_layouts(cyr=True, mouse=True):
    """Дві сторінки однакового розміру (15u × 6.25u)."""
    p0 = _main_block(0, 0, cyr)
    p1 = _nav_block(0, 0) + _numpad_block(3.5, 0)
    caps1 = []
    for i in range(12):
        r, c = divmod(i, 4)
        p1.append(_k(f"f{i + 13}", 8 + c * 1.75, (0, 1.25, 2.25)[r], 1.75, 1))
    if mouse:
        caps1.append((tr("Миша"), QRectF(8, 3.3, 7, 0.9)))
        row1 = ("mouse_left", "mouse_middle", "mouse_right", "mouse_wheel_up")
        row2 = ("mouse_x1", "mouse_x2", None, "mouse_wheel_down")
        for c, k in enumerate(row1):
            p1.append(_k(k, 8 + c * 1.75, 4.25, 1.75))
        for c, k in enumerate(row2):
            if k:
                p1.append(_k(k, 8 + c * 1.75, 5.25, 1.75))
    return [(p0, [], (15.0, 6.25)), (p1, caps1, (15.0, 6.25))]


PAGE_NAMES = (N_("Основні"), N_("Навігація\nNum\nF13–F24\nМиша"))


class KeyboardView(QWidget):
    """Клавіатура, що вписується в будь-який прямокутник. keyClicked(id) — клік по клавіші."""
    keyClicked = Signal(str)
    modeChanged = Signal(bool)       # True — дві сторінки
    pageChanged = Signal(int)

    MAX_UNIT = 46.0
    MIN_FULL_UNIT = 27.0

    def __init__(self, parent=None, cyrillic=None, mouse=True):
        super().__init__(parent)
        if cyrillic is None:
            cyrillic = language() == "uk"     # дрібні українські літери на клавішах
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._full = full_layout(cyrillic, mouse)
        self._pages = page_layouts(cyrillic, mouse)
        self._paged = False
        self._page = 0
        self._selected = []
        self._badges = True
        self._hover = None
        self._pressed = None
        self._rects = []
        self._caps = []
        self._unit = 30.0
        self.paged_extra_w = 0
        self.bubble = None          # HintBubble — підказка над окремою клавішею

    # ---------------------------------------------------------------- розмір
    @classmethod
    def choose(cls, width, height, full_size=(22.5, 7.35), page_size=(15.0, 6.25)):
        uf = min(width / full_size[0], height / full_size[1], cls.MAX_UNIT)
        up = min(width / page_size[0], height / page_size[1], cls.MAX_UNIT)
        if uf >= cls.MIN_FULL_UNIT or uf >= up * 0.92:
            return False, max(1.0, uf)
        return True, max(1.0, up)

    def _sizes(self):
        return self._full[2], self._pages[0][2]

    def height_for(self, width, max_height, paged=None):
        """Скільки висоти потрібно клавіатурі при цій ширині (не більше max_height)."""
        fs, ps = self._sizes()
        p, unit = self.choose(max(1, width), max(1, max_height), fs, ps)
        if paged is True:
            unit = min(width / ps[0], max_height / ps[1], self.MAX_UNIT)
            p = True
        return int(math.ceil(unit * (ps[1] if p else fs[1])))

    def sizeHint(self):
        return QSize(680, 225)

    def minimumSizeHint(self):
        return QSize(240, 100)

    # ---------------------------------------------------------------- стан
    def is_paged(self):
        return self._paged

    def page(self):
        return self._page

    def set_page(self, page):
        page = max(0, min(1, int(page)))
        if page != self._page:
            self._page = page
            self._relayout()
            self.pageChanged.emit(page)

    def page_of(self, kid):
        kid = canon_key(kid)
        return 0 if any(k.kid == kid for k in self._pages[0][0]) else 1

    def set_selected(self, keys, badges=True):
        self._selected = [canon_key(k) for k in keys]
        self._badges = badges
        self.update()

    def selected(self):
        return list(self._selected)

    def key_rect(self, kid):
        """Прямокутник першої клавіші з таким id на поточній сторінці (для тестів і підказок)."""
        kid = canon_key(kid)
        for r, k in self._rects:
            if k.kid == kid:
                return r
        return None

    def visible_keys(self):
        return [k.kid for _, k in self._rects]

    # ---------------------------------------------------------------- розкладка
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self):
        fs, ps = self._sizes()
        # у режимі сторінок під клавіатурою стоїть перемикач (paged_extra px) — повна клавіатура
        # отримала б і цю висоту, тож рішення не «залипає» на сторінках
        w_full = self.width() + (self.paged_extra_w if self._paged else 0)
        paged, unit = self.choose(max(1, w_full), max(1, self.height()), fs, ps)
        if paged:
            unit = max(1.0, min(self.width() / ps[0], self.height() / ps[1], self.MAX_UNIT))
        if paged != self._paged:
            self._paged = paged
            if not paged:
                self._page = 0
            QTimer.singleShot(0, lambda p=paged: self.modeChanged.emit(p))
        if paged:
            keys, caps, size = self._pages[self._page]
        else:
            keys, caps, size = self._full
        self._unit = unit
        ox = (self.width() - size[0] * unit) / 2.0
        oy = (self.height() - size[1] * unit) / 2.0
        self._rects = [(QRectF(ox + k.x * unit, oy + k.y * unit, k.w * unit, k.h * unit), k) for k in keys]
        self._caps = [(t, QRectF(ox + r.x() * unit, oy + r.y() * unit, r.width() * unit, r.height() * unit))
                      for t, r in caps]
        self.update()

    def _key_at(self, pos):
        for r, k in self._rects:
            if r.contains(QPointF(pos)):
                return k
        return None

    # ---------------------------------------------------------------- малювання
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        u = self._unit
        for text, r in self._caps:
            f = QFont("Arial")
            f.setPixelSize(max(8, int(u * 0.3)))
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("#5b656b"))
            p.drawText(r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        multi = len(self._selected) > 1 and self._badges
        for r, k in self._rects:
            sel = k.kid in self._selected
            hov = self._hover is not None and self._hover.kid == k.kid
            if self._pressed is not None and self._pressed is k and hov:
                state = "pressed"
            elif sel:
                state = "selected_hover" if hov else "selected"
            else:
                state = "hover" if hov else "normal"
            badge = None
            if sel and multi:
                # номер лише на першій з однакових клавіш (лівий/правий Ctrl)
                first = next((rr for rr, kk in self._rects if kk.kid == k.kid), None)
                if first is r:
                    badge = self._selected.index(k.kid) + 1
            fpx = u * (0.36 if k.kind in ("char", "num") else 0.3)
            if k.kid in ("up", "down", "left", "right"):
                fpx = u * 0.46
            elif k.h < 0.95:
                fpx = u * 0.27
            paint_keycap(p, r, k.label, state, k.kind, k.sub, badge, font_px=fpx)

    # ---------------------------------------------------------------- миша
    def mouseMoveEvent(self, event):
        k = self._key_at(event.position().toPoint())
        if (k and k.kid) != (self._hover and self._hover.kid):
            self._hover = k
            if self.bubble is not None and getattr(self.bubble, "owner", None) == _ptr(self):
                self.bubble.hide_tip()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = None
        self._pressed = None
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = self._key_at(event.position().toPoint())
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            k = self._key_at(event.position().toPoint())
            pressed, self._pressed = self._pressed, None
            self.update()
            if k is not None and pressed is not None and k.kid == pressed.kid:
                self.keyClicked.emit(k.kid)
        super().mouseReleaseEvent(event)

    def click_key(self, kid):
        """Програмний клік (тести)."""
        self.keyClicked.emit(canon_key(kid))

    def event(self, e):
        if e.type() == QEvent.Type.ToolTip:
            k = self._key_at(e.pos())
            if k is not None and self.bubble is not None:
                tip = key_full_name(k.kid)
                if tip and tip != k.label:
                    r = next(rr for rr, kk in self._rects if kk is k)
                    g = QRect(self.mapToGlobal(r.topLeft().toPoint()), r.size().toSize())
                    self.bubble.show_for(g, tip, "top", owner=_ptr(self))
                    return True
            if self.bubble is not None:
                self.bubble.hide_tip()
            return True
        return super().event(e)


# ------------------------------------------------------------------ панель під макетом
class VirtualKeyboardPanel(QFrame):
    """Панель «Комбінація клавіш»: рядок з комбінацією й кнопками + клавіатура.
    keyClicked(id) — клік по клавіші; caught(list) — комбінацію натиснуто на фізичній клавіатурі."""
    keyClicked = Signal(str)
    caught = Signal(list)
    clearRequested = Signal()
    closeRequested = Signal()

    HEADER_H = 34
    PAD = 12
    SPACING = 10
    SIDE_W = 96

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("vkbPanel")
        self.setStyleSheet("""
            QFrame#vkbPanel { background: #0f0f0f; border: 1px solid #1f1f1f; border-radius: 12px; }
            QPushButton#vkbTool { background: transparent; border: 1px solid #2c2c2c; border-radius: 6px;
                                  color: #b8c0c5; font-size: 12px; padding: 0 10px; }
            QPushButton#vkbTool:hover { border: 1px solid #00e5ff; color: #ffffff; }
            QPushButton#vkbTool[armed="true"] { background: rgba(0,229,255,0.14); border: 1px solid #00e5ff;
                                                color: #00e5ff; }
            QFrame#vkbPages { background: #141414; border: 1px solid #262626; border-radius: 9px; }
            QPushButton#vkbPage { background: transparent; border: none; border-radius: 7px; color: #8a9399;
                                  font-size: 12px; font-weight: normal; padding: 4px; text-align: center; }
            QPushButton#vkbPage:hover { color: #ffffff; }
            QPushButton#vkbPage:checked { background: #1d1d1d; color: #00e5ff; font-weight: bold; }
            QPushButton#vkbClose { background: transparent; border: none; border-radius: 6px; }
            QPushButton#vkbClose:hover { background: #1f1f1f; }
            QLabel#vkbTitle { color: #e6e6e6; font-size: 13px; font-weight: bold; background: transparent; border: none; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(self.PAD, 10, self.PAD, self.PAD)
        lay.setSpacing(self.SPACING)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("keyboard", 18, "#00e5ff"))
        ic.setStyleSheet("background: transparent; border: none;")
        head.addWidget(ic)
        self.lbl_title = QLabel(tr("Комбінація:"))
        self.lbl_title.setObjectName("vkbTitle")
        head.addWidget(self.lbl_title)
        self.chips = KeyChips(placeholder=tr("клацніть клавіші по черзі — напр. Ctrl, потім C"), height=26)
        self.chips.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        head.addWidget(self.chips, stretch=1)

        # Перемикач сторінок — вертикальний, ліворуч від клавіатури: коли клавіатура ділиться
        # на сторінки, бракує саме висоти, а ширини вистачає
        self.page_box = QFrame()
        self.page_box.setObjectName("vkbPages")
        self.page_box.setFixedWidth(self.SIDE_W)
        pb = QVBoxLayout(self.page_box)
        pb.setContentsMargins(3, 3, 3, 3)
        pb.setSpacing(3)
        self.page_group = QButtonGroup(self)
        self.page_btns = []
        for i, t in enumerate(PAGE_NAMES):
            b = QPushButton(tr(t))
            b.setObjectName("vkbPage")
            b.setCheckable(True)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setToolTip(tr("Основні клавіші") if i == 0 else tr("Навігація, цифровий блок (Num), F13–F24 і кнопки миші"))
            self.page_group.addButton(b, i)
            pb.addWidget(b)
            self.page_btns.append(b)
        self.page_btns[0].setChecked(True)
        self.page_group.idClicked.connect(self._on_page)
        self.page_box.hide()

        self.btn_catch = QPushButton(tr("З клавіатури"))
        self.btn_catch.setObjectName("vkbTool")
        self.btn_catch.setIcon(icons.icon("keyboard", "#b8c0c5"))
        self.btn_catch.setFixedHeight(30)
        self.btn_catch.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_catch.setToolTip(tr("Натисніть комбінацію на своїй клавіатурі — вона з'явиться тут "
                                  "(напр. Ctrl+Shift+S). Esc — скасувати."))
        self.btn_catch.clicked.connect(self.toggle_catch)
        head.addWidget(self.btn_catch)

        self.btn_clear = QPushButton(tr("Очистити"))
        self.btn_clear.setObjectName("vkbTool")
        self.btn_clear.setIcon(icons.icon("eraser", "#b8c0c5"))
        self.btn_clear.setFixedHeight(30)
        self.btn_clear.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_clear.clicked.connect(self.clearRequested.emit)
        self.btn_clear.hide()
        head.addWidget(self.btn_clear)

        self.btn_close = QPushButton()
        self.btn_close.setObjectName("vkbClose")
        self.btn_close.setIcon(icons.icon("close", ICON_MUTED, active="#ffffff"))
        self.btn_close.setIconSize(QSize(14, 14))
        self.btn_close.setFixedSize(30, 30)
        self.btn_close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_close.setToolTip(tr("Сховати клавіатуру"))
        self.btn_close.clicked.connect(self.closeRequested.emit)
        head.addWidget(self.btn_close)
        lay.addLayout(head)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(self.SPACING)
        body.addWidget(self.page_box)
        self.view = KeyboardView(self)
        self.view.keyClicked.connect(self.keyClicked.emit)
        self.view.modeChanged.connect(self._on_mode)
        body.addWidget(self.view, stretch=1)
        lay.addLayout(body, stretch=1)
        self.view.paged_extra_w = self.SIDE_W + self.SPACING
        self._narrow = None

        self.catcher = ComboCatcher(self)
        self.catcher.progress.connect(self._on_catch_progress)
        self.catcher.caught.connect(self._on_caught)
        self.catcher.cancelled.connect(self._end_catch)
        self.catcher.timed_out.connect(self._end_catch)
        self._keys = []

    # ---------------------------------------------------------------- розмір
    def ideal_height(self, width, max_height):
        head = self.HEADER_H + self.SPACING + 10 + self.PAD
        kw = max(1, width - 2 * self.PAD)
        fs, ps = self.view._sizes()
        paged, _u = KeyboardView.choose(kw, max(1, max_height - head), fs, ps)
        if paged:
            kw = max(1, kw - self.SIDE_W - self.SPACING)
        return head + self.view.height_for(kw, max(1, max_height - head), paged)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        narrow = self.width() < 640
        if narrow != self._narrow:
            self._narrow = narrow
            self.lbl_title.setVisible(not narrow)
            self.btn_catch.setText("" if narrow else tr("З клавіатури"))
            self.btn_clear.setText("" if narrow else tr("Очистити"))
            self.btn_clear.setToolTip(tr("Очистити комбінацію") if narrow else "")
            for b in (self.btn_catch, self.btn_clear):
                if narrow:
                    b.setFixedWidth(34)
                else:
                    b.setMinimumWidth(0)
                    b.setMaximumWidth(16777215)

    # ---------------------------------------------------------------- стан
    def set_keys(self, keys):
        self._keys = list(keys)
        self.chips.set_keys(self._keys)
        self.view.set_selected(self._keys)
        self.btn_clear.setVisible(bool(self._keys))
        self._mark_pages()

    def _mark_pages(self):
        if not self.view.is_paged():
            return
        other = 1 - self.view.page()
        has = any(self.view.page_of(k) == other for k in self._keys)
        self.page_btns[other].setText(("• " if has else "") + tr(PAGE_NAMES[other]))
        self.page_btns[self.view.page()].setText(tr(PAGE_NAMES[self.view.page()]))

    def _on_page(self, idx):
        self.view.set_page(idx)
        self._mark_pages()

    def _on_mode(self, paged):
        self.page_box.setVisible(paged)
        self.page_btns[self.view.page()].setChecked(True)
        self._mark_pages()

    # ---------------------------------------------------------------- фізична клавіатура
    def toggle_catch(self):
        if self.catcher.active:
            self.catcher.cancel()
            return
        if self.catcher.start():
            if self._narrow:
                self.btn_catch.setMinimumWidth(0)
                self.btn_catch.setMaximumWidth(16777215)
            self.btn_catch.setText(tr("Натисніть комбінацію…  Esc — скасувати"))
            self.btn_catch.setProperty("armed", "true")
            self.btn_catch.style().unpolish(self.btn_catch)
            self.btn_catch.style().polish(self.btn_catch)

    def _on_catch_progress(self, keys):
        self.chips.set_keys(keys)
        self.view.set_selected(keys)

    def _on_caught(self, keys):
        self._end_catch()
        self.caught.emit(keys)

    def _end_catch(self):
        self.btn_catch.setText("" if self._narrow else tr("З клавіатури"))
        if self._narrow:
            self.btn_catch.setFixedWidth(34)
        self.btn_catch.setProperty("armed", "false")
        self.btn_catch.style().unpolish(self.btn_catch)
        self.btn_catch.style().polish(self.btn_catch)
        self.chips.set_keys(self._keys)
        self.view.set_selected(self._keys)

    def hideEvent(self, event):
        if not event.spontaneous():
            self.catcher.cancel()
        super().hideEvent(event)

    def changeEvent(self, e):
        # вікно програми втратило фокус — перестаємо перехоплювати клавіатуру
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.catcher.cancel()
        super().changeEvent(e)
