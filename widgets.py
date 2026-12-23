import os
import html
import math
import ctypes
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, 
                             QPushButton, QLabel, QScrollArea, QFrame, 
                             QComboBox, QLineEdit, QMenu, QDialog, QSizePolicy, QInputDialog,
                             QWidgetAction, QCheckBox, QPlainTextEdit)
from PySide6.QtCore import (Qt, Signal, QTimer, QThread, QVariantAnimation, QPropertyAnimation, 
                            QEasingCurve, QPoint, QPointF, QSize, QRect, QRectF)
from PySide6.QtGui import (QPainter, QPainterPath, QPolygonF, QColor, QPen, 
                           QCursor, QFont, QMouseEvent, QAction, QIcon)

from PySide6.QtGui import QPainter, QColor, QPen, QFont, QRadialGradient, QLinearGradient, QCursor, QMouseEvent

from config import OVERLAY_STYLE, ACCENT, TEXT_MAIN, TEXT_SUB, BTN_DANGER, BG_HOVER, BG_MAIN
import hints
import icons
from i18n import tr, is_default_profile_name, LANGUAGES, language
from icons import ICON_COLOR, ICON_MUTED, ICON_ACCENT, ICON_DANGER
ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
# Лише файл: вбудовані data:-картинки таблиці стилів Qt не підтримують — галочки в налаштуваннях не було видно
CHECKMARK_URL = os.path.join(ASSETS_DIR, "checkmark.svg").replace("\\", "/")

class ProfileWidget(QFrame):
    """Рядок списку профілів: номер і назва. Коли місця мало, видно лише номер, а назва
    відкривається разом з усім списком (ширину задає MacroPadPro.update_dynamic_layout)."""
    clicked = Signal(int)
    SIZE = 40              # висота рядка і його ширина, коли видно лише номер
    MIN_W, MAX_W = 118, 260
    READABLE_W = 190       # стільки назвам досить, щоб показувати їх постійно

    def __init__(self, index, name, main_app, parent=None):
        super().__init__(parent)
        self.index = index
        self.name = name
        self.main_app = main_app
        self.is_active = None

        self.setObjectName("profileFrame")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self.lbl_num = QLabel(str(self.index + 1), self)
        self.lbl_num.setObjectName("profileNum")
        self.lbl_num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_num.setGeometry(0, 0, self.SIZE, self.SIZE)

        self.lbl_name = QLabel("", self)
        self.lbl_name.setObjectName("profileName")
        self.lbl_name.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.lbl_link = QLabel(self)            # профіль вмикається сам разом з програмою
        self.lbl_link.setStyleSheet("background: transparent; border: none;")
        self.lbl_link.setPixmap(icons.icon("link", ICON_MUTED).pixmap(QSize(14, 14), self.devicePixelRatioF()))
        self.lbl_link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for lbl in (self.lbl_num, self.lbl_name, self.lbl_link):
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.lbl_name.hide()
        self.lbl_link.hide()

        self.set_active(False)
        self.setFixedSize(self.SIZE, self.SIZE)

    def app_bind(self):
        profiles = self.main_app.config.get("PROFILES", [])
        return profiles[self.index].get("app_bind", "") if self.index < len(profiles) else ""

    def display_name(self):
        name = self.name.strip()
        # «4  Профіль 4» — номер і так поруч
        return tr("Профіль") if not name or is_default_profile_name(name) else name

    def natural_width(self):
        """Скільки треба рядку, щоб назву було видно повністю."""
        self.lbl_name.ensurePolished()
        text_w = self.lbl_name.fontMetrics().horizontalAdvance(self.display_name())
        return self.SIZE + text_w + 14 + (20 if self.app_bind() else 0)

    def set_open_width(self, width):
        """Ширина відкритого рядка: назва обрізається один раз, а не на кожному кадрі анімації."""
        link = bool(self.app_bind())
        room = width - self.SIZE - 12 - (20 if link else 0)
        self.lbl_name.ensurePolished()
        self.lbl_name.setText(self.lbl_name.fontMetrics().elidedText(
            self.display_name(), Qt.TextElideMode.ElideRight, room))
        self.lbl_name.setGeometry(self.SIZE, 0, room + 2, self.SIZE)
        self.lbl_link.setGeometry(width - 28, 0, 20, self.SIZE)
        self._has_link = link
        self.set_row_width(self.width())

    def set_row_width(self, width):
        self.setFixedWidth(width)
        opened = width > self.SIZE + 8
        self.lbl_name.setVisible(opened)
        self.lbl_link.setVisible(opened and getattr(self, "_has_link", False))

    def refresh_hint(self):
        """Підказка: повна назва (у вузькому вікні видно лише номер), прив'язка і про меню."""
        from board_sync import BOARD_MAX_PROFILES
        bind = self.app_bind()
        lines = []
        if bind:
            lines.append(tr("Вмикається сам у програмі <b>{exe}</b>", exe=html.escape(bind)))
        if self.index >= BOARD_MAX_PROFILES:
            lines.append(tr("Працює лише з програмою: у пам'яті макропада зберігаються перші {n} профілів",
                            n=BOARD_MAX_PROFILES))
        self.setProperty("hintSide", "left")
        self.setToolTip(hints.hint_html(f"{self.index + 1}. {html.escape(self.name)}", lines,
                                        tr("Клік — увімкнути · правий клік — меню")))

    def set_active(self, state):
        if state == self.is_active:
            return
        self.is_active = state
        self.setProperty("active", str(state).lower())
        self.lbl_num.setProperty("active", str(state).lower())
        self.lbl_name.setProperty("active", str(state).lower())
        self.style().unpolish(self)
        self.style().polish(self)
        self.lbl_num.style().unpolish(self.lbl_num)
        self.lbl_num.style().polish(self.lbl_num)
        self.lbl_name.style().unpolish(self.lbl_name)
        self.lbl_name.style().polish(self.lbl_name)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.index)
        elif e.button() == Qt.MouseButton.RightButton:
            self.show_menu(e.globalPosition().toPoint())
        super().mousePressEvent(e)

    def bind_app(self):
        profiles = self.main_app.config.get("PROFILES", [])
        current = profiles[self.index].get("app_bind", "")
        
        dialog = AppBindDialog(current, self)
        if dialog.exec():
            self.main_app.bind_profile(self.index, dialog.get_exe_name())

    def show_menu(self, pos):
        from config import BUILTIN_PRESETS
        menu = QMenu(self)
        profiles = self.main_app.config.get("PROFILES", [])
        bind = profiles[self.index].get("app_bind", "") if self.index < len(profiles) else ""
        a_bind = QAction(icons.icon("link", ICON_ACCENT if bind else ICON_COLOR),
                         tr("Прив'язано до {exe}…", exe=bind) if bind else tr("Прив'язати до програми (.exe)…"), menu)
        a_ren = QAction(icons.icon("rename", ICON_COLOR), tr("Перейменувати…"), menu)
        a_dup = QAction(icons.icon("copy", ICON_COLOR), tr("Дублювати профіль"), menu)
        a_exp = QAction(icons.icon("export", ICON_COLOR), tr("Експорт профілю (.json)…"), menu)

        preset_menu = menu.addMenu(icons.icon("sparkles", ICON_ACCENT), tr("Завантажити готовий набір"))
        preset_actions = {}
        for p_name in BUILTIN_PRESETS.keys():
            act_p = preset_menu.addAction(icons.icon("layers", ICON_MUTED), tr(p_name))
            preset_actions[act_p] = p_name

        a_clear = QAction(icons.icon("eraser", ICON_COLOR), tr("Очистити призначення"), menu)
        a_del = QAction(icons.icon("trash", ICON_DANGER), tr("Видалити профіль"), menu)
        a_del.setObjectName("danger")

        menu.addAction(a_bind)
        menu.addAction(a_ren)
        menu.addAction(a_dup)
        menu.addSeparator()
        menu.addAction(a_exp)
        menu.addSeparator()
        menu.addAction(a_clear)
        menu.addAction(a_del)

        a_del.setEnabled(len(profiles) > 1)

        menu_size = menu.sizeHint()
        shifted_pos = QPoint(pos.x() - menu_size.width(), pos.y())
        action = menu.exec(shifted_pos)
        menu.deleteLater()
        if action is None:
            return
        if action == a_ren:
            self.rename_profile()
        elif action == a_bind:
            self.bind_app()
        elif action == a_dup and hasattr(self.main_app, 'duplicate_profile'):
            self.main_app.duplicate_profile(self.index)
        elif action == a_exp and hasattr(self.main_app, 'export_profile'):
            self.main_app.export_profile(self.index)
        elif action in preset_actions and hasattr(self.main_app, 'apply_preset_to_profile'):
            used = self.index < len(profiles) and profiles[self.index].get("actions")
            if not used or self.main_app.confirm(
                    tr("Готовий набір"),
                    tr("Замінити всі призначення профілю «{name}» набором «{preset}»?",
                       name=self.name, preset=tr(preset_actions[action]))):
                self.main_app.apply_preset_to_profile(self.index, preset_actions[action])
        elif action == a_clear and hasattr(self.main_app, 'clear_profile'):
            if self.main_app.confirm(tr("Очистити профіль"),
                                     tr("Прибрати всі призначення з профілю «{name}»?\n\n"
                                     "Перемикання профілів на кнопках залишиться.", name=self.name)):
                self.main_app.clear_profile(self.index)
        elif action == a_del and hasattr(self.main_app, 'delete_profile'):
            if self.main_app.confirm(tr("Видалити профіль"),
                                     tr("Видалити профіль «{name}»?\n\nЦю дію не можна скасувати. "
                                     "Порада: спершу експортуйте його у файл.", name=self.name)):
                self.main_app.delete_profile(self.index)

    def rename_profile(self):
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(self, tr("Перейменувати"), tr("Нова назва профілю:"), text=self.name)
        if ok and text.strip():
            self.name = text.strip()
            self.main_app.rename_profile(self.index, self.name)
            self.refresh_hint()


