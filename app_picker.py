# app_picker.py
"""Вибір програм для «Запуску» і мульти-запуску: усі програми з меню «Пуск» з пошуком.

Не потрібно шукати .exe на диску: у списку є і звичайні програми (зокрема ті, що
ставляться в AppData — Claude, Discord…), і програми з Microsoft Store (Spotify тощо).
Для портативних програм лишається «Інший файл…» — власний діалог Qt, а не системний
(системний на деяких ПК підвисав через розширення Провідника, завантажені в процес).
"""
import os

from PySide6.QtCore import Qt, QThread, Signal, QSize, QTimer, QFileInfo, QUrl, QItemSelectionModel
from PySide6.QtGui import QCursor, QIcon
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QFileDialog, QAbstractItemView, QFileIconProvider)

import app_catalog
import icons
import win_icons
from config import ACCENT, BG_MAIN, TEXT_MAIN, TEXT_SUB
from icons import ICON_MUTED

ROLE_ENTRY = Qt.ItemDataRole.UserRole + 1


class _StoreLoader(QThread):
    """Get-StartApps (кілька секунд) і іконки програм з Microsoft Store — один раз за сеанс,
    у фоні (COM ініціалізовано в цьому потоці); результат кешується."""
    loaded = Signal(list, dict)

    def run(self):
        inited = app_catalog._com_init()
        apps, pixels = [], {}
        try:
            apps = app_catalog.query_start_apps()
            menu = app_catalog.scan_start_menu()
            for e in app_catalog.merge_catalog(menu, apps):
                if e.source == "store":
                    px = win_icons.shell_icon_pixels(win_icons.apps_folder_name(e.action.split(":", 1)[1]))
                    if px:
                        pixels[e.action] = px
        except Exception:
            pass
        finally:
            app_catalog._com_uninit(inited)
        self.loaded.emit(apps, pixels)


_store_cache = {"apps": None}
_loader = None


def _start_store_loader():
    global _loader
    if _store_cache["apps"] is not None or (_loader is not None and _loader.isRunning()):
        return _loader
    _loader = _StoreLoader()

    def done(apps, pixels):
        for action, px in pixels.items():
            win_icons.remember_pixels(action, px)     # QIcon — у GUI-потоці
        _store_cache["apps"] = apps
    _loader.loaded.connect(done)
    _loader.start()
    return _loader


def shutdown_loader(timeout_ms=3000):
    """Перед виходом: дочекатися фонового завантаження (інакше Qt аварійно завершить процес,
    знищуючи потік, що ще працює)."""
    if _loader is not None and _loader.isRunning():
        _loader.wait(timeout_ms)


def pick_file(parent, title="Виберіть файл", folder=False, start_dir=None):
    """Власний діалог Qt (не системний). Ярлики (.lnk) повертаються як є — з їхніми параметрами."""
    dlg = QFileDialog(parent, title, start_dir or _default_dir(folder))
    dlg.setOption(QFileDialog.Option.DontUseNativeDialog, True)
    dlg.setOption(QFileDialog.Option.DontResolveSymlinks, True)
    if folder:
        dlg.setFileMode(QFileDialog.FileMode.Directory)
        dlg.setOption(QFileDialog.Option.ShowDirsOnly, True)
    else:
        dlg.setFileMode(QFileDialog.FileMode.ExistingFile)
        dlg.setNameFilters(["Програми та ярлики (*.exe *.lnk *.bat *.cmd *.appref-ms)", "Усі файли (*)"])
    dlg.setSidebarUrls([QUrl.fromLocalFile(d) for d in _sidebar_dirs()])
    dlg.setStyleSheet(_FILE_DIALOG_STYLE)
    dlg.resize(880, 560)
    if dlg.exec() and dlg.selectedFiles():
        return os.path.normpath(dlg.selectedFiles()[0])
    return ""


_FILE_DIALOG_STYLE = f"""
    QDialog {{ background-color: {BG_MAIN}; color: {TEXT_MAIN}; }}
    QTreeView, QListView {{ background: #111; color: #e6e6e6; border: 1px solid #2a2a2a; border-radius: 6px;
                            selection-background-color: rgba(0, 229, 255, 0.22); selection-color: #ffffff; }}
    QHeaderView {{ background: #181818; border: none; }}
    QHeaderView::section {{ background: #181818; color: {TEXT_SUB}; border: none; border-right: 1px solid #222;
                            padding: 4px 6px; }}
    QLabel {{ color: {TEXT_SUB}; }}
    QToolButton {{ background: transparent; border: 1px solid #333; border-radius: 4px; padding: 3px; }}
    QToolButton:hover {{ border: 1px solid {ACCENT}; }}
"""


