# hints.py
"""Підказки програми: «бульбашка» зі стрілкою та пояснення до дій.

HintBubble — єдиний вигляд для всіх підказок (кнопки макета, енкодери, звичайні
setToolTip). Стрілка завжди вказує на елемент, а бульбашка сама вибирає сторону, де
вистачає місця, і не виходить за межі екрана (раніше підказки обрізалися краєм вікна
й заходили під колонку профілів).

TooltipRouter перехоплює стандартні підказки Qt (setToolTip) і показує їх тією самою
бульбашкою — тож новий елемент отримує правильний вигляд просто через setToolTip().

action_hint() — що робить дія і чи працює вона без запущеної програми (зберігається
в пам'яті макропада). Текст показується при наведенні на дію у списках.
"""
import html

from PySide6.QtCore import (Qt, QObject, QEvent, QPoint, QPointF, QRect, QRectF, QSize,
                            QPropertyAnimation, QEasingCurve)
from PySide6.QtGui import (QPainter, QPainterPath, QPolygonF, QColor, QPen, QLinearGradient,
                           QTextDocument, QFont, QGuiApplication)
from PySide6 import QtGui
from PySide6.QtWidgets import QWidget, QLabel

import app_catalog
from i18n import tr, N_

ACCENT = "#00e5ff"
MUTED = "#8b95a1"
DOT_TAP, DOT_DTAP, DOT_HOLD = "#ffffff", "#ffaa00", "#b366ff"
OK_COLOR, WARN_COLOR = "#3ddc84", "#ffaa00"


# ------------------------------------------------------------------ форматування тексту
def dot(color):
    return f"<span style='color:{color}'>●</span>"


def muted_html(text):
    return f"<span style='color:#888888'>{text}</span>"


def error_html(text):
    return f"<span style='color:#ff3366'>✕</span>&nbsp;{text}"


def to_html(text):
    """Звичайний текст підказки (з \\n) -> HTML; HTML лишається як є."""
    if not text:
        return ""
    if QtGui.Qt.mightBeRichText(text):
        return text
    return html.escape(text).replace("\n", "<br>")


def hint_html(title="", lines=(), footer=""):
    """Типова підказка: жирний заголовок, рядки, приглушений підпис знизу."""
    parts = []
    if title:
        parts.append(f"<div style='font-weight:bold; color:#ffffff; margin-bottom:3px'>{title}</div>")
    for ln in lines:
        if ln:
            parts.append(f"<div style='margin-top:2px'>{ln}</div>")
    if footer:
        parts.append(f"<div style='color:{MUTED}; font-size:11px; margin-top:6px'>{footer}</div>")
    return "".join(parts)


def bubble_path(b, side, tail_at, tail=8, half=7, radius=9):
    """Контур бульбашки: заокруглений прямокутник b + стрілка. side — де бульбашка стоїть
    відносно елемента ("top" -> стрілка донизу і т.д.); None — без стрілки."""
    path = QPainterPath()
    path.addRoundedRect(b, radius, radius)
    if side is None:
        return path
    a = tail_at
    if side == "top":
        pts = [QPointF(b.left() + a - half, b.bottom() - 1), QPointF(b.left() + a, b.bottom() + tail),
               QPointF(b.left() + a + half, b.bottom() - 1)]
    elif side == "bottom":
        pts = [QPointF(b.left() + a - half, b.top() + 1), QPointF(b.left() + a, b.top() - tail),
               QPointF(b.left() + a + half, b.top() + 1)]
    elif side == "right":
        pts = [QPointF(b.left() + 1, b.top() + a - half), QPointF(b.left() - tail, b.top() + a),
               QPointF(b.left() + 1, b.top() + a + half)]
    else:
        pts = [QPointF(b.right() - 1, b.top() + a - half), QPointF(b.right() + tail, b.top() + a),
               QPointF(b.right() - 1, b.top() + a + half)]
    tail_path = QPainterPath()
    tail_path.addPolygon(QPolygonF(pts))
    tail_path.closeSubpath()
    return path.united(tail_path)