class AddProfileButton(QPushButton):
    """«+» під списком профілів; у відкритому списку — ще й слово «Додати»."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("addProfileBtn")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedSize(ProfileWidget.SIZE, ProfileWidget.SIZE)

    def set_row_width(self, width):
        self.setFixedWidth(width)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(ACCENT if self.underMouse() else "#888888")
        pen = QPen(color, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        c = ProfileWidget.SIZE / 2
        p.drawLine(QPointF(c - 6, c), QPointF(c + 6, c))
        p.drawLine(QPointF(c, c - 6), QPointF(c, c + 6))
        if self.width() > ProfileWidget.SIZE + 8:
            p.setPen(color)
            p.setFont(self.font())
            p.drawText(QRectF(ProfileWidget.SIZE, 0, self.width() - ProfileWidget.SIZE, self.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, tr("Додати"))


class ProfilesScroll(QScrollArea):
    """Область списку профілів; повідомляє, коли на неї навели курсор."""
    hovered = Signal(bool)

    def enterEvent(self, e):
        super().enterEvent(e)
        self.hovered.emit(True)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.hovered.emit(False)


class Toast(QFrame):
    """Коротке повідомлення внизу вікна з однією кнопкою («Скасувати»). Зникає саме; поки на ньому
    курсор — чекає."""
    SHOW_MS = 5000
    H = 42

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setStyleSheet(OVERLAY_STYLE)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 8, 0)
        lay.setSpacing(10)
        self.lbl_icon = QLabel()
        self.lbl_icon.setFixedSize(18, 18)
        self.lbl_text = QLabel()
        self.lbl_text.setObjectName("toastText")
        self.btn = QPushButton()
        self.btn.setObjectName("toastBtn")
        self.btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn.clicked.connect(self._on_click)
        lay.addWidget(self.lbl_icon)
        lay.addWidget(self.lbl_text, stretch=1)
        lay.addWidget(self.btn)
        self._action = None
        self._text = ""
        self._at_top, self._center = False, None
        self._shown = 0.0             # 0 — за краєм вікна, 1 — на місці
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._slide)
        self.anim.finished.connect(lambda: self.hide() if self._shown < 0.01 else None)
        self.hide()

    def show_message(self, text, button="", action=None, icon_name="", ms=SHOW_MS):
        self._text, self._action = text, action
        self.lbl_icon.setVisible(bool(icon_name))
        if icon_name:
            self.lbl_icon.setPixmap(icons.icon(icon_name, ICON_MUTED).pixmap(QSize(18, 18), self.devicePixelRatioF()))
        self.btn.setText(button)
        self.btn.setVisible(bool(button))
        self.show()
        self.raise_()
        self.place(self._at_top, self._center)
        self._animate(1.0)
        self.timer.start(ms)

    def dismiss(self):
        self.timer.stop()
        if self.isVisible():
            self._animate(0.0)

    def place(self, at_top=False, center=None):
        """Знизу під макетом (center — його середина); коли там відкрито клавіатуру — згори."""
        self._at_top, self._center = at_top, center
        if self.isHidden():
            return
        self.raise_()
        area = self.parentWidget()
        for w in (self.lbl_text, self.btn):
            w.ensurePolished()
        fm = self.lbl_text.fontMetrics()
        extra = 22 + (28 if not self.lbl_icon.isHidden() else 0) + \
            (self.btn.sizeHint().width() + 10 if not self.btn.isHidden() else 0) + 8
        text_w = min(fm.horizontalAdvance(self._text) + 4, max(60, area.width() - 40 - extra))
        self.lbl_text.setText(fm.elidedText(self._text, Qt.TextElideMode.ElideRight, text_w))
        w = text_w + extra
        hidden = -self.H if at_top else area.height()
        rest = 12 if at_top else area.height() - self.H - 14
        x = (area.width() // 2 if center is None else center) - w // 2
        self.setGeometry(max(12, min(x, area.width() - w - 12)), round(hidden + (rest - hidden) * self._shown), w, self.H)

    def _slide(self, value):
        self._shown = float(value)
        self.place(self._at_top, self._center)

    def _animate(self, target):
        self.anim.stop()
        self.anim.setStartValue(self._shown)
        self.anim.setEndValue(target)
        self.anim.start()

    def _on_click(self):
        action = self._action
        self.dismiss()
        if action is not None:
            action()

    def enterEvent(self, e):
        super().enterEvent(e)
        self.timer.stop()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        if self._shown > 0.5 and not self.timer.isActive():
            self.timer.start(1500)

class ArrowWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(20, 20)
        self.angle = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(250)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.anim.valueChanged.connect(self.set_angle)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_angle(self, angle):
        self.angle = angle
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        p.rotate(self.angle)
        
        pen = QPen(QColor("#ffffff"), 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        
        p.drawLine(-5, -2, 0, 3)
        p.drawLine(0, 3, 5, -2)

class AnimatedComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.arrow = ArrowWidget(self)
        self.setStyleSheet("QComboBox::down-arrow { image: none; }")
        
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.arrow.move(self.width() - 25, (self.height() - 20) // 2)
        
    def showPopup(self):
        super().showPopup()
        self.arrow.anim.stop()
        self.arrow.anim.setStartValue(self.arrow.angle)
        self.arrow.anim.setEndValue(180.0)
        self.arrow.anim.start()
        
    def hidePopup(self):
        super().hidePopup()
        self.arrow.anim.stop()
        self.arrow.anim.setStartValue(self.arrow.angle)
        self.arrow.anim.setEndValue(0.0)
        self.arrow.anim.start()
        
    def wheelEvent(self, event):
        event.ignore()

class OSDOverlay(QWidget):
    """Спливаючий напівпрозорий Mini-HUD (OSD) поверх вікон та ігор."""
    def __init__(self, main_app):
        super().__init__(None)
        self.main_app = main_app
        self.setWindowFlags(
            Qt.WindowType.ToolTip |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(310, 74)

        self.mode = "status"
        self.title = ""
        self.val = 0.0
        self.icon_text = "volume"
        self.app_icon = None
        self.is_danger = False

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.fade_out)

        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self._hide_connected = False
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def show_osd(self, mode, title, val=0.0, icon_text="volume", is_danger=False, app_icon=None):
        if not self.main_app.config.get("show_osd", True):
            return
        self.mode = mode
        self.title = title
        self.val = max(0.0, min(1.0, float(val))) if val is not None else 0.0
        self.icon_text = icon_text
        self.is_danger = is_danger
        self.app_icon = app_icon

        from PySide6.QtWidgets import QApplication
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 28, geo.top() + 28)

        self.anim.stop()
        self._disconnect_hide()

        self.update()
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self.anim.setStartValue(self.windowOpacity())
        self.anim.setEndValue(0.96)
        self.anim.start()
        self.hide_timer.start(1500)

    def _disconnect_hide(self):
        # Відключаємо лише якщо підключали — інакше PySide пише попередження в лог
        if self._hide_connected:
            self.anim.finished.disconnect(self.hide)
            self._hide_connected = False

    def fade_out(self):
        self.anim.stop()
        self._disconnect_hide()
        self.anim.setStartValue(self.windowOpacity())
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self.hide)
        self._hide_connected = True
        self.anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        border_col = QColor(BTN_DANGER) if self.is_danger else QColor(ACCENT)

        bg_grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg_grad.setColorAt(0.0, QColor(18, 22, 28, 240))
        bg_grad.setColorAt(1.0, QColor(10, 12, 16, 248))
        p.setBrush(bg_grad)
        p.setPen(QPen(border_col, 1.6))
        p.drawRoundedRect(rect, 14, 14)

        # Іконка зліва
        icon_rect = QRectF(16, 17, 40, 40)
        p.setBrush(QColor(border_col.red(), border_col.green(), border_col.blue(), 35))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(icon_rect, 10, 10)

        if self.app_icon and not self.app_icon.isNull():
            pix = self.app_icon.pixmap(26, 26)
            p.drawPixmap(int(icon_rect.center().x() - 13), int(icon_rect.center().y() - 13), pix)
        elif icons.has_icon(self.icon_text):
            icons.paint_icon(p, self.icon_text, icon_rect.adjusted(9, 9, -9, -9), border_col.name())
        else:
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Segoe UI Emoji", 16))
            p.drawText(icon_rect, Qt.AlignmentFlag.AlignCenter, self.icon_text)

        if self.mode in ("volume", "progress"):
            # Заголовок + відсотки ("progress" — без відсотків, напр. позиція у відео)
            p.setFont(QFont("Arial", 10, QFont.Weight.Bold))
            p.setPen(QColor("#ffffff"))
            title_w = 175 if self.mode == "volume" else 225
            p.drawText(QRectF(68, 15, title_w, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(self.title, Qt.TextElideMode.ElideRight, title_w))

            if self.mode == "volume":
                pct_str = f"{int(round(self.val * 100))}%"
                p.setPen(border_col)
                p.setFont(QFont("Arial", 11, QFont.Weight.Bold))
                p.drawText(QRectF(235, 15, 58, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, pct_str)

            # Прогрес-бар
            bar_bg = QRectF(68, 44, 224, 8)
            p.setBrush(QColor("#262a30"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(bar_bg, 4, 4)

            if self.val > 0:
                fill_w = max(8.0, bar_bg.width() * self.val)
                p.setBrush(border_col)
                p.drawRoundedRect(QRectF(68, 44, fill_w, 8), 4, 4)
        else:
            # Один рядок, або заголовок + дрібніший підпис (після "\n"), напр. назва відео
            head, _, sub = self.title.partition("\n")
            p.setFont(QFont("Arial", 11, QFont.Weight.Bold))
            p.setPen(border_col if self.is_danger else QColor("#ffffff"))
            head = p.fontMetrics().elidedText(head, Qt.TextElideMode.ElideRight, 225)
            if sub:
                p.drawText(QRectF(68, 14, 225, 24), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, head)
                p.setFont(QFont("Arial", 9))
                p.setPen(QColor("#9aa0a6"))
                p.drawText(QRectF(68, 37, 225, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, 225))
            else:
                p.drawText(QRectF(68, 12, 225, 50), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, head)
        p.end()

class StatusDot(QWidget):
    """Кругла позначка стану, намальована вектором. Символ «●» у підписі залежав від шрифту:
    у Windows він брався із запасного шрифту і зверху обрізався."""

    def __init__(self, color="#888888", size=10, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._d = size
        self._on = True
        self.setFixedSize(size + 4, size + 4)          # запас під згладжування і м'яке світіння
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def color(self):
        return self._color.name()

    def set_color(self, color):
        if QColor(color) != self._color:
            self._color = QColor(color)
            self.update()

    def set_on(self, on):
        if on != self._on:
            self._on = on
            self.update()

    def toggle(self):
        self.set_on(not self._on)

    def paintEvent(self, event):
        if not self._on:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2.0, self.height() / 2.0)
        p.setPen(Qt.PenStyle.NoPen)
        halo = QColor(self._color)
        halo.setAlpha(60)
        p.setBrush(halo)
        p.drawEllipse(c, self._d / 2.0 + 1.6, self._d / 2.0 + 1.6)
        p.setBrush(self._color)
        p.drawEllipse(c, self._d / 2.0, self._d / 2.0)
        p.end()


class StatusIndicator(QWidget):
    """Стан зв'язку з макропадом у заголовку: кругла позначка + підпис."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addStretch()
        self.dot = StatusDot("#888888", 10)
        lay.addWidget(self.dot, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.label = QLabel()
        self.label.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        lay.addWidget(self.label, alignment=Qt.AlignmentFlag.AlignVCenter)

    def set_state(self, text, color):
        self.dot.set_color(color)
        if self.label.text() != text:
            self.label.setText(text)

    def text(self):
        return self.label.text()


class EncoderCompoundWidget(QWidget):
    leftClicked = Signal(str)
    rightClicked = Signal(str)

    def __init__(self, enc_base_id, main_app, parent=None):
        super().__init__(parent)
        self.enc_base_id = enc_base_id
        self.bid = enc_base_id
        self.main_app = main_app
        self.setFixedSize(90, 90)
        self.setMouseTracking(True)
        self.hover_part = None
        self.drag_hover_part = None
        self.drag_hover_valid = True
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        
        self.pulse_alpha = 0
        self.pulse_targets = {}
        self.pulse_anim = QVariantAnimation(self)
        self.pulse_anim.setDuration(1200)
        self.pulse_anim.setLoopCount(2) 
        self.pulse_anim.setKeyValueAt(0.0, 0)
        self.pulse_anim.setKeyValueAt(0.5, 200)
        self.pulse_anim.setKeyValueAt(1.0, 0)
        self.pulse_anim.valueChanged.connect(self._update_pulse)

        # Підсвітка фізичних дій на платі: натискання SW та обертання
        self.hw_pressed = False
        self.hw_sw_glow = 0.0
        self.hw_sw_anim = QVariantAnimation(self)
        self.hw_sw_anim.setDuration(260)
        self.hw_sw_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hw_sw_anim.setStartValue(1.0)
        self.hw_sw_anim.setEndValue(0.0)
        self.hw_sw_anim.valueChanged.connect(self._update_hw_sw_glow)

        self.hw_rot_part = None
        self.hw_rot_glow = 0.0
        self.hw_knob_angle = 90.0     # положення "риски" на ручці, градуси
        self.hw_rot_anim = QVariantAnimation(self)
        self.hw_rot_anim.setDuration(320)
        self.hw_rot_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hw_rot_anim.setStartValue(1.0)
        self.hw_rot_anim.setEndValue(0.0)
        self.hw_rot_anim.valueChanged.connect(self._update_hw_rot_glow)

        # Сплин поглинання
        self.drop_ripple_progress = 0.0
        self.drop_ripple_target = None
        self.drop_anim = QVariantAnimation(self)
        self.drop_anim.setDuration(350)
        self.drop_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.drop_anim.setKeyValueAt(0.0, 0.0)
        self.drop_anim.setKeyValueAt(1.0, 1.0)
        self.drop_anim.valueChanged.connect(self._update_drop_ripple)

    def _update_pulse(self, val):
        self.pulse_alpha = val
        self.update()

    def _update_drop_ripple(self, val):
        self.drop_ripple_progress = val
        self.update()

    def _update_hw_sw_glow(self, val):
        self.hw_sw_glow = float(val)
        self.update()

    def _update_hw_rot_glow(self, val):
        self.hw_rot_glow = float(val)
        self.update()

    def set_hw_pressed(self, pressed):
        """Кнопку енкодера (SW) натиснули/відпустили на платі."""
        if pressed:
            self.hw_sw_anim.stop()
            self.hw_pressed = True
            self.hw_sw_glow = 1.0
            self.update()
        elif self.hw_pressed:
            self.hw_pressed = False
            self.hw_sw_anim.start()

    def flash_rotation(self, direction):
        """Енкодер повернули на платі: спалахує сектор напрямку, риска на ручці робить крок."""
        self.hw_rot_part = "right" if direction == "right" else "left"
        self.hw_knob_angle = (self.hw_knob_angle + (-24.0 if direction == "right" else 24.0)) % 360.0
        self.hw_rot_anim.stop()
        self.hw_rot_glow = 1.0
        self.hw_rot_anim.start()
        self.update()

    def trigger_drop_effect(self, target_part):
        self.drop_ripple_target = target_part
        self.drop_anim.stop()
        self.drop_anim.start()
        
    def trigger_pulse(self, targets_dict):
        self.pulse_targets = targets_dict
        self.pulse_anim.stop()
        self.pulse_anim.start()

    def _get_hit_part(self, pos):
        cx, cy = self.width() / 2.0, self.height() / 2.0
        dx = pos.x() - cx; dy = pos.y() - cy
        dist = math.hypot(dx, dy)
        if dist <= 18.0: return "center"
        elif 21.0 <= dist <= 42.5:
            angle = math.degrees(math.atan2(-dy, dx)) % 360.0
            margin = math.degrees(math.asin(min(1.0, 1.4 / max(1.0, dist))))
            if (45.0 + margin) <= angle <= (135.0 - margin): return "sw"
            elif (135.0 + margin) <= angle <= (270.0 - margin): return "left"
            elif (angle >= 270.0 + margin) or (angle <= 45.0 - margin): return "right"
        return None

    def _part_anchor(self, part):
        """Глобальний прямокутник зони енкодера і бажана сторона підказки."""
        local = {"center": (QRect(27, 27, 36, 36), "top"),
                 "sw": (QRect(25, 3, 40, 20), "top"),
                 "left": (QRect(3, 25, 20, 40), "top"),
                 "right": (QRect(67, 25, 20, 40), "top")}.get(part, (QRect(0, 0, 90, 90), "top"))
        r, side = local
        return QRect(self.mapToGlobal(r.topLeft()), r.size()), side

    def _get_bid_by_part(self, part):
        if part == "center": return self.enc_base_id
        elif part == "sw": return f"{self.enc_base_id}_SW"
        elif part == "left": return f"{self.enc_base_id}_L"
        elif part == "right": return f"{self.enc_base_id}_R"
        return None

    def _is_part_muted(self, bid):
        if not hasattr(self.main_app, 'mute_states'):
            return False
        if bid.endswith("_SW") and hasattr(self.main_app, 'get_button_triggers'):
            acts = list(self.main_app.get_button_triggers(bid).values())
        elif bid == self.enc_base_id and hasattr(self.main_app, 'get_enc_active_action'):
            acts = [self.main_app.get_enc_active_action(bid)]
        else:
            acts = [self.main_app.get_action(bid) if hasattr(self.main_app, 'get_action') else "NONE"]

        for act in acts:
            if act in ("MED:MUTE", "ENC:VOL"):
                return self.main_app.mute_states.get("sys", False)
            elif act == "MED:MIC_MUTE":
                return self.main_app.mute_states.get("mic", False)
            elif act.startswith("APP_MUTE:") or act.startswith("ENC:APP:"):
                app = act.split(":")[-1].lower()
                return self.main_app.mute_states.get("apps", {}).get(app, False)
        return False

    def _get_part_volume(self, bid):
        if not hasattr(self.main_app, 'volume_states'):
            return None
        act = self.main_app.get_enc_active_action(bid) if hasattr(self.main_app, 'get_enc_active_action') else self.main_app.get_action(bid)
        if act == "ENC:VOL":
            return self.main_app.volume_states.get("sys", 0.0)
        elif act == "ENC:BRIGHTNESS":
            return self.main_app.volume_states.get("brightness", 0.7)
        elif act.startswith("ENC:APP:"):
            app = act.split(":")[-1].lower()
            return self.main_app.volume_states.get("apps", {}).get(app, 0.0)
        return None

    def mouseMoveEvent(self, event):
        old_hover = self.hover_part
        self.hover_part = self._get_hit_part(event.position())
        if old_hover != self.hover_part:
            self.update()
            if self.hover_part:
                bid = self._get_bid_by_part(self.hover_part)
                if self.hover_part == "center" and hasattr(self.main_app, 'get_enc_tooltip'):
                    tip = self.main_app.get_enc_tooltip(bid)
                elif hasattr(self.main_app, 'get_btn_tooltip'):
                    tip = self.main_app.get_btn_tooltip(bid)
                else:
                    tip = ""
                if tip:
                    # стрілка вказує на зону під курсором: дуга натискання, бік чи центр
                    part_rect, side = self._part_anchor(self.hover_part)
                    self.main_app.tooltip.show_for(part_rect, tip, side)
                else:
                    self.main_app.tooltip.hide_tip()
            else:
                self.main_app.tooltip.hide_tip()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hover_part = None
        self.update()
        if hasattr(self.main_app, 'tooltip'):
            self.main_app.tooltip.hide_tip()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        part = self._get_hit_part(event.position())
        if part:
            bid = self._get_bid_by_part(part)
            if event.button() == Qt.MouseButton.LeftButton:
                self.leftClicked.emit(bid)
            elif event.button() == Qt.MouseButton.RightButton:
                self.main_app.tooltip.hide_tip()
                menu = QMenu(self)
                add_mode_act = None
                clear_modes_act = None
                if part == "center":
                    modes = self.main_app.get_enc_modes(self.enc_base_id)
                    staged = self.main_app.staged_val
                    if is_rotation_action(staged) and staged not in modes:
                        add_mode_act = menu.addAction(
                            icons.icon("plus", ICON_ACCENT),
                            tr("Додати «{name}» як ще один режим", name=self.main_app.staged_name))
                    else:
                        # інакше про кілька режимів крутилки не дізнатись: пункту просто не було
                        hint = menu.addAction(icons.icon("plus", ICON_MUTED),
                                              tr("Щоб додати режим — спершу виберіть дію зі значком крутилки"))
                        hint.setEnabled(False)
                    if len(modes) > 1:
                        clear_modes_act = menu.addAction(icons.icon("eraser", ICON_COLOR),
                                                         tr("Залишити лише один режим"))
                    menu.addSeparator()
                clear_acts = self.main_app.fill_clear_actions(menu, bid)
                action = menu.exec(event.globalPosition().toPoint())
                menu.deleteLater()
                if action is None:
                    pass
                elif action == add_mode_act:
                    self.main_app.add_enc_smart_mode(self.enc_base_id, staged)
                elif action == clear_modes_act:
                    self.main_app.clear_enc_smart_modes(self.enc_base_id)
                elif clear_acts.get(action) == "all":
                    self.rightClicked.emit(bid)
                elif action in clear_acts:
                    self.main_app.clear_slot(bid, clear_acts[action])
        super().mousePressEvent(event)

    def _draw_curved_arrow(self, painter, is_left, color):
        cx, cy = 45.0, 45.0; r = 31.75
        painter.setPen(QPen(color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        rect = QRectF(cx - r, cy - r, r * 2, r * 2)
        path = QPainterPath()

        if is_left:
            path.arcMoveTo(rect, 150); path.arcTo(rect, 150, 58); painter.drawPath(path)
            rad = math.radians(208.0)
            tip_x = cx + r * math.cos(rad); tip_y = cy - r * math.sin(rad)
            tangent_x = -math.sin(rad); tangent_y = -math.cos(rad)
            t_len = math.hypot(tangent_x, tangent_y)
            tx, ty = tangent_x / t_len, tangent_y / t_len
            nx, ny = -ty, tx
            base_x = tip_x - 5.2 * tx; base_y = tip_y - 5.2 * ty
            painter.setBrush(color); painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(QPolygonF([QPointF(tip_x, tip_y), QPointF(base_x + 3.2 * nx, base_y + 3.2 * ny), QPointF(base_x - 3.2 * nx, base_y - 3.2 * ny)]))
        else:
            path.arcMoveTo(rect, 30); path.arcTo(rect, 30, -58); painter.drawPath(path)
            rad = math.radians(-28.0)
            tip_x = cx + r * math.cos(rad); tip_y = cy - r * math.sin(rad)
            tangent_x = math.sin(rad); tangent_y = math.cos(rad)
            t_len = math.hypot(tangent_x, tangent_y)
            tx, ty = tangent_x / t_len, tangent_y / t_len
            nx, ny = -ty, tx
            base_x = tip_x - 5.2 * tx; base_y = tip_y - 5.2 * ty
            painter.setBrush(color); painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(QPolygonF([QPointF(tip_x, tip_y), QPointF(base_x + 3.2 * nx, base_y + 3.2 * ny), QPointF(base_x - 3.2 * nx, base_y - 3.2 * ny)]))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy = 45.0, 45.0
        r_out = 42.0; r_in = 21.5; r_cnt = 17.5
        gap_half = 1.4
        a_out = math.degrees(math.asin(gap_half / r_out))
        a_in = math.degrees(math.asin(gap_half / r_in))

        sel = getattr(self.main_app, 'selected_btn', None)
        is_cnt_active = (sel == self.enc_base_id)
        is_sw_active = (sel == f"{self.enc_base_id}_SW")
        is_l_active = (sel == f"{self.enc_base_id}_L")
        is_r_active = (sel == f"{self.enc_base_id}_R")

        c_accent = QColor(ACCENT)
        c_bg = QColor(10, 10, 10)
        c_bg_hover = QColor(BG_HOVER)
        c_border = QColor(45, 45, 45)
        c_muted = QColor(BTN_DANGER)

        rect_out = QRectF(cx - r_out, cy - r_out, r_out * 2, r_out * 2)
        rect_in = QRectF(cx - r_in, cy - r_in, r_in * 2, r_in * 2)

        # 1. SW
        path_sw = QPainterPath()
        path_sw.arcMoveTo(rect_out, 45.0 + a_out)
        path_sw.arcTo(rect_out, 45.0 + a_out, 90.0 - 2 * a_out)
        path_sw.arcTo(rect_in, 135.0 - a_in, -(90.0 - 2 * a_in))
        path_sw.closeSubpath()

        is_sw_muted = self._is_part_muted(f"{self.enc_base_id}_SW")
        is_sw_drag = (self.drag_hover_part == "sw")
        drag_sw_col = c_accent if self.drag_hover_valid else c_muted
        sw_color = c_muted if is_sw_muted else (drag_sw_col if is_sw_drag else (c_accent if (is_sw_active or self.hover_part == "sw") else c_border))
        p.setBrush(QColor(drag_sw_col.red(), drag_sw_col.green(), drag_sw_col.blue(), 50) if is_sw_drag else (c_bg_hover if self.hover_part == "sw" else c_bg))
        p.setPen(QPen(sw_color, 2.0 if (is_sw_active or is_sw_muted or is_sw_drag) else 1.0))
        p.drawPath(path_sw)

        p.setPen(QPen(sw_color if (is_sw_active or is_sw_muted or is_sw_drag or self.hover_part == "sw") else QColor("#666666"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        sw_y = cy - 30.5
        p.drawLine(QPointF(cx - 4, sw_y - 2), QPointF(cx, sw_y + 2))
        p.drawLine(QPointF(cx, sw_y + 2), QPointF(cx + 4, sw_y - 2))

        # 2. Left
        path_l = QPainterPath()
        path_l.arcMoveTo(rect_out, 135.0 + a_out)
        path_l.arcTo(rect_out, 135.0 + a_out, 135.0 - 2 * a_out)
        path_l.arcTo(rect_in, 270.0 - a_in, -(135.0 - 2 * a_in))
        path_l.closeSubpath()

        is_l_muted = self._is_part_muted(f"{self.enc_base_id}_L")
        is_l_drag = (self.drag_hover_part == "left")
        drag_l_col = c_accent if self.drag_hover_valid else c_muted
        l_color = c_muted if is_l_muted else (drag_l_col if is_l_drag else (c_accent if (is_l_active or self.hover_part == "left") else c_border))
        p.setBrush(QColor(drag_l_col.red(), drag_l_col.green(), drag_l_col.blue(), 50) if is_l_drag else (c_bg_hover if self.hover_part == "left" else c_bg))
        p.setPen(QPen(l_color, 2.0 if (is_l_active or is_l_muted or is_l_drag) else 1.0))
        p.drawPath(path_l)

        # 3. Right
        path_r = QPainterPath()
        path_r.arcMoveTo(rect_out, -90.0 + a_out)
        path_r.arcTo(rect_out, -90.0 + a_out, 135.0 - 2 * a_out)
        path_r.arcTo(rect_in, 45.0 - a_in, -(135.0 - 2 * a_in))
        path_r.closeSubpath()

        is_r_muted = self._is_part_muted(f"{self.enc_base_id}_R")
        is_r_drag = (self.drag_hover_part == "right")
        drag_r_col = c_accent if self.drag_hover_valid else c_muted
        r_color = c_muted if is_r_muted else (drag_r_col if is_r_drag else (c_accent if (is_r_active or self.hover_part == "right") else c_border))
        p.setBrush(QColor(drag_r_col.red(), drag_r_col.green(), drag_r_col.blue(), 50) if is_r_drag else (c_bg_hover if self.hover_part == "right" else c_bg))
        p.setPen(QPen(r_color, 2.0 if (is_r_active or is_r_muted or is_r_drag) else 1.0))
        p.drawPath(path_r)

        # 4. Arrows
        arrow_col_l = l_color if (is_l_active or is_l_muted or is_l_drag or self.hover_part == "left") else QColor("#666666")
        self._draw_curved_arrow(p, True, arrow_col_l)

        arrow_col_r = r_color if (is_r_active or is_r_muted or is_r_drag or self.hover_part == "right") else QColor("#666666")
        self._draw_curved_arrow(p, False, arrow_col_r)

        # 5. Center
        is_cnt_drag = (self.drag_hover_part == "center")
        drag_cnt_col = c_accent if self.drag_hover_valid else c_muted
        cnt_color = drag_cnt_col if is_cnt_drag else (c_accent if (is_cnt_active or self.hover_part == "center") else c_border)
        p.setBrush(QColor(drag_cnt_col.red(), drag_cnt_col.green(), drag_cnt_col.blue(), 50) if is_cnt_drag else (c_bg_hover if self.hover_part == "center" else c_bg))
        p.setPen(QPen(cnt_color, 2.0 if (is_cnt_active or is_cnt_drag) else 1.0))
        p.drawEllipse(QPointF(cx, cy), r_cnt, r_cnt)

        # Progress bar
        vol = self._get_part_volume(self.enc_base_id)
        if vol is not None:
            arc_r = 19.5 
            arc_rect = QRectF(cx - arc_r, cy - arc_r, arc_r * 2, arc_r * 2)
            p.setPen(QPen(QColor("#222222"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(arc_rect, 225 * 16, -270 * 16)
            if vol > 0:
                is_vol_muted = self._is_part_muted(self.enc_base_id)
                bar_color = c_muted if is_vol_muted else c_accent
                p.setPen(QPen(bar_color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(arc_rect, 225 * 16, int(-270 * 16 * vol))

        # Action dots
        def has_act(bid):
            if not hasattr(self.main_app, 'get_action'):
                return False
            if bid.endswith("_SW") and hasattr(self.main_app, 'get_button_triggers'):
                return any(v != "NONE" for v in self.main_app.get_button_triggers(bid).values())
            if bid == self.enc_base_id and hasattr(self.main_app, 'get_enc_active_action'):
                return self.main_app.get_enc_active_action(bid) != "NONE"
            return self.main_app.get_action(bid) != "NONE"

        p.setBrush(QColor("#ffffff"))
        p.setPen(Qt.PenStyle.NoPen)
        if has_act(f"{self.enc_base_id}_SW"): p.drawEllipse(QPointF(cx, cy - 36.5), 2.2, 2.2)
        if has_act(f"{self.enc_base_id}_L"): p.drawEllipse(QPointF(cx - 13.5, cy + 27.5), 2.5, 2.5)
        if has_act(f"{self.enc_base_id}_R"): p.drawEllipse(QPointF(cx + 13.5, cy + 27.5), 2.5, 2.5)
        if has_act(self.enc_base_id):
            # центр: іконка поточного режиму крутилки (гучність, прокрутка…), інакше — крапка
            import pad_labels
            act = self.main_app.get_enc_active_action(self.enc_base_id) if hasattr(self.main_app, "get_enc_active_action") else "NONE"
            name = pad_labels.icon_name(act)
            if name and icons.has_icon(name):
                col = ACCENT if (self.hover_part == "center" or getattr(self.main_app, "selected_btn", None) == self.enc_base_id) else "#c7d0d9"
                icons.paint_icon(p, name, QRectF(cx - 9, cy - 9, 18, 18), col)
                p.setBrush(QColor("#ffffff"))
                p.setPen(Qt.PenStyle.NoPen)
            else:
                p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)

        # Фізичні дії на платі
        if self.hw_sw_glow > 0.01:
            p.setPen(QPen(QColor(0, 229, 255, int(255 * self.hw_sw_glow)), 2.0))
            p.setBrush(QColor(0, 229, 255, int(90 * self.hw_sw_glow)))
            p.drawPath(path_sw)
        if self.hw_rot_glow > 0.01 and self.hw_rot_part:
            g = self.hw_rot_glow
            p.setPen(QPen(QColor(0, 229, 255, int(255 * g)), 2.0))
            p.setBrush(QColor(0, 229, 255, int(90 * g)))
            p.drawPath(path_r if self.hw_rot_part == "right" else path_l)
            self._draw_curved_arrow(p, self.hw_rot_part == "left", QColor(255, 255, 255, int(255 * g)))
            # риска на ручці показує напрямок і сам факт кроку
            rad = math.radians(self.hw_knob_angle)
            tick = QPen(QColor(0, 229, 255, int(255 * g)), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(tick)
            p.drawLine(QPointF(cx + 9.5 * math.cos(rad), cy - 9.5 * math.sin(rad)),
                       QPointF(cx + 15.0 * math.cos(rad), cy - 15.0 * math.sin(rad)))

        # Drop Ripple
        if self.drop_ripple_progress > 0 and self.drop_anim.state() == QVariantAnimation.State.Running:
            alpha = int((1.0 - self.drop_ripple_progress) * 255)
            p.setPen(QPen(QColor(0, 229, 255, alpha), 2.0))
            p.setBrush(QColor(0, 229, 255, int(alpha * 0.4)))
            if self.drop_ripple_target == "center":
                p.drawEllipse(QPointF(cx, cy), r_cnt * self.drop_ripple_progress, r_cnt * self.drop_ripple_progress)
            elif self.drop_ripple_target == "sw":
                p.drawPath(path_sw)
            elif self.drop_ripple_target == "left":
                p.drawPath(path_l)
            elif self.drop_ripple_target == "right":
                p.drawPath(path_r)

        # Pulse Error
        if self.pulse_alpha > 0 and self.pulse_targets:
            p.setPen(Qt.PenStyle.NoPen)
            for target, color_hex in self.pulse_targets.items():
                c = QColor(color_hex); c.setAlpha(self.pulse_alpha)
                p.setBrush(c)
                if target == "center":
                    p.drawEllipse(QPointF(cx, cy), r_cnt, r_cnt)
                elif target == "outer":
                    path = QPainterPath()
                    path.addEllipse(QPointF(cx, cy), r_out, r_out)
                    inner = QPainterPath()
                    inner.addEllipse(QPointF(cx, cy), r_in, r_in)
                    p.drawPath(path.subtracted(inner))

class FloatingDragOverlay(QWidget):
    """
    Повноекранний шар для плавного 60 FPS морфінгу без ривків і стрибків.
    """
    def __init__(self, main_app):
        super().__init__(main_app.centralWidget())
        self.main_app = main_app
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.hide()

        self.current_btn = None
        self.action_val = ""
        self.action_text = ""
        
        self.cur_pos = QPointF(0, 0)
        self.start_rect = QRectF(0, 0, 100, 40)
        self.initial_mouse_offset = QPointF(0, 0)
        self.morph_progress = 0.0
        self.is_active = False

        # Плавне перетворення без стрибків (OutCubic)
        self.morph_anim = QVariantAnimation(self)
        self.morph_anim.setDuration(190)
        self.morph_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.morph_anim.valueChanged.connect(self._on_morph_step)

        # Анімація поглинання / скасування
        self.absorb_progress = 0.0
        self.target_absorb_pos = QPointF(0, 0)
        self.absorb_anim = QVariantAnimation(self)
        self.absorb_anim.setDuration(150)
        self.absorb_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.absorb_anim.valueChanged.connect(self._on_absorb_step)
        self.absorb_anim.finished.connect(self.hide)

    def start_drag(self, btn, val, text, global_mouse_pos):
        self.current_btn = btn
        self.action_val = val
        self.action_text = text
        self.is_active = True
        self.absorb_progress = 0.0

        parent = self.main_app.centralWidget()
        self.resize(parent.size())
        self.raise_()
        self.show()

        btn_pos = btn.mapTo(parent, QPoint(0, 0))
        self.start_rect = QRectF(btn_pos.x(), btn_pos.y(), btn.width(), btn.height())
        self.cur_pos = QPointF(parent.mapFromGlobal(global_mouse_pos))

        # Фіксуємо точний зсув точки хвату, щоб усунути стартовий ривок
        start_center = self.start_rect.center()
        self.initial_mouse_offset = start_center - self.cur_pos

        self.morph_anim.stop()
        self.morph_anim.setStartValue(0.0)
        self.morph_anim.setEndValue(1.0)
        self.morph_anim.start()
        self.update()

    def update_position(self, global_mouse_pos):
        if not self.is_active: return
        parent = self.main_app.centralWidget()
        self.cur_pos = QPointF(parent.mapFromGlobal(global_mouse_pos))
        self.update()

    def end_drag_absorb(self, target_center_global):
        """Анімація плавного втягування в кнопку."""
        self.is_active = False
        parent = self.main_app.centralWidget()
        self.target_absorb_pos = QPointF(parent.mapFromGlobal(target_center_global))
        
        self.absorb_anim.stop()
        self.absorb_anim.setStartValue(0.0)
        self.absorb_anim.setEndValue(1.0)
        self.absorb_anim.start()

    def end_drag_cancel(self):
        """Плавне повернення на початкове місце."""
        self.is_active = False
        self.target_absorb_pos = QPointF(self.start_rect.center())
        self.absorb_anim.stop()
        self.absorb_anim.setStartValue(0.0)
        self.absorb_anim.setEndValue(1.0)
        self.absorb_anim.start()

    def _on_morph_step(self, val):
        self.morph_progress = val
        self.update()

    def _on_absorb_step(self, val):
        self.absorb_progress = val
        self.update()

    def paintEvent(self, event):
        if not self.isVisible(): return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        t = self.morph_progress
        target_w = 160.0
        target_h = 36.0
        
        cur_w = self.start_rect.width() + (target_w - self.start_rect.width()) * t
        cur_h = self.start_rect.height() + (target_h - self.start_rect.height()) * t
        radius = 5.0 + (target_h / 2.0 - 5.0) * t

        # Безперервна інтерполяція центру без стрибка
        current_offset = self.initial_mouse_offset * (1.0 - t)
        cx = self.cur_pos.x() + current_offset.x()
        cy = self.cur_pos.y() + current_offset.y()

        if self.absorb_progress > 0.0:
            ap = self.absorb_progress
            cx = cx + (self.target_absorb_pos.x() - cx) * ap
            cy = cy + (self.target_absorb_pos.y() - cy) * ap
            cur_w *= (1.0 - ap * 0.7)
            cur_h *= (1.0 - ap * 0.7)
            p.setOpacity(max(0.0, 1.0 - ap))

        card_rect = QRectF(cx - cur_w / 2.0, cy - cur_h / 2.0, cur_w, cur_h)

        # 1. Зовнішнє неонове світіння
        glow_alpha = int(60 * t)
        if glow_alpha > 0:
            glow_grad = QRadialGradient(card_rect.center(), cur_w * 0.65)
            glow_grad.setColorAt(0.0, QColor(0, 229, 255, glow_alpha))
            glow_grad.setColorAt(0.7, QColor(0, 229, 255, int(glow_alpha * 0.2)))
            glow_grad.setColorAt(1.0, QColor(0, 229, 255, 0))
            p.setBrush(glow_grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(card_rect.adjusted(-6, -6, 6, 6), radius + 4, radius + 4)

        # 2. Тінь під капсулою
        if t > 0.1:
            p.setBrush(QColor(0, 0, 0, int(80 * t)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(card_rect.adjusted(0, 4 * t, 0, 4 * t), radius, radius)

        # 3. Тіло капсули
        bg_grad = QLinearGradient(card_rect.topLeft(), card_rect.bottomRight())
        bg_grad.setColorAt(0.0, QColor(16, 26, 36, 250))
        bg_grad.setColorAt(1.0, QColor(8, 12, 18, 255))
        p.setBrush(bg_grad)
        
        border_pen = QPen(QColor(ACCENT), 1.5)
        p.setPen(border_pen)
        p.drawRoundedRect(card_rect, radius, radius)

        # 4. Неонова енерго-крапка
        dot_x = card_rect.left() + 14
        dot_y = card_rect.center().y()
        p.setBrush(QColor(ACCENT))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(dot_x, dot_y), 3.5, 3.5)

        # 5. Текст дії
        p.setFont(QFont("Arial", 9, QFont.Weight.Bold))
        p.setPen(QColor(255, 255, 255))
        text_rect = QRectF(dot_x + 8, card_rect.top(), card_rect.width() - 28, card_rect.height())
        fm = p.fontMetrics()
        elided = fm.elidedText(self.action_text, Qt.TextElideMode.ElideRight, int(text_rect.width()))
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)
        p.end()

def is_rotation_action(val):
    """Дія для обертання крутилки (призначається на центр крутилки)."""
    return bool(val) and val.startswith("ENC:") and val != "ENC:MODE_TOGGLE"


class DraggableActionButton(QPushButton):
    def __init__(self, text, val, main_app, parent=None):
        super().__init__(text, parent)
        self._val = ""
        self.main_app = main_app
        self.val = val
        self.drag_start_pos = None
        self.is_dragging = False
        self.setObjectName("actionBtn")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setIconSize(QSize(18, 18))
        
        self.ghost_alpha = 255
        self.ghost_anim = QVariantAnimation(self)
        self.ghost_anim.setDuration(160)
        self.ghost_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self.ghost_anim.valueChanged.connect(self._update_ghost)

    @property
    def val(self):
        return self._val

    @val.setter
    def val(self, value):
        """Дії для крутилки позначаються круглим значком зі стрілками праворуч."""
        self._val = value or ""
        dial = "true" if is_rotation_action(self._val) else "false"
        if self.property("dial") != dial:
            self.setProperty("dial", dial)
            self.style().unpolish(self)
            self.style().polish(self)
        self.update()

    def set_custom_icon(self, qicon):
        """Іконка лише там, де вона несе інформацію (іконка .exe-файлу, глобус для сайту)."""
        self.setIcon(qicon)

    def vpt_hint(self):
        """Пояснення при наведенні (hints.TooltipRouter): що робить дія і чи працює без програми."""
        import hints
        if not self.val or self.val.endswith(":None"):
            return ""
        macros = self.main_app.config.get("MACROS", {}) if hasattr(self.main_app, "config") else {}
        val = self.val.replace(":?", ":0")        # «Перейти на профіль…» — профіль вибирають потім
        title = self.text().rstrip("…") if self.val.endswith(":?") else (
            self.main_app.get_fname(val) if hasattr(self.main_app, "get_fname") else "")
        return hints.action_hint(val, title, macros_cfg=macros)

    def _update_ghost(self, val):
        self.ghost_alpha = val
        self.update()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start_pos = event.position().toPoint()
            self.is_dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if (event.buttons() & Qt.MouseButton.LeftButton) and self.drag_start_pos:
            dist = (event.position().toPoint() - self.drag_start_pos).manhattanLength()
            from PySide6.QtWidgets import QApplication
            # Дія без цілі (мікшер, поки програму не вибрано) — не перетягується
            if not self.is_dragging and (not self.val or self.val.endswith(":None")):
                return super().mouseMoveEvent(event)
            if not self.is_dragging and dist >= QApplication.startDragDistance():
                self.is_dragging = True
                
                self.ghost_anim.stop()
                self.ghost_anim.setStartValue(255)
                self.ghost_anim.setEndValue(60)
                self.ghost_anim.start()

                if hasattr(self.main_app, 'drag_overlay'):
                    self.main_app.drag_overlay.start_drag(self, self.val, self.text(), event.globalPosition().toPoint())

            if self.is_dragging and hasattr(self.main_app, 'drag_overlay'):
                g_pos = event.globalPosition().toPoint()
                self.main_app.drag_overlay.update_position(g_pos)
                self._check_pad_hover(g_pos)
                return

        super().mouseMoveEvent(event)

    def _check_pad_hover(self, global_pos):
        """Підсвічує фізичні кнопки та перевіряє конфлікти в реальному часі."""
        for btn in self.main_app.ui_pad_btns.values():
            local_p = btn.mapFromGlobal(global_pos)
            is_inside = btn.rect().contains(local_p)
            
            if isinstance(btn, EncoderCompoundWidget):
                part = btn._get_hit_part(local_p) if is_inside else None
                if btn.drag_hover_part != part:
                    btn.drag_hover_part = part
                    if part:
                        # Перевіряємо чи дозволено скидання на цей сектор
                        is_valid, _, _ = self._validate_encoder_drop(btn.enc_base_id, part)
                        btn.drag_hover_valid = is_valid
                    else:
                        btn.drag_hover_valid = True
                    btn.update()
            else:
                if btn.is_drag_over != is_inside:
                    btn.is_drag_over = is_inside
                    btn.is_drag_valid = not (self.val.startswith("ENC:") and self.val != "ENC:MODE_TOGGLE")
                    btn.update()

    def _validate_encoder_drop(self, base_enc_id, part):
        """Безконфліктна перевірка для енкодера (Центр і Боки не блокують одне одного)."""
        is_enc_action = self.val.startswith("ENC:") and self.val != "ENC:MODE_TOGGLE"

        if part == "center":
            if not is_enc_action:
                return False, {"center": BTN_DANGER, "outer": ACCENT}, tr("Центр крутилки — лише для дій зі значком крутилки")
            return True, None, None

        elif part in ["left", "right"]:
            return True, None, None

        elif part == "sw":
            if is_enc_action:
                return False, {"outer": BTN_DANGER, "center": ACCENT}, tr("Натискання крутилки — для дій кнопок; дії зі значком крутилки ставте в центр")
            return True, None, None

        return False, None, None

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self.is_dragging:
            self.is_dragging = False
            g_pos = event.globalPosition().toPoint()
            
            self.ghost_anim.stop()
            self.ghost_anim.setStartValue(self.ghost_alpha)
            self.ghost_anim.setEndValue(255)
            self.ghost_anim.start()

            target_hit = False
            for bid, btn in self.main_app.ui_pad_btns.items():
                local_p = btn.mapFromGlobal(g_pos)
                if btn.rect().contains(local_p):
                    target_hit = True
                    target_center = btn.mapToGlobal(QPoint(btn.width() // 2, btn.height() // 2))
                    
                    if isinstance(btn, EncoderCompoundWidget):
                        part = btn._get_hit_part(local_p)
                        btn.drag_hover_part = None
                        btn.update()
                        
                        if part:
                            is_valid, pulse_targets, err_msg = self._validate_encoder_drop(btn.enc_base_id, part)
                            if not is_valid:
                                if hasattr(self.main_app, 'drag_overlay'):
                                    self.main_app.drag_overlay.end_drag_cancel()
                                if pulse_targets:
                                    btn.trigger_pulse(pulse_targets)
                                if err_msg and hasattr(self.main_app, 'tooltip'):
                                    self.main_app.tooltip.show_for(btn, hints.error_html(err_msg), "top")
                                    QTimer.singleShot(2200, self.main_app.tooltip.hide_tip)
                            else:
                                if hasattr(self.main_app, 'drag_overlay'):
                                    self.main_app.drag_overlay.end_drag_absorb(target_center)
                                target_bid = btn._get_bid_by_part(part)
                                val = self.main_app.resolve_action_value(self.val)
                                if val and self.main_app.drop_action(target_bid, val):
                                    btn.trigger_drop_effect(part)
                        else:
                            if hasattr(self.main_app, 'drag_overlay'):
                                self.main_app.drag_overlay.end_drag_cancel()
                                
                    else:
                        btn.is_drag_over = False
                        btn.update()

                        if self.val.startswith("ENC:") and self.val != "ENC:MODE_TOGGLE":
                            if hasattr(self.main_app, 'drag_overlay'):
                                self.main_app.drag_overlay.end_drag_cancel()
                            btn.trigger_pulse(BTN_DANGER)
                            if hasattr(self.main_app, 'tooltip'):
                                self.main_app.tooltip.show_for(
                                    btn, hints.error_html(tr("Ця дія — для крутилки: перетягніть її на центр крутилки")), "top")
                                QTimer.singleShot(2200, self.main_app.tooltip.hide_tip)
                        else:
                            if hasattr(self.main_app, 'drag_overlay'):
                                self.main_app.drag_overlay.end_drag_absorb(target_center)
                            val = self.main_app.resolve_action_value(self.val)
                            if val and self.main_app.drop_action(bid, val):
                                btn.trigger_drop_effect()
                    break

            if not target_hit:
                for b in self.main_app.ui_pad_btns.values():
                    if isinstance(b, EncoderCompoundWidget):
                        b.drag_hover_part = None
                        b.update()
                    else:
                        b.is_drag_over = False
                        b.update()
                if hasattr(self.main_app, 'drag_overlay'):
                    self.main_app.drag_overlay.end_drag_cancel()
            return

        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        if self.ghost_alpha >= 255:
            super().paintEvent(event)
            if self.property("dial") == "true":
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                col = ACCENT if self.property("staged") == "true" else "#7d8893"
                icons.paint_icon(p, "rotate", QRectF(self.width() - 27, (self.height() - 18) / 2, 18, 18), col)
                p.end()
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)

        p.setBrush(QColor(10, 15, 20, int(self.ghost_alpha * 0.4)))
        p.setPen(QPen(QColor(0, 229, 255, int(self.ghost_alpha * 0.7)), 1.2, Qt.PenStyle.DashLine))
        p.drawRoundedRect(rect, 6, 6)

        p.setFont(self.font())
        p.setPen(QColor(120, 140, 150, int(self.ghost_alpha * 0.5)))
        p.drawText(QRectF(15, 0, self.width() - 30, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()


class PadButton(QPushButton):
    leftClicked = Signal(str)
    rightClicked = Signal(str)
    
    def __init__(self, text, bid, main_app, *args, **kwargs):
        super().__init__(text, *args, **kwargs)
        self.bid = bid
        self.main_app = main_app
        self.has_action = False
        self.is_drag_over = False
        self.is_drag_valid = True
        
        # Пульсація помилки
        self.pulse_alpha = 0
        self.pulse_color = QColor(BTN_DANGER)
        self.pulse_anim = QVariantAnimation(self)
        self.pulse_anim.setDuration(1200)
        self.pulse_anim.setLoopCount(2)
        self.pulse_anim.setKeyValueAt(0.0, 0)
        self.pulse_anim.setKeyValueAt(0.5, 200)
        self.pulse_anim.setKeyValueAt(1.0, 0)
        self.pulse_anim.valueChanged.connect(self._update_pulse)

        # Підсвітка фізичного натискання на платі
        self.hw_pressed = False
        self.hw_glow = 0.0
        self.hw_anim = QVariantAnimation(self)
        self.hw_anim.setDuration(260)
        self.hw_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hw_anim.setStartValue(1.0)
        self.hw_anim.setEndValue(0.0)
        self.hw_anim.valueChanged.connect(self._update_hw_glow)

        # Сплеск успішного поглинання
        self.drop_ripple_radius = 0.0
        self.drop_ripple_alpha = 0
        self.drop_anim = QVariantAnimation(self)
        self.drop_anim.setDuration(350)
        self.drop_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.drop_anim.setKeyValueAt(0.0, 0.0)
        self.drop_anim.setKeyValueAt(1.0, 1.0)
        self.drop_anim.valueChanged.connect(self._update_drop_ripple)

    def _update_pulse(self, val):
        self.pulse_alpha = val
        self.update()

    def _update_drop_ripple(self, progress):
        max_r = math.hypot(self.width() / 2, self.height() / 2)
        self.drop_ripple_radius = progress * max_r
        self.drop_ripple_alpha = int((1.0 - progress) * 255)
        self.update()

    def trigger_drop_effect(self):
        self.drop_anim.stop()
        self.drop_anim.start()

    def trigger_pulse(self, color_hex):
        self.pulse_color = QColor(color_hex)
        self.pulse_anim.stop()
        self.pulse_anim.start()

    def _update_hw_glow(self, val):
        self.hw_glow = float(val)
        self.update()

    def set_hw_pressed(self, pressed):
        """Кнопку натиснули/відпустили на самій платі: світиться, поки тримають, і згасає."""
        if pressed:
            self.hw_anim.stop()
            self.hw_pressed = True
            self.hw_glow = 1.0
            self.update()
        elif self.hw_pressed:
            self.hw_pressed = False
            self.hw_anim.start()
        
    def set_has_action(self, state):
        self.has_action = state
        self.update()
        
    def enterEvent(self, event):
        super().enterEvent(event)
        if hasattr(self.main_app, 'get_btn_tooltip'):
            tip = self.main_app.get_btn_tooltip(self.bid)
            if tip:
                self.main_app.tooltip.show_for(self, tip, "top")

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.main_app.tooltip.hide_tip()
        
    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.leftClicked.emit(self.bid)
        elif event.button() == Qt.MouseButton.RightButton:
            self.main_app.tooltip.hide_tip()
            menu = QMenu(self)
            clear_acts = self.main_app.fill_clear_actions(menu, self.bid)
            action = menu.exec(event.globalPosition().toPoint())
            menu.deleteLater()
            slot = clear_acts.get(action) if action is not None else None
            if slot == "all":
                self.rightClicked.emit(self.bid)
            elif slot:
                self.main_app.clear_slot(self.bid, slot)
        super().mousePressEvent(event)

    def _paint_label(self, p, triggers, is_muted=False):
        """Іконка й коротка назва призначеної дії — видно без наведення курсора."""
        import pad_labels
        act = pad_labels.primary_action(triggers)
        if act == "NONE":
            return
        app = self.main_app
        text = pad_labels.caption(
            act, app.get_fname, getattr(app, "launch_label", None),
            lambda i: (app.config.get("PROFILES", [])[i].get("name", f"{i + 1}")
                       if 0 <= i < len(app.config.get("PROFILES", [])) else f"#{i + 1}"))
        w, h = self.width(), self.height()
        qicon = None
        name = pad_labels.icon_name(act)
        if act.startswith(("EXE:", "APP:")) and hasattr(app, "launch_icon"):
            qicon = app.launch_icon(act)          # справжня іконка програми
        color = "#ff3366" if is_muted else "#c7d0d9"
        has_icon = (qicon is not None and not qicon.isNull()) or bool(name)
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(False)
        p.setFont(font)
        fm = p.fontMetrics()
        lines = pad_labels.wrap_lines(text, fm, w - 14, 2 if has_icon else 3)
        line_h = fm.height()
        if has_icon:
            icon_rect = QRectF(w / 2 - 12, 14 if len(lines) > 1 else 20, 24, 24)
            if qicon is not None and not qicon.isNull():
                qicon.paint(p, icon_rect.toRect())
            else:
                icons.paint_icon(p, name, icon_rect, color)
            top = icon_rect.bottom() + 5
        else:
            top = (h - line_h * len(lines)) / 2 - 4
        p.setPen(QColor("#ff8aa5" if is_muted else "#dfe6ee"))
        for i, ln in enumerate(lines):
            p.drawText(QRectF(4, top + i * line_h, w - 8, line_h), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, ln)

    def paintEvent(self, event):
        super().paintEvent(event)
        triggers = self.main_app.get_button_triggers(self.bid) if hasattr(self.main_app, 'get_button_triggers') else {
            "tap": self.main_app.get_action(self.bid), "dtap": "NONE", "hold": "NONE"
        }
        action = triggers.get("tap", "NONE")
        dtap_act = triggers.get("dtap", "NONE")
        hold_act = triggers.get("hold", "NONE")

        is_muted = False
        icon_type = None

        if hasattr(self.main_app, 'mute_states'):
            for a in (action, dtap_act, hold_act):
                if a == "MED:MUTE":
                    icon_type = "audio"
                    is_muted = self.main_app.mute_states.get("sys", False)
                    break
                elif a.startswith("APP_MUTE:"):
                    icon_type = "audio"
                    app_name = a.split(":")[-1].lower()
                    is_muted = self.main_app.mute_states.get("apps", {}).get(app_name, False)
                    break
                elif a == "MED:MIC_MUTE":
                    icon_type = "mic"
                    is_muted = self.main_app.mute_states.get("mic", False)
                    break

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.is_drag_over:
            c = QColor(ACCENT) if self.is_drag_valid else QColor(BTN_DANGER)
            p.setBrush(QColor(c.red(), c.green(), c.blue(), 45))
            p.setPen(QPen(c, 2.0))
            p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 15, 15)

        if self.hw_glow > 0.01:
            c = QColor(ACCENT)
            p.setBrush(QColor(c.red(), c.green(), c.blue(), int(70 * self.hw_glow)))
            p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), int(255 * self.hw_glow)), 2.0))
            p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 15, 15)

        if self.drop_ripple_alpha > 0:
            p.setPen(QPen(QColor(0, 229, 255, self.drop_ripple_alpha), 2.5))
            p.setBrush(QColor(0, 229, 255, int(self.drop_ripple_alpha * 0.35)))
            p.drawEllipse(QPointF(self.width() / 2, self.height() / 2), self.drop_ripple_radius, self.drop_ripple_radius)

        if self.has_action:
            p.setPen(Qt.PenStyle.NoPen)
            d = 6
            margin = 12
            dots = []
            if action != "NONE":
                col = QColor(ACCENT) if action.startswith("SYS:PROFILE_") else QColor(255, 255, 255)
                dots.append(col)
            if dtap_act != "NONE":
                dots.append(QColor("#ffaa00"))  # Бурштиновий для 2x Кліку
            if hold_act != "NONE":
                dots.append(QColor("#b366ff"))  # Неоново-фіолетовий для Утримання

            for i, col in enumerate(reversed(dots)):
                p.setBrush(col)
                p.drawEllipse(self.width() - margin - d - (i * 10), self.height() - margin - d, d, d)

            self._paint_label(p, triggers, is_muted)
            if is_muted and icon_type:
                # звук / мікрофон вимкнено — червона рамка (іконка в центрі теж червона)
                p.setPen(QPen(QColor("#ff3366"), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 14, 14)

        if self.pulse_alpha > 0:
            p.setPen(Qt.PenStyle.NoPen)
            c = QColor(self.pulse_color)
            c.setAlpha(self.pulse_alpha)
            p.setBrush(c)
            p.drawRoundedRect(0, 0, self.width(), self.height(), 15, 15)

        p.end()

class DelayLineEdit(QLineEdit):
    def __init__(self, val, main_app, parent=None):
        super().__init__(f"{val:g}" if isinstance(val, (int, float)) else str(val), parent)
        self.main_app = main_app
        self.setFixedSize(38, 26)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(f"QLineEdit {{ background: #111; color: #fff; border: 1px solid #444; border-radius: 4px; font-size: 12px; padding: 0px; }} QLineEdit:focus {{ border: 1px solid {ACCENT}; }}")
        
        self.tooltip_timer = QTimer(self)
        self.tooltip_timer.setSingleShot(True)
        self.tooltip_timer.timeout.connect(self._show_tooltip)

    def enterEvent(self, e):
        super().enterEvent(e)
        self.tooltip_timer.start(500)

    def _show_tooltip(self):
        pos = self.mapToGlobal(QPoint(self.width() // 2, 0))
        self.main_app.tooltip.show_text(tr("Затримка після запуску цієї програми (перед наступною)"), pos, "top")

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.tooltip_timer.stop()
        self.main_app.tooltip.hide_tip()

class MultiLaunchEditor(QFrame):
    def __init__(self, main_app, parent=None):
        super().__init__(parent)
        self.main_app = main_app
        self.current_group = None
        
        self.setObjectName("multiEditor")
        self.setStyleSheet("#multiEditor { background: #111; border: 1px solid #222; border-radius: 8px; }")
        self.setMinimumWidth(0)
        self.setMaximumWidth(0)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)
        
        self.header = QFrame()
        self.header.setStyleSheet("border: none; background: transparent;")
        header_lay = QHBoxLayout(self.header)
        header_lay.setContentsMargins(0, 0, 0, 0)
        
        titles = QVBoxLayout()
        titles.setSpacing(0)
        cap = QLabel(tr("Група запуску"))
        cap.setStyleSheet(f"color: {TEXT_SUB}; font-size: 11px; border: none; padding-left: 5px;")
        titles.addWidget(cap)
        self.inp_name = QLineEdit()
        self.inp_name.setMaxLength(40)
        self.inp_name.setToolTip(tr("Назва групи — клацніть, щоб змінити"))
        self.inp_name.setStyleSheet(
            f"QLineEdit {{ color: {ACCENT}; font-weight: bold; font-size: 16px; background: transparent;"
            " border: 1px solid transparent; border-radius: 6px; padding: 3px 4px; }"
            "QLineEdit:hover { border: 1px solid #333; }"
            f"QLineEdit:focus {{ border: 1px solid {ACCENT}; background: #0c0c0c; }}")
        self.inp_name.editingFinished.connect(self._rename_from_field)
        titles.addWidget(self.inp_name)
        
        btn_close = QPushButton("")
        btn_close.setIcon(icons.icon("close", ICON_COLOR, active=ICON_DANGER))
        btn_close.setIconSize(QSize(16, 16))
        btn_close.setFixedSize(30, 30)
        btn_close.setStyleSheet("QPushButton { background: transparent; border: none; } QPushButton:hover { background: rgba(255, 51, 102, 0.15); border-radius: 4px; }")
        btn_close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_close.clicked.connect(self.hide_editor)
        
        btn_close.setToolTip(tr("Закрити — усі зміни вже збережено"))
        header_lay.addLayout(titles, stretch=1)
        header_lay.addWidget(btn_close, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.header)
        
        self.scroll = QScrollArea()
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidgetResizable(True)
        
        self.content = QWidget()
        self.content.setStyleSheet("background: transparent;")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(8)
        
        self.btn_add = QPushButton(tr("Додати елемент"))
        self.btn_add.setIcon(icons.icon("plus", ICON_COLOR))
        self.btn_add.setIconSize(QSize(16, 16))
        self.btn_add.setFixedHeight(40)
        self.btn_add.setStyleSheet(f"QPushButton {{ background-color: {BG_HOVER}; border: 1px dashed #555; color: {TEXT_MAIN}; border-radius: 5px; font-weight: bold; }} QPushButton:hover {{ border: 1px solid {ACCENT}; color: {ACCENT}; }}")
        self.btn_add.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_add.clicked.connect(self.show_add_menu)
        
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll)
        
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(350)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self.set_editor_width)

    def set_editor_width(self, val):
        self.setMinimumWidth(val)
        self.setMaximumWidth(val)
        self.main_app.update_dynamic_layout()

    def _rename_from_field(self):
        if self.current_group is None:
            return
        new = self.inp_name.text().strip()
        if new == self.current_group:
            return
        ok, msg = self.main_app.rename_multi_group(self.current_group, new)
        if ok:
            self.current_group = new
            self.main_app.update_multi_list()
        else:
            self.inp_name.setText(self.current_group)
            if msg:
                self.main_app.tooltip.show_for(self.inp_name, hints.error_html(html.escape(msg)), "bottom")
                QTimer.singleShot(2600, self.main_app.tooltip.hide_tip)

    def load(self, name):
        self.current_group = name
        self.inp_name.setText(name)
        self.render()
        if self.maximumWidth() < 340:       # закрита або саме закривається
            self.anim.stop()
            self.anim.setStartValue(self.maximumWidth())
            self.anim.setEndValue(340)
            self.anim.start()

    def hide_editor(self):
        self._rename_from_field()
        if self.maximumWidth() > 0 or self.current_group is not None:
            self.anim.stop()
            self.anim.setStartValue(self.maximumWidth())
            self.anim.setEndValue(0)
            self.anim.start()
            
            self.current_group = None
            if hasattr(self.main_app, 'update_multi_list'):
                self.main_app.update_multi_list()

    def render(self):
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget() and item.widget() != self.btn_add:
                item.widget().deleteLater()
            
        items = self.main_app.config.get("MULTI_LAUNCH", {}).get(self.current_group, [])
        
        if not items:
            lbl = QLabel(tr("Тут поки порожньо.\nДодайте програми, папки чи сайти."))
            lbl.setStyleSheet("color: #666; font-style: italic; border: none;")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.content_layout.addWidget(lbl)
            
        for i, item_data in enumerate(items):
            
            if isinstance(item_data, str):
                action_str = item_data
                delay_val = 0.5 
            else:
                action_str = item_data.get("action", "")
                delay_val = item_data.get("delay", 0.5)
            
            row = QWidget()
            row.setObjectName("rowWidget")
            row.setStyleSheet("#rowWidget { background: #1a1a1a; border: 1px solid #333; border-radius: 6px; }")
            row.setMinimumHeight(46)
            
            row_lay = QHBoxLayout(row)
            row_lay.setContentsMargins(10, 5, 8, 5)
            row_lay.setSpacing(6)
            
            import app_catalog
            val_clean = app_catalog.display_name(action_str, self.main_app.config.get("LABELS", {}))

            lbl_icon = QLabel()
            lbl_icon.setStyleSheet("border: none; background: transparent;")
            lbl_icon.setFixedSize(24, 24)
            lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_icon.setPixmap(self.main_app.launch_icon(action_str).pixmap(22, 22))
            if action_str.startswith("EXE:") and not os.path.exists(action_str.split(":", 1)[1]):
                lbl_icon.setToolTip(tr("Файл не знайдено — програму видалено або переміщено"))
            else:
                lbl_icon.setToolTip(action_str.split(":", 1)[1] if not action_str.startswith("APP:")
                                    else tr("Програма з меню «Пуск»"))

            lbl_text = QLabel(val_clean)
            lbl_text.setStyleSheet("border: none; background: transparent; color: #ddd; font-weight: bold;")
            lbl_text.setWordWrap(True)
            lbl_text.setMinimumWidth(10)
            
            is_last_item = (i == len(items) - 1)
            
            if not is_last_item:
                inp_delay = DelayLineEdit(delay_val, self.main_app)
                
                def make_update_func(idx, inp_widget, current_act):
                    def _update():
                        try: 
                            v = max(0.0, min(60.0, float(inp_widget.text().replace(',', '.'))))
                        except ValueError:
                            v = 0.5
                        inp_widget.setText(f"{v:g}")
                        group = self.main_app.config["MULTI_LAUNCH"].get(self.current_group, [])
                        if 0 <= idx < len(group):
                            group[idx] = {"action": current_act, "delay": v}
                            self.main_app.save_config()
                    return _update
                    
                inp_delay.editingFinished.connect(make_update_func(i, inp_delay, action_str))
                
                lbl_sec = QLabel(tr("с"))
                lbl_sec.setStyleSheet("color: #777; font-size: 12px; background: transparent; border: none;")
            
            btn_del = QPushButton("")
            btn_del.setIcon(icons.icon("trash", ICON_MUTED))
            btn_del.setIconSize(QSize(18, 18))
            btn_del.setFixedSize(26, 26)
            btn_del.setStyleSheet(f"QPushButton {{ background: transparent; border: none; border-radius: 4px; }} QPushButton:hover {{ background: rgba(255, 51, 102, 0.2); }}")
            btn_del.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn_del.clicked.connect(lambda checked, idx=i: QTimer.singleShot(50, lambda: self.delete_item(idx)))
            
            # порядок запуску: стрілки вгору / вниз
            if len(items) > 1:
                order = QVBoxLayout()
                order.setContentsMargins(0, 0, 0, 0)
                order.setSpacing(0)
                for delta, icon_name, tip in ((-1, "chevron-up", tr("Запускати раніше")),
                                              (1, "chevron-down", tr("Запускати пізніше"))):
                    ob = QPushButton("")
                    ob.setIcon(icons.icon(icon_name, ICON_MUTED, active=ICON_ACCENT, disabled="#2c2c2c"))
                    ob.setIconSize(QSize(12, 12))
                    ob.setFixedSize(18, 16)
                    ob.setToolTip(tip)
                    ob.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; border-radius: 3px; }"
                                     "QPushButton:hover { background: #262626; }")
                    ob.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                    ob.setEnabled(0 <= i + delta < len(items))
                    ob.clicked.connect(lambda checked=False, idx=i, d=delta:
                                       QTimer.singleShot(0, lambda: self.move_item(idx, d)))
                    order.addWidget(ob)
                row_lay.setContentsMargins(5, 5, 8, 5)
                row_lay.addLayout(order)
            row_lay.addWidget(lbl_icon)
            row_lay.addWidget(lbl_text, stretch=1)
            
            if not is_last_item:
                row_lay.addWidget(inp_delay)
                row_lay.addWidget(lbl_sec)
                
            row_lay.addWidget(btn_del)
            
            self.content_layout.addWidget(row)
            
        self.content_layout.addWidget(self.btn_add)
        self.content_layout.addStretch()

    def show_add_menu(self):
        menu = QMenu(self)
        a_exe = menu.addAction(icons.icon("app", ICON_COLOR), tr("Програму…"))
        a_folder = menu.addAction(icons.icon("folder", ICON_COLOR), tr("Папку…"))
        a_url = menu.addAction(icons.icon("globe", ICON_COLOR), tr("Сайт або посилання…"))

        action = menu.exec(self.btn_add.mapToGlobal(self.btn_add.rect().bottomLeft()))
        if action == a_exe:
            self.add_programs()
        elif action == a_folder:
            import file_dialog
            path = file_dialog.open_folder(self, tr("Виберіть папку"))
            if path:
                self.add_item(f"EXE:{path}")
        elif action == a_url:
            from PySide6.QtWidgets import QInputDialog
            text, ok = QInputDialog.getText(self, tr("Посилання"), tr("Адреса сайту або посилання (steam://, mailto: …):"))
            if ok and text.strip():
                from app_catalog import action_from_text
                self.add_item(action_from_text(text))

    def add_programs(self):
        """Програми зі списку встановлених (можна кілька одразу) — в кінець групи."""
        from app_picker import AppPickerDialog
        dlg = AppPickerDialog(self, multi=True, icon_provider=self.main_app.icon_provider)
        accepted = dlg.exec()
        picked = dlg.selected_entries()
        dlg.deleteLater()
        if not accepted:
            return
        labels = self.main_app.config.setdefault("LABELS", {})
        for e in picked:
            labels[e.action] = e.name
            self.add_item(e.action, render=False)
        self.main_app.save_config()
        self.render()

    def add_item(self, val, render=True):
        if self.current_group:
            group = self.main_app.config.get("MULTI_LAUNCH", {}).get(self.current_group, [])
            group.append({"action": val, "delay": 0.5})
            self.main_app.config["MULTI_LAUNCH"][self.current_group] = group
            self.main_app.save_config()
            if render:
                self.render()

    def move_item(self, index, delta):
        group = self.main_app.config.get("MULTI_LAUNCH", {}).get(self.current_group, [])
        j = index + delta
        if 0 <= index < len(group) and 0 <= j < len(group):
            group[index], group[j] = group[j], group[index]
            self.main_app.save_config()
            self.render()

    def delete_item(self, index):
        if self.current_group:
            group = self.main_app.config["MULTI_LAUNCH"].get(self.current_group, [])
            if 0 <= index < len(group):
                group.pop(index)
                self.main_app.config["MULTI_LAUNCH"][self.current_group] = group
                self.main_app.save_config()
                self.render()

class InfoButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__("", parent)
        self.setIcon(icons.icon("help", ICON_MUTED))
        self.setIconSize(QSize(18, 18))
        self.setFixedSize(22, 22)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 11px;
                padding: 0;
                margin: 0;
            }
            QPushButton:hover {
                background: #222;
            }
        """)

class InfoPopup(QWidget):
    def __init__(self, text, btn_text, callback, parent=None, icon_name=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        
        frame = QFrame()
        frame.setStyleSheet("QFrame { background-color: #1a1a1a; border: 1px solid #444; border-radius: 8px; }")
        flay = QVBoxLayout(frame)
        flay.setSpacing(10)
        
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #ccc; font-size: 12px; border: none;")
        lbl.setWordWrap(True)
        flay.addWidget(lbl)
        
        btn = QPushButton(btn_text)
        if icon_name:
            btn.setIcon(icons.icon(icon_name, ICON_COLOR))
            btn.setIconSize(QSize(16, 16))
        btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn.setStyleSheet("""
            QPushButton {
                background-color: #222; border: 1px solid #555; color: #fff; border-radius: 4px; padding: 6px; font-size: 12px;
            }
            QPushButton:hover {
                background-color: #333; border: 1px solid #777;
            }
        """)
        btn.clicked.connect(self.close)
        btn.clicked.connect(callback)
        flay.addWidget(btn)
        
        lay.addWidget(frame)

class AutoGrowTextEdit(QPlainTextEdit):
    """Поле тексту, що росте у висоту разом із текстом (з переносом рядків), щоб було видно
    весь текст; після max_lines рядків — прокрутка. Enter — submitted, Shift+Enter — новий рядок."""
    submitted = Signal()

    def __init__(self, placeholder="", max_lines=5, parent=None):
        super().__init__(parent)
        self.max_lines = max_lines
        self.setObjectName("growText")
        self.setPlaceholderText(placeholder)
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.document().documentLayout().documentSizeChanged.connect(lambda _s: self._fit_height())
        self._fit_height()

    def _line_count(self):
        """Кількість видимих рядків з урахуванням переносу."""
        doc = self.document()
        n = 0
        block = doc.begin()
        while block.isValid():
            lay = block.layout()
            n += max(1, lay.lineCount() if lay is not None else 1)
            block = block.next()
        return max(1, n)

    def _fit_height(self):
        lines = self._line_count()
        shown = min(lines, self.max_lines)
        fm = self.fontMetrics()
        margins = self.contentsMargins()
        doc_margin = self.document().documentMargin()
        h = int(shown * fm.lineSpacing() + 2 * doc_margin + margins.top() + margins.bottom() + 2)
        self.setFixedHeight(max(h, 38))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if lines > self.max_lines
                                        else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_height()      # інша ширина — інший перенос

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.submitted.emit()
            return
        super().keyPressEvent(e)

    # той самий інтерфейс, що й QLineEdit
    def text(self):
        return self.toPlainText()

    def setText(self, text):
        self.setPlainText(text)


class ActionGroup(QFrame):
    """Група дій у ледь помітному блоці: заголовок + вміст; за потреби згортається."""
    toggled = Signal(bool)

    def __init__(self, title, collapsible=False, expanded=True, header_extra=None, parent=None):
        super().__init__(parent)
        self.setObjectName("actionGroup")
        self.collapsible = collapsible
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(6)
        if collapsible:
            self.header = QPushButton(title)
            self.header.setObjectName("groupHeader")
            self.header.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            self.header.setIconSize(QSize(14, 14))
            self.header.clicked.connect(lambda: self.set_expanded(not self.body.isVisible(), emit=True))
        else:
            self.header = QLabel(title)
            self.header.setObjectName("groupTitle")
        head.addWidget(self.header)
        if header_extra is not None:
            head.addWidget(header_extra)
        head.addStretch()
        lay.addLayout(head)

        self.body = QWidget()
        self.body.setStyleSheet("background: transparent;")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(6)
        lay.addWidget(self.body)
        self.set_expanded(expanded)

    def set_expanded(self, expanded, emit=False):
        self.body.setVisible(expanded)
        if self.collapsible:
            self.header.setIcon(icons.icon("chevron-down" if expanded else "chevron-right", ACCENT))
            self.header.setToolTip(tr("Згорнути") if expanded else tr("Розгорнути"))
        if emit:
            self.toggled.emit(expanded)


class HelpButton(QPushButton):
    """Кнопка «?» поруч із налаштуваннями: покрокові підказки та інструкція користувача."""
    def __init__(self, parent=None):
        super().__init__("", parent)
        self.setIcon(icons.icon("help", ICON_MUTED))
        self.setIconSize(QSize(22, 22))
        self.setFixedSize(32, 32)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip(tr("Довідка: покрокові підказки та інструкція"))
        self.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }"
                           " QPushButton:hover { background: #1f1f1f; border-radius: 5px; }")

class _AutostartWorker(QThread):
    """Запит / зміна автозапуску: schtasks працює 0,1–1 с, тож не в GUI-потоці
    (раніше через це вікно налаштувань відкривалося із затримкою)."""
    done = Signal(bool)

    def __init__(self, enable=None, parent=None):
        super().__init__(parent)
        self.enable = enable        # None — лише дізнатися стан

    def run(self):
        import autostart
        try:
            if self.enable is not None:
                autostart.set_enabled(self.enable)
            state = autostart.is_enabled()
        except Exception:
            state = False
        self.done.emit(state)


class SettingsDialog(QDialog):
    LANGUAGE_CHANGED = 2        # код завершення: вікно програми треба перебудувати іншою мовою

    def __init__(self, parent=None):
        super().__init__(parent)
        main = self.parent()
        self.new_language = None
        self.setWindowTitle(tr("Налаштування"))
        self.setFixedWidth(440)
        self.setStyleSheet(f"background-color: {BG_MAIN}; color: {TEXT_MAIN};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(10)

        combo_style = (f"QComboBox {{ background: #111; color: #fff; border: 1px solid #333; border-radius: 5px;"
                       f" padding: 6px 8px; font-size: 13px; }} QComboBox:hover {{ border: 1px solid {ACCENT}; }}")
        section_style = f"color: {TEXT_SUB}; font-size: 11px; font-weight: bold; margin-top: 6px;"
        plain_btn_style = (f"QPushButton {{ background-color: transparent; border: 1px solid #333; padding: 8px; "
                           f"border-radius: 5px; text-align: left; padding-left: 12px; font-weight: normal; }} "
                           f"QPushButton:hover {{ border: 1px solid {ACCENT}; }}"
                           "QPushButton:disabled { color: #555; border: 1px solid #222; }")
        checkbox_style = f"""
            QCheckBox {{ font-size: 13px; color: {TEXT_MAIN}; spacing: 10px; }}
            QCheckBox:disabled {{ color: #777; }}
            QCheckBox::indicator {{ width: 20px; height: 20px; border-radius: 5px; border: 1px solid #444;
                                    background-color: #141414; }}
            QCheckBox::indicator:hover {{ border: 1px solid {ACCENT}; background-color: #1a1a1a; }}
            QCheckBox::indicator:checked {{
                background-color: {ACCENT};
                border: 1px solid {ACCENT};
                image: url("{CHECKMARK_URL}");
            }}
        """

        def section(text):
            lbl = QLabel(text)
            lbl.setStyleSheet(section_style)
            layout.addWidget(lbl)
            return lbl

        def button(text, icon_name, slot, color=ICON_COLOR, danger=False):
            b = QPushButton(text)
            b.setIcon(icons.icon(icon_name, color))
            b.setIconSize(QSize(16, 16))
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setAutoDefault(False)
            b.setStyleSheet(plain_btn_style.replace(f"border: 1px solid {ACCENT}", f"border: 1px solid {BTN_DANGER}")
                            if danger else plain_btn_style)
            b.clicked.connect(slot)
            layout.addWidget(b)
            return b

        def checkbox(text, tip, checked, slot):
            cb = QCheckBox(text)
            cb.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            cb.setChecked(checked)
            cb.clicked.connect(slot)
            cb.setStyleSheet(checkbox_style)
            cb.setToolTip(tip)
            layout.addWidget(cb)
            return cb

        # --- Мова (підпис двома мовами — щоб знайти її, навіть не розуміючи поточної)
        lang_row = QHBoxLayout()
        lang_icon = QLabel()
        lang_icon.setPixmap(icons.pixmap("globe", 18, ICON_COLOR))
        lang_row.addWidget(lang_icon)
        lang_row.addWidget(QLabel("Language / " + "Мова"))
        lang_row.addStretch()
        self.combo_language = AnimatedComboBox()
        self.combo_language.setStyleSheet(combo_style)
        self.combo_language.setMinimumWidth(170)
        for code, name in LANGUAGES:
            self.combo_language.addItem(name, code)
        self.combo_language.setCurrentIndex(max(0, self.combo_language.findData(language())))
        self.combo_language.currentIndexChanged.connect(self._language_picked)
        lang_row.addWidget(self.combo_language)
        layout.addLayout(lang_row)
        layout.addSpacing(4)

        self.cb_autostart = checkbox(
            tr("Запускати разом з Windows"),
            tr("Програма запускатиметься згорнутою в трей одразу після входу в Windows."),
            False, self.toggle_autostart)
        self.cb_autostart.setEnabled(False)          # стан дізнаємось у фоні
        self._autostart_worker = None
        self._run_autostart(None)
        self.cb_auto_prof = checkbox(
            tr("Автоперемикання профілів за програмою"),
            tr("Профіль, прив'язаний до програми (.exe), вмикається сам, коли ви переходите в цю програму, "
               "і вимикається, коли виходите з неї. Прив'язка — правим кліком по профілю."),
            main.config.get("auto_profile_switch", True), self.toggle_auto_prof)
        self.cb_show_osd = checkbox(
            tr("Екранний індикатор поверх ігор (OSD)"),
            tr("Невелике вікно в куті екрана показує гучність, перемикання профілів, стан мікрофона тощо — "
               "навіть поверх ігор."),
            main.config.get("show_osd", True), self.toggle_osd)
        self.cb_show_hints = checkbox(
            tr("Пояснення до дій при наведенні"),
            tr("Коли наводите курсор на дію у списку, з'являється пояснення: що вона робить і чи працює без "
               "програми."),
            main.config.get("show_hints", True), self.toggle_hints)

        # --- Плата
        if main.device_connected:
            section(tr("МАКРОПАД  ·  прошивка {fw}, протокол v{proto}", fw=main.fw_version or "≤ 1.0",
                       proto=main.hw_proto))
        else:
            section(tr("МАКРОПАД  ·  не підключено"))
        self.btn_flash = button(tr("Прошити плату з файлу (.uf2)…"), "download", self.flash_board)
        self.btn_flash.setEnabled(main.device_connected)
        if not main.device_connected:
            self.btn_flash.setToolTip(tr("Спершу підключіть макропад."))

        lbl_sa = QLabel(tr("З якого профілю макропад стартує без програми:"))
        lbl_sa.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 12px;")
        lbl_sa.setWordWrap(True)
        layout.addWidget(lbl_sa)
        self.combo_standalone = AnimatedComboBox()
        self.combo_standalone.setStyleSheet(combo_style)
        self.combo_standalone.addItem(tr("Останній вибраний"), -1)
        from board_sync import BOARD_MAX_PROFILES
        for i, prof in enumerate(main.config.get("PROFILES", [])[:BOARD_MAX_PROFILES]):
            self.combo_standalone.addItem(f"{i + 1}. {prof.get('name') or tr('Профіль')}", i)
        self.combo_standalone.setCurrentIndex(
            max(0, self.combo_standalone.findData(main.standalone_profile_setting())))
        self.combo_standalone.currentIndexChanged.connect(
            lambda _: main.set_standalone_profile(self.combo_standalone.currentData()))
        self.combo_standalone.setToolTip(
            tr("Прошивка 1.3+: у пам'яті макропада зберігаються перші 8 профілів, макроси і режими крутилок —\n"
               "без програми працює все, що не потребує ПК (запуск програм, мікшер, мут мікрофона, YouTube).\n"
               "Старіша прошивка зберігає лише цей один профіль."))
        layout.addWidget(self.combo_standalone)

        # --- Поточний профіль
        profiles = main.config.get("PROFILES", [])
        prof_name = profiles[main.active_profile_idx].get("name", "") if 0 <= main.active_profile_idx < len(profiles) else ""
        lbl_prof = section("")
        head = tr("ПРОФІЛЬ") + "  ·  "
        lbl_prof.setText(head + lbl_prof.fontMetrics().elidedText(prof_name, Qt.TextElideMode.ElideRight, 280))
        self.btn_reset = button(tr("Очистити призначення цього профілю…"), "eraser", self.reset_profile,
                                ICON_DANGER, danger=True)
        self.btn_defaults = button(tr("Відновити стандартні профілі…"), "refresh", self.restore_defaults, danger=True)

        # --- Програма
        import updater
        section(tr("ПРОГРАМА  ·  версія {v}", v=updater.CURRENT_VERSION.lstrip("v")))
        self.btn_updates = button(tr("Перевірити оновлення"), "refresh", self.check_updates)
        self._update_check = None

        layout.addSpacing(6)
        btn_close = QPushButton(tr("Закрити"))
        btn_close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_close.clicked.connect(self.accept)
        btn_close.setDefault(True)
        btn_close.setStyleSheet(f"QPushButton {{ background-color: {BG_HOVER}; border: 1px solid #333; padding: 8px; border-radius: 5px; font-weight: bold; }} QPushButton:hover {{ border: 1px solid {ACCENT}; }}")
        layout.addWidget(btn_close)

    # ---------------------------------------------------------------- мова
    def _language_picked(self, _index):
        code = self.combo_language.currentData()
        if code != language():
            self.new_language = code
            self.done(self.LANGUAGE_CHANGED)

    # ---------------------------------------------------------------- оновлення
    def check_updates(self):
        from updater import CheckUpdateThread
        if self._update_check is not None and self._update_check.isRunning():
            return
        self.btn_updates.setEnabled(False)
        self.btn_updates.setText(tr("Пошук оновлень…"))
        self._update_check = CheckUpdateThread()
        self._update_check.checked_signal.connect(self._on_update_checked)
        self._update_check.start()

    def _on_update_checked(self, state, version):
        main = self.parent()
        self.btn_updates.setEnabled(True)
        if state == "newer":
            self.btn_updates.setText(tr("Завантажити версію {version}", version=version))
            self.btn_updates.setIcon(icons.icon("download", ICON_ACCENT))
            main.show_update_button(version)
            try:
                self.btn_updates.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            self.btn_updates.clicked.connect(lambda: (self.accept(), main.check_for_updates()))
        elif state == "latest":
            self.btn_updates.setText(tr("У вас найновіша версія"))
            self.btn_updates.setIcon(icons.icon("check", "#3ddc84"))
        else:
            self.btn_updates.setText(tr("Не вдалося перевірити — немає зв'язку. Спробувати ще раз"))
            self.btn_updates.setIcon(icons.icon("warning", ICON_DANGER))

    # ---------------------------------------------------------------- профілі
    def restore_defaults(self):
        main = self.parent()
        if main.confirm(tr("Стандартні профілі"),
                        tr("Замінити всі профілі стандартними: «{a}», «{b}», «{c}»?\n\n"
                           "Ваші поточні профілі буде видалено. Макроси, групи запуску та збережені\n"
                           "програми залишаться. Порада: спершу експортуйте потрібні профілі.",
                           a=tr("Медіа"), b="NumPad", c=tr("Офіс і браузер"))):
            main.restore_default_profiles()
            self.accept()

    def reset_profile(self):
        main = self.parent()
        profiles = main.config.get("PROFILES", [])
        name = profiles[main.active_profile_idx].get("name", "")
        if main.confirm(tr("Очистити профіль"),
                        tr("Прибрати всі призначення з профілю «{name}»?\n\n"
                           "Перемикання профілів на кнопках залишиться.", name=name)):
            main.clear_profile(main.active_profile_idx)

    def flash_board(self):
        main = self.parent()
        main.flash_firmware_from_file(self)
        if main._flashing:
            self.accept()

    def toggle_auto_prof(self):
        self.parent().config["auto_profile_switch"] = self.cb_auto_prof.isChecked()
        self.parent().save_config()

    def toggle_osd(self):
        self.parent().config["show_osd"] = self.cb_show_osd.isChecked()
        self.parent().save_config()

    def toggle_hints(self):
        self.parent().config["show_hints"] = self.cb_show_hints.isChecked()
        self.parent().save_config()

    # ---------------------------------------------------------------- автозапуск
    def _run_autostart(self, enable):
        self._autostart_wanted = enable
        self.cb_autostart.setEnabled(False)
        self._autostart_worker = _AutostartWorker(enable)
        self._autostart_worker.done.connect(self._on_autostart)
        self._autostart_worker.start()

    def _on_autostart(self, state):
        self.cb_autostart.setEnabled(True)
        self.cb_autostart.setChecked(state)
        if self._autostart_wanted is not None and state != self._autostart_wanted:
            self.parent().tooltip.show_for(
                self.cb_autostart, hints.error_html(tr("Windows не дозволила змінити автозапуск")), "bottom")

    def toggle_autostart(self):
        self._run_autostart(self.cb_autostart.isChecked())

    def done(self, code):
        # потоки, що ще працюють, переживають вікно: їхні об'єкти тримає головне вікно
        for t, sig in ((self._autostart_worker, "done"), (self._update_check, "checked_signal")):
            if t is not None and t.isRunning():
                getattr(t, sig).disconnect()
                self.parent().keep_thread(t)
        super().done(code)

class AppBindDialog(QDialog):
    def __init__(self, current_bind, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Прив'язка до програми"))
        self.setFixedSize(450, 240)
        self.setStyleSheet(f"background-color: {BG_MAIN}; color: {TEXT_MAIN};")
        
        layout = QVBoxLayout(self)
        
        lbl1 = QLabel(tr("Профіль вмикатиметься сам, коли ви переходите в цю програму.\n"
                         "Назва процесу (напр. photoshop.exe), порожньо — без прив'язки:"))
        lbl1.setWordWrap(True)
        lbl1.setStyleSheet("font-size: 13px;")
        layout.addWidget(lbl1)
        
        self.inp_exe = QLineEdit(current_bind)
        self.inp_exe.setStyleSheet(f"QLineEdit {{ background: #111; color: #fff; border: 1px solid #444; border-radius: 4px; padding: 8px; font-size: 13px; }} QLineEdit:focus {{ border: 1px solid {ACCENT}; }}")
        layout.addWidget(self.inp_exe)
        
        lbl2 = QLabel(tr("Або виберіть зі списку відкритих програм:"))
        lbl2.setStyleSheet("margin-top: 10px; color: #aaa;")
        layout.addWidget(lbl2)
        
        self.combo = AnimatedComboBox()
        self.combo.setStyleSheet(f"QComboBox {{ background: #111; color: #fff; border: 1px solid #444; border-radius: 4px; padding: 8px; font-size: 13px; }} QComboBox:hover {{ border: 1px solid {ACCENT}; }}")
        self.combo.addItem(tr("Виберіть відкриту програму…"), "")
        
        # Заповнюємо список активними програмами
        for exe, title in self.get_running_apps():
            display_text = f"[{exe}]  {title[:40]}..." if len(title) > 40 else f"[{exe}]  {title}"
            self.combo.addItem(display_text, exe)
            
        self.combo.currentIndexChanged.connect(self.on_combo_change)
        layout.addWidget(self.combo)
        
        layout.addStretch()
        
        h_lay = QHBoxLayout()
        h_lay.addStretch()
        btn_cancel = QPushButton(tr("Скасувати"))
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton(tr("Зберегти"))
        btn_save.setDefault(True)
        btn_save.setStyleSheet(f"QPushButton {{ background: {ACCENT}; color: #061014; border: none; }}"
                               "QPushButton:hover { background: #5cefff; }")
        btn_save.clicked.connect(self.accept)
        for b in (btn_cancel, btn_save):
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setMinimumWidth(110)
            h_lay.addWidget(b)
        layout.addLayout(h_lay)

    def on_combo_change(self, index):
        exe = self.combo.itemData(index)
        if exe:
            self.inp_exe.setText(exe)

    def get_exe_name(self):
        """Ім'я процесу так, як його бачить автоперемикання: «photoshop» -> «photoshop.exe»,
        повний шлях -> лише ім'я файла (раніше такі прив'язки ніколи не спрацьовували)."""
        text = self.inp_exe.text().strip().strip('"').lower()
        if not text:
            return ""
        text = text.replace("/", "\\").rsplit("\\", 1)[-1]
        if not text.endswith(".exe"):
            text += ".exe"
        return text

    def get_running_apps(self):
        import ctypes.wintypes as wt
        from utils import get_process_exe_name
        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is None:
            return []

        apps = []
        seen = set()
        own_pid = os.getpid()
        # Ігноруємо системні вікна Windows, які висять у фоні
        ignore = {"applicationframehost.exe", "shellexperiencehost.exe", "systemsettings.exe",
                  "textinputhost.exe", "searchhost.exe", "explorer.exe"}

        EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def foreach_window(hwnd, lParam):
            try:
                if user32.IsWindowVisible(hwnd):
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        pid = wt.DWORD()
                        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                        if pid.value and pid.value != own_pid:
                            # PROCESS_QUERY_LIMITED_INFORMATION: бачимо й програми, запущені від адміністратора
                            exe_name = get_process_exe_name(pid.value)
                            if exe_name and exe_name not in ignore and exe_name not in seen:
                                seen.add(exe_name)
                                title_buf = ctypes.create_unicode_buffer(length + 1)
                                user32.GetWindowTextW(hwnd, title_buf, length + 1)
                                apps.append((exe_name, title_buf.value))
            except Exception:
                pass
            return True

        try:
            user32.EnumWindows(EnumWindowsProc(foreach_window), 0)
        except Exception:
            pass
        return sorted(apps, key=lambda x: x[0])
