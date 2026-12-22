# tour.py
"""Покрокові підказки (екскурсія по програмі).

Вікно затемнюється, потрібний елемент підсвічується «прожектором», а поруч з'являється
картка з поясненням і кнопками «Назад / Далі / Пропустити». Картка сама вибирає сторону,
де вистачає місця, і завжди лишається в межах вікна; стрілка вказує на елемент.
Запускається автоматично при першому запуску програми і будь-коли — з меню «Довідка».
Клавіші: → / Enter — далі, ← — назад, Esc — закрити.
"""
from PySide6.QtCore import (Qt, Signal, QEvent, QPoint, QRect, QRectF, QVariantAnimation, QEasingCurve)
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen, QCursor
from PySide6.QtWidgets import QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QSizePolicy

import icons
from i18n import tr
from hints import bubble_path, paint_bubble, dot, DOT_TAP, DOT_DTAP, DOT_HOLD

CARD_W = 340


class TourStep:
    def __init__(self, title, body, targets=None, side="right"):
        self.title = title
        self.body = body
        self.targets = targets      # callable -> список віджетів (None — картка по центру)
        self.side = side            # бажана сторона картки відносно елемента


def build_steps(app):
    """Кроки екскурсії по головному вікну (app — MacroPadPro)."""
    def pad_buttons():
        return list(app.ui_pad_btns.values())

    def profiles():
        return list(getattr(app, "ui_profiles", [])) + [getattr(app, "btn_add_profile", None)]

    def library():
        return list(app.tab_btns.values()) + [app.stacked]

    return [
        TourStep(tr("Ласкаво просимо до VPT | Pad"),
                 tr("За хвилину покажемо головне: де вибирати дії, як призначити їх на кнопки й крутилки "
                 "та як працюють профілі.<br><br>Повернутися до підказок можна будь-коли — кнопка "
                 "<b>«?»</b> поруч із налаштуваннями. Там же — повна інструкція з картинками.")),
        TourStep(tr("Ваш макропад"),
                 tr("9 кнопок і 3 крутилки — розташовані так само, як на пристрої. "
                 "На кожній кнопці видно, що на ній призначено; у центрі крутилки — її поточний режим. "
                 "<b>Клікніть кнопку</b>, щоб вибрати її для налаштування, а <b>наведіть курсор</b> — "
                 "побачите всі її дії.<br><br>Точки в кутку кнопки: "
                 "{tap} клік, {dtap} подвійний клік, {hold} утримання.", tap=dot(DOT_TAP), dtap=dot(DOT_DTAP), hold=dot(DOT_HOLD)),
                 pad_buttons, side="left"),
        TourStep(tr("Крутилка має чотири зони"),
                 tr("<b>Верхня дуга</b> — натискання на крутилку.<br>"
                 "<b>Ліва й права зони</b> — дія на кожен крок повороту ліворуч / праворуч.<br>"
                 "<b>Центр</b> — що робить сама крутилка: гучність, прокрутка, яскравість тощо.<br><br>"
                 "Наведіть курсор на зону — підказка скаже, що це за зона і що на ній призначено."),
                 lambda: [app.ui_pad_btns.get("ENC_1")], side="left"),
        TourStep(tr("Бібліотека дій"),
                 tr("Дії згруповані за вкладками: <b>Система, Медіа, Клавіатура, Запуск, Макроси</b>. "
                 "Клікніть дію, щоб вибрати її, — або просто <b>перетягніть її мишею</b> на кнопку макета.<br><br>"
                 "Дії зі значком <b>крутилки</b> праворуч — для обертання: їх ставлять у центр крутилки.<br><br>"
                 "Наведіть курсор на дію — підказка пояснить, що вона робить і чи працює без програми."),
                 library, side="right"),
        TourStep(tr("Клік, подвійний клік, утримання"),
                 tr("Одна кнопка (або натискання крутилки) може виконувати до трьох різних дій. Спершу виберіть тут, на що "
                 "реагувати, а потім — саму дію."),
                 lambda: [app.trigger_selector_widget], side="right"),
        TourStep(tr("Збережіть призначення"),
                 tr("Коли вибрано кнопку й дію, натисніть <b>«Призначити»</b> — і кнопка одразу почне працювати.<br><br>"
                 "Прибрати дію: виберіть кнопку макета й натисніть <b>Del</b> (або правий клік → «Видалити "
                 "призначення»). Помилились — <b>Ctrl+Z</b> усе поверне."),
                 lambda: [app.btn_assign], side="right"),
        TourStep(tr("Профілі"),
                 tr("Профіль — окремий набір призначень, напр. для ігор, монтажу чи роботи. "
                 "Клік — увімкнути профіль, <b>«+»</b> — створити новий.<br><br>"
                 "<b>Правий клік</b> по профілю відкриває меню: перейменувати, прив'язати до програми (.exe) "
                 "для автоперемикання, дублювати, експорт / імпорт, готові набори."),
                 profiles, side="left"),
        TourStep(tr("Підключення і пам'ять макропада"),
                 tr("Тут видно, чи підключено макропад. Налаштування автоматично записуються в його пам'ять "
                 "(до 8 профілів), тож клавіші, медіа, перемикання профілів і прості макроси працюють "
                 "навіть без запущеної програми."),
                 lambda: [app.lbl_status], side="bottom"),
        TourStep(tr("Налаштування і довідка"),
                 tr("<b>Шестерня</b> — налаштування: автозапуск разом з Windows, екранний індикатор (OSD), "
                 "автоперемикання профілів, з якого профілю стартує макропад, оновлення прошивки.<br><br>"
                 "<b>Знак питання</b> — довідка: ці підказки ще раз і повна інструкція з картинками "
                 "та відповідями на часті питання."),
                 lambda: [app.btn_settings, getattr(app, "btn_main_help", None)], side="right"),
    ]


