"""Знімки екрана для інструкції користувача: docs/manual/img (українська) та img_en (англійська).

Запускає справжнє вікно програми без показу на екрані (Qt offscreen, масштаб 2× для чіткого
друку), зі стандартними профілями в тимчасовій теці, проводить його через потрібні стани
і зберігає кадри з номерними позначками. Windows-модулі (звук, клавіатура) підміняються
заглушками з тестів, тож скрипт працює і в Linux.

Запуск з кореня репозиторію:   python tools/manual_screenshots.py              (українські)
                                python tools/manual_screenshots.py --lang en    (англійські)
Потім PDF:                      node tools/build_manual.cjs
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LANG = "en" if "en" in sys.argv[1:] else "uk"
OUT = os.path.join(ROOT, "docs", "manual", "img_en" if LANG == "en" else "img")
os.environ["VPT_PAD_LANG"] = LANG


def L(uk, en):
    """Демонстраційні дані й підписи мовою інструкції."""
    return en if LANG == "en" else uk


# Віртуальний екран 1920×1080 логічних пікселів з масштабом 2× — до створення QApplication
_screen_cfg = os.path.join(tempfile.mkdtemp(prefix="vpt_manual_"), "screen.json")
with open(_screen_cfg, "w") as f:
    json.dump({"screens": [{"name": "s1", "x": 0, "y": 0, "width": 3840, "height": 2160,
                            "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1}]}, f)
os.environ["QT_QPA_PLATFORM"] = f"offscreen:configfile={_screen_cfg}"
os.environ["QT_SCALE_FACTOR"] = "2"

sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import conftest  # noqa: E402,F401  — заглушки Windows-модулів + тимчасовий %APPDATA%

from PySide6.QtCore import Qt, QPoint, QPointF, QRect, QRectF, QTimer  # noqa: E402
from PySide6.QtGui import QPainter, QPixmap, QColor, QPen, QFont, QFontMetricsF, QPainterPath  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

app = QApplication.instance() or QApplication([])
from config import STYLESHEET  # noqa: E402
app.setStyleSheet(STYLESHEET)

import threads as th  # noqa: E402
import updater  # noqa: E402
th.serial.tools.list_ports.comports = lambda: []
updater.get_latest_release_data = lambda: {}
import main_window  # noqa: E402

ACCENT = QColor("#00e5ff")


def pump(ms=120):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.003)
    app.processEvents()


# ------------------------------------------------------------------ кадри
def grab_window(w, extras=()):
    """Знімок вікна разом зі спливаючими вікнами (підказки, меню), що лежать поверх нього."""
    pm = w.grab()
    p = QPainter(pm)
    origin = w.mapToGlobal(QPoint(0, 0))
    for e in extras:
        if e is not None and e.isVisible():
            top_left = e.geometry().topLeft() - origin
            if isinstance(e, QMenu):
                # фон меню (напівпрозоре вікно із заокругленням) у знімок не потрапляє — малюємо його
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#151515"))
                p.drawRoundedRect(QRectF(top_left.x(), top_left.y(), e.width(), e.height()), 8, 8)
            p.drawPixmap(top_left, e.grab())
    p.end()
    return pm


def crop(pm, rect):
    dpr = pm.devicePixelRatio()
    r = QRect(int(rect.x() * dpr), int(rect.y() * dpr), int(rect.width() * dpr), int(rect.height() * dpr))
    out = pm.copy(r)
    out.setDevicePixelRatio(dpr)
    return out


def widget_rect(w, widget, pad=0):
    return QRect(widget.mapTo(w, QPoint(0, 0)), widget.size()).adjusted(-pad, -pad, pad, pad)


def marker(p, center, n, r=13):
    """Номерна позначка: бірюзове коло з темною цифрою і тонкою темною обвідкою."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(0, 0, 0, 200), 3))
    p.setBrush(ACCENT)
    p.drawEllipse(QPointF(center), r, r)
    f = QFont("Inter", 11)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#041014"))
    p.drawText(QRectF(center.x() - r, center.y() - r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, str(n))


def outline(p, rect, radius=10):
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ACCENT, 2.2, Qt.PenStyle.DashLine))
    p.drawRoundedRect(QRectF(rect), radius, radius)


def annotate(pm, outlines=(), markers=()):
    p = QPainter(pm)
    for r in outlines:
        outline(p, r)
    for n, pt in markers:
        marker(p, pt, n)
    p.end()
    return pm