def paint_bubble(p, path, body, border_alpha=120):
    """Спільне малювання: м'яка тінь, темний градієнт, тонка бірюзова рамка."""
    p.setBrush(Qt.BrushStyle.NoBrush)
    for width, alpha in ((12, 18), (8, 26), (4, 40)):
        p.setPen(QPen(QColor(0, 0, 0, alpha), width, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
    grad = QLinearGradient(body.topLeft(), body.bottomLeft())
    grad.setColorAt(0.0, QColor(28, 33, 41, 250))
    grad.setColorAt(1.0, QColor(17, 20, 26, 252))
    p.setBrush(grad)
    p.setPen(QPen(QColor(0, 229, 255, border_alpha), 1.0))
    p.drawPath(path)


# ------------------------------------------------------------------ бульбашка
class HintBubble(QWidget):
    """Підказка зі стрілкою. show_for(віджет або QRect у глобальних координатах, html, сторона)."""
    MAX_W = 300      # максимальна ширина тексту
    PAD_X, PAD_Y = 12, 9
    TAIL = 8         # довжина стрілки
    TAIL_HALF = 7    # півширина основи стрілки
    SHADOW = 7       # запас під м'яку тінь
    RADIUS = 9
    GAP = 4          # відстань від елемента до кінчика стрілки

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowTransparentForInput |
                            Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.label = QLabel(self)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("QLabel { color: #dfe6ee; background: transparent; border: none; font-size: 12px; }")
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.side = "top"          # з якого боку від елемента стоїть бульбашка
        self.tail_at = 0.0         # положення стрілки вздовж краю бульбашки
        self.body = QRectF()
        self.owner = None          # ідентифікатор віджета, якому належить підказка

        self.anim = QPropertyAnimation(self, b"windowOpacity", self)
        self.anim.setDuration(130)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hide_connected = False

    # ---------------------------------------------------------------- API
    def show_for(self, target, text, prefer="top", owner=None):
        """target — QWidget або QRect у глобальних координатах."""
        if isinstance(target, QWidget):
            anchor = QRect(target.mapToGlobal(QPoint(0, 0)), target.size())
        else:
            anchor = QRect(target)
        text = to_html(text)
        if not text:
            self.hide_tip()
            return
        self.owner = owner
        self._layout(anchor, text, prefer)
        self._fade_in()

    def show_text(self, text, pos, align="top"):
        """Сумісність зі старим AnimatedToolTip: pos — глобальна точка, до якої веде стрілка."""
        side = {"top": "top", "right": "right", "left": "left", "bottom": "bottom"}.get(align, "top")
        self.show_for(QRect(pos, QSize(1, 1)), text, side)

    def hide_tip(self):
        self.owner = None
        if not self.isVisible():
            return
        self.anim.stop()
        self._disconnect()
        self.anim.setStartValue(self.windowOpacity())
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self._hide_now)
        self._hide_connected = True
        self.anim.start()

    # ---------------------------------------------------------------- розміщення
    def _text_size(self, text):
        doc = QTextDocument()
        doc.setDefaultFont(self.label.font())
        doc.setDefaultStyleSheet("body { font-size: 12px; }")
        doc.setHtml(f"<body>{text}</body>")
        doc.setDocumentMargin(0)
        w = min(self.MAX_W, int(doc.idealWidth()) + 2)
        self.label.setText(text)
        self.label.setFixedWidth(max(20, w))
        h = self.label.heightForWidth(self.label.width())
        if h <= 0:
            h = self.label.sizeHint().height()
        self.label.setFixedHeight(h)
        return QSize(self.label.width(), h)

    def _layout(self, anchor, text, prefer):
        ts = self._text_size(text)
        bw, bh = ts.width() + 2 * self.PAD_X, ts.height() + 2 * self.PAD_Y
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 4000, 3000)
        reach = self.GAP + self.TAIL

        def body_for(side):
            cx, cy = anchor.center().x(), anchor.center().y()
            if side == "top":
                return QRect(cx - bw // 2, anchor.top() - reach - bh, bw, bh)
            if side == "bottom":
                return QRect(cx - bw // 2, anchor.bottom() + reach + 1, bw, bh)
            if side == "right":
                return QRect(anchor.right() + reach + 1, cy - bh // 2, bw, bh)
            return QRect(anchor.left() - reach - bw, cy - bh // 2, bw, bh)

        def fits(side, r):
            m = 4
            if side in ("top", "bottom"):
                return r.top() >= area.top() + m and r.bottom() <= area.bottom() - m
            return r.left() >= area.left() + m and r.right() <= area.right() - m

        opposite = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
        order = [prefer, opposite.get(prefer, "bottom")] + [s for s in ("top", "bottom", "right", "left")
                                                             if s not in (prefer, opposite.get(prefer))]
        side, body = prefer, body_for(prefer)
        for s in order:
            r = body_for(s)
            if fits(s, r):
                side, body = s, r
                break

        # Уздовж краю бульбашка зсувається в межі екрана, а стрілка лишається навпроти елемента
        m = 4
        if side in ("top", "bottom"):
            body.moveLeft(max(area.left() + m, min(body.left(), area.right() - m - bw)))
            along = anchor.center().x() - body.left()
            lo, hi = self.RADIUS + self.TAIL_HALF, bw - self.RADIUS - self.TAIL_HALF
        else:
            body.moveTop(max(area.top() + m, min(body.top(), area.bottom() - m - bh)))
            along = anchor.center().y() - body.top()
            lo, hi = self.RADIUS + self.TAIL_HALF, bh - self.RADIUS - self.TAIL_HALF
        self.tail_at = float(max(lo, min(along, hi)))
        self.side = side

        # Вікно = бульбашка + запас під тінь + стрілка з потрібного боку
        s, t = self.SHADOW, self.TAIL
        left = s + (t if side == "right" else 0)
        top = s + (t if side == "bottom" else 0)
        win_w = bw + 2 * s + (t if side in ("left", "right") else 0)
        win_h = bh + 2 * s + (t if side in ("top", "bottom") else 0)
        self.body = QRectF(left, top, bw, bh)
        self.setGeometry(body.left() - left, body.top() - top, win_w, win_h)
        self.label.move(int(left + self.PAD_X), int(top + self.PAD_Y))

    def bubble_path(self):
        return bubble_path(self.body, self.side, self.tail_at, self.TAIL, self.TAIL_HALF, self.RADIUS)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_bubble(p, self.bubble_path(), self.body)
        p.end()

    # ---------------------------------------------------------------- анімація
    def _fade_in(self):
        self.anim.stop()
        self._disconnect()
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self.raise_()
        self.update()
        self.anim.setStartValue(self.windowOpacity())
        self.anim.setEndValue(1.0)
        self.anim.start()

    def _disconnect(self):
        if self._hide_connected:
            try:
                self.anim.finished.disconnect(self._hide_now)
            except (TypeError, RuntimeError):
                pass
            self._hide_connected = False

    def _hide_now(self):
        self._disconnect()
        self.hide()


def _ptr(obj):
    try:
        import shiboken6
        return shiboken6.getCppPointer(obj)[0]
    except Exception:
        return id(obj)


# ------------------------------------------------------------------ стандартні підказки Qt
class TooltipRouter(QObject):
    """Фільтр подій застосунку: підказки setToolTip() і віджети з методом vpt_hint()
    показуються бульбашкою HintBubble замість системної жовтої підказки.
    help_enabled() вимикає лише пояснення до дій (vpt_hint) — налаштування
    «Пояснення до дій при наведенні»."""

    def __init__(self, bubble, help_enabled=lambda: True, parent=None):
        super().__init__(parent)
        self.bubble = bubble
        self.help_enabled = help_enabled
        self._types = {QEvent.Type.ToolTip, QEvent.Type.Leave, QEvent.Type.MouseButtonPress,
                       QEvent.Type.Wheel, QEvent.Type.Hide, QEvent.Type.ApplicationDeactivate,
                       QEvent.Type.WindowDeactivate}

    def eventFilter(self, obj, event):
        t = event.type()
        if t not in self._types:
            return False
        if t == QEvent.Type.ToolTip:
            if not isinstance(obj, QWidget):
                return False
            provider = getattr(obj, "vpt_hint", None)
            if callable(provider):
                if not self.help_enabled():
                    return True
                try:
                    text = provider()
                except Exception:
                    text = ""
            else:
                text = obj.toolTip()
            if not text:
                return False
            side = obj.property("hintSide") or ("right" if obj.width() >= 220 else "top")
            self.bubble.show_for(obj, text, side, owner=_ptr(obj))
            return True
        if self.bubble.owner is None:
            return False
        if t in (QEvent.Type.Leave, QEvent.Type.Hide):
            if _ptr(obj) == self.bubble.owner:
                self.bubble.hide_tip()
        else:   # натискання, прокрутка, вікно втратило фокус
            self.bubble.hide_tip()
        return False


# ------------------------------------------------------------------ пояснення до дій
ACTION_HINTS = {
    "SYS:PROFILE_NEXT": N_("Перемикає на наступний профіль (після останнього — знову на перший)."),
    "SYS:PROFILE_PREV": N_("Перемикає на попередній профіль."),
    "SYS:PROFILE_GOTO:": N_("Одразу вмикає профіль, який ви виберете зі списку."),
    "SYS:PROFILE_HOLD:": N_("Поки кнопку тримаєте, діє інший профіль (вибирається зі списку) — як Shift на "
                         "клавіатурі дає інші символи. Відпустили — повертається попередній."),
    "ENC:MODE_TOGGLE": N_("Перемикає режим крутилки (напр. гучність → прокрутка → масштаб). Програма сама ставить це "
                       "на утримання натискання крутилки, коли ви додаєте їй другий режим — правим кліком по її центру."),
    "ENC:BRIGHTNESS": N_("Крутилка змінює яскравість монітора. З програмою — усіх моніторів (DDC/CI), "
                      "без програми — клавішами яскравості (екран ноутбука)."),
    "ENC:SCROLL": N_("Крутилка прокручує сторінку чи документ під курсором."),
    "ENC:ZOOM": N_("Крутилка збільшує та зменшує масштаб (Ctrl + / Ctrl −) у браузері й більшості програм."),
    "ENC:TIMELINE": N_("Крутилка натискає ← / → — покадрова перемотка у відеоредакторах і плеєрах."),
    "ENC:BRUSH": N_("Крутилка натискає [ / ] — розмір пензля у Photoshop, Krita тощо."),
    "ENC:UNDO_REDO": N_("Поворот ліворуч — скасувати (Ctrl+Z), праворуч — повторити (Ctrl+Y)."),
    "SYS:TASK": N_("Відкриває диспетчер завдань (Ctrl+Shift+Esc)."),
    "SYS:DESKTOP": N_("Згортає всі вікна й показує робочий стіл (Win+D)."),
    "SYS:SNIP": N_("Знімок частини екрана — «Ножиці» (Win+Shift+S)."),
    "SYS:LOCK": N_("Блокує комп'ютер (Win+L)."),
    "SYS:SLEEP": N_("Переводить комп'ютер у режим сну."),
    "MED:PLAY": N_("Пауза / відтворення в будь-якому плеєрі — як медіаклавіша на клавіатурі."),
    "MED:NEXT": N_("Наступний трек у плеєрі."),
    "MED:PREV": N_("Попередній трек у плеєрі."),
    "ENC:VOL": N_("Крутилка змінює загальну гучність Windows."),
    "MED:VOL_UP": N_("Гучність системи на крок вище."),
    "MED:VOL_DOWN": N_("Гучність системи на крок нижче."),
    "MED:MUTE": N_("Вмикає / вимикає звук системи. Коли звук вимкнено, кнопка на макеті позначається червоним."),
    "MED:MIC_MUTE": N_("Вимикає / вмикає мікрофон для всіх програм (Discord, Zoom, Teams…). "
                    "Стан видно на кнопці макета й в OSD."),
    "EXT:YT_": N_("Керує відео YouTube у браузері. Потрібне розширення «VPT Pad — YouTube Control» "
               "(кнопка «?» біля заголовка YouTube)."),
    "ENC:YT_": N_("Крутилка керує відео YouTube у браузері. Потрібне розширення «VPT Pad — YouTube Control»."),
    "ENC:APP:": N_("Крутилка змінює гучність лише вибраної програми (гри, Discord, браузера), не чіпаючи інші."),
    "APP_MUTE:": N_("Вимикає / вмикає звук лише вибраної програми."),
    "TEXT:": N_("Вводить збережений текст туди, де стоїть курсор (будь-якою мовою, з емодзі)."),
    "URL:": N_("Відкриває посилання в браузері за замовчуванням."),
    "EXE:": N_("Запускає програму (через її ярлик, з усіма параметрами) або відкриває файл чи папку."),
    "APP:": N_("Запускає програму з меню «Пуск» (зокрема з Microsoft Store)."),
    "CMD:": N_("Запускає програму командою Windows."),
    "MULTI:": N_("Запускає всі програми й посилання групи по черзі, з вашими затримками."),
    "MACRO:": N_("Виконує макрос — записану послідовність натискань і пауз (вкладка «Макроси»)."),
}


def _hint_for(act):
    if act in ACTION_HINTS:
        return tr(ACTION_HINTS[act])
    for key, text in ACTION_HINTS.items():
        if key.endswith(":") or key.endswith("_"):
            if act.startswith(key):
                return tr(text)
    if act.startswith("HOTKEY:"):
        from keyboard_view import combo_label
        return tr("Натискає {keys}.", keys=html.escape(combo_label(act.split(":", 1)[1])))
    return ""


def works_without_app(act, macros_cfg=None):
    """True — дія записується в пам'ять макропада і працює навіть без запущеної програми."""
    import board_sync
    if not act or act == "NONE":
        return False
    if act.startswith("MACRO:"):
        raw = (macros_cfg or {}).get(act.split(":", 1)[1])
        return bool(raw) and board_sync.macro_runs_on_board(raw)
    if act.startswith("ENC:") and act != "ENC:MODE_TOGGLE":
        spec = board_sync.rotation_to_board_spec(act, True)
    else:
        spec = board_sync.action_to_board_spec(act, macro_ids={})
    return spec not in ("SERIAL", "NONE")


def _macro_preview(raw):
    """Перші кроки макросу одним рядком: «Ctrl + A → Ctrl + C → Ввести текст …»."""
    try:
        import macro_editor
        data = macro_editor.load_macro(raw or "{}")
    except Exception:
        return tr(ACTION_HINTS["MACRO:"])
    steps = [e for e in data["events"] if e.get("type") != "delay"]
    if not steps:
        return tr("Макрос поки порожній — відкрийте редактор (олівець), щоб записати дії.")
    parts = [html.escape(macro_editor.describe_step(e)) for e in steps[:4]]
    text = " → ".join(parts)
    if len(steps) > 4:
        text += " … " + tr("(ще {n})", n=len(steps) - 4)
    mode = {"One Shot": tr("один раз"), "Repeat while held": tr("повторюється, поки тримаєте"),
            "Toggle": tr("повтор вмикається й вимикається натисканням")}.get(data["mode"], "")
    return text + "<br>" + tr("Режим: {mode}.", mode=mode)


def availability_line(act, macros_cfg=None):
    if works_without_app(act, macros_cfg):
        return f"{dot(OK_COLOR)} " + tr("Працює і без програми — зберігається в пам'яті макропада")
    return f"{dot(WARN_COLOR)} " + tr("Потрібна запущена програма VPT | Pad")


def action_hint(act, title="", macros_cfg=None):
    """HTML-пояснення до дії для підказки у списках дій."""
    if not act or act == "NONE":
        return ""
    footer = tr("Клік — вибрати · можна перетягнути на кнопку макета")
    lines = [_hint_for(act)]
    if app_catalog.is_folder(act):
        lines = [tr("Відкриває папку у Провіднику."), html.escape(act.split(":", 1)[1])]
    if act.startswith("TEXT:"):
        full = act.split(":", 1)[1]           # у списку й на кнопці текст скорочено — тут видно весь
        full = full if len(full) <= 400 else full[:400] + "…"
        title = ""
        lines.insert(0, "<b>" + html.escape(full).replace("\n", "<br>") + "</b>")
    if act.startswith("MACRO:") and macros_cfg is not None:
        lines = [_macro_preview(macros_cfg.get(act.split(":", 1)[1]))]
    if act.startswith("ENC:") and act != "ENC:MODE_TOGGLE":
        lines.append(tr("Дія для обертання — ставиться в центр крутилки"))
    lines.append(availability_line(act, macros_cfg))
    return hint_html(html.escape(title) if title else "", lines, footer)