def _sidebar_dirs():
    """Бічна панель: робочий стіл, завантаження, Program Files, меню «Пуск», домашня тека."""
    home = os.path.expanduser("~")
    cands = [os.path.join(home, "Desktop"), os.path.join(home, "Downloads"),
             os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs") if os.environ.get("LOCALAPPDATA") else ""]
    cands += app_catalog.start_menu_dirs() + [home]
    out = []
    for d in cands:
        if d and os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def _default_dir(folder):
    if folder:
        return os.path.expanduser("~")
    for env in ("ProgramFiles", "ProgramW6432"):
        d = os.environ.get(env)
        if d and os.path.isdir(d):
            return d
    return os.path.expanduser("~")


class AppPickerDialog(QDialog):
    def __init__(self, parent=None, multi=True, title="Вибір програми", icon_provider=None, menu_dirs=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(520, 620)
        self.setMinimumSize(420, 420)
        self.multi = multi
        self.icon_provider = icon_provider or QFileIconProvider()
        self._extra = []           # «Інший файл…»
        self._icon_queue = []
        self._menu_dirs = menu_dirs
        self.setStyleSheet(f"""
            QDialog {{ background-color: {BG_MAIN}; color: {TEXT_MAIN}; }}
            QListWidget {{ background: #111; border: 1px solid #2a2a2a; border-radius: 8px; padding: 4px;
                          color: {TEXT_MAIN}; font-size: 13px; outline: none; }}
            QListWidget::item {{ padding: 6px 8px; border-radius: 6px; }}
            QListWidget::item:hover {{ background: #1b1f24; }}
            QListWidget::item:selected {{ background: rgba(0, 229, 255, 0.16); color: #ffffff; }}
        """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        head = QLabel("Виберіть програму" + ("" if not multi else " (можна кілька)"))
        head.setStyleSheet("font-size: 16px; font-weight: bold;")
        lay.addWidget(head)
        sub = QLabel("Усі програми з меню «Пуск», зокрема з Microsoft Store. "
                     + ("Кілька — з Ctrl або Shift." if multi else ""))
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color: {TEXT_SUB}; font-size: 12px;")
        lay.addWidget(sub)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Пошук програми…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        self.search.returnPressed.connect(self._accept_first_visible)
        lay.addWidget(self.search)

        self.list = QListWidget()
        self.list.setIconSize(QSize(26, 26))
        self.list.setUniformItemSizes(True)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if multi
                                   else QAbstractItemView.SelectionMode.SingleSelection)
        self.list.itemSelectionChanged.connect(self._update_buttons)
        self.list.itemDoubleClicked.connect(lambda _it: self.accept())
        lay.addWidget(self.list, stretch=1)

        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet(f"color: {TEXT_SUB}; font-size: 12px;")
        lay.addWidget(self.lbl_status)

        row = QHBoxLayout()
        self.btn_file = QPushButton("Інший файл…")
        self.btn_file.setIcon(icons.icon("folder", ICON_MUTED))
        self.btn_file.setToolTip("Портативна програма, файл чи ярлик, якого немає в меню «Пуск»")
        self.btn_file.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_file.clicked.connect(self._pick_other_file)
        row.addWidget(self.btn_file)
        row.addStretch()
        btn_cancel = QPushButton("Скасувати")
        btn_cancel.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_cancel.clicked.connect(self.reject)
        row.addWidget(btn_cancel)
        self.btn_ok = QPushButton("Додати")
        self.btn_ok.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_ok.setDefault(True)
        self.btn_ok.setStyleSheet(f"QPushButton {{ background: {ACCENT}; color: #061014; border: none; }}"
                                  f"QPushButton:disabled {{ background: #1f2a2c; color: #557; }}")
        self.btn_ok.clicked.connect(self.accept)
        row.addWidget(self.btn_ok)
        lay.addLayout(row)

        self.entries = app_catalog.merge_catalog(app_catalog.scan_start_menu(self._menu_dirs), [])
        if _store_cache["apps"] is not None:
            self.set_entries(app_catalog.merge_catalog(app_catalog.scan_start_menu(self._menu_dirs),
                                                       _store_cache["apps"]))
        else:
            self.set_entries(self.entries)
            loader = _start_store_loader()
            if loader is not None:
                self.lbl_status.setText("Завантажуємо програми з Microsoft Store…")
                loader.loaded.connect(self._on_store_loaded)
        self._update_buttons()
        self.search.setFocus()

    # ---------------------------------------------------------------- список
    def set_entries(self, entries):
        selected = {e.action for e in self.selected_entries()}
        self.entries = entries
        self.list.clear()
        generic = icons.icon("app", ICON_MUTED)
        self._icon_queue = []
        for e in entries:
            it = QListWidgetItem(generic, e.name)
            it.setData(ROLE_ENTRY, e)
            it.setToolTip(e.path or "Microsoft Store / меню «Пуск»")
            self.list.addItem(it)
            if e.action in selected:
                it.setSelected(True)
            if e.path:
                self._icon_queue.append(it)
            else:
                cached = win_icons._icon_cache.get(e.action)
                if cached is not None and not cached.isNull():
                    it.setIcon(cached)
        self.apply_filter(self.search.text())
        self._update_status()
        QTimer.singleShot(0, self._load_icons_chunk)

    def _load_icons_chunk(self):
        """Іконки — порціями, щоб вікно відкрилось одразу навіть із сотнями програм."""
        for _ in range(25):
            if not self._icon_queue:
                return
            it = self._icon_queue.pop(0)
            try:
                e = it.data(ROLE_ENTRY)
                ic = self.icon_provider.icon(QFileInfo(e.path))
                if ic.isNull():
                    ic = win_icons.icon_for_action(e.action)     # як у меню «Пуск»
                if not ic.isNull():
                    it.setIcon(ic)
            except RuntimeError:
                return
        QTimer.singleShot(0, self._load_icons_chunk)

    def _on_store_loaded(self, apps, _pixels=None):
        try:
            self.set_entries(app_catalog.merge_catalog(app_catalog.scan_start_menu(self._menu_dirs), apps))
        except RuntimeError:
            pass        # вікно вже закрили

    def apply_filter(self, text):
        words = [w for w in (text or "").lower().split() if w]
        first = None
        for i in range(self.list.count()):
            it = self.list.item(i)
            hide = any(w not in it.text().lower() for w in words)
            it.setHidden(hide)
            if not hide and first is None:
                first = it
        if words and first is not None:
            # лише курсор на першу знайдену (Enter додасть її), без виділення — інакше вона
            # непомітно додалася б разом із програмами, вибраними потім через Ctrl
            self.list.setCurrentItem(first, QItemSelectionModel.SelectionFlag.NoUpdate)
        self._update_status()

    def _update_status(self):
        visible = sum(1 for i in range(self.list.count()) if not self.list.item(i).isHidden())
        loading = _store_cache["apps"] is None and _loader is not None and _loader.isRunning()
        msg = f"Програм: {visible}"
        if loading:
            msg += " · завантажуємо програми з Microsoft Store…"
        elif self.list.count() and visible == 0:
            msg = "Нічого не знайдено. Немає в списку? «Інший файл…»"
        self.lbl_status.setText(msg)

    def _update_buttons(self):
        n = len(self.list.selectedItems())
        self.btn_ok.setEnabled(n > 0)
        self.btn_ok.setText(f"Додати ({n})" if n > 1 else "Додати")

    def _accept_first_visible(self):
        if not self.list.selectedItems():
            cur = self.list.currentItem()
            if cur is not None and not cur.isHidden():
                cur.setSelected(True)
            else:
                for i in range(self.list.count()):
                    if not self.list.item(i).isHidden():
                        self.list.item(i).setSelected(True)
                        break
        if self.list.selectedItems():
            self.accept()

    def _pick_other_file(self):
        path = pick_file(self, "Виберіть програму або ярлик")
        if path:
            self._extra = [app_catalog.AppEntry(app_catalog.display_name(f"EXE:{path}"), f"EXE:{path}", path, "file")]
            self.accept()

    def selected_entries(self):
        if self._extra:
            return list(self._extra)
        return [it.data(ROLE_ENTRY) for it in self.list.selectedItems()]