def save(pm, name):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{name}.png")
    pm.save(path, "PNG")
    print("  ", os.path.relpath(path, ROOT), f"{pm.width()}×{pm.height()}")


def grab_popup_after(delay_ms, opener, w, crop_rect=None, extra_draw=None):
    """Меню (QMenu.exec) блокує виконання — знімаємо його з таймера і закриваємо."""
    shot = {}

    def take():
        menu = QApplication.activePopupWidget()
        pump(150)
        shot["pm"] = grab_window(w, [menu])
        if menu:
            menu.close()
    QTimer.singleShot(delay_ms, take)
    opener()
    pump(100)
    pm = shot.get("pm") or w.grab()
    return crop(pm, crop_rect) if crop_rect else pm


def set_connected(w):
    w._link_state = "connected"
    w._apply_link_state()


# ------------------------------------------------------------------ сцени
def main():
    w = main_window.MacroPadPro()
    w.resize(1200, 750)
    w.move(200, 150)
    w.show()
    pump(600)
    # демонстраційні дані: тексти, посилання, група, макроси
    w.add_recent("TEXT", L("З повагою, Олена", "Best regards, Olena"))
    w.add_recent("URL", "https://youtube.com")
    projects = os.path.join(tempfile.mkdtemp(prefix="vpt_demo_"), L("Проєкти", "Projects"))
    os.mkdir(projects)
    w.add_recent("EXE", projects)
    for app_id, name in (("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "Spotify"),
                         ("com.squirrel.AnthropicClaude.claude", "Claude"),
                         ("TelegramDesktop!App", "Telegram")):
        w.config["LABELS"][f"APP:{app_id}"] = name
        w.add_recent("APP", app_id)
    w.config["MULTI_LAUNCH"][L("Робочий ранок", "Work morning")] = [
        {"action": "URL:https://mail.google.com", "delay": 0.5},
        {"action": "URL:https://calendar.google.com", "delay": 1.0},
        {"action": "APP:TelegramDesktop!App", "delay": 0.5}]
    w.config["MACROS"][L("Відповідь на лист", "Email reply")] = json.dumps({"mode": "One Shot", "events": [
        {"type": "hotkey", "val": "ctrl+a"}, {"type": "delay", "val": 80, "unit": "мс"},
        {"type": "hotkey", "val": "ctrl+c"}, {"type": "delay", "val": 250, "unit": "мс"},
        {"type": "tap", "val": "mouse_left"}, {"type": "text", "val": L("Добрий день!\nДякую за лист.", "Hello!\nThank you for your email.")},
        {"type": "delay", "val": 500, "unit": "мс"}, {"type": "press", "val": "shift"},
        {"type": "tap", "val": "page down"}, {"type": "release", "val": "shift"},
        {"type": "hotkey", "val": "ctrl+v"}, {"type": "tap", "val": "enter"}]})
    w.config["MACROS"][L("Копіювати і вставити", "Copy and paste")] = json.dumps({"mode": "One Shot", "events": [
        {"type": "hotkey", "val": "ctrl+c"}, {"type": "delay", "val": 150, "unit": "мс"},
        {"type": "tap", "val": "end"}, {"type": "delay", "val": 50, "unit": "мс"},
        {"type": "hotkey", "val": "ctrl+v"}]})
    w.config["MACROS"][L("Автоклік", "Auto-clicker")] = json.dumps({"mode": "Toggle", "cycle_delay": 100, "events": [
        {"type": "tap", "val": "mouse_left"}]})
    w.update_multi_list()
    w.update_macros_list()
    w.save_config()
    set_connected(w)
    pump(200)

    print("знімки інструкції:")
    # 1. Головне вікно (для обкладинки) і з номерами
    pm = grab_window(w)
    save(pm.copy(), "main")
    tabs = [widget_rect(w, b) for b in w.tab_btns.values()]
    tabs_rect = tabs[0].united(tabs[-1])
    prof = widget_rect(w, w.ui_profiles[0])
    st = widget_rect(w, w.lbl_status.dot)
    annotate(pm, markers=[
        (1, QPoint(widget_rect(w, w.btn_settings).center().x(), widget_rect(w, w.btn_settings).top() - 11)),
        (2, QPoint(widget_rect(w, w.btn_main_help).center().x(), widget_rect(w, w.btn_main_help).top() - 11)),
        (3, QPoint(st.left() - 20, st.center().y())),
        (4, QPoint(tabs_rect.right() + 12, tabs_rect.center().y())),
        (5, widget_rect(w, w.stacked).topRight() + QPoint(-18, 18)),
        (6, widget_rect(w, w.trigger_selector_widget).topRight() + QPoint(4, -6)),
        (7, widget_rect(w, w.btn_assign).topRight() + QPoint(-6, -4)),
        (8, widget_rect(w, w.ui_pad_btns["BTN_1"]).topLeft() + QPoint(-16, -16)),
        (9, QPoint(prof.left() - 18, prof.top() + 20)),
    ])
    save(pm, "main_annotated")

    # 2. Призначення дії: кнопка -> дія -> «Призначити»
    w.switch_tab("keyboard")
    pump(100)
    w.select_pad("BTN_2")
    act_btn = next(b for b in w.all_action_btns if b.val == "HOTKEY:ctrl+c")
    act_btn.click()
    pump(250)
    pm = grab_window(w)
    annotate(pm, outlines=[widget_rect(w, w.ui_pad_btns["BTN_2"], 4), widget_rect(w, act_btn, 3),
                           widget_rect(w, w.btn_assign, 3)],
             markers=[(1, widget_rect(w, w.ui_pad_btns["BTN_2"], 4).topRight()),
                      (2, widget_rect(w, act_btn, 3).topRight() + QPoint(-4, 0)),
                      (3, widget_rect(w, w.btn_assign, 3).topRight() + QPoint(-4, 0))])
    save(pm, "assign_steps")
    w.deselect_action()
    w.deselect_pad()
    pump(100)

    # 3. Режими натискання (клік / подвійний / утримання)
    w.set_trigger_mode("hold")
    pump(80)
    r = widget_rect(w, w.trigger_selector_widget, 8)
    save(crop(grab_window(w), r), "triggers")
    w.set_trigger_mode("tap")

    # 4. Підказка над кнопкою макета
    b5 = w.ui_pad_btns["BTN_5"]
    w.set_action("BTN_5", "SYS:PROFILE_NEXT", trigger="hold")
    w.tooltip.show_for(b5, w.get_btn_tooltip("BTN_5"), "top")
    pump(200)
    pad = widget_rect(w, w.pad_frame)
    save(crop(grab_window(w, [w.tooltip]), QRect(pad.left() - 40, pad.top() - 30, pad.width() + 80, pad.height() - 20)),
         "hover_button")
    w.tooltip.hide()

    # 5. Зони енкодера — великим планом з підписами
    save(encoder_zones(w.ui_pad_btns["ENC_1"]), "encoder_zones")

    # 6. Smart Dial: меню центру енкодера
    w.switch_tab("system")
    pump(80)
    scroll_btn = next(b for b in w.all_action_btns if b.val == "ENC:SCROLL")
    scroll_btn.click()
    pump(150)
    enc3 = w.ui_pad_btns["ENC_3"]
    from PySide6.QtTest import QTest
    w.resize(1700, 750)            # меню відкривається праворуч від енкодера — потрібне місце
    pump(300)
    er = widget_rect(w, enc3)
    pm = grab_popup_after(400, lambda: QTest.mouseClick(enc3, Qt.MouseButton.RightButton,
                                                       Qt.KeyboardModifier.NoModifier, QPoint(45, 45)), w,
                          QRect(er.left() - 40, er.top() - 16, 620, 200))
    save(pm, "smart_dial_menu")
    w.deselect_action()
    w.resize(1200, 750)
    pump(300)

    # 7. Пояснення до дії при наведенні
    nb = next(b for b in w.all_action_btns if b.val == "SYS:PROFILE_NEXT")
    w.tooltip.show_for(nb, nb.vpt_hint(), "right")
    pump(200)
    lp = widget_rect(w, w.left_panel)
    save(crop(grab_window(w, [w.tooltip]), QRect(0, 60, lp.width() + 320, 260)), "hover_action")
    w.tooltip.hide()

    # 8. Вкладки бібліотеки дій — уміст вкладки повністю (групи-блоки), без порожнього низу
    tab_crop = QRect(0, tabs_rect.top() - 14, lp.width(), widget_rect(w, w.stacked).bottom() - tabs_rect.top() + 22)
    for tab, name in (("system", "tab_system"), ("media", "tab_media"), ("keyboard", "tab_keyboard"),
                      ("launch", "tab_launch"), ("macros", "tab_macros")):
        w.switch_tab(tab)
        pump(120)
        inner = w.stacked.currentWidget().widget()
        save(inner.grab(QRect(0, 0, inner.width(), inner.sizeHint().height())), name)
    # YouTube (розгорнутий) і мікшер — окремими блоками
    w.switch_tab("media")
    yt = w.action_groups["youtube"]
    yt.set_expanded(True)
    pump(200)
    save(yt.grab(), "tab_media_youtube")
    save(w.action_groups["mixer"].grab(), "tab_media_mixer")
    yt.set_expanded(False)
    pump(80)

    # 9. Віртуальна клавіатура — повна (звичайне вікно) і на дві сторінки (мінімальне вікно)
    w.switch_tab("keyboard")
    w.resize(1200, 750)
    pump(200)
    w.toggle_vkb()
    pump(700)
    for k in ("ctrl", "shift", "s"):
        w.handle_vkb_key(k)
    pump(150)
    save(crop(grab_window(w), widget_rect(w, w.vkb_panel, 6)), "virtual_keyboard")
    w.resize(1000, 650)
    pump(500)
    save(crop(grab_window(w), widget_rect(w, w.vkb_panel, 6)), "virtual_keyboard_compact")
    w.toggle_vkb()
    pump(700)
    w.resize(1200, 750)
    pump(300)
    rp = widget_rect(w, w.right_panel)

    # 10. Редактор макросу і крок «Клавіші»
    w.switch_tab("macros")
    pump(100)
    w.resize(1200, 640)            # нижче вікно — у списку кроків без порожнього низу
    w.open_macro_editor(L("Відповідь на лист", "Email reply"))
    pump(500)
    rp = widget_rect(w, w.right_panel)
    ed = w.macro_editor
    ed.list.item(2).setSelected(True)
    pump(100)
    save(crop(grab_window(w), rp.adjusted(0, 0, 0, 0)), "macro_editor")
    from macro_editor import KeyStepDialog
    dlg = KeyStepDialog(ed, ["ctrl", "shift", "s"])
    dlg.resize(860, 470)
    dlg.show()
    pump(400)
    save(dlg.grab(), "macro_keys")
    dlg.reject()
    ed.close_editor()
    w.deselect_action()
    w.resize(1200, 750)
    pump(300)
    rp = widget_rect(w, w.right_panel)

    # 11. Редактор групи мульти-запуску
    w.switch_tab("launch")
    pump(100)
    w.edit_multi_group(L("Робочий ранок", "Work morning"))
    pump(600)
    save(crop(grab_window(w), QRect(rp.left() + 10, rp.top() + 10, 400, 320)), "multi_launch")
    w.multi_editor.hide_editor()
    pump(500)

    # 11б. Вибір програми (каталог меню «Пуск» — демонстраційний, у Windows він справжній)
    save(app_picker_shot(), "app_picker")

    # 12. Меню профілю + розгорнута назва
    w.switch_tab("system")
    pf = w.ui_profiles[0]
    pr = widget_rect(w, w.profiles_scroll)
    pm = grab_popup_after(400, lambda: pf.show_menu(pf.mapToGlobal(QPoint(0, 20))), w,
                          QRect(pr.left() - 262, pr.top() - 20, 262 + pf.width() + 14, 360))
    save(pm, "profile_menu")

    # 13. Налаштування
    from widgets import SettingsDialog
    w.device_connected, w.fw_version, w.hw_proto = True, "1.3.0", 3
    dlg = SettingsDialog(w)
    dlg.show()
    pump(300)
    dlg.cb_autostart.setChecked(True)          # планувальник завдань Windows тут недоступний
    save(dlg.grab(), "settings")
    dlg.close()

    # 14. OSD
    w.osd.show_osd("volume", L("Гучність системи", "System volume"), 0.62, icon_text="volume")
    pump(250)
    save(w.osd.grab(), "osd_volume")
    w.osd.show_osd("profile", L("Профіль: NumPad", "Profile: NumPad"), icon_text="layers")
    pump(250)
    save(w.osd.grab(), "osd_profile")
    w.osd.hide()

    # 15. Меню значка в треї
    menu = w.tray_icon.contextMenu()
    menu.popup(QPoint(600, 400))
    pump(200)
    save(menu.grab(), "tray_menu")
    menu.close()

    # 16. Покрокові підказки
    set_connected(w)
    w.start_tour()
    w.tour.go(2)
    pump(200)
    save(grab_window(w), "tour")
    w.tour.finish(True)
    pump(100)

    # 17. Кнопка «Довідка» з меню
    hb = w.btn_main_help
    hr = widget_rect(w, hb)
    pm = grab_popup_after(400, w.show_help_menu, w, QRect(0, 0, 440, 150))
    save(pm, "help_menu")

    w.cleanup_threads()
    print("готово")


def app_picker_shot():
    import app_picker
    from PySide6.QtWidgets import QFileIconProvider
    demo = tempfile.mkdtemp(prefix="vpt_startmenu_")
    for rel in ("Anthropic/Claude.lnk", "Discord Inc/Discord.lnk", "Google Chrome.lnk", "OBS Studio.lnk",
                "Steam/Steam.lnk", "Telegram Desktop/Telegram.lnk", "Visual Studio Code.lnk", "Notepad++.lnk",
                "Adobe Photoshop 2025.lnk", "DaVinci Resolve.lnk", "Microsoft Word.lnk", "Microsoft Excel.lnk"):
        path = os.path.join(demo, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").close()
    app_picker._store_cache["apps"] = [("Spotify", "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"),
                                       (L("Калькулятор", "Calculator"), "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"),
                                       ("WhatsApp", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App")]

    class _Icons(QFileIconProvider):          # у Linux немає іконок програм Windows — однакова «програма»
        def icon(self, *_a):
            return icons_mod.icon("app", "#9aa4ae")
    import icons as icons_mod
    dlg = app_picker.AppPickerDialog(None, multi=True, icon_provider=_Icons(), menu_dirs=[demo])
    dlg.resize(500, 560)
    dlg.show()
    pump(300)
    dlg.search.setText("s")
    pump(50)
    dlg.search.setText("")
    for i in range(dlg.list.count()):
        if dlg.list.item(i).text() in ("Claude", "Discord"):
            dlg.list.item(i).setSelected(True)
    pump(200)
    pm = dlg.grab()
    dlg.close()
    return pm


def encoder_zones(enc):
    """Енкодер ×3 з виносками до чотирьох зон."""
    scale = 2.4
    W, H = 800, 330
    pm = QPixmap(int(W * 2), int(H * 2))
    pm.setDevicePixelRatio(2)
    pm.fill(QColor("#0a0a0a"))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx, cy = W / 2, H / 2 + 10
    size = 90 * scale
    p.save()
    p.translate(cx - size / 2, cy - size / 2)
    p.scale(scale, scale)
    enc.render(p, QPoint(0, 0))
    p.restore()

    f = QFont("Inter", 12)
    f.setBold(True)
    small = QFont("Inter", 10)

    def callout(anchor, text_pos, title, sub, align_right=False):
        p.setPen(QPen(ACCENT, 1.6))
        p.drawLine(QPointF(*anchor), QPointF(*text_pos))
        p.setBrush(ACCENT)
        p.drawEllipse(QPointF(*anchor), 3.5, 3.5)
        tx, ty = text_pos
        fm = QFontMetricsF(f)
        w1 = fm.horizontalAdvance(title)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        x = tx - w1 - 8 if align_right else tx + 8
        p.drawText(QPointF(x, ty - 2), title)
        p.setFont(small)
        p.setPen(QColor("#9aa4ae"))
        w2 = QFontMetricsF(small).horizontalAdvance(sub)
        x2 = tx - w2 - 8 if align_right else tx + 8
        p.drawText(QPointF(x2, ty + 16), sub)

    r = size / 2
    callout((cx, cy - r * 0.78), (cx + 70, cy - r - 30), L("Натискання", "Press"),
            L("верхня дуга: клік, 2× клік, утримання", "top arc: click, 2× click, hold"))
    callout((cx - r * 0.72, cy + 4), (cx - r - 50, cy + 50), L("Поворот ліворуч", "Turn left"),
            L("дія на кожен крок", "an action per step"), align_right=True)
    callout((cx + r * 0.72, cy + 4), (cx + r + 50, cy + 50), L("Поворот праворуч", "Turn right"),
            L("дія на кожен крок", "an action per step"))
    callout((cx, cy), (cx - r - 50, cy - r + 10), L("Обертання (центр)", "Rotation (center)"),
            L("гучність, прокрутка, масштаб…", "volume, scroll, zoom…"), align_right=True)
    p.end()
    return pm


if __name__ == "__main__":
    main()