class _Card(QWidget):
    """Картка кроку: малює бульбашку зі стрілкою, вміст — звичайні віджети."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.side = None
        self.tail_at = 0.0
        self.body = QRectF()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_bubble(p, bubble_path(self.body, self.side, self.tail_at, 10, 9, 12), self.body, 170)
        p.end()


class GuidedTour(QWidget):
    finished = Signal(bool)      # True — пройдено до кінця, False — пропущено
    open_manual = Signal()

    TAIL = 10
    GAP = 12
    MARGIN = 12

    def __init__(self, host, steps):
        super().__init__(host)
        self.host = host
        self.steps = steps
        self.index = 0
        self.spot = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))

        self.glow = 0.0
        self.pulse = QVariantAnimation(self)
        self.pulse.setDuration(1800)
        self.pulse.setKeyValueAt(0.0, 0.0)
        self.pulse.setKeyValueAt(0.5, 1.0)
        self.pulse.setKeyValueAt(1.0, 0.0)
        self.pulse.setLoopCount(-1)
        self.pulse.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.pulse.valueChanged.connect(self._on_pulse)

        self.card = _Card(self)
        self.content = QWidget(self.card)
        self.content.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(self.content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.lbl_step = QLabel()
        self.lbl_step.setStyleSheet("color: #8b95a1; font-size: 12px; background: transparent;")
        top.addWidget(self.lbl_step)
        top.addStretch()
        self.btn_close = QPushButton("")
        self.btn_close.setIcon(icons.icon("close", "#8b95a1"))
        self.btn_close.setFixedSize(24, 24)
        self.btn_close.setToolTip(tr("Закрити підказки (Esc)"))
        self.btn_close.setStyleSheet("QPushButton { border: none; background: transparent; padding: 0; border-radius: 4px; }"
                                     "QPushButton:hover { background: #2a2f36; }")
        self.btn_close.clicked.connect(lambda: self.finish(False))
        top.addWidget(self.btn_close)
        lay.addLayout(top)

        self.lbl_title = QLabel()
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: bold; background: transparent;")
        lay.addWidget(self.lbl_title)

        self.lbl_body = QLabel()
        self.lbl_body.setWordWrap(True)
        self.lbl_body.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_body.setStyleSheet("color: #cfd6de; font-size: 13px; background: transparent;")
        self.lbl_body.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        lay.addWidget(self.lbl_body)
        lay.addSpacing(4)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.btn_skip = self._button(tr("Пропустити"), "link")
        self.btn_skip.clicked.connect(lambda: self.finish(False))
        bottom.addWidget(self.btn_skip)
        bottom.addStretch()
        self.btn_manual = self._button(tr("Інструкція"), "ghost")
        self.btn_manual.setIcon(icons.icon("document", "#d6d6d6"))
        self.btn_manual.clicked.connect(self._open_manual)
        bottom.addWidget(self.btn_manual)
        self.btn_back = self._button(tr("Назад"), "ghost")
        self.btn_back.clicked.connect(self.back)
        bottom.addWidget(self.btn_back)
        self.btn_next = self._button(tr("Далі"), "primary")
        self.btn_next.clicked.connect(self.next)
        bottom.addWidget(self.btn_next)
        lay.addLayout(bottom)

        host.installEventFilter(self)
        self.setGeometry(host.rect())

    def _button(self, text, kind):
        b = QPushButton(text)
        b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)    # стрілки й Enter обробляє сам оверлей
        b.setFixedHeight(32)
        if kind == "primary":
            b.setStyleSheet("QPushButton { background: #00e5ff; color: #061014; border: none; border-radius: 6px;"
                            " padding: 0 18px; font-weight: bold; font-size: 13px; }"
                            "QPushButton:hover { background: #5ff0ff; }")
        elif kind == "ghost":
            b.setStyleSheet("QPushButton { background: transparent; color: #e6ebf0; border: 1px solid #3a414b;"
                            " border-radius: 6px; padding: 0 12px; font-weight: bold; font-size: 13px; }"
                            "QPushButton:hover { border: 1px solid #00e5ff; background: #1c2129; }")
        else:
            b.setStyleSheet("QPushButton { background: transparent; color: #8b95a1; border: none; padding: 0 4px;"
                            " font-size: 12px; font-weight: normal; }"
                            "QPushButton:hover { color: #ffffff; }")
        return b

    # ---------------------------------------------------------------- керування
    def start(self):
        self.setGeometry(self.host.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.pulse.start()
        self.go(0)

    def go(self, index):
        self.index = max(0, min(index, len(self.steps) - 1))
        step = self.steps[self.index]
        last = self.index == len(self.steps) - 1
        self.lbl_step.setText(tr("Крок {n} з {total}", n=self.index + 1, total=len(self.steps)))
        self.lbl_title.setText(step.title)
        self.lbl_body.setText(step.body)
        self.btn_back.setVisible(self.index > 0)
        self.btn_skip.setVisible(not last)
        self.btn_manual.setVisible(last)
        self.btn_next.setText(tr("Готово") if last else (tr("Почати") if self.index == 0 else tr("Далі")))
        self.relayout()

    def next(self):
        if self.index >= len(self.steps) - 1:
            self.finish(True)
        else:
            self.go(self.index + 1)

    def back(self):
        if self.index > 0:
            self.go(self.index - 1)

    def finish(self, completed):
        self.pulse.stop()
        try:
            self.host.removeEventFilter(self)
        except RuntimeError:
            pass
        self.hide()
        self.finished.emit(completed)
        self.deleteLater()

    def _open_manual(self):
        self.open_manual.emit()

    # ---------------------------------------------------------------- геометрія
    def _target_rect(self, step):
        if step.targets is None:
            return None
        rect = QRect()
        for w in step.targets() or []:
            if w is None or not w.isVisible():
                continue
            r = QRect(w.mapTo(self.host, QPoint(0, 0)), w.size())
            rect = r if rect.isNull() else rect.united(r)
        if rect.isNull():
            return None
        return rect.adjusted(-6, -6, 6, 6).intersected(self.rect().adjusted(2, 2, -2, -2))

    def relayout(self):
        step = self.steps[self.index]
        self.spot = self._target_rect(step)

        # розмір вмісту картки при фіксованій ширині
        pad = 18
        inner_w = CARD_W - 2 * pad
        self.content.setFixedWidth(inner_w)
        self.content.layout().activate()
        inner_h = self.content.layout().heightForWidth(inner_w)
        if inner_h <= 0:
            inner_h = self.content.sizeHint().height()
        self.content.setFixedHeight(inner_h)
        bw, bh = CARD_W, inner_h + 2 * pad

        area = self.rect().adjusted(self.MARGIN, self.MARGIN, -self.MARGIN, -self.MARGIN)
        side, body = None, None
        if self.spot is not None:
            s = self.spot
            reach = self.GAP + self.TAIL

            def body_for(sd):
                if sd == "right":
                    return QRect(s.right() + reach, s.center().y() - bh // 2, bw, bh)
                if sd == "left":
                    return QRect(s.left() - reach - bw, s.center().y() - bh // 2, bw, bh)
                if sd == "bottom":
                    return QRect(s.center().x() - bw // 2, s.bottom() + reach, bw, bh)
                return QRect(s.center().x() - bw // 2, s.top() - reach - bh, bw, bh)

            def fits(sd, r):
                if sd in ("left", "right"):
                    return r.left() >= area.left() and r.right() <= area.right() and bh <= area.height()
                return r.top() >= area.top() and r.bottom() <= area.bottom() and bw <= area.width()

            for sd in [step.side, "right", "left", "bottom", "top"]:
                r = body_for(sd)
                if fits(sd, r):
                    side, body = sd, r
                    break
        if body is None:
            # без цілі або ніде не вміщається поруч — по центру вікна (чи внизу, якщо є ціль)
            side = None
            y = (self.height() - bh) // 2 if self.spot is None else area.bottom() - bh
            body = QRect((self.width() - bw) // 2, y, bw, bh)

        # уздовж краю — в межах вікна; стрілка навпроти цілі
        if side in ("left", "right"):
            body.moveTop(max(area.top(), min(body.top(), area.bottom() - bh)))
            along = self.spot.center().y() - body.top()
            span = bh
        elif side in ("top", "bottom"):
            body.moveLeft(max(area.left(), min(body.left(), area.right() - bw)))
            along = self.spot.center().x() - body.left()
            span = bw
        else:
            along, span = 0, 0
        tail_at = float(max(24, min(along, span - 24))) if side else 0.0

        # вікно картки = тіло + місце під стрілку з потрібного боку + запас під тінь
        sh, t = 8, self.TAIL
        left = sh + (t if side == "right" else 0)
        top = sh + (t if side == "bottom" else 0)
        cw = bw + 2 * sh + (t if side in ("left", "right") else 0)
        ch = bh + 2 * sh + (t if side in ("top", "bottom") else 0)
        self.card.side = {"right": "right", "left": "left", "bottom": "bottom", "top": "top"}.get(side)
        self.card.tail_at = tail_at
        self.card.body = QRectF(left, top, bw, bh)
        self.card.setGeometry(body.left() - left, body.top() - top, cw, ch)
        self.content.move(left + pad, top + pad)
        self.card.update()
        self.update()

    # ---------------------------------------------------------------- події
    def eventFilter(self, obj, event):
        if obj is self.host and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.host.rect())
            self.relayout()
        return False

    def _on_pulse(self, v):
        self.glow = float(v)
        if self.spot is not None:
            self.update(self.spot.adjusted(-14, -14, 14, 14))

    def keyPressEvent(self, event):
        k = event.key()
        if k == Qt.Key.Key_Escape:
            self.finish(False)
        elif k in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.next()
        elif k == Qt.Key.Key_Left:
            self.back()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        event.accept()      # під час екскурсії вікно під затемненням не реагує на кліки

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        if self.spot is not None:
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(self.spot), 12, 12)
            shade = shade.subtracted(hole)
        p.fillPath(shade, QColor(4, 7, 10, 185))
        if self.spot is not None:
            r = QRectF(self.spot)
            for i, base in ((7, 40), (4, 70)):
                a = int(base * (0.4 + 0.6 * self.glow))
                p.setPen(QPen(QColor(0, 229, 255, a), i))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 12, 12)
            p.setPen(QPen(QColor(0, 229, 255, 230), 2))
            p.drawRoundedRect(r, 12, 12)
        p.end()
