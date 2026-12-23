import os
import json
import time
import copy
import shutil
import webbrowser
import ctypes
import ctypes.wintypes
import logging

from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QLabel, QStackedWidget, QScrollArea,
                             QFrame, QLineEdit, QPlainTextEdit, QFileIconProvider,
                             QSystemTrayIcon, QMenu, QMessageBox, QComboBox, QApplication, QSizePolicy)
from PySide6.QtCore import Qt, Signal, QTimer, QByteArray, QFileInfo, QVariantAnimation, QEasingCurve, QEvent, QSize, QPoint
from PySide6.QtGui import QFont, QCursor, QIcon, QAction

from comtypes import CoInitialize

from updater import UpdaterThread, CheckUpdateThread
import updater as updater_mod

from config import *
import i18n
from i18n import tr, N_
from utils import get_app_path
from threads import AudioScannerThread, SerialThread, WebSocketServerThread, MutePollerThread, ActiveWindowThread
from widgets import *
from keyboard_view import VirtualKeyboardPanel, combo_label
from widgets import StatusIndicator
from macro_editor import MacroEditorPanel, load_macro, plural_steps, action_count
from action_executor import ActionExecutor
from history import History, ASSIGNMENT_KEYS
from board_sync import (BOARD_MAX_PROFILES, TEMP_PROFILE, build_board_image, board_image_commands,
                        profile_enc_modes, profile_to_board_hex)
import icons
from icons import ICON_COLOR, ICON_MUTED, ICON_ACCENT, ICON_DANGER
import html
import hints
import app_catalog
import file_dialog
import win_icons
from hints import HintBubble, TooltipRouter, hint_html, dot

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

log = logging.getLogger("vpt")


def sanitize_profile(prof, fallback_name=None):
    """Приводить профіль (з конфігу чи імпорту) до очікуваної структури.
    Повертає None, якщо це взагалі не профіль."""
    if not isinstance(prof, dict):
        return None
    name = prof.get("name")
    out = dict(prof)
    out["name"] = name.strip() if isinstance(name, str) and name.strip() else (fallback_name or tr("Профіль"))
    out["app_bind"] = prof.get("app_bind", "") if isinstance(prof.get("app_bind", ""), str) else ""
    actions = {}
    raw_actions = prof.get("actions", {})
    if isinstance(raw_actions, dict):
        for k, v in raw_actions.items():
            if not isinstance(k, str):
                continue
            if isinstance(v, str):
                actions[k] = v
            elif isinstance(v, dict):
                slots = {sl: (v.get(sl) if isinstance(v.get(sl), str) else "NONE") for sl in ("tap", "dtap", "hold")}
                if any(x != "NONE" for x in slots.values()):
                    actions[k] = slots
    out["actions"] = actions
    enc_modes = {}
    raw_modes = prof.get("enc_modes", {})
    if isinstance(raw_modes, dict):
        for k, v in raw_modes.items():
            if isinstance(k, str) and isinstance(v, list):
                lst = [m for m in v if isinstance(m, str) and m and m != "NONE"]
                if lst:
                    enc_modes[k] = lst
    if enc_modes:
        out["enc_modes"] = enc_modes
    else:
        out.pop("enc_modes", None)
    return out

def builtin_profiles():
    """Стандартні профілі з назвами поточною мовою."""
    out = [copy.deepcopy(p) for p in BUILTIN_PRESETS.values()]
    for p in out:
        p["name"] = tr(p["name"])
    return out


def profile_actions(prof):
    """Усі дії профілю: кнопки (кожен режим натискання), зони й режими крутилок."""
    for v in (prof.get("actions") or {}).values():
        if isinstance(v, dict):
            yield from (a for a in v.values() if isinstance(a, str))
        elif isinstance(v, str):
            yield v
    for modes in (prof.get("enc_modes") or {}).values():
        yield from modes


def fix_profile_refs(profiles, removed_idx):
    """Профіль removed_idx видалено: у діях «Перейти / Тимчасовий профіль N» зсуває номери,
    а дії, що вели на нього, прибирає."""
    def fix(val):
        for prefix in ("SYS:PROFILE_GOTO:", "SYS:PROFILE_HOLD:"):
            if isinstance(val, str) and val.startswith(prefix):
                try:
                    target = int(val.split(":")[-1])
                except ValueError:
                    return val
                if target == removed_idx:
                    return "NONE"
                return f"{prefix}{target - 1}" if target > removed_idx else val
        return val

    for prof in profiles:
        actions = prof.get("actions", {})
        for k, v in list(actions.items()):
            if isinstance(v, dict):
                for slot in ("tap", "dtap", "hold"):
                    v[slot] = fix(v.get(slot, "NONE"))
                if all(sv == "NONE" for sv in v.values()):
                    del actions[k]
            else:
                actions[k] = fix(v)
                if actions[k] == "NONE":
                    del actions[k]


def migrate_mode_toggle(prof):
    """Старі налаштування: перемикач режимів крутилки стояв на звичайному натисканні — переносимо
    його на утримання (якщо воно вільне), щоб натискання знову було для звичайної дії."""
    acts = prof.get("actions") or {}
    for i in range(1, 4):
        base = f"ENC_{i}"
        if len((prof.get("enc_modes") or {}).get(base, [])) < 2:
            continue
        raw = acts.get(f"{base}_SW")
        trig = dict(raw) if isinstance(raw, dict) else {"tap": raw or "NONE", "dtap": "NONE", "hold": "NONE"}
        if trig.get("tap") == "ENC:MODE_TOGGLE" and trig.get("hold", "NONE") in ("NONE", None, ""):
            trig["tap"], trig["hold"] = "NONE", "ENC:MODE_TOGGLE"
            trig.setdefault("dtap", "NONE")
            acts[f"{base}_SW"] = trig


class RightPanel(QFrame):
    def __init__(self, main_app):
        super().__init__()
        self.main_app = main_app
        self.setStyleSheet("background: transparent;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self.main_app, 'vkb_panel', None) is not None:
            self.main_app.update_dynamic_layout()

class MacroPadPro(QMainWindow):
    osd_signal = Signal(str, str, float, str, bool, str)
    profile_switch_signal = Signal(int, bool, bool, bool)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("VPT | Pad")
        try:
            CoInitialize()
        except Exception:
            pass

        self.setMinimumSize(1000, 600)      # вміщається й на ноутбуці 1920×1080 з масштабом 150 %

        self.active_profile_idx = 0
        self.ui_profiles = []
        self._enc_mode_by_prof = {}

        # Синхронізація з платою: що вже відправлено (тіньова копія) + відкладений flush
        self._hw_shadow = {}
        self._eeprom_specs = None   # що програма востаннє записала у флеш плати (профіль "без програми")
        # Прошивка ≥ 1.3 (протокол v3): тіньова копія пам'яті плати та її поточного стану
        self._board_image = None    # профілі, макроси, стартовий профіль — як у флеші плати
        self._board_cur = None      # активний профіль на платі (255 — тимчасовий)
        self._board_temp_hex = None
        self._board_enc = [None, None, None]
        self.board_caps = {}
        self.device_connected = False
        self.hw_proto = 1
        self.fw_version = ""
        self._flashing = False
        self._hw_sync_timer = QTimer(self)
        self._hw_sync_timer.setSingleShot(True)
        self._hw_sync_timer.setInterval(40)
        self._hw_sync_timer.timeout.connect(self._flush_hw_sync)

        self._saved_json = None        # що вже записано на диск — щоб не переписувати файл без змін
        self._bg_threads = []
        self.config = self.load_config()
        i18n.install_qt_translation(QApplication.instance())
        self._restore_window_size()
        self._link_state = "searching"
        self._status_hold = False
        self._found_version = ""
        self._update_btn_wanted = False
        self.selected_btn = None
        self.staged_val = None
        self.staged_name = None
        self.ui_pad_btns = {}
        self.all_action_btns = []
        self.scrolls = []
        self.icon_provider = QFileIconProvider()

        self.history = History()      # Ctrl+Z / Ctrl+Y для призначень
        self.executor = ActionExecutor(self)
        self.active_vkb_keys = []
        self._vkb_progress = 0.0      # 0 — клавіатуру сховано, 1 — показано повністю

        # Список профілів: 0 — лише номери, 1 — з назвами (постійно / поки на ньому курсор)
        self._names_pinned = None
        self._names_pin = self._names_hover = 0.0
        self._profiles_open_w = self._profiles_need_w = ProfileWidget.MIN_W
        self.names_pin_anim, self.names_hover_anim = QVariantAnimation(self), QVariantAnimation(self)
        for anim, step in ((self.names_pin_anim, self._set_names_pin), (self.names_hover_anim, self._set_names_hover)):
            anim.setDuration(180)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.valueChanged.connect(step)
        self.names_close_timer = QTimer(self)
        self.names_close_timer.setInterval(180)
        self.names_close_timer.timeout.connect(self._close_names_drawer)

        # Усі підказки — одна бульбашка зі стрілкою (hints.py); стандартні setToolTip теж
        self.tooltip = HintBubble()
        self.tooltip_router = TooltipRouter(self.tooltip, lambda: self.config.get("show_hints", True), self)
        QApplication.instance().installEventFilter(self.tooltip_router)
        self.tour = None
        self.osd = OSDOverlay(self)
        self.osd_signal.connect(self._show_osd_slot)
        self.profile_switch_signal.connect(self.switch_profile)
        self.current_trigger_type = "tap"  # "tap", "dtap", "hold"
        self.volume_states = {"sys": 0.5, "mic": 0.5, "brightness": 0.7, "apps": {}}
        self.mute_states = {"sys": False, "mic": False, "apps": {}}

        self.build_ui()
        self._after_build()

        self.win_tracker = ActiveWindowThread()
        self.win_tracker.app_changed.connect(self.handle_app_changed)
        self.win_tracker.start()

        self.mute_poller = MutePollerThread()
        self._update_poller_needs()
        self.mute_poller.states_updated.connect(self.update_mute_states)
        self.mute_poller.start()

        self.ws_thread = WebSocketServerThread()
        self.ws_thread.yt_feedback.connect(self.on_yt_feedback)
        self.ws_thread.start()

        self.serial_thread = SerialThread()
        self.serial_thread.status_signal.connect(self.update_status)
        self.serial_thread.link_signal.connect(self.on_link_changed)
        # executor — QObject у GUI-потоці, тож з'єднання автоматично queued:
        # уся обробка подій відбувається в GUI-потоці
        self.serial_thread.macro_signal.connect(self.executor.execute)
        self.executor.hw_activity.connect(self.on_hw_activity)
        self.serial_thread.start()

        self.setup_tray()
        self.run_silent_update_check()

        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self.run_silent_update_check)
        self.update_timer.start(86400000)

    def request_profile_switch(self, idx, from_hotkey=False, is_temp_hold=False, persist=True):
        """Потокобезпечний запит на перемикання профілю з будь-якого потоку.
        persist=False — тимчасове перемикання (шар, повернення з шару), яке не запам'ятовується."""
        self.profile_switch_signal.emit(int(idx), bool(from_hotkey), bool(is_temp_hold), bool(persist))

    def trigger_osd(self, mode, title, val=0.0, icon_text="volume", is_danger=False, app_exe=""):
        self.osd_signal.emit(mode, title, float(val), icon_text, bool(is_danger), app_exe or "")

    def _show_osd_slot(self, mode, title, val, icon_text, is_danger, app_exe):
        app_icon = None
        if app_exe:
            path = get_app_path(app_exe)
            if path and os.path.exists(path):
                app_icon = self.icon_provider.icon(QFileInfo(path))
        self.osd.show_osd(mode, title, val, icon_text, is_danger, app_icon)

    def is_hw_handled(self, act_str):
        return action_to_hid_spec(act_str).startswith("HID_")

    def is_button_fully_hw(self, bid):
        triggers = self.get_button_triggers(bid)
        vals = [v for v in triggers.values() if v != "NONE"]
        if not vals:
            return False
        return all(self.is_hw_handled(v) for v in vals)

    def _get_enc_dir_hid_spec(self, base_enc, is_right):
        """Визначає HID-специфікацію для напрямку обертання енкодера (бокова дія або центр)."""
        sfx = "_R" if is_right else "_L"
        side_act = self.get_action(f"{base_enc}{sfx}")
        center_act = self.get_enc_active_action(base_enc)

        # Якщо одночасно задані і бокова дія, і центральна — обробляємо через ПК (SERIAL)
        if side_act != "NONE" and center_act != "NONE":
            return "SERIAL"
        if side_act != "NONE":
            return encoder_action_to_hid_spec(side_act, is_right)
        if center_act != "NONE":
            return encoder_action_to_hid_spec(center_act, is_right)
        return "NONE"

    def is_enc_dir_hw_handled(self, base_enc, is_right):
        return self._get_enc_dir_hid_spec(base_enc, is_right).startswith("HID_")

    def compute_hw_specs(self):
        """Прив'язки плати для активного профілю (поки працює програма): {ціль SET_KEY: spec}."""
        profiles = self.config.get("PROFILES", [])
        if not profiles or not (0 <= self.active_profile_idx < len(profiles)):
            return profile_to_hw_specs({})
        return profile_to_hw_specs(profiles[self.active_profile_idx], enc_mode_indices=self.enc_mode_indices)

    # ---- стартовий профіль плати (з якого вона працює без програми)
    def standalone_profile_setting(self):
        """-1 — останній вибраний профіль (типово), інакше — номер закріпленого профілю."""
        profiles = self.config.get("PROFILES", [])
        try:
            idx = int(self.config.get("standalone_profile", -1))
        except (TypeError, ValueError):
            idx = -1
        if idx < 0 or not profiles:
            return -1
        return min(idx, len(profiles) - 1)

    def last_profile_index(self):
        profiles = self.config.get("PROFILES", [])
        try:
            idx = int(self.config.get("last_profile", 0))
        except (TypeError, ValueError):
            idx = 0
        return max(0, min(idx, len(profiles) - 1)) if profiles else 0

    def standalone_profile_index(self):
        """Профіль, з якого плата стартує без програми."""
        sa = self.standalone_profile_setting()
        return sa if sa >= 0 else self.last_profile_index()

    def set_standalone_profile(self, idx):
        self.config["standalone_profile"] = int(idx) if idx is not None else -1
        self.save_config()
        self.sync_hardware_bindings(immediate=True)

    def compute_board_image(self):
        """Пам'ять плати v3: перші 8 профілів, макроси, стартовий профіль."""
        profiles = self.config.get("PROFILES", [])
        stored = min(len(profiles), BOARD_MAX_PROFILES)
        start = self.standalone_profile_index()
        if start >= stored:
            # Останній вибраний профіль не вміщається в плату — лишаємо попередній стартовий
            start = (self._board_image or {}).get("active", 0)
        return build_board_image(profiles, self.config.get("MACROS", {}), start,
                                 fixed_start=self.standalone_profile_setting() >= 0)

    def compute_standalone_specs(self):
        profiles = self.config.get("PROFILES", [])
        if not profiles:
            return profile_to_hw_specs({}, standalone=True)
        return profile_to_hw_specs(profiles[self.standalone_profile_index()], standalone=True)

    def _diff_cmds(self, specs):
        cmds = []
        for target, spec in specs.items():
            if self._hw_shadow.get(target) != spec:
                cmds.append(f"SET_KEY:{target}:{spec}")
                self._hw_shadow[target] = spec
        return cmds

    def sync_hardware_bindings(self, save_eeprom=False, immediate=False):
        """Планує відправку прив'язок на плату RP2040. Кілька змін поспіль зливаються
        в одну відправку; надсилаються лише змінені рядки. Профіль "без програми"
        перезаписується у флеш лише коли він справді змінився (save_eeprom лишено для сумісності)."""
        if immediate:
            self._hw_sync_timer.stop()
            self._flush_hw_sync()
        else:
            self._hw_sync_timer.start()

    def _flush_hw_sync(self):
        st = getattr(self, 'serial_thread', None)
        if st is None or not self.device_connected:
            return  # після підключення буде повна синхронізація
        if self.hw_proto >= 3:
            st.send_commands(self._board_sync_cmds())
            return
        cmds = []
        standalone = self.compute_standalone_specs()
        if standalone != self._eeprom_specs:
            # Флеш плати зберігає те, що зараз в її пам'яті, тож спершу ставимо туди профіль
            # "без програми", зберігаємо, а потім повертаємо активний профіль.
            cmds += self._diff_cmds(standalone)
            cmds.append("SAVE_EEPROM")
            self._eeprom_specs = standalone
        cmds += self._diff_cmds(self.compute_hw_specs())
        st.send_commands(cmds)

    def _board_sync_cmds(self):
        """v3: команди, що приводять плату у відповідність до програми. Флеш перезаписується
        лише коли змінилось те, що в ньому зберігається (профілі, макроси, стартовий профіль)."""
        img = self.compute_board_image()
        old = self._board_image
        cmds = board_image_commands(img, old)
        if cmds:
            cmds.append("CFG_SAVE")
        count_changed = old is None or old.get("count") != img["count"]
        self._board_image = img

        # Поточний стан плати: активний профіль і режими Smart Dial (лише в пам'яті)
        profiles = self.config.get("PROFILES", [])
        idx = self.active_profile_idx if 0 <= self.active_profile_idx < len(profiles) else 0
        prof = profiles[idx] if profiles else {}
        board_idx = idx if idx < img["count"] else TEMP_PROFILE
        if board_idx == TEMP_PROFILE:
            temp_hex = profile_to_board_hex(prof, img["macro_ids"])
            if temp_hex != self._board_temp_hex:
                cmds.append(f"CFG_TEMP:{temp_hex}")
                self._board_temp_hex = temp_hex
        if count_changed or board_idx != self._board_cur:
            cmds.append(f"PROFILE:{board_idx}:0")
            # прошивка скидає режими Smart Dial при зміні профілю; при зміні кількості — невідомо
            self._board_enc = [None] * 3 if count_changed else (
                [0, 0, 0] if board_idx != self._board_cur else self._board_enc)
            self._board_cur = board_idx
        modes_idx = self.enc_mode_indices
        for e in range(3):
            base = f"ENC_{e + 1}"
            modes = profile_enc_modes(prof, base)
            m = modes_idx.get(base, 0) % len(modes) if modes else 0
            if self._board_enc[e] != m:
                cmds.append(f"ENC_MODE:{e}:{m}")
                self._board_enc[e] = m
        return cmds

    def _reset_board_shadow(self):
        self._hw_shadow.clear()
        self._eeprom_specs = None
        self._board_image = None
        self._board_cur = None
        self._board_temp_hex = None
        self._board_enc = [None, None, None]

    def restore_board_standalone(self):
        """Перед виходом: плата переходить на профіль "без програми" — як після перепідключення.
        Інакше в її пам'яті лишаються прив'язки, яким потрібна програма."""
        st = getattr(self, 'serial_thread', None)
        if st is None or not self.device_connected:
            return
        if self.hw_proto >= 3:
            # Усе вже у флеші плати (CFG_SAVE після кожної зміни) — дописуємо незавершене
            # і повертаємо плату до стартового профілю
            self._hw_sync_timer.stop()
            cmds = self._board_sync_cmds()
            cmds.append("LOAD_EEPROM")
            st.send_commands(cmds)
            log.info("board returned to its start profile before exit")
            return
        cmds = self._diff_cmds(self.compute_standalone_specs())
        cmds.append("LOAD_EEPROM")   # прошивка ≥1.2 перечитає флеш; стара мовчки ігнорує
        st.send_commands(cmds)
        log.info("board switched to the standalone profile before exit")

    def on_link_changed(self, connected, proto, fw_version, reset_reason="", caps=None):
        self.device_connected = bool(connected)
        self.hw_proto = proto
        self.fw_version = fw_version
        self.board_caps = dict(caps or {})
        if connected:
            log.info("board connected: firmware %s, protocol v%s%s", fw_version or "<=1.0", proto,
                     ", reset by watchdog" if reset_reason == "WDT" else "")
            self._reset_board_shadow()   # повна синхронізація (без змін — флеш не стирається)
            self._hw_sync_timer.stop()
            if proto >= 3:
                self._adopt_board_profile(self.board_caps.get("C"))
            self._flush_hw_sync()
            self.last_board_reset = ""
            if reset_reason == "WDT":
                # Апаратний watchdog перезапустив плату після зависання. Прив'язки вже
                # відновлено повною синхронізацією вище — лише повідомляємо користувача.
                self.last_board_reset = time.strftime("%H:%M:%S")
                msg = tr("Макропад перезапустився після зависання (watchdog). Налаштування відновлено.")
                try:
                    self.tray_icon.showMessage("VPT | Pad", msg, QSystemTrayIcon.MessageIcon.Warning, 6000)
                except Exception:
                    pass
                self.trigger_osd("status", tr("Плату перезапущено (watchdog)"), is_danger=True, icon_text="warning")
        else:
            log.info("board disconnected")
            self._reset_board_shadow()
            # Плата зникла під час утримання кнопки — відпускаємо все, що тримає ПК
            self.executor.on_device_disconnected()
            self.clear_hw_highlights()

    def _adopt_board_profile(self, board_cur):
        """Якщо профіль перемикали на самій платі (без програми), програма підхоплює його —
        щоб після підключення все було так, як користувач лишив на макропаді."""
        profiles = self.config.get("PROFILES", [])
        try:
            board_cur = int(board_cur)
        except (TypeError, ValueError):
            return
        stored = min(len(profiles), BOARD_MAX_PROFILES)
        if not (0 <= board_cur < stored) or board_cur == self.active_profile_idx:
            return
        if self.standalone_profile_setting() >= 0:
            return   # стартовий профіль закріплено — плата завжди стартує з нього
        if getattr(self, 'is_in_auto_profile', False) or self.executor._temp_profile_holds:
            return   # зараз активний профіль програми (автоперемикання / шар)
        if self.active_profile_idx >= stored:
            return   # профіль понад 8 обрано в програмі — плата його не знає
        log.info("adopting profile %d selected on the board", board_cur)
        self.switch_profile(board_cur, from_hotkey=True)

    @staticmethod
    def _fmt_time(sec):
        sec = int(max(0, sec))
        h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

    def on_yt_feedback(self, fb):
        """Розширення браузера повідомило результат команди — показуємо його в OSD."""
        if not fb.get("ok"):
            text = {
                "no_tab": tr("YouTube: немає відкритого відео"),
                "no_video": tr("YouTube: немає відкритого відео"),
                "unsupported": tr("YouTube: на цій сторінці недоступно"),
            }.get(fb.get("err"), tr("YouTube: не вдалося виконати"))
            self.trigger_osd("status", text, is_danger=True, icon_text="youtube")
            return

        cmd = fb.get("cmd", "")
        title = fb.get("title", "")
        sub = f"\n{title}" if title else ""
        if cmd in ("PLAYPAUSE", "PLAY", "PAUSE"):
            self.trigger_osd("status", (tr("Пауза") if fb["paused"] else tr("Відтворення")) + sub, icon_text="play-pause")
        elif cmd in ("SEEK", "RESTART", "SEEKPCT"):
            if fb["live"] or fb["dur"] <= 0:
                self.trigger_osd("status", tr("Пряма трансляція") + sub, icon_text="timeline")
            else:
                self.trigger_osd("progress", f"{self._fmt_time(fb['time'])} / {self._fmt_time(fb['dur'])}",
                                 fb["time"] / fb["dur"], icon_text="timeline")
        elif cmd in ("VOL", "MUTE"):
            muted = fb["muted"] or fb["vol"] <= 0
            self.trigger_osd("volume", tr("Гучність YouTube"), 0.0 if fb["muted"] else fb["vol"] / 100.0,
                             icon_text="volume-x" if muted else "volume", is_danger=fb["muted"])
        elif cmd in ("SPEED", "SPEEDSET"):
            self.trigger_osd("status", tr("Швидкість {n:g}×", n=fb['rate']) + sub, icon_text="forward")
        elif cmd == "NEXT":
            self.trigger_osd("status", tr("Наступне відео"), icon_text="next")
        elif cmd == "PREV":
            self.trigger_osd("status", tr("Попереднє відео") if fb.get("note") != "restart" else tr("На початок"), icon_text="prev")
        elif cmd == "CAPTIONS":
            text = {"captions_on": tr("Субтитри увімкнено"), "captions_off": tr("Субтитри вимкнено")}.get(fb.get("note"), tr("Субтитри недоступні"))
            self.trigger_osd("status", text, icon_text="captions", is_danger=fb.get("note") == "na")
        elif cmd == "THEATER":
            self.trigger_osd("status", tr("Режим кінотеатру"), icon_text="theater")
        elif cmd == "LIKE":
            text = {"like_on": tr("Лайк поставлено"), "like_off": tr("Лайк знято")}.get(fb.get("note"), tr("Кнопку лайка не знайдено"))
            self.trigger_osd("status", text + (sub if fb.get("note") in ("like_on", "like_off") else ""),
                             icon_text="heart", is_danger=fb.get("note") == "na")

    def on_hw_activity(self, key, kind):
        """Фізичне натискання/обертання підсвічує відповідний елемент макета."""
        if not self.isVisible() or self.isMinimized():
            return
        if key.endswith("_SW"):
            w = self.ui_pad_btns.get(key[:-3])
            if w is not None:
                w.set_hw_pressed(kind == "press")
        elif key.startswith("ENC_"):
            w = self.ui_pad_btns.get(key)
            if w is not None and kind in ("left", "right"):
                w.flash_rotation(kind)
        else:
            w = self.ui_pad_btns.get(key)
            if w is not None:
                w.set_hw_pressed(kind == "press")

    def clear_hw_highlights(self):
        for w in self.ui_pad_btns.values():
            w.set_hw_pressed(False)

    def run_silent_update_check(self):
        if getattr(self, 'bg_updater', None) is not None and self.bg_updater.isRunning():
            return
        self.bg_updater = CheckUpdateThread()
        self.bg_updater.update_found_signal.connect(self.show_update_button)
        self.bg_updater.start()

    def keep_thread(self, thread):
        """Тримає посилання на фоновий потік, доки він не завершиться (знищений під час роботи
        QThread аварійно закриває програму)."""
        self._bg_threads.append(thread)
        thread.finished.connect(lambda t=thread: self._bg_threads.remove(t) if t in self._bg_threads else None)

    def _set_update_btn(self, text, icon_name=None, color=ICON_MUTED):
        self.btn_update.setText(text)
        self.btn_update.setIcon(icons.icon(icon_name, color) if icon_name else QIcon())
        self.btn_update.setIconSize(QSize(18, 18))

    def show_update_button(self, version):
        self._found_version = version
        self._set_update_btn(tr("Доступна версія {version}", version=version), "download", ICON_ACCENT)
        self.btn_update.setStyleSheet(f"""
            QPushButton {{ background-color: {BG_HOVER}; color: {ACCENT}; border: 1px solid {ACCENT}; border-radius: 5px; font-weight: bold; padding: 5px; }}
            QPushButton:hover {{ background-color: {ACCENT}; color: {BG_MAIN}; }}
        """)
        self._update_btn_wanted = True
        self.update_dynamic_layout()

    def check_for_updates(self):
        if hasattr(self, 'updater') and self.updater.isRunning():
            return

        self._set_update_btn(tr("Завантаження…"), "clock")
        self.btn_update.setDisabled(True)

        self.updater = UpdaterThread()
        self.updater.status_signal.connect(self._show_update_progress)
        self.updater.failed_signal.connect(self._on_update_failed)
        self.updater.update_ready_signal.connect(self.prompt_update)
        self.updater.start()

    def _show_update_progress(self, text):
        self.btn_update.setText(text)
        self.update_dynamic_layout()

    def _on_update_failed(self, text):
        """Причина — на кнопці, а за 4 с кнопка знову активна (раніше після деяких помилок
        вона лишалась вимкненою до перезапуску)."""
        self._set_update_btn(text, "warning", ICON_DANGER)
        QTimer.singleShot(4000, self.reset_update_btn)

    def reset_update_btn(self):
        self.btn_update.setDisabled(False)
        if self._found_version:
            self.show_update_button(self._found_version)
        else:
            self._set_update_btn(tr("Оновити програму"), "refresh")

    def prompt_update(self, exe_path, uf2_path):
        self._set_update_btn(tr("Оновлення готове"), "check", "#00ff66")

        msg = QMessageBox(self)
        msg.setWindowTitle(tr("Оновлення доступне"))

        skipped_fw = bool(uf2_path) and not self.device_connected
        if skipped_fw:
            uf2_path = ""            # без плати прошивати нічого — раніше програма 30 с чекала її дарма
        if exe_path and uf2_path:
            text = tr("Знайдено нову версію програми та прошивки.\nМакропад буде автоматично перезавантажено.\nОновити зараз?")
        elif exe_path:
            text = tr("Знайдено нову версію програми.\nОновити зараз?")
        elif uf2_path:
            text = tr("Знайдено нову версію прошивки.\nМакропад буде автоматично перезавантажено.\nОновити зараз?")
        else:
            self.reset_update_btn()
            return

        if skipped_fw:
            text += "\n\n" + tr("Макропад не підключено — його прошивку можна буде оновити пізніше.")
        msg.setText(text)
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        msg.setStyleSheet(f"background-color: {BG_MAIN}; color: {TEXT_MAIN};")

        if msg.exec() == QMessageBox.StandardButton.Yes:
            self.apply_update(exe_path, uf2_path)
        else:
            self.reset_update_btn()

    def apply_update(self, exe_path, uf2_path):
        if uf2_path and not updater_mod.is_verified(uf2_path):
            self._show_status_message(tr("Прошивка не пройшла перевірку"), "#ff3366", 8000)
            uf2_path = ""
        if uf2_path:
            self._flashing = True
            self._show_status_message(tr("Прошивка плати…"))
            self.serial_thread.send_command("ENTER_BOOTLOADER")

            self.pico_attempts = 0
            self.pico_flash_timer = QTimer(self)

            def check_drive():
                self.pico_attempts += 1
                pico_drive = None
                for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                    drive = f"{letter}:\\"
                    if os.path.exists(os.path.join(drive, "INFO_UF2.TXT")):
                        pico_drive = drive
                        break

                if pico_drive:
                    self.pico_flash_timer.stop()
                    self._flashing = False
                    flashed = False
                    try:
                        dest_file = os.path.join(pico_drive, os.path.basename(uf2_path))
                        with open(uf2_path, 'rb') as f_src:
                            content = f_src.read()
                        # Перевіряємо саме ті байти, які пишемо на плату (без вікна для підміни файлу)
                        expected = updater_mod.expected_sha256_for_path(uf2_path)
                        if expected and updater_mod.sha256_bytes(content) == expected:
                            with open(dest_file, 'wb') as f_dst:
                                f_dst.write(content)
                                f_dst.flush()
                            flashed = True
                    except Exception:
                        pass

                    if flashed:
                        self._show_status_message(tr("Прошивку оновлено!"), "#00ff66", 6000)
                    else:
                        self._show_status_message(tr("Прошивку не записано"), "#ff3366", 8000)
                    if exe_path and os.path.exists(exe_path):
                        QTimer.singleShot(2000, lambda: self.run_exe_update(exe_path))

                elif self.pico_attempts >= 30:
                    self.pico_flash_timer.stop()
                    self._flashing = False
                    self.serial_thread.clear_queue()
                    self._show_status_message(tr("Плату не знайдено"), "#ff3366", 8000)
                    if exe_path and os.path.exists(exe_path):
                        self.run_exe_update(exe_path)

            self.pico_flash_timer.timeout.connect(check_drive)
            self.pico_flash_timer.start(1000)

        elif exe_path and os.path.exists(exe_path):
            self.run_exe_update(exe_path)

    def flash_firmware_from_file(self, parent=None):
        """Прошиває плату вибраним .uf2 без Arduino IDE (плата сама переходить у режим завантажувача)."""
        parent = parent or self
        if not self.device_connected:
            QMessageBox.information(parent, tr("Прошивка плати"), tr("Спершу підключіть макропад."))
            return
        base_dir = os.path.dirname(os.path.abspath(__file__))
        start_dir = os.path.join(base_dir, "firmware", "uf2")
        path = file_dialog.open_file(parent, tr("Файл прошивки"), [(tr("Прошивка UF2"), "*.uf2")], "firmware",
                                     start_dir if os.path.isdir(start_dir) else "")
        if not path:
            return
        ok, info = updater_mod.inspect_uf2(path)
        if not ok:
            QMessageBox.warning(parent, tr("Прошивка плати"), tr("Цей файл не підходить: {info}.", info=info))
            return
        current = self.fw_version or "≤ 1.0"
        answer = QMessageBox.question(
            parent, tr("Прошивка плати"),
            tr("Прошити макропад файлом\n{file}?\n\n"
            "Зараз на платі: {current}. Плата перезавантажиться, а призначення кнопок "
            "програма відновить автоматично.", file=os.path.basename(path), current=current),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        updater_mod.register_verified(path, updater_mod.sha256_file(path))
        self.apply_update("", path)

    def run_exe_update(self, exe_path):
        from PySide6.QtWidgets import QApplication
        if not updater_mod.is_verified(exe_path):
            # Файл змінився після завантаження (або не мав контрольної суми) — з правами
            # адміністратора такий файл не запускаємо
            self._set_update_btn(tr("Інсталятор не пройшов перевірку"), "warning", ICON_DANGER)
            QTimer.singleShot(4000, self.reset_update_btn)
            return
        params = "/VERYSILENT /SUPPRESSMSGBOXES /FORCECLOSEAPPLICATIONS"
        res = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe_path, params, None, 1)
        if int(res) <= 32:
            # Користувач відхилив UAC або запуск не вдався — програма НЕ закривається
            self._set_update_btn(tr("Оновлення скасовано"), "warning", ICON_DANGER)
            QTimer.singleShot(3000, self.reset_update_btn)
            return
        self.quit_app()

    def handle_app_changed(self, exe_name):
        if not self.config.get("auto_profile_switch", True):
            return

        profiles = self.config.get("PROFILES", [])
        target_idx = -1
        for i, prof in enumerate(profiles):
            bind = prof.get("app_bind", "").lower()
            if bind and bind == exe_name:
                target_idx = i
                break

        if target_idx != -1:
            if self.active_profile_idx != target_idx:
                if not getattr(self, 'is_in_auto_profile', False):
                    self.fallback_profile_idx = self.active_profile_idx

                self.is_in_auto_profile = True
                self.switch_profile(target_idx, from_hotkey=True, persist=False)
        else:
            if getattr(self, 'is_in_auto_profile', False):
                fallback = getattr(self, 'fallback_profile_idx', 0)
                if fallback < len(profiles) and fallback != self.active_profile_idx:
                    self.switch_profile(fallback, from_hotkey=True, persist=False)
                self.is_in_auto_profile = False

    def cleanup_threads(self):
        try:
            self.executor.shutdown()
        except Exception:
            pass
        try:
            QApplication.instance().removeEventFilter(self.tooltip_router)
            self.tooltip.hide()
        except (AttributeError, RuntimeError):
            pass
        try:
            import app_picker
            app_picker.shutdown_loader()
        except Exception:
            pass
        thread_attrs = ('win_tracker', 'mute_poller', 'serial_thread', 'ws_thread', 'scanner', 'bg_updater', 'updater')
        for i, t in enumerate(list(self._bg_threads)):
            setattr(self, f"_bg_thread_{i}", t)
            thread_attrs += (f"_bg_thread_{i}",)
        for attr in thread_attrs:
            t = getattr(self, attr, None)
            if t is not None and hasattr(t, 'stop'):
                try:
                    t.stop()
                except Exception:
                    pass
        # 400 мс не вистачало (readline з таймаутом 0.35 с + sleep 0.5 с у SerialThread):
        # QThread, знищений під час роботи, аварійно завершує процес при виході.
        deadline = time.monotonic() + 2.5
        for attr in thread_attrs:
            t = getattr(self, attr, None)
            if t is None:
                continue
            try:
                left_ms = max(50, int((deadline - time.monotonic()) * 1000))
                if not t.wait(left_ms):
                    t.terminate()
                    t.wait(200)
            except Exception:
                pass

    def update_mute_states(self, sys_mic_mute, apps_mute, sys_mic_vol, apps_vol):
        self.mute_states["sys"] = sys_mic_mute.get("sys", False)
        self.mute_states["mic"] = sys_mic_mute.get("mic", False)
        self.mute_states["apps"] = apps_mute

        if not hasattr(self, 'volume_states'):
            self.volume_states = {"sys": 0.0, "mic": 0.0, "brightness": 0.7, "apps": {}}

        if time.time() - getattr(self, 'last_local_vol_time', 0) > 0.5:
            self.volume_states["sys"] = sys_mic_vol.get("sys", 0.0)
            self.volume_states["mic"] = sys_mic_vol.get("mic", 0.0)
            self.volume_states["apps"] = apps_vol

        # Опитування йде щосекунди — перемальовуємо макет, лише коли справді щось змінилось
        snapshot = (self.mute_states["sys"], self.mute_states["mic"], dict(self.mute_states["apps"]),
                    self.volume_states["sys"], dict(self.volume_states["apps"]))
        if snapshot != getattr(self, "_audio_snapshot", None):
            self._audio_snapshot = snapshot
            for btn in self.ui_pad_btns.values():
                btn.update()

    def update_instant_vol(self, target, vol, is_app=False):
        if not hasattr(self, 'volume_states'):
            self.volume_states = {"sys": 0.0, "mic": 0.0, "brightness": 0.7, "apps": {}}

        self.last_local_vol_time = time.time()

        if is_app:
            self.volume_states["apps"][target] = vol
        else:
            self.volume_states[target] = vol

        for btn in self.ui_pad_btns.values():
            if isinstance(btn, EncoderCompoundWidget):      # рівень показують лише крутилки
                btn.update()

    def load_config(self):
        config_data = None

        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    config_data = json.load(f)
            except Exception:
                pass

        backup_file = CONFIG_FILE + ".bak"
        if not isinstance(config_data, dict):
            config_data = None      # зіпсований файл (напр. список замість об'єкта) — як відсутній
        if not config_data and os.path.exists(backup_file):
            try:
                with open(backup_file, "r", encoding="utf-8") as f:
                    config_data = json.load(f)
            except Exception:
                pass
            if not isinstance(config_data, dict):
                config_data = None

        # Мова — до створення стандартних профілів: їхні назви теж залежать від неї
        saved_lang = config_data.get("language") if config_data else None
        lang = i18n.set_language(saved_lang)

        if not config_data:
            default_profiles = builtin_profiles()
            config_data = {
                "RECENTS": {"EXE": [], "APP": [], "URL": [], "TEXT": []},
                "MACROS": {},
                "MULTI_LAUNCH": {},
                "PROFILES": default_profiles,
                "show_osd": True,
                "auto_profile_switch": True
            }

        if "RECENTS" not in config_data: config_data["RECENTS"] = {"EXE": [], "URL": [], "TEXT": []}
        if "TEXT" not in config_data["RECENTS"]: config_data["RECENTS"]["TEXT"] = []
        if "MACROS" not in config_data: config_data["MACROS"] = {}
        if "MULTI_LAUNCH" not in config_data: config_data["MULTI_LAUNCH"] = {}
        if not isinstance(config_data.get("RECENTS"), dict): config_data["RECENTS"] = {}
        for rk in ("EXE", "APP", "URL", "TEXT"):
            if not isinstance(config_data["RECENTS"].get(rk), list):
                config_data["RECENTS"][rk] = []
        if not isinstance(config_data.get("MACROS"), dict): config_data["MACROS"] = {}
        if not isinstance(config_data.get("MULTI_LAUNCH"), dict): config_data["MULTI_LAUNCH"] = {}
        # Пошкоджений профіль (без name/actions) раніше валив програму на старті (KeyError)
        raw_profiles = config_data.get("PROFILES")
        profiles = []
        if isinstance(raw_profiles, list):
            for i, p in enumerate(raw_profiles):
                sp = sanitize_profile(p, i18n.default_profile_name(i + 1))
                if sp is not None:
                    profiles.append(sp)
        if not profiles:
            profiles = builtin_profiles()
        for prof in profiles:
            migrate_mode_toggle(prof)
        config_data["PROFILES"] = profiles
        config_data["language"] = lang
        if saved_lang != lang:
            for prof in profiles:
                prof["name"] = i18n.localized_profile_name(prof["name"])
        if "show_osd" not in config_data: config_data["show_osd"] = True
        if not isinstance(config_data.get("LABELS"), dict): config_data["LABELS"] = {}

        return config_data

    def save_config(self):
        temp_file = CONFIG_FILE + ".tmp"
        backup_file = CONFIG_FILE + ".bak"
        try:
            data = json.dumps(self.config, indent=4, ensure_ascii=False)
            if data != self._saved_json or not os.path.exists(CONFIG_FILE):
                if os.path.exists(CONFIG_FILE):
                    shutil.copy(CONFIG_FILE, backup_file)
                with open(temp_file, "w", encoding="utf-8") as f:
                    f.write(data)
                os.replace(temp_file, CONFIG_FILE)
                self._saved_json = data
        except Exception:
            log.warning("settings not saved to %s", CONFIG_FILE, exc_info=True)
        self._update_poller_needs()
        self.refresh_pad_dots()

    def _update_poller_needs(self):
        """Стан окремих програм (мікшер) опитуємо, лише якщо такі дії є хоч в одному профілі."""
        poller = getattr(self, "mute_poller", None)
        if poller is not None:
            poller.apps_needed = any(a.startswith(("ENC:APP:", "APP_MUTE:"))
                                     for prof in self.config.get("PROFILES", []) for a in profile_actions(prof))

    # ------------------------------------------------------------------ розмір і місце вікна
    def _restore_window_size(self):
        """Вікно відкривається там і таким, як його закрили; уперше — за розміром екрана."""
        geo = self.config.get("window")
        if isinstance(geo, str) and self.restoreGeometry(QByteArray.fromBase64(geo.encode("ascii", "ignore"))):
            return
        w, h = 1200, 750
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            w, h = min(w, area.width() - 40), min(h, area.height() - 60)
        self.resize(max(w, self.minimumWidth()), max(h, self.minimumHeight()))

    def _remember_window_size(self):
        geo = bytes(self.saveGeometry().toBase64()).decode("ascii")
        if geo != self.config.get("window"):
            self.config["window"] = geo
            self.save_config()

    # ------------------------------------------------------------------ мова
    def set_language(self, code):
        """Перемикає мову одразу: вікно будується заново, стан (вкладка, кнопка, профіль) зберігається."""
        if code == i18n.language() or not i18n.is_supported(code):
            return
        self.config["language"] = i18n.set_language(code)
        i18n.install_qt_translation(QApplication.instance())
        for prof in self.config.get("PROFILES", []):
            prof["name"] = i18n.localized_profile_name(prof.get("name"))
        self.save_config()
        self.rebuild_ui()

    def rebuild_ui(self):
        tab = next((k for k, b in self.tab_btns.items() if b.property("active") == "true"), "system")
        selected = self.selected_btn
        if self.tour is not None:
            self.tour.finish(False)
        self.tooltip.hide_tip()
        self.macro_editor.close_editor()
        if self.macro_editor.rec_bar is not None:
            self.macro_editor.rec_bar.deleteLater()
        for anim in (self.vkb_anim,):
            anim.stop()
            anim.deleteLater()
        self.names_hover_anim.stop()
        self.names_close_timer.stop()
        self._names_hover = 0.0
        # Методи, що перевіряють hasattr(self, ...), під час побудови не мають бачити старих віджетів
        for name in ("vkb_panel", "vkb_anim", "pad_frame", "multi_editor", "macro_editor", "btn_update",
                     "lbl_assign_info", "btn_assign", "profiles_scroll", "drag_overlay", "macros_layout",
                     "texts_layout", "lbl_macros_note", "trigger_area", "right_panel", "btn_add_profile", "toast"):
            self.__dict__.pop(name, None)
        self.ui_pad_btns = {}
        self.all_action_btns = []
        self.scrolls = []
        self.ui_profiles = []
        self.selected_btn = self.staged_val = self.staged_name = None
        self.active_vkb_keys = []
        self._vkb_progress = 0.0
        self.build_ui()
        self._after_build()
        self._build_tray_menu()
        if self._found_version:
            self.show_update_button(self._found_version)
        self.switch_tab(tab)
        if selected:
            self.select_pad(selected)
        self.update_dynamic_layout()

    def _after_build(self):
        self.drag_overlay = FloatingDragOverlay(self)
        for w in [self.centralWidget(), self.left_panel, self.right_panel] + [s.viewport() for s in self.scrolls]:
            w.installEventFilter(self)

    def get_button_triggers(self, bid):
        profiles = self.config.get("PROFILES", [])
        if not profiles or self.active_profile_idx >= len(profiles):
            return {"tap": "NONE", "dtap": "NONE", "hold": "NONE"}
        raw = profiles[self.active_profile_idx].get("actions", {}).get(bid, "NONE")
        if isinstance(raw, dict):
            return {
                "tap": raw.get("tap", "NONE"),
                "dtap": raw.get("dtap", "NONE"),
                "hold": raw.get("hold", "NONE")
            }
        return {"tap": raw if raw else "NONE", "dtap": "NONE", "hold": "NONE"}

    def get_action(self, bid, trigger=None):
        profiles = self.config.get("PROFILES", [])
        if not profiles or self.active_profile_idx >= len(profiles):
            return "NONE"
        raw = profiles[self.active_profile_idx].get("actions", {}).get(bid, "NONE")
        if isinstance(raw, dict):
            t = trigger if trigger else "tap"
            return raw.get(t, "NONE")
        if trigger in ("dtap", "hold"):
            return "NONE"
        return raw if raw else "NONE"

    def set_action(self, bid, val, trigger=None, commit=True):
        profiles = self.config.get("PROFILES", [])
        if not profiles or self.active_profile_idx >= len(profiles):
            return

        prof = profiles[self.active_profile_idx]
        is_multi_btn = bid.startswith("BTN_") or bid.endswith("_SW")
        is_center_enc = bid in ("ENC_1", "ENC_2", "ENC_3")
        t_slot = trigger if trigger else getattr(self, 'current_trigger_type', 'tap')

        if is_multi_btn:
            cur = self.get_button_triggers(bid)
            cur[t_slot] = val
            if all(v == "NONE" for v in cur.values()):
                prof.get("actions", {}).pop(bid, None)
            else:
                prof.setdefault("actions", {})[bid] = cur
        else:
            if val != "NONE":
                prof.setdefault("actions", {})[bid] = val
            else:
                prof.get("actions", {}).pop(bid, None)

            # Пряме призначення на центр крутилки оновлює список Smart Dial
            if is_center_enc:
                self.enc_mode_indices[bid] = 0
                if "enc_modes" in prof and bid in prof["enc_modes"]:
                    if val == "NONE":
                        del prof["enc_modes"][bid]
                    else:
                        prof["enc_modes"][bid] = [val]
                    self._drop_mode_toggle(bid)

        if commit:
            self.save_config()
            self.sync_hardware_bindings(save_eeprom=True)
            self.refresh_pad_dots()
            if self.selected_btn == bid:
                self.update_assign_ui()

    @property
    def enc_mode_indices(self):
        """Поточні режими Smart Dial — окремо для кожного профілю
        (раніше індекс з одного профілю переносився в інший)."""
        profiles = self.config.get("PROFILES", [])
        if not profiles or self.active_profile_idx >= len(profiles):
            return {}
        return self._enc_mode_by_prof.setdefault(id(profiles[self.active_profile_idx]), {})

    def get_enc_modes(self, base_enc):
        profiles = self.config.get("PROFILES", [])
        if not profiles or self.active_profile_idx >= len(profiles):
            return []
        prof = profiles[self.active_profile_idx]
        modes = prof.get("enc_modes", {}).get(base_enc, [])
        primary = self.get_action(base_enc)
        if not modes and primary != "NONE":
            return [primary]
        return modes

    def get_enc_active_action(self, base_enc):
        modes = self.get_enc_modes(base_enc)
        if not modes:
            return self.get_action(base_enc)
        idx = self.enc_mode_indices.get(base_enc, 0) % len(modes)
        return modes[idx]

    MODES_NOTE = N_("Режим перемикається <b>утриманням</b> натискання крутилки")

    def _drop_mode_toggle(self, base_enc):
        """Прибирає «Перемкнути режим крутилки» з натискання крутилки (режим лишився один)."""
        sw = f"{base_enc}_SW"
        for slot in ("hold", "tap", "dtap"):
            if self.get_action(sw, slot) == "ENC:MODE_TOGGLE":
                self.set_action(sw, "NONE", slot, commit=False)

    def add_enc_smart_mode(self, base_enc, act_val):
        """Ще один режим крутилки. Режими перемикаються УТРИМАННЯМ натискання крутилки, а звичайне
        натискання лишається для своєї дії (раніше перемикач займав натискання, і призначена на
        нього дія переставала працювати)."""
        profiles = self.config.get("PROFILES", [])
        if not profiles or self.active_profile_idx >= len(profiles):
            return
        prof = profiles[self.active_profile_idx]
        sw = f"{base_enc}_SW"
        hold = self.get_action(sw, "hold")
        if hold not in ("NONE", "ENC:MODE_TOGGLE"):
            n = base_enc.replace("ENC_", "")
            if not self.confirm(tr("Режими крутилки"),
                                tr("Режими крутилки {n} перемикаються утриманням її натискання, а на утриманні зараз "
                                "«{action}».\n\nЗамінити його перемиканням режимів?", n=n, action=self.get_fname(hold))):
                return
        with self.history.change(prof, lambda: tr("{part}: режим «{action}»", part=self.part_title(base_enc),
                                                  action=self.get_fname(act_val)), base_enc):
            if "enc_modes" not in prof:
                prof["enc_modes"] = {}
            modes = list(self.get_enc_modes(base_enc))
            if act_val not in modes:
                modes.append(act_val)
            prof["enc_modes"][base_enc] = modes
            if self.get_action(base_enc) == "NONE":
                prof.setdefault("actions", {})[base_enc] = modes[0]
            if self.get_action(sw, "tap") == "ENC:MODE_TOGGLE":
                self.set_action(sw, "NONE", "tap", commit=False)      # старий варіант — перемикач на натисканні
            if len(modes) >= 2:
                self.set_action(sw, "ENC:MODE_TOGGLE", "hold", commit=False)
        self.save_config()
        self.sync_hardware_bindings(save_eeprom=True)
        self.refresh_pad_dots()
        if len(modes) >= 2:
            self.show_modes_notice(base_enc)

    def show_modes_notice(self, base_enc, ms=3000):
        """На 3 с біля крутилки: як перемикати режими (далі — у підказці при наведенні)."""
        enc = self.ui_pad_btns.get(base_enc)
        if enc is None:
            return
        self.tooltip.show_for(enc, hint_html(tr("Кілька режимів крутилки"),
                                             [tr(self.MODES_NOTE), tr("Звичайне натискання працює як і раніше")]), "top")
        QTimer.singleShot(ms, self.tooltip.hide_tip)

    def clear_enc_smart_modes(self, base_enc):
        profiles = self.config.get("PROFILES", [])
        if not profiles or self.active_profile_idx >= len(profiles):
            return
        prof = profiles[self.active_profile_idx]
        with self.history.change(prof, lambda: tr("{part}: залишено один режим", part=self.part_title(base_enc)),
                                 base_enc) as change:
            if "enc_modes" in prof and base_enc in prof["enc_modes"]:
                del prof["enc_modes"][base_enc]
            self.enc_mode_indices[base_enc] = 0
            self._drop_mode_toggle(base_enc)
        self._announce(change)
        self.save_config()
        # Активна дія центру могла змінитись — плата має про це дізнатись
        self.sync_hardware_bindings(save_eeprom=True)
        self.refresh_pad_dots()

    def cycle_enc_mode(self, base_enc):
        modes = self.get_enc_modes(base_enc)
        if not modes:
            return
        new_idx = (self.enc_mode_indices.get(base_enc, 0) + 1) % len(modes)
        self.enc_mode_indices[base_enc] = new_idx
        active_act = modes[new_idx]
        enc_num = base_enc.replace("ENC_", "")
        self.trigger_osd("profile", tr("Крутилка {n}: {action}", n=enc_num, action=self.get_fname(active_act)), icon_text="dial")
        self.sync_hardware_bindings(save_eeprom=False, immediate=True)
        if base_enc in self.ui_pad_btns:
            self.ui_pad_btns[base_enc].update()

    @staticmethod
    def part_title(bid):
        """Назва елемента макета для підказок: «Кнопка 5», «Енкодер 1 · натискання»."""
        if bid.startswith("BTN_"):
            return tr("Кнопка {n}", n=bid[4:])
        if bid.startswith("ENC_"):
            parts = bid.split("_")
            num = parts[1]
            sub = parts[2] if len(parts) > 2 else ""
            return {"SW": tr("Крутилка {n} · натискання", n=num), "L": tr("Крутилка {n} · поворот ліворуч", n=num),
                    "R": tr("Крутилка {n} · поворот праворуч", n=num)}.get(sub, tr("Крутилка {n} · обертання", n=num))
        return bid

    def _modes_line(self, bid):
        """Для крутилки з кількома режимами — як їх перемикати (видно при наведенні на будь-яку зону)."""
        if not bid.startswith("ENC_"):
            return None
        base = "_".join(bid.split("_")[:2])
        if len(self.get_enc_modes(base)) < 2:
            return None
        return f"<span style='color:{ACCENT}'>↻</span>&nbsp;{tr(self.MODES_NOTE)}"

    def get_btn_tooltip(self, bid):
        """Підказка кнопки (або натискання / бокової зони крутилки): що призначено на клік,
        подвійний клік і утримання. Кольори маркерів — як точки на кнопках і кнопки режимів."""
        if bid.endswith("_L") or bid.endswith("_R"):
            val = self.get_action(bid)
            lines = [html.escape(self.get_fname(val)) if val != "NONE"
                     else hints.muted_html(tr("Нічого не призначено")), self._modes_line(bid)]
            return hint_html(self.part_title(bid), lines, tr("Спрацьовує на кожен крок повороту"))
        trig = self.get_button_triggers(bid)
        lines = []
        for slot, label, color in (("tap", tr("Клік"), hints.DOT_TAP), ("dtap", tr("Подвійний клік"), hints.DOT_DTAP),
                                   ("hold", tr("Утримання"), hints.DOT_HOLD)):
            if trig[slot] != "NONE":
                lines.append(f"{dot(color)}&nbsp;{label}: <b>{html.escape(self.get_fname(trig[slot]))}</b>")
        if not lines:
            lines = [hints.muted_html(tr("Нічого не призначено"))]
        lines.append(self._modes_line(bid))
        return hint_html(self.part_title(bid), lines, tr("Клік — вибрати · правий клік — меню"))

    def get_enc_tooltip(self, base_enc):
        """Підказка центру енкодера: дія крутилки, а для Smart Dial — усі режими (поточний виділено)."""
        modes = self.get_enc_modes(base_enc)
        if len(modes) > 1:
            idx = self.enc_mode_indices.get(base_enc, 0) % len(modes)
            names = [f"<b style='color:{ACCENT}'>{html.escape(self.get_fname(m))}</b>" if i == idx
                     else html.escape(self.get_fname(m)) for i, m in enumerate(modes)]
            return hint_html(self.part_title(base_enc), [tr("Режими:") + " " + " → ".join(names), self._modes_line(base_enc)],
                             tr("Клік — вибрати · правий клік — меню"))
        val = self.get_action(base_enc)
        line = (f"<b>{html.escape(self.get_fname(val))}</b>" if val != "NONE"
                else hints.muted_html(tr("Нічого не призначено")))
        return hint_html(self.part_title(base_enc), [line], tr("Клік — вибрати · правий клік — меню"))

    SLOT_NAMES = {"tap": N_("клік"), "dtap": N_("подвійний клік"), "hold": N_("утримання")}

    def _keeps_mode_toggle(self, bid):
        """На цьому натисканні крутилки стоїть перемикач її режимів, і режимів справді кілька."""
        return bid.endswith("_SW") and len(self.get_enc_modes(bid[:-3])) > 1

    def fill_clear_actions(self, menu, bid):
        """Пункти «прибрати» в меню кнопки чи зони крутилки -> {пункт: слот або "all"}. Коли призначено
        кілька натискань, кожне можна прибрати окремо (раніше — лише все разом)."""
        acts = {}
        used = []
        if bid.startswith("BTN_") or bid.endswith("_SW"):
            trig = self.get_button_triggers(bid)
            used = [s for s in ("tap", "dtap", "hold") if trig[s] != "NONE"
                    and not (trig[s] == "ENC:MODE_TOGGLE" and self._keeps_mode_toggle(bid))]
            if len(used) > 1:
                for s in used:
                    a = menu.addAction(icons.icon("eraser", ICON_COLOR),
                                       tr("Прибрати {slot}: «{action}»", slot=tr(self.SLOT_NAMES[s]),
                                          action=self.get_fname(trig[s])))
                    acts[a] = s
                menu.addSeparator()
        elif self.get_action(bid) != "NONE" or self.get_enc_modes(bid):
            used = ["tap"]
        a = menu.addAction(icons.icon("trash", ICON_DANGER),
                           (tr("Прибрати всі призначення") if len(used) > 1 else tr("Видалити призначення")) + "\tDel")
        a.setObjectName("danger")
        a.setEnabled(bool(used))
        acts[a] = "all"
        return acts

    def _may_replace_mode_toggle(self, bid, slot):
        """Утримання крутилки з кількома режимами перемикає їх — перш ніж зайняти його, питаємо."""
        if slot is None or not self._keeps_mode_toggle(bid) or self.get_action(bid, slot) != "ENC:MODE_TOGGLE":
            return True
        return self.confirm(tr("Режими крутилки"),
                            tr("Утримання цієї крутилки перемикає її режими.\n\n"
                               "Замінити його новою дією? Режими тоді перемикатись не будуть."))

    def drop_action(self, bid, val):
        """Дію перетягнули на кнопку макета. Кнопка стає вибраною, і діють ті самі правила, що й при
        кліку: інша кнопка — знову «Клік» (раніше дія могла потрапити на «Утримання» попередньої)."""
        self.select_pad(bid)
        if not self._may_replace_mode_toggle(bid, self.current_trigger_type):
            return False
        self._assign(bid, val)
        return True

    # ------------------------------------------------------------------ зміни призначень зі скасуванням
    def active_profile(self):
        profiles = self.config.get("PROFILES", [])
        return profiles[self.active_profile_idx] if self.active_profile_idx < len(profiles) else None

    def _slot_title(self, bid, slot=None):
        """«Кнопка 2 · утримання»; для поворотів і обертання — без виду натискання."""
        presses = bid.startswith("BTN_") or bid.endswith("_SW")
        return self.part_title(bid) + (f" · {tr(self.SLOT_NAMES[slot])}" if presses and slot else "")

    def _assign(self, bid, val):
        """Призначення, зроблене людиною (кнопкою «Призначити» чи перетягуванням)."""
        prof, slot = self.active_profile(), self.current_trigger_type
        if prof is None:
            return
        with self.history.change(prof, lambda: f"{self._slot_title(bid, slot)} → {self.get_fname(val)}", bid):
            self.set_action(bid, val)
        self.toast.dismiss()

    def clear_slot(self, bid, slot):
        """Прибирає одне натискання (клік, подвійний клік або утримання) і лишає решту."""
        prof = self.active_profile()
        if prof is None:
            return
        with self.history.change(prof, lambda: tr("{part}: призначення прибрано", part=self._slot_title(bid, slot)),
                                 bid) as change:
            self.set_action(bid, "NONE", slot)
        self._announce(change)

    def _announce(self, change):
        """Щойно щось прибрали — кілька секунд пропонуємо повернути."""
        if change.after != change.before:
            self.toast.show_message(change.label(), tr("undo::Скасувати"), self.undo_assignment, "eraser")

    def undo_assignment(self):
        change = self.history.undo(self.config.get("PROFILES", []))
        if change is None:
            self.toast.show_message(tr("Немає змін, які можна скасувати"), ms=2000)
            return
        self._show_restored(change)
        self.toast.show_message(tr("Скасовано · {what}", what=change.label()), tr("redo::Повернути"),
                                self.redo_assignment, "undo")

    def redo_assignment(self):
        change = self.history.redo(self.config.get("PROFILES", []))
        if change is None:
            self.toast.show_message(tr("Немає змін, які можна повернути"), ms=2000)
            return
        self._show_restored(change)
        self.toast.show_message(tr("Повернуто · {what}", what=change.label()), tr("undo::Скасувати"),
                                self.undo_assignment, "redo")

    def _show_restored(self, change):
        """Призначення змінила історія: записуємо їх у макропад і показуємо, де саме сталася зміна."""
        idx = next(i for i, p in enumerate(self.config["PROFILES"]) if p is change.prof)
        self._enc_mode_by_prof.pop(id(change.prof), None)
        self.save_config()
        if "name" in change.keys:
            self.refresh_profiles_ui()
        if idx != self.active_profile_idx:
            self.switch_profile(idx)
        self.sync_hardware_bindings(save_eeprom=True)
        for btn in self.ui_pad_btns.values():
            btn.update()
        self.update_assign_ui()
        if change.bid:
            btn = self.ui_pad_btns.get("_".join(change.bid.split("_")[:2]))
            if isinstance(btn, EncoderCompoundWidget):
                btn.trigger_pulse({"outer" if change.bid.count("_") > 1 else "center": ACCENT})
            elif btn is not None:
                btn.trigger_pulse(ACCENT)

    # ------------------------------------------------------------------ клавіші вікна
    KEY_GUARD_MS = 90
    _VK_Z, _VK_Y, _VK_DELETE = 0x5A, 0x59, 0x2E

    def _edit_command(self, event):
        """Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z / Del -> дія. Літери впізнаємо й за кодом клавіші Windows:
        з українською розкладкою Qt замість Z повідомляє «Я»."""
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        ctrl, shift = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier
        key, vk = event.key(), event.nativeVirtualKey()
        is_z = key == Qt.Key.Key_Z or vk == self._VK_Z
        is_y = key == Qt.Key.Key_Y or vk == self._VK_Y
        if mods == ctrl and is_z:
            return self.undo_assignment
        if (mods == ctrl and is_y) or (mods == (ctrl | shift) and is_z):
            return self.redo_assignment
        if key == Qt.Key.Key_Delete and mods == Qt.KeyboardModifier.NoModifier and not event.isAutoRepeat() \
                and self.selected_btn:
            bid = self.selected_btn
            return lambda: self.clear_btn_assignment(bid)
        return None

    def keyPressEvent(self, event):
        # Поля вводу й редактор макросу обробляють ці клавіші самі — сюди вони тоді не доходять
        command = self._edit_command(event)
        if command is None:
            super().keyPressEvent(event)
            return
        event.accept()
        # Кнопка макропада з дією «Скасувати» надсилає той самий Ctrl+Z: перевіряючи її при відкритому
        # вікні, можна було б скасувати її ж призначення. Чекаємо мить, чи не повідомить плата про натискання.
        QTimer.singleShot(self.KEY_GUARD_MS, lambda: self._run_edit_command(command))

    def _run_edit_command(self, command):
        if self.executor.macropad_active() or self.tour is not None or self.macro_editor.isVisible() \
                or self.vkb_panel.catcher.active or QApplication.activeModalWidget() is not None:
            return
        command()

    def bind_profile(self, idx, exe):
        """Прив'язка профілю до програми. Одна програма — один профіль: інакше спрацьовував би лише перший."""
        profiles = self.config.get("PROFILES", [])
        if not (0 <= idx < len(profiles)):
            return False
        for i, p in enumerate(profiles):
            if exe and i != idx and (p.get("app_bind") or "").lower() == exe:
                if not self.confirm(tr("Прив'язка до програми"),
                                    tr("{exe} уже прив'язано до профілю «{name}».\n\n"
                                       "Прив'язати до цього профілю замість нього?", exe=exe, name=p.get("name", ""))):
                    return False
                p["app_bind"] = ""
                if i < len(self.ui_profiles):
                    self.ui_profiles[i].refresh_hint()
        profiles[idx]["app_bind"] = exe
        if idx < len(self.ui_profiles):
            self.ui_profiles[idx].refresh_hint()
        self._measure_profiles()
        self.save_config()
        return True

    def refresh_pad_dots(self):
        for bid, btn in self.ui_pad_btns.items():
            if isinstance(btn, EncoderCompoundWidget):
                btn.update()
            else:
                trig = self.get_button_triggers(bid)
                btn.set_has_action(any(v != "NONE" for v in trig.values()))

    def refresh_profiles_ui(self):
        while self.profiles_layout.count():
            item = self.profiles_layout.takeAt(0)
            if item.widget():
                item.widget().hide()          # видалення відкладене — старий рядок не має просвічувати
                item.widget().deleteLater()

        self.ui_profiles = []
        profiles = self.config.get("PROFILES", [])

        for i, prof in enumerate(profiles):
            w = ProfileWidget(i, prof["name"], self, self.profiles_container)
            w.clicked.connect(self.switch_profile)
            w.refresh_hint()
            self.profiles_layout.addWidget(w, alignment=Qt.AlignmentFlag.AlignLeft)
            self.ui_profiles.append(w)
            if i == self.active_profile_idx:
                w.set_active(True)

        self.btn_add_profile = AddProfileButton(self.profiles_container)
        self.btn_add_profile.setToolTip(tr("Новий профіль або імпорт з файлу"))
        self.btn_add_profile.clicked.connect(self.show_add_profile_menu)
        self.profiles_layout.addWidget(self.btn_add_profile, alignment=Qt.AlignmentFlag.AlignLeft)

        self.profiles_layout.addStretch()
        self._apply_link_state()          # у підказці — скільки профілів у пам'яті макропада
        self._measure_profiles()

    # ------------------------------------------------------------------ список профілів: назви чи лише номери
    PAD_VISIBLE_W = 420        # видима ширина макета (рамка ширша на порожнє поле праворуч)
    PROFILES_MARGIN = 16       # відступ списку від краю вікна
    NAMES_GAP = 30             # найменший вільний простір обабіч макета, коли назви видно завжди

    def _measure_profiles(self):
        """Ширина відкритого списку — за найдовшою назвою; викликати, коли змінились назви чи прив'язки."""
        need = max((p.natural_width() for p in self.ui_profiles), default=0)
        self._profiles_need_w = max(ProfileWidget.MIN_W, min(ProfileWidget.MAX_W, need))
        self._profiles_open_w = 0          # підписи оновляться, навіть якщо ширина та сама
        self.update_dynamic_layout()

    def _show_active_profile(self):
        """Довгий список прокручується до ввімкненого профілю."""
        if self.active_profile_idx < len(self.ui_profiles):
            # щойно доданий рядок ще не розставлено — без цього прокручувати було б нікуди
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest.value)
            self.profiles_scroll.ensureWidgetVisible(self.ui_profiles[self.active_profile_idx], 0, 10)

    def _choose_profiles_width(self, room):
        """room — скільки місця є для списку поруч із макетом. Повертає, чи показувати назви постійно."""
        need = self._profiles_need_w
        pinned = room >= min(need, ProfileWidget.READABLE_W)
        width = min(need, room) if pinned else need
        if width != self._profiles_open_w:
            self._profiles_open_w = width
            for p in self.ui_profiles:
                p.set_open_width(width)
        return pinned

    def _pin_profile_names(self, pinned):
        """Назви видно постійно (місця досить) чи лише при наведенні."""
        if pinned == self._names_pinned:
            return
        self._names_pinned = pinned
        self.names_pin_anim.stop()
        if not self.isVisible():
            self._names_pin = float(pinned)
            return
        self.names_pin_anim.setStartValue(self._names_pin)
        self.names_pin_anim.setEndValue(float(pinned))
        self.names_pin_anim.start()

    def _set_names_pin(self, value):
        self._names_pin = float(value)
        self.update_dynamic_layout()

    def _set_names_hover(self, value):
        self._names_hover = float(value)
        self.update_dynamic_layout()

    def _on_profiles_hover(self, inside):
        if inside:
            self.names_close_timer.stop()
            if not self._names_pinned:
                self._animate_names_hover(1.0)
        elif self._names_hover > 0 or self.names_hover_anim.state() == QVariantAnimation.State.Running:
            self.names_close_timer.start()

    def _close_names_drawer(self):
        """Список згортається, коли курсор пішов; поки відкрито меню профілю — чекає."""
        inside = self.profiles_scroll.rect().contains(self.profiles_scroll.mapFromGlobal(QCursor.pos()))
        if QApplication.activePopupWidget() is not None or (inside and self.isActiveWindow()):
            return
        self.names_close_timer.stop()
        self._animate_names_hover(0.0)

    def _animate_names_hover(self, target):
        self.names_hover_anim.stop()
        self.names_hover_anim.setStartValue(self._names_hover)
        self.names_hover_anim.setEndValue(target)
        self.names_hover_anim.start()

    def _layout_profiles(self, w, h, top, Y_pad, bottom):
        """Розставляє список профілів і повертає його поточну ширину."""
        size = ProfileWidget.SIZE
        opened = max(self._names_pin, self._names_hover)
        col_w = round(size + (self._profiles_open_w - size) * opened)
        rows = self.ui_profiles + [self.btn_add_profile]
        for row in rows:
            if row.width() != col_w:
                row.set_row_width(col_w)

        # Список — на рівні першого ряду кнопок. Якщо не вміщається — по центру макета, на всю
        # доступну висоту, і лише тоді з прокруткою.
        content = len(rows) * (size + 5) - 5
        pad_h = self.pad_frame.height() - 2 * self.PAD_BLANK
        y = Y_pad + self.PAD_BLANK if content <= pad_h else Y_pad + self.PAD_BLANK + (pad_h - content) // 2
        y = max(top + 8, min(y, bottom - content))
        height = max(size, min(content, bottom - y))
        x = w - self.PROFILES_MARGIN - col_w
        self.profiles_scroll.setGeometry(x, y, col_w + 12, height)

        # У вузькому вікні відкритий список лежить поверх макета — під ним темна картка
        floating = self._names_hover > 0 and self._names_pin < 1
        self.profiles_drawer.setVisible(floating)
        if floating:
            self.profiles_drawer.setGeometry(x - 10, y - 10, col_w + 20, height + 20)
            self.profiles_drawer.raise_()
        self.profiles_scroll.raise_()
        return col_w

    def show_add_profile_menu(self):
        menu = QMenu(self)
        a_new = menu.addAction(icons.icon("plus", ICON_ACCENT), tr("Новий профіль"))
        a_imp = menu.addAction(icons.icon("import", ICON_COLOR), tr("Імпорт профілю з файлу (.json)…"))
        btn = self.btn_add_profile
        pos = btn.mapToGlobal(QPoint(btn.width(), btn.height() + 4))
        chosen = menu.exec(QPoint(pos.x() - menu.sizeHint().width(), pos.y()))
        if chosen == a_new:
            self.add_profile()
        elif chosen == a_imp:
            self.import_profile()

    def add_profile(self):
        profiles = self.config.get("PROFILES", [])
        new_name = i18n.default_profile_name(len(profiles) + 1)
        profiles.append({"name": new_name, "actions": {}})
        self.config["PROFILES"] = profiles
        self.save_config()
        self.refresh_profiles_ui()
        self.switch_profile(len(profiles) - 1)

    def restore_default_profiles(self):
        """Замінює всі профілі стандартними (Медіа, NumPad, Офіс і браузер)."""
        self.config["PROFILES"] = builtin_profiles()
        self.config["standalone_profile"] = -1
        self.config["last_profile"] = 0
        self._enc_mode_by_prof.clear()
        self.active_profile_idx = 0
        self.is_in_auto_profile = False
        self.history.clear()
        self.save_config()
        self.refresh_profiles_ui()
        self.switch_profile(0)

    def duplicate_profile(self, idx):
        profiles = self.config.get("PROFILES", [])
        if not (0 <= idx < len(profiles)):
            return
        new_prof = copy.deepcopy(profiles[idx])
        existing = {p.get("name", "") for p in profiles}
        orig = profiles[idx].get("name") or tr("Профіль")
        base = tr("{name} (копія)", name=orig)
        name, n = base, 2
        while name in existing:
            name = f"{base} {n}"
            n += 1
        new_prof["name"] = name
        # Прив'язку до .exe не копіюємо: дві прив'язки до однієї програми конфліктували б
        new_prof["app_bind"] = ""
        # Додаємо в кінець, щоб не зсувати індекси в діях "Перейти/Утримувати профіль N"
        profiles.append(new_prof)
        self.save_config()
        self.refresh_profiles_ui()
        self.switch_profile(len(profiles) - 1)

    def export_profile(self, idx):
        profiles = self.config.get("PROFILES", [])
        if not (0 <= idx < len(profiles)):
            return
        prof = profiles[idx]
        safe_name = "".join(c for c in prof.get("name", "") if c.isalnum() or c in (" ", "_", "-")).strip() or "profile"
        path = file_dialog.save_file(self, tr("Експорт профілю"), f"{safe_name}.json",
                                     [(tr("Профіль VPT | Pad"), "*.json")], "profile")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.profile_bundle(prof), f, indent=4, ensure_ascii=False)
            except OSError as e:
                QMessageBox.warning(self, tr("Експорт профілю"), tr("Не вдалося записати файл:\n{e}", e=e))

    def profile_bundle(self, prof):
        """Профіль для файла разом з макросами, групами запуску й назвами програм, які він використовує:
        без них на іншому комп'ютері кнопки з макросами мовчки не працювали б."""
        out = copy.deepcopy(prof)
        extra = {"MACROS": {}, "MULTI_LAUNCH": {}, "LABELS": {}}
        labels = self.config.get("LABELS", {})

        def add_label(act):
            if act in labels:
                extra["LABELS"][act] = labels[act]
        for act in profile_actions(prof):
            kind, _sep, name = act.partition(":")
            if kind == "MACRO" and name in self.config.get("MACROS", {}):
                extra["MACROS"][name] = self.config["MACROS"][name]
            elif kind == "MULTI" and name in self.config.get("MULTI_LAUNCH", {}):
                extra["MULTI_LAUNCH"][name] = self.config["MULTI_LAUNCH"][name]
                for item in extra["MULTI_LAUNCH"][name]:
                    add_label(item.get("action", "") if isinstance(item, dict) else str(item))
            add_label(act)
        extra = {k: v for k, v in extra.items() if v}
        if extra:
            out["bundle"] = extra
        return out

    def _unpack_bundle(self, prof):
        """Макроси й групи з файла профілю -> у програму. Якщо така назва вже зайнята іншим вмістом,
        імпортований отримує нову назву, а кнопки профілю — посилання на неї."""
        extra = prof.pop("bundle", None)
        if not isinstance(extra, dict):
            return
        for store, prefix, ok in (("MACROS", "MACRO:", lambda v: isinstance(v, (str, dict, list))),
                                  ("MULTI_LAUNCH", "MULTI:", lambda v: isinstance(v, list))):
            items = extra.get(store)
            own = self.config.setdefault(store, {})
            for name, val in (items.items() if isinstance(items, dict) else ()):
                if not isinstance(name, str) or not name.strip() or not ok(val) or own.get(name) == val:
                    continue
                new = name
                n = 2
                while new in own:
                    new = f"{name} ({n})"
                    n += 1
                own[new] = val
                if new != name:
                    self.replace_action_refs(prefix + name, prefix + new, [prof])
        labels = extra.get("LABELS")
        for act, name in (labels.items() if isinstance(labels, dict) else ()):
            if isinstance(act, str) and isinstance(name, str):
                self.config.setdefault("LABELS", {}).setdefault(act, name)

    def import_profile(self):
        path = file_dialog.open_file(self, tr("Імпорт профілю"), [(tr("Профіль VPT | Pad"), "*.json")], "profile")
        if path:
            self.import_profile_file(path)

    def import_profile_file(self, path):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                prof = json.load(f)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, tr("Імпорт профілю"), tr("Не вдалося прочитати файл:\n{e}", e=e))
            return False
        prof = sanitize_profile(prof) if isinstance(prof, dict) and "actions" in prof else None
        if prof is None:
            QMessageBox.warning(self, tr("Імпорт профілю"),
                                tr("У цьому файлі немає профілю VPT | Pad.\n"
                                   "Потрібен файл .json, збережений через «Експорт профілю»."))
            return False
        self._unpack_bundle(prof)
        migrate_mode_toggle(prof)
        self.config.setdefault("PROFILES", []).append(prof)
        self.save_config()
        self.refresh_profiles_ui()
        self.update_macros_list()
        self.update_multi_list()
        self.switch_profile(len(self.config["PROFILES"]) - 1)
        return True

    def rename_profile(self, idx, new_name):
        self.config["PROFILES"][idx]["name"] = new_name
        self.save_config()
        self._measure_profiles()
        for btn in self.ui_pad_btns.values():       # «Перейти на профіль» показує назву на кнопці
            btn.update()

    def clear_profile(self, idx):
        profiles = self.config.get("PROFILES", [])
        if not profiles or idx >= len(profiles):
            return

        actions = profiles[idx].get("actions", {})
        new_actions = {}
        # Залишаємо дії навігації між профілями (у будь-якому слоті), щоб з профілю можна було вийти
        is_nav = lambda a: isinstance(a, str) and a.startswith("SYS:PROFILE_")
        for k, v in actions.items():
            if is_nav(v):
                new_actions[k] = v
            elif isinstance(v, dict):
                kept = {sl: (v.get(sl) if is_nav(v.get(sl)) else "NONE") for sl in ("tap", "dtap", "hold")}
                if any(x != "NONE" for x in kept.values()):
                    new_actions[k] = kept

        prof, name = profiles[idx], profiles[idx].get("name", "")
        with self.history.change(prof, lambda: tr("Профіль «{name}» очищено", name=name)) as change:
            prof["actions"] = new_actions
            prof.pop("enc_modes", None)
        self._announce(change)
        self.save_config()
        self.sync_hardware_bindings(save_eeprom=True)

        if idx == self.active_profile_idx:
            self.refresh_pad_dots()
            self.update_assign_ui()

    def delete_profile(self, idx):
        profiles = self.config.get("PROFILES", [])
        if len(profiles) <= 1 or not (0 <= idx < len(profiles)):
            return
        profiles.pop(idx)
        fix_profile_refs(profiles + self.history.snapshots(), idx)

        self.config["PROFILES"] = profiles
        if self.active_profile_idx > idx:
            self.active_profile_idx -= 1
        elif self.active_profile_idx == idx:
            self.active_profile_idx = max(0, idx - 1)
        self.active_profile_idx = min(self.active_profile_idx, len(profiles) - 1)
        # Збережені індекси "повернення" теж зсуваються
        fb = getattr(self, 'fallback_profile_idx', 0)
        self.fallback_profile_idx = fb - 1 if fb > idx else (0 if fb == idx else fb)
        sa = self.standalone_profile_setting()
        if sa >= 0:
            self.config["standalone_profile"] = sa - 1 if sa > idx else (0 if sa == idx else sa)
        lp = self.last_profile_index()
        self.config["last_profile"] = lp - 1 if lp > idx else (0 if lp == idx else lp)
        self.executor._temp_profile_holds = {
            k: (v - 1 if v > idx else v) for k, v in self.executor._temp_profile_holds.items() if v != idx
        }
        self.save_config()
        self.refresh_profiles_ui()
        self.switch_profile(self.active_profile_idx)

    def apply_preset_to_profile(self, idx, preset_name):
        if preset_name not in BUILTIN_PRESETS:
            return
        profiles = self.config.get("PROFILES", [])
        if 0 <= idx < len(profiles):
            old = profiles[idx]
            new = copy.deepcopy(BUILTIN_PRESETS[preset_name])
            new["name"] = tr(preset_name)
            # Пресет замінює призначення, але не прив'язку до програми (.exe) і не власну назву
            # профілю — раніше «Photoshop» з прив'язкою мовчки ставав «Медіа» без неї.
            old_name = (old.get("name") or "").strip()
            if old_name and not i18n.is_default_profile_name(old_name):
                new["name"] = old_name
            new["app_bind"] = old.get("app_bind", "")
            name = new["name"]
            with self.history.change(old, lambda: tr("Профіль «{name}»: набір «{preset}»", name=name,
                                                     preset=tr(preset_name)),
                                     keys=ASSIGNMENT_KEYS + ("name",)) as change:
                old.clear()
                old.update(new)
            self._enc_mode_by_prof.pop(id(old), None)
            self._announce(change)
            self.save_config()
            self.refresh_profiles_ui()
            self.switch_profile(idx)

    def switch_profile(self, idx, from_hotkey=False, is_temp_hold=False, persist=True):
        profiles = self.config.get("PROFILES", [])
        if not (0 <= idx < len(profiles)):
            return
        self.active_profile_idx = idx
        if persist and not is_temp_hold and self.config.get("last_profile") != idx:
            # Вибраний вручну профіль: з нього стартують програма і плата (без програми)
            self.config["last_profile"] = idx
            self.save_config()
        for i, w in enumerate(self.ui_profiles):
            w.set_active(i == idx)
        QTimer.singleShot(0, self._show_active_profile)
        self.refresh_pad_dots()
        # Перемикання профілю — без затримки, щоб вікно розсинхрону з платою було мінімальним
        self.sync_hardware_bindings(save_eeprom=False, immediate=True)
        if self.selected_btn:
            self.update_assign_ui()
        for btn in self.ui_pad_btns.values():
            btn.update()
        if from_hotkey:
            prof_name = profiles[idx].get("name") or i18n.default_profile_name(idx + 1)
            prefix = tr("Утримання шару") if is_temp_hold else tr("Профіль")
            self.trigger_osd("profile", f"{prefix}: {prof_name}", icon_text="layers" if is_temp_hold else "profile-goto")

    def get_fname(self, val):
        if not val or val == "NONE": return tr("НЕ ПРИЗНАЧЕНО")
        if val in FRIENDLY_NAMES: return tr(FRIENDLY_NAMES[val])
        if val == "HOTKEY:mouse_wheel_up": return tr("Прокрутка вгору")
        if val == "HOTKEY:mouse_wheel_down": return tr("Прокрутка вниз")
        if val.startswith("SYS:PROFILE_GOTO:") or val.startswith("SYS:PROFILE_HOLD:"):
            try:
                idx = int(val.split(":")[-1])
            except ValueError:
                return val
            profs = self.config.get("PROFILES", [])
            pname = profs[idx].get("name", f"#{idx+1}") if 0 <= idx < len(profs) else f"#{idx+1}"
            return (tr("Перейти: {name}", name=pname) if val.startswith("SYS:PROFILE_GOTO:")
                    else tr("Тимчасовий профіль: {name}", name=pname))
        if val.startswith("EXT:YT_FWD:"): return tr("YouTube: вперед {n} с", n=val.split(':')[-1])
        if val.startswith("EXT:YT_BACK:"): return tr("YouTube: назад {n} с", n=val.split(':')[-1])
        if val.startswith("ENC:APP:"): return tr("Гучність: {app}", app=val.split(':')[-1].replace('.exe', '').capitalize())
        if val.startswith("APP_MUTE:"): return tr("Вимкнути звук: {app}", app=val.split(':')[-1].replace('.exe', '').capitalize())
        if val.startswith("HOTKEY:"): return combo_label(val.split(":", 1)[1])
        if val.startswith("TEXT:"):
            txt = val.split(":", 1)[1].replace("\n", " ↵ ")
            return tr("Текст: {text}", text=txt if len(txt) <= 24 else txt[:24] + "…")
        if val.startswith("MACRO:"): return tr("Макрос: {name}", name=val.split(':', 1)[1])
        if val.startswith("MULTI:"): return tr("Група: {name}", name=val.split(':', 1)[1])
        if val.startswith("URL:"): return val.split(":", 1)[1]
        if val.startswith(("EXE:", "APP:")): return self.launch_label(val)
        return val

    # ------------------------------------------------------------------ довідка
    def manual_path(self):
        name = "manual.pdf" if i18n.language() == "uk" else f"manual_{i18n.language()}.pdf"
        path = os.path.join(ASSETS_DIR, name)
        return path if os.path.exists(path) else os.path.join(ASSETS_DIR, "manual.pdf")

    def open_manual(self):
        """Інструкція користувача (PDF) — у програмі для перегляду PDF за замовчуванням."""
        path = self.manual_path()
        if not os.path.exists(path):
            QMessageBox.warning(self, tr("Інструкція"), tr("Файл інструкції не знайдено:") + "\n" + path)
            return
        try:
            if hasattr(os, "startfile"):
                os.startfile(path)
            else:
                from PySide6.QtGui import QDesktopServices
                from PySide6.QtCore import QUrl
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        except OSError as e:
            QMessageBox.warning(self, tr("Інструкція"), tr("Не вдалося відкрити інструкцію:\n{e}", e=e))

    def show_help_menu(self):
        menu = QMenu(self)
        a_tour = menu.addAction(icons.icon("sparkles", ICON_ACCENT), tr("Покрокові підказки"))
        a_manual = menu.addAction(icons.icon("document", ICON_COLOR), tr("Інструкція користувача (PDF)"))
        btn = self.btn_main_help
        pos = btn.mapToGlobal(QPoint(0, 0))
        action = menu.exec(QPoint(pos.x(), pos.y() + btn.height() + 4))
        if action == a_tour:
            self.start_tour()
        elif action == a_manual:
            self.open_manual()

    def start_tour(self):
        """Покрокові підказки по головному вікну (tour.py)."""
        from tour import GuidedTour, build_steps
        if self.tour is not None:
            return
        self.tooltip.hide_tip()
        # підказки показують макет — усе, що його перекриває, закриваємо
        self.macro_editor.close_editor()
        self.multi_editor.hide_editor()
        self.set_vkb_visible(False)
        self.deselect_pad()
        self.tour = GuidedTour(self.centralWidget(), build_steps(self))
        self.tour.finished.connect(self._on_tour_finished)
        self.tour.open_manual.connect(self.open_manual)
        self.tour.start()

    def _on_tour_finished(self, completed):
        self.tour = None
        if not self.config.get("tour_done"):
            self.config["tour_done"] = True
            self.save_config()

    def maybe_start_first_run_tour(self):
        """При першому запуску (і першому показі вікна) — підказки автоматично, один раз."""
        if self.config.get("tour_done") or self.tour is not None:
            return
        QTimer.singleShot(700, lambda: self.isVisible() and not self.config.get("tour_done") and self.start_tour())

    def show_yt_info(self):
        btn = self.sender()
        pos = btn.mapToGlobal(QPoint(25, -10)) if btn else QCursor.pos()

        def open_store():
            webbrowser.open("https://chromewebstore.google.com/detail/deihndpelcbeahgbambapfmaaidhonni")

        versions = [v for v in self.ws_thread.client_versions.values()]
        if not versions:
            status = tr("Зараз розширення не підключене.")
        elif any(v for v in versions):
            status = tr("Розширення підключене (версія {v}).", v=max(v for v in versions if v))
        else:
            status = tr("Підключене старе розширення — оновіть його,\nщоб працювали всі дії YouTube.")
        self.yt_popup = InfoPopup(
            tr("Для керування YouTube потрібно встановити\nнаше розширення для браузера.") + "\n\n" + status,
            tr("Скачати розширення"),
            open_store,
            icon_name="download"
        )
        self.yt_popup.move(pos)
        self.yt_popup.show()

    def eventFilter(self, obj, event):
        is_recording = getattr(getattr(self, 'macro_editor', None), 'is_recording', False)

        if is_recording:
            if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
                return True

        if event.type() == QEvent.Type.MouseButtonPress:
            from PySide6.QtWidgets import QApplication, QAbstractItemView, QScrollBar
            from widgets import EncoderCompoundWidget
            global_pos = QCursor.pos()
            w = QApplication.widgetAt(global_pos)

            if hasattr(self, 'multi_editor') and self.multi_editor.maximumWidth() > 0:
                if w and (self.multi_editor.isAncestorOf(w) or w == self.multi_editor):
                    return super().eventFilter(obj, event)

            interactive_types = (QPushButton, QComboBox, QLineEdit, QAbstractItemView, QScrollBar, EncoderCompoundWidget)
            if not w or not isinstance(w, interactive_types):
                local_pos = self.centralWidget().mapFromGlobal(global_pos)

                if 0 <= local_pos.x() < 460:
                    self.deselect_action()

                elif 460 <= local_pos.x() <= self.width():
                    if getattr(self, 'macro_editor', None) is not None and not self.macro_editor.isVisible() \
                            and not self.vkb_visible():
                        self.deselect_pad()

        return super().eventFilter(obj, event)

    def deselect_action(self):
        self.staged_val = None
        self.staged_name = None
        self._mark_staged(None)
        self.set_vkb_visible(False)
        self.update_assign_ui()

    def _mark_staged(self, btn_obj):
        """Підсвічує вибрану дію. Стиль перераховується лише для кнопок, у яких стан змінився
        (раніше — для всіх ~80 на кожен клік)."""
        for b in self.all_action_btns + ([btn_obj] if btn_obj is not None else []):
            try:
                state = "true" if b is btn_obj else "false"
                if b.property("staged") != state and not (state == "false" and b.property("staged") is None):
                    b.setProperty("staged", state)
                    b.style().unpolish(b)
                    b.style().polish(b)
            except RuntimeError:
                pass

    def clear_layout(self, layout):
        if layout is not None:
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget()
                if widget:
                    if widget in self.all_action_btns:
                        self.all_action_btns.remove(widget)
                    widget.hide()          # видалення відкладене — старий рядок не має просвічувати під новим
                    widget.deleteLater()
                elif item.layout():
                    self.clear_layout(item.layout())
                    item.layout().deleteLater()

    PAD_BLANK = 30      # порожнє місце над першим і під останнім рядом кнопок у рамці макета

    def update_dynamic_layout(self):
        if not hasattr(self, 'right_panel') or not hasattr(self, 'pad_frame') or not hasattr(self, 'vkb_panel'):
            return
        w = self.right_panel.width()
        h = self.right_panel.height()

        editor_w = self.multi_editor.width() if hasattr(self, 'multi_editor') else 0
        # Редактор групи (340 px) стає поруч із макетом лише коли обидва вміщаються.
        # Інакше він працює як висувна панель поверх, а макет лишається на місці
        # (раніше макет виштовхувало під колонку профілів і за межі вікна).
        side_by_side = w >= 30 + 340 + 20 + self.pad_frame.width() + 90
        M_W = editor_w if side_by_side else 0

        # Кнопка «Доступна версія…» стоїть угорі — макет зсувається під неї, а не ховається за нею
        # (а поки відкрито клавіатуру і місця обмаль — тимчасово ховається).
        show_update_btn = bool(self._update_btn_wanted and not (self._vkb_progress > 0 and h < 720))
        if hasattr(self, 'btn_update') and self.btn_update.isHidden() == show_update_btn:
            self.btn_update.setVisible(show_update_btn)
        top = 52 if show_update_btn else 0

        # Віртуальна клавіатура займає рівно стільки висоти, скільки їй потрібно при цій ширині
        # (і не більше, ніж лишається під макетом) — масштабується сама, без прокрутки.
        # Рамка макета має по 30 px порожнього місця зверху й знизу — рахуємо видиму частину.
        H_pad = self.pad_frame.height()
        blank = self.PAD_BLANK
        visible = H_pad - 2 * blank
        kb_x = 20 + M_W
        kb_w = max(10, w - 40 - M_W)
        min_gap = 14
        kb_max = max(0, h - top - visible - 3 * min_gap)
        kb_full = self.vkb_panel.ideal_height(kb_w, kb_max) if kb_max > 0 else 0
        p = max(0.0, min(1.0, self._vkb_progress))
        H_vkb = int(round(kb_full * p))
        G = max(0.0, (h - top - visible - H_vkb) / (2.0 + p))
        Y_pad = int(top + G - blank)
        Y_vkb = int(top + G + visible + p * G)

        rem_w = w - (30 + M_W)
        available_w_for_center = w - 60 - M_W
        pad_x = (30 + M_W) + (available_w_for_center - self.pad_frame.width()) // 2 + 12
        if pad_x < (30 + M_W):
            pad_x = 30 + M_W if M_W else 10
        # Макет ніколи не заходить під список профілів. На мінімальній ширині вікна видно лише
        # номери (40 px), і центроване положення макета перекривало їх.
        profiles_left = w - ProfileWidget.SIZE - self.PROFILES_MARGIN
        pad_x = max(10, min(pad_x, profiles_left - 16 - self.pad_frame.width()))

        # Коли вистачає місця, назви профілів видно завжди, а макет стоїть посередині між лівим
        # краєм і списком. Інакше список відкривається при наведенні — поверх макета, не зсуваючи його.
        left = 30 + M_W if M_W else 0
        free = w - self.PROFILES_MARGIN - left - self.PAD_VISIBLE_W
        self._pin_profile_names(self._choose_profiles_width(free - 2 * self.NAMES_GAP))
        free -= self._profiles_open_w
        pad_x = round(pad_x + (left + free / 2 - pad_x) * self._names_pin)
        if hasattr(self, 'btn_add_profile'):
            self._layout_profiles(w, h, top, Y_pad, Y_vkb - 6 if p > 0 else h - 8)

        if hasattr(self, 'multi_editor'):
            self.multi_editor.setGeometry(30, 30, editor_w, h - 60)
            self.multi_editor.raise_()

        self.pad_frame.setGeometry(pad_x, Y_pad, self.pad_frame.width(), H_pad)
        self.vkb_panel.setGeometry(kb_x, Y_vkb, kb_w, max(1, H_vkb))
        self.vkb_panel.setVisible(H_vkb > 8)
        self.toast.place(H_vkb > 8, pad_x + self.PAD_VISIBLE_W // 2)

        if hasattr(self, 'btn_update'):
            bw = min(max(200, self.btn_update.sizeHint().width() + 20), max(200, w - 60))
            self.btn_update.setGeometry((30 + M_W) + (rem_w - bw) // 2, 10, bw, 36)

        if hasattr(self, 'macro_editor'):
            self.macro_editor.setGeometry(0, 0, w, h)
            if self.macro_editor.isVisible():
                self.macro_editor.raise_()

    def set_trigger_mode(self, mode_key):
        self.current_trigger_type = mode_key
        colors = {"tap": ACCENT, "dtap": "#ffaa00", "hold": "#b366ff"}
        trig_icons = {"tap": "tap", "dtap": "double-tap", "hold": "hold"}
        for k, btn in self.trigger_btns.items():
            is_act = (k == mode_key)
            col = colors[k]
            btn.setIcon(icons.icon(trig_icons[k], col if is_act else ICON_MUTED))
            if is_act:
                btn.setStyleSheet(f"QPushButton {{ background: rgba(0, 229, 255, 0.12); border: 1px solid {col}; color: {col}; font-size: 11px; font-weight: bold; border-radius: 5px; padding: 2px; }}")
            else:
                btn.setStyleSheet("QPushButton { background: #141414; border: 1px solid #333; color: #888; font-size: 11px; border-radius: 5px; padding: 2px; } QPushButton:hover { border: 1px solid #555; color: #ccc; }")
        if hasattr(self, 'lbl_assign_info') and hasattr(self, 'btn_assign'):
            self.update_assign_ui()

    TABS = (("system", N_("Система")), ("media", N_("Медіа")), ("keyboard", N_("Клавіатура")),
            ("launch", N_("Запуск")), ("macros", N_("Макроси")))

    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.left_panel = QFrame()
        self.left_panel.setObjectName("leftPanel")
        self.left_panel.setFixedWidth(460)

        left_layout = QVBoxLayout(self.left_panel)
        left_layout.setContentsMargins(20, 30, 20, 20)

        header_lay = QHBoxLayout()

        self.btn_settings = QPushButton("")
        self.btn_settings.setIcon(icons.icon("settings", ICON_MUTED))
        self.btn_settings.setIconSize(QSize(22, 22))
        self.btn_settings.setFixedSize(32, 32)
        self.btn_settings.setStyleSheet("QPushButton { background: transparent; border: none; } QPushButton:hover { background: #1f1f1f; border-radius: 5px; }")
        self.btn_settings.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_settings.clicked.connect(self.open_settings)
        self.btn_settings.setToolTip(tr("Налаштування програми"))
        header_lay.addWidget(self.btn_settings)

        # Довідка — поруч із налаштуваннями: завжди на видноті й нічого не перекриває
        self.btn_main_help = HelpButton()
        self.btn_main_help.clicked.connect(self.show_help_menu)
        header_lay.addWidget(self.btn_main_help)

        header_lay.addSpacing(8)

        logo = QLabel("VPT | Pad")
        logo.setFont(QFont("Arial", 22, QFont.Weight.Bold))
        logo.setStyleSheet(f"color: {ACCENT};")
        header_lay.addWidget(logo)

        self.lbl_status = StatusIndicator()
        header_lay.addWidget(self.lbl_status, stretch=1)
        self._apply_link_state()
        left_layout.addLayout(header_lay)
        left_layout.addSpacing(15)

        tabs_layout = QHBoxLayout()
        self.tab_btns = {}
        for key, t in self.TABS:
            b = QPushButton(tr(t))
            b.setObjectName("tabBtn")
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(lambda checked, k=key: self.switch_tab(k))
            tabs_layout.addWidget(b)
            self.tab_btns[key] = b
        left_layout.addLayout(tabs_layout)
        left_layout.addSpacing(10)

        self.stacked = QStackedWidget()
        left_layout.addWidget(self.stacked, stretch=1)     # уся вільна висота — списку дій
        self.build_tabs()

        assign_frame = QFrame()
        assign_layout = QVBoxLayout(assign_frame)
        assign_layout.setContentsMargins(0, 5, 0, 0)
        assign_layout.setSpacing(6)

        self.trigger_selector_widget = QWidget()
        trig_lay = QHBoxLayout(self.trigger_selector_widget)
        trig_lay.setContentsMargins(0, 0, 0, 0)
        trig_lay.setSpacing(6)
        self.trigger_btns = {}
        for t_key, t_label in [("tap", tr("Клік")), ("dtap", tr("Подвійний")), ("hold", tr("Утримання"))]:
            tb = QPushButton(t_label)
            tb.setIconSize(QSize(16, 16))
            tb.setFixedHeight(32)
            tb.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            tb.clicked.connect(lambda checked, k=t_key: self.on_trigger_clicked(k))
            trig_lay.addWidget(tb)
            self.trigger_btns[t_key] = tb
        # Для поворотів (бокові зони, центр крутилки) режим натискання не має сенсу — на його
        # місці коротке пояснення, щоб розмітка не стрибала
        self.trigger_area = QStackedWidget()
        self.trigger_area.setFixedHeight(32)
        self.trigger_area.addWidget(self.trigger_selector_widget)
        self.lbl_rotation_note = QLabel(tr("Поворот крутилки: дія спрацьовує на кожен крок"))
        self.lbl_rotation_note.setObjectName("groupNote")
        self.lbl_rotation_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trigger_area.addWidget(self.lbl_rotation_note)
        assign_layout.addWidget(self.trigger_area)

        self.lbl_assign_info = QLabel(" ")
        self.lbl_assign_info.setStyleSheet(f"color: {TEXT_MAIN};")
        self.lbl_assign_info.setMinimumHeight(20)
        self.lbl_assign_info.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.btn_assign = QPushButton(tr("ПРИЗНАЧИТИ"))
        self.btn_assign.setObjectName("assignBtn")
        self.btn_assign.setFixedHeight(50)
        self.btn_assign.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        self.btn_assign.setDisabled(True)
        self.btn_assign.clicked.connect(self.commit_assignment)
        assign_layout.addWidget(self.lbl_assign_info)
        assign_layout.addWidget(self.btn_assign)
        left_layout.addWidget(assign_frame)

        self.set_trigger_mode("tap")

        self.right_panel = RightPanel(self)
        self.multi_editor = MultiLaunchEditor(self, self.right_panel)

        self.pad_frame = QFrame(self.right_panel)
        self.pad_frame.setFixedSize(450, 390)
        self.toast = Toast(self.right_panel)

        for r in range(3):
            for c in range(3):
                x = c * 110
                y = r * 120 + 30
                bid = f"BTN_{r*3+c+1}"
                b = PadButton("", bid, self, self.pad_frame)
                b.setObjectName("padBtn")
                b.setFixedSize(90, 90)
                b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
                b.move(x, y)
                b.leftClicked.connect(self.select_pad)
                b.rightClicked.connect(self.clear_btn_assignment)
                self.ui_pad_btns[bid] = b

            ex = 330
            ey = r * 120 + 30
            eid = f"ENC_{r+1}"

            enc_widget = EncoderCompoundWidget(eid, self, self.pad_frame)
            enc_widget.move(ex, ey)
            enc_widget.leftClicked.connect(self.select_pad)
            enc_widget.rightClicked.connect(self.clear_btn_assignment)
            self.ui_pad_btns[eid] = enc_widget

        self.profiles_drawer = QFrame(self.right_panel)
        self.profiles_drawer.setObjectName("profilesDrawer")
        self.profiles_drawer.setStyleSheet(OVERLAY_STYLE)
        self.profiles_drawer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.profiles_drawer.hide()
        self.profiles_scroll = ProfilesScroll(self.right_panel)
        self.profiles_scroll.hovered.connect(self._on_profiles_hover)
        self.profiles_scroll.setWidgetResizable(True)
        self.profiles_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.profiles_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.profiles_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.profiles_container = QFrame()
        self.profiles_container.setObjectName("profilesList")
        self.profiles_container.setStyleSheet("QFrame#profilesList { background: transparent; }" + OVERLAY_STYLE)
        self.profiles_layout = QVBoxLayout(self.profiles_container)
        self.profiles_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.profiles_layout.setContentsMargins(0, 0, 0, 0)
        self.profiles_layout.setSpacing(5)
        self.profiles_scroll.setWidget(self.profiles_container)

        # Віртуальна клавіатура — картка під макетом; масштабується під ширину вікна
        self.vkb_panel = VirtualKeyboardPanel(self.right_panel)
        self.vkb_panel.view.bubble = self.tooltip
        self.vkb_panel.keyClicked.connect(self.handle_vkb_key)
        self.vkb_panel.caught.connect(self.set_vkb_combo)
        self.vkb_panel.clearRequested.connect(self.clear_vkb_combo)
        self.vkb_panel.closeRequested.connect(lambda: self.set_vkb_visible(False))
        self.vkb_panel.hide()

        self.vkb_anim = QVariantAnimation(self)
        self.vkb_anim.setDuration(260)
        self.vkb_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.vkb_anim.valueChanged.connect(self._set_vkb_progress)

        # Редактор макросу — окрема сторінка поверх макета
        self.macro_editor = MacroEditorPanel(self, self.right_panel)
        self.macro_editor.closed.connect(self._on_macro_editor_closed)

        main_layout.addWidget(self.left_panel)
        main_layout.addWidget(self.right_panel)

        if hasattr(self, 'pad_frame'): self.pad_frame.lower()
        if hasattr(self, 'multi_editor'): self.multi_editor.raise_()
        if hasattr(self, 'vkb_panel'): self.vkb_panel.raise_()
        if hasattr(self, 'profiles_scroll'): self.profiles_scroll.raise_()
        self.toast.raise_()

        self.btn_update = QPushButton(tr("Оновити програму"), self.right_panel)
        self.btn_update.setIcon(icons.icon("refresh", ICON_MUTED))
        self.btn_update.setIconSize(QSize(18, 18))
        self.btn_update.setFixedHeight(40)
        self.btn_update.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_update.setStyleSheet(f"""
            QPushButton {{ background-color: transparent; color: {TEXT_SUB}; border: 1px solid #333; border-radius: 5px; font-weight: bold; padding: 5px; }}
            QPushButton:hover {{ border: 1px solid {ACCENT}; color: {TEXT_MAIN}; background-color: {BG_HOVER}; }}
        """)
        self.btn_update.clicked.connect(self.check_for_updates)
        self.btn_update.hide()

        self.refresh_profiles_ui()
        self.switch_profile(self.last_profile_index())   # профіль, вибраний минулого разу
        self.switch_tab("system")
        QTimer.singleShot(50, self.update_dynamic_layout)

    def open_settings(self):
        from widgets import SettingsDialog
        while True:
            dialog = SettingsDialog(self)
            code = dialog.exec()
            lang = dialog.new_language
            dialog.deleteLater()
            if code != SettingsDialog.LANGUAGE_CHANGED:
                return
            self.set_language(lang)       # і знову показуємо налаштування — вже новою мовою

    def _set_vkb_progress(self, val):
        self._vkb_progress = float(val)
        self.update_dynamic_layout()

    def create_scroll_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.scrolls.append(scroll)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.setContentsMargins(0, 0, 10, 0)
        lay.setSpacing(10)
        scroll.setWidget(w)
        self.stacked.addWidget(scroll)
        return lay

    def add_title(self, layout, text):
        lbl = QLabel(text)
        lbl.setStyleSheet(f"color: {ACCENT}; font-weight: bold; margin-top: 15px; margin-bottom: 5px;")
        layout.addWidget(lbl)

    def add_action(self, layout, text, val):
        from widgets import DraggableActionButton
        b = DraggableActionButton(text, val, self)
        b.setFixedHeight(36)
        b.clicked.connect(lambda checked, t=text, v=val, btn=b: self.stage_action(t, v, btn))
        layout.addWidget(b)
        self.all_action_btns.append(b)
        return b

    def add_action_row(self, layout, items):
        """Кілька коротких дій в один рядок (компактніше, ніж кожна окремим рядком)."""
        from widgets import DraggableActionButton
        row = QHBoxLayout()
        row.setSpacing(6)
        for text, val in items:
            b = DraggableActionButton(text, val, self)
            b.setFixedHeight(36)
            b.clicked.connect(lambda checked, v=val, btn=b: self.stage_action(self.get_fname(v), v, btn))
            row.addWidget(b, stretch=1)
            self.all_action_btns.append(b)
        layout.addLayout(row)

    ROW_H = 36      # висота дій у списках і кнопок «олівець» / «кошик» поруч

    def _row_button(self, icon_name, tip, slot, danger=False, active=False):
        """Квадратна кнопка-іконка праворуч від збереженого елемента (олівець, кошик)."""
        b = QPushButton("")
        b.setObjectName("rowDelBtn" if danger else "rowEditBtn")
        b.setIcon(icons.icon(icon_name, ACCENT if active else ICON_MUTED,
                             active=ICON_DANGER if danger else ICON_COLOR))
        b.setIconSize(QSize(17, 17))
        b.setFixedSize(self.ROW_H, self.ROW_H)
        b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        b.setToolTip(tip)
        b.setProperty("editing", "true" if active else "false")
        b.clicked.connect(lambda checked=False: slot())
        return b

    def add_saved_row(self, layout, text, val, on_delete, on_edit=None, icon=None, staged_name=None,
                      edit_tip="", editing=False):
        """Рядок збереженого (текст, програма, сайт, група, макрос): дія + «олівець» + «кошик».
        Подвійний клік — те саме, що олівець."""
        from widgets import DraggableActionButton
        row = QHBoxLayout()
        row.setSpacing(6)
        b = DraggableActionButton(text, val, self)
        b.setFixedHeight(self.ROW_H)
        if icon and not icon.isNull():
            b.set_custom_icon(icon)
        if self.staged_val == val:
            b.setProperty("staged", "true")
        b.clicked.connect(lambda checked=False, t=staged_name or text, v=val, btn=b: self.stage_action(t, v, btn))
        row.addWidget(b, stretch=1)
        self.all_action_btns.append(b)
        if on_edit is not None:
            b.mouseDoubleClickEvent = lambda e: on_edit()
            row.addWidget(self._row_button("rename", edit_tip or tr("Редагувати"), on_edit, active=editing))
        row.addWidget(self._row_button("trash", tr("Видалити"), on_delete, danger=True))
        layout.addLayout(row)
        return b

    # ------------------------------------------------------------------ групи дій
    def new_group(self, layout, title, collapsible=False, key=None, header_extra=None):
        """Блок групи дій (ледь помітна рамка) — повертає розмітку для дій усередині.
        Згортані групи пам'ятають свій стан (config["expanded_groups"])."""
        from widgets import ActionGroup
        expanded = True
        if collapsible:
            expanded = key in self.config.get("expanded_groups", [])
        g = ActionGroup(title, collapsible=collapsible, expanded=expanded, header_extra=header_extra)
        if collapsible and key:
            def remember(state, k=key):
                groups = [x for x in self.config.get("expanded_groups", []) if x != k]
                if state:
                    groups.append(k)
                self.config["expanded_groups"] = groups
                self.save_config()
            g.toggled.connect(remember)
        layout.addWidget(g)
        self.action_groups[title] = g
        if key:
            self.action_groups[key] = g
        return g.body_layout

    def add_note(self, layout, text):
        lbl = QLabel(text)
        lbl.setObjectName("groupNote")
        lbl.setWordWrap(True)
        layout.addWidget(lbl)
        return lbl

    # ------------------------------------------------------------------ профіль для «Перейти / Тимчасовий»
    def ask_profile(self, pos, title=""):
        """Меню зі списком профілів біля pos; повертає індекс або None."""
        menu = QMenu(self)
        if title:
            head = menu.addAction(title)
            head.setEnabled(False)
            menu.addSeparator()
        acts = {}
        for i, prof in enumerate(self.config.get("PROFILES", [])):
            a = menu.addAction(icons.icon("profile-goto", ICON_MUTED), f"{i + 1}. {prof.get('name') or tr('Профіль')}")
            acts[a] = i
        chosen = menu.exec(pos)
        return acts.get(chosen)

    def add_profile_pick_action(self, text, prefix):
        """Дія «Перейти на профіль…» / «Тимчасовий профіль…»: профіль вибирається з меню
        (раніше — окремим списком посеред дій)."""
        from widgets import DraggableActionButton
        b = DraggableActionButton(text, f"{prefix}:?", self)
        b.setFixedHeight(36)
        b.clicked.connect(lambda checked=False, btn=b, pf=prefix: self.pick_profile_for(btn, pf))
        self.all_action_btns.append(b)
        return b

    def pick_profile_for(self, btn, prefix):
        title = tr("На який профіль перейти?") if prefix.endswith("GOTO") else tr("Який профіль — поки тримаю кнопку?")
        idx = self.ask_profile(btn.mapToGlobal(QPoint(0, btn.height())), title)
        if idx is None:
            return
        val = f"{prefix}:{idx}"
        self.stage_action(self.get_fname(val), val, btn)

    def resolve_action_value(self, val):
        """Перетягнута дія «…:?» — питаємо профіль у місці відпускання; None — скасовано."""
        if val and val.endswith(":?"):
            prefix = val[:-2]
            title = tr("На який профіль перейти?") if prefix.endswith("GOTO") else tr("Який профіль — поки тримаю кнопку?")
            idx = self.ask_profile(QCursor.pos(), title)
            return f"{prefix}:{idx}" if idx is not None else None
        return val

    # ------------------------------------------------------------------ YouTube: крок перемотки
    def set_yt_seek_step(self, sec):
        self.yt_seek_step = sec
        for n, b in self.yt_step_btns.items():
            b.setChecked(n == sec)
        self.btn_yt_back.setText(tr("Назад {sec} с", sec=sec))
        self.btn_yt_fwd.setText(tr("Вперед {sec} с", sec=sec))
        self.btn_yt_back.val = f"EXT:YT_BACK:{sec}"
        self.btn_yt_fwd.val = f"EXT:YT_FWD:{sec}"

    def build_tabs(self):
        from widgets import DraggableActionButton
        self.action_groups = {}

        # ============================== Система
        s = self.create_scroll_tab()
        g = self.new_group(s, tr("Профілі"))
        self.add_action_row(g, [(tr("Наступний профіль"), "SYS:PROFILE_NEXT"), (tr("Попередній профіль"), "SYS:PROFILE_PREV")])
        row = QHBoxLayout()
        row.setSpacing(6)
        self.btn_prof_goto = self.add_profile_pick_action(tr("Перейти на профіль…"), "SYS:PROFILE_GOTO")
        self.btn_prof_hold = self.add_profile_pick_action(tr("Тимчасовий профіль…"), "SYS:PROFILE_HOLD")
        row.addWidget(self.btn_prof_goto, stretch=1)
        row.addWidget(self.btn_prof_hold, stretch=1)
        g.addLayout(row)

        g = self.new_group(s, tr("Крутилка"))
        self.add_action_row(g, [(tr("Яскравість монітора"), "ENC:BRIGHTNESS"), (tr("Прокрутка"), "ENC:SCROLL")])
        self.add_action_row(g, [(tr("Масштаб"), "ENC:ZOOM"), (tr("Скасувати / повторити"), "ENC:UNDO_REDO")])

        g = self.new_group(s, "Windows")
        self.add_action_row(g, [(tr("Диспетчер завдань"), "SYS:TASK"), (tr("Згорнути всі вікна"), "SYS:DESKTOP")])
        self.add_action_row(g, [(tr("Знімок екрана"), "SYS:SNIP"), (tr("Заблокувати ПК"), "SYS:LOCK")])
        self.add_action_row(g, [(tr("Режим сну"), "SYS:SLEEP")])

        # ============================== Медіа
        m = self.create_scroll_tab()
        g = self.new_group(m, tr("Звук і плеєр"))
        self.add_action_row(g, [(tr("Попередній трек"), "MED:PREV"), (tr("Наступний трек"), "MED:NEXT")])
        self.add_action_row(g, [(tr("Пауза / відтворення"), "MED:PLAY"), (tr("Вимкнути звук"), "MED:MUTE")])
        self.add_action_row(g, [(tr("Гучність −"), "MED:VOL_DOWN"), (tr("Гучність +"), "MED:VOL_UP")])
        self.add_action_row(g, [(tr("Гучність системи"), "ENC:VOL"), (tr("Вимкнути мікрофон"), "MED:MIC_MUTE")])

        self.btn_yt_info = InfoButton()
        self.btn_yt_info.setToolTip(tr("Чи підключене розширення для браузера і де його взяти"))
        self.btn_yt_info.clicked.connect(self.show_yt_info)
        g = self.new_group(m, "YouTube", collapsible=True, key="youtube", header_extra=self.btn_yt_info)
        self.add_action_row(g, [(tr("Пауза / відтворення"), "EXT:YT_PLAYPAUSE"), (tr("На початок"), "EXT:YT_RESTART")])
        seek = QHBoxLayout()
        seek.setSpacing(6)
        self.btn_yt_back = DraggableActionButton(tr("Назад {sec} с", sec=10), "EXT:YT_BACK:10", self)
        self.btn_yt_fwd = DraggableActionButton(tr("Вперед {sec} с", sec=10), "EXT:YT_FWD:10", self)
        for b in (self.btn_yt_back, self.btn_yt_fwd):
            b.setFixedHeight(36)
            b.clicked.connect(lambda checked=False, btn=b: self.stage_action(self.get_fname(btn.val), btn.val, btn))
            seek.addWidget(b, stretch=1)
            self.all_action_btns.append(b)
        g.addLayout(seek)
        step_row = QHBoxLayout()
        step_row.setSpacing(4)
        lbl_step = QLabel(tr("Крок перемотки:"))
        lbl_step.setObjectName("groupNote")
        step_row.addWidget(lbl_step)
        self.yt_step_btns = {}
        for sec in (1, 3, 5, 10):
            sb = QPushButton(tr("{sec} с", sec=sec))
            sb.setObjectName("stepBtn")
            sb.setCheckable(True)
            sb.setFixedSize(48, 26)
            sb.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            sb.setToolTip(tr("На скільки секунд перемотують кнопки «Назад» і «Вперед» вище"))
            sb.clicked.connect(lambda checked=False, n=sec: self.set_yt_seek_step(n))
            step_row.addWidget(sb)
            self.yt_step_btns[sec] = sb
        step_row.addStretch()
        g.addLayout(step_row)
        self.set_yt_seek_step(10)
        self.add_action_row(g, [(tr("Попереднє відео"), "EXT:YT_PREV"), (tr("Наступне відео"), "EXT:YT_NEXT")])
        self.add_action_row(g, [(tr("Гучність −"), "EXT:YT_VOL_DOWN"), (tr("Гучність +"), "EXT:YT_VOL_UP")])
        self.add_action_row(g, [(tr("Швидкість −"), "EXT:YT_SPEED_DOWN"), (tr("Швидкість +"), "EXT:YT_SPEED_UP")])
        self.add_action_row(g, [(tr("Звук вкл / викл"), "EXT:YT_MUTE"), (tr("Швидкість 1×"), "EXT:YT_SPEED_RESET")])
        self.add_action_row(g, [(tr("Субтитри"), "EXT:YT_CAPTIONS"), (tr("Кінотеатр"), "EXT:YT_THEATER")])
        self.add_action_row(g, [(tr("Лайк"), "EXT:YT_LIKE")])
        self.add_action_row(g, [(tr("Перемотка"), "ENC:YT_SEEK"), (tr("Гучність"), "ENC:YT_VOL"), (tr("Швидкість"), "ENC:YT_SPEED")])

        g = self.new_group(m, tr("Гучність окремих програм"), key="mixer")
        self.add_note(g, tr("1. Виберіть програму (вона має зараз відтворювати звук):"))
        mix_h = QHBoxLayout()
        self.combo_apps = AnimatedComboBox()
        self.combo_apps.setFixedHeight(40)
        self.combo_apps.addItem(tr("Сканування…"))
        mix_h.addWidget(self.combo_apps, stretch=1)
        btn_scan = QPushButton("")
        btn_scan.setIcon(icons.icon("refresh", ICON_COLOR))
        btn_scan.setIconSize(QSize(18, 18))
        btn_scan.setToolTip(tr("Оновити список програм, що зараз відтворюють звук"))
        btn_scan.setFixedSize(40, 40)
        btn_scan.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_scan.clicked.connect(self.scan_audio_apps)
        mix_h.addWidget(btn_scan)
        g.addLayout(mix_h)
        self.add_note(g, tr("2. Призначте дію для неї:"))
        mix_row = QHBoxLayout()
        mix_row.setSpacing(6)
        btn_vol = DraggableActionButton(tr("Зміна гучності"), "", self)
        btn_vol.setFixedHeight(36)
        btn_vol.clicked.connect(lambda checked, btn=btn_vol: self._stage_app_audio("ENC:APP", tr("Гучність"), btn))
        self.combo_apps.currentIndexChanged.connect(lambda idx, b=btn_vol: setattr(b, 'val', f"ENC:APP:{self.combo_apps.currentData()}"))
        btn_mute = DraggableActionButton(tr("Вимкнути звук"), "", self)
        btn_mute.setFixedHeight(36)
        btn_mute.clicked.connect(lambda checked, btn=btn_mute: self._stage_app_audio("APP_MUTE", tr("Вимкнути звук"), btn))
        self.combo_apps.currentIndexChanged.connect(lambda idx, b=btn_mute: setattr(b, 'val', f"APP_MUTE:{self.combo_apps.currentData()}"))
        for b in (btn_vol, btn_mute):
            mix_row.addWidget(b, stretch=1)
            self.all_action_btns.append(b)
        g.addLayout(mix_row)
        self.scan_audio_apps()

        # ============================== Клавіатура
        k = self.create_scroll_tab()
        self.btn_vkb = QPushButton(tr("ВІРТУАЛЬНА КЛАВІАТУРА"))
        self.btn_vkb.setIcon(icons.icon("keyboard", ICON_COLOR))
        self.btn_vkb.setIconSize(QSize(20, 20))
        self.btn_vkb.setFixedHeight(50)
        self.btn_vkb.setStyleSheet(f"background-color: {BG_HOVER}; border: 1px solid {ACCENT};")
        self.btn_vkb.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_vkb.setToolTip(tr("Будь-яка комбінація клавіш: клацніть клавіші по черзі, потім кнопку макета"))
        self.btn_vkb.clicked.connect(self.toggle_vkb)
        k.addWidget(self.btn_vkb)

        g = self.new_group(k, tr("Гарячі клавіші"))
        self.add_action_row(g, [(tr("Копіювати"), "HOTKEY:ctrl+c"), (tr("Вставити"), "HOTKEY:ctrl+v")])
        self.add_action_row(g, [(tr("Вирізати"), "HOTKEY:ctrl+x"), (tr("undo::Скасувати"), "HOTKEY:ctrl+z")])
        self.add_action_row(g, [(tr("Виділити все"), "HOTKEY:ctrl+a"), (tr("Зберегти"), "HOTKEY:ctrl+s")])
        self.add_action_row(g, [(tr("Закрити вікно"), "HOTKEY:alt+f4")])

        g = self.new_group(k, tr("Швидке введення тексту"))
        h_txt = QHBoxLayout()
        h_txt.setAlignment(Qt.AlignmentFlag.AlignTop)
        from widgets import AutoGrowTextEdit
        self.inp_quick_text = AutoGrowTextEdit(tr("Текст… (Shift+Enter — новий рядок)"))
        self.inp_quick_text.setToolTip(tr("Enter — додати текст у список, Shift+Enter — новий рядок"))
        self.inp_quick_text.submitted.connect(lambda: self.add_recent("TEXT", self.inp_quick_text.text()))
        h_txt.addWidget(self.inp_quick_text, stretch=1)
        btn_add_txt = QPushButton(tr("Додати"))
        btn_add_txt.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_add_txt.clicked.connect(lambda: self.add_recent("TEXT", self.inp_quick_text.text()))
        h_txt.addWidget(btn_add_txt, alignment=Qt.AlignmentFlag.AlignTop)
        g.addLayout(h_txt)
        self.texts_widget = QWidget()
        self.texts_layout = QVBoxLayout(self.texts_widget)
        self.texts_layout.setContentsMargins(0, 0, 0, 0)
        g.addWidget(self.texts_widget)
        self.update_texts_list()

        # ============================== Запуск
        l = self.create_scroll_tab()
        g = self.new_group(l, tr("Програми, папки та сайти"))
        self.btn_pick_programs = QPushButton(tr("Вибрати програму…"))
        self.btn_pick_programs.setToolTip(tr(
            "Усі програми з меню «Пуск» (зокрема з Microsoft Store) з пошуком. "
            "Портативну програму чи ярлик — кнопкою «Інший файл…» у вікні вибору."))
        self.btn_pick_programs.clicked.connect(self.pick_programs)
        self.btn_pick_folder = QPushButton(tr("Вибрати папку…"))
        self.btn_pick_folder.setToolTip(tr("Кнопка макропада відкриватиме цю папку у Провіднику"))
        self.btn_pick_folder.clicked.connect(self.pick_folder)
        h_pick = QHBoxLayout()
        for b, icon_name in ((self.btn_pick_programs, "app"), (self.btn_pick_folder, "folder")):
            b.setIcon(icons.icon(icon_name, ICON_COLOR))
            b.setIconSize(QSize(18, 18))
            b.setFixedHeight(42)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setStyleSheet(f"background-color: {BG_HOVER}; border: 1px solid {ACCENT}; padding: 5px 6px;")
            h_pick.addWidget(b, stretch=1)
        g.addLayout(h_pick)
        h_url = QHBoxLayout()
        self.inp_url = QLineEdit()
        self.inp_url.setPlaceholderText(tr("Сайт: youtube.com або steam://…"))
        self.inp_url.returnPressed.connect(self.add_url_from_field)
        h_url.addWidget(self.inp_url)
        btn_url = QPushButton(tr("Додати"))
        btn_url.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_url.clicked.connect(self.add_url_from_field)
        h_url.addWidget(btn_url)
        g.addLayout(h_url)
        self.recents_widget = QWidget()
        self.recents_layout = QVBoxLayout(self.recents_widget)
        self.recents_layout.setContentsMargins(0, 0, 0, 0)
        g.addWidget(self.recents_widget)
        self.update_recents()

        g = self.new_group(l, tr("Мульти-запуск (групи)"))
        h_multi = QHBoxLayout()
        self.inp_multi_name = QLineEdit()
        self.inp_multi_name.setPlaceholderText(tr("Назва групи…"))
        self.inp_multi_name.returnPressed.connect(self.create_multi_group)
        h_multi.addWidget(self.inp_multi_name, stretch=1)
        btn_create_multi = QPushButton(tr("Створити"))
        btn_create_multi.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_create_multi.clicked.connect(self.create_multi_group)
        h_multi.addWidget(btn_create_multi)
        g.addLayout(h_multi)
        self.multi_widget = QWidget()
        self.multi_layout = QVBoxLayout(self.multi_widget)
        self.multi_layout.setContentsMargins(0, 0, 0, 0)
        g.addWidget(self.multi_widget)
        self.update_multi_list()

        # ============================== Макроси
        ma = self.create_scroll_tab()
        self.btn_new_macro = QPushButton(tr("Створити макрос"))
        self.btn_new_macro.setObjectName("newMacroBtn")
        self.btn_new_macro.setIcon(icons.icon("plus", ACCENT))
        self.btn_new_macro.setIconSize(QSize(18, 18))
        self.btn_new_macro.setFixedHeight(46)
        self.btn_new_macro.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_new_macro.setToolTip(tr("Новий макрос відкриється в редакторі: запишіть дії або додайте кроки вручну"))
        self.btn_new_macro.clicked.connect(lambda: self.create_new_macro())
        ma.addWidget(self.btn_new_macro)

        g = self.new_group(ma, tr("Мої макроси"))
        self.macros_widget = QWidget()
        self.macros_layout = QVBoxLayout(self.macros_widget)
        self.macros_layout.setContentsMargins(0, 0, 0, 0)
        self.macros_layout.setSpacing(6)
        g.addWidget(self.macros_widget)
        self.lbl_macros_note = QLabel()
        self.lbl_macros_note.setObjectName("groupNote")
        self.lbl_macros_note.setWordWrap(True)
        g.addWidget(self.lbl_macros_note)
        self.update_macros_list()

    def vkb_visible(self):
        """Клавіатуру показано (або вона саме з'являється)."""
        if self.vkb_anim.state() == QVariantAnimation.State.Running:
            return float(self.vkb_anim.endValue()) > 0.5
        return self._vkb_progress > 0.5

    def set_vkb_visible(self, visible):
        if visible == self.vkb_visible():
            return
        if visible and self.macro_editor.isVisible():
            self.macro_editor.close_editor()
        self.vkb_anim.stop()
        self.vkb_anim.setStartValue(self._vkb_progress)
        self.vkb_anim.setEndValue(1.0 if visible else 0.0)
        self.vkb_anim.start()
        if visible:
            self.btn_vkb.setText(tr("СХОВАТИ КЛАВІАТУРУ"))
            self.btn_vkb.setStyleSheet("background-color: #1a1a1a; border: 1px solid #444;")
        else:
            self.btn_vkb.setText(tr("ВІРТУАЛЬНА КЛАВІАТУРА"))
            self.btn_vkb.setStyleSheet(f"background-color: {BG_HOVER}; border: 1px solid {ACCENT};")
            self.vkb_panel.catcher.cancel()
            self.clear_vkb_combo()

    def toggle_vkb(self):
        self.set_vkb_visible(not self.vkb_visible())

    def handle_vkb_key(self, key_id):
        keys = list(self.active_vkb_keys)
        if key_id in keys:
            keys.remove(key_id)
        else:
            keys.append(key_id)
        self.set_vkb_combo(keys)

    def set_vkb_combo(self, keys):
        """Комбінація з віртуальної (або фізичної) клавіатури -> дія «HOTKEY:…» для призначення."""
        from utils import order_hotkey_tokens
        self.active_vkb_keys = order_hotkey_tokens(list(dict.fromkeys(keys)))   # Ctrl/Shift/Alt/Win — першими
        self.vkb_panel.set_keys(self.active_vkb_keys)
        if self.active_vkb_keys:
            self.stage_action(tr("Комбінація: {keys}", keys=combo_label(self.active_vkb_keys)),
                              "HOTKEY:" + "+".join(self.active_vkb_keys))
        else:
            self.clear_vkb_combo()

    def clear_vkb_combo(self):
        self.active_vkb_keys = []
        self.vkb_panel.set_keys([])
        if self.staged_val and self.staged_val.startswith("HOTKEY:"):
            self.staged_val = None
            self.staged_name = None
            self.update_assign_ui()

    def _stage_app_audio(self, prefix, title, btn):
        """Дія мікшера для вибраної програми. Поки список сканується (або порожній), програми
        немає — раніше призначалась дія для «None», яка нічого не робила."""
        exe = self.combo_apps.currentData()
        if not exe:
            self.tooltip.show_for(btn, hints.error_html(tr("Спершу виберіть програму у списку вище")), "right")
            QTimer.singleShot(2200, self.tooltip.hide_tip)
            return
        self.stage_action(f"{title}: {self.combo_apps.currentText()}", f"{prefix}:{exe}", btn)

    def scan_audio_apps(self):
        # Повторний клік під час сканування перезаписував self.scanner, і працюючий QThread
        # знищувався збирачем сміття -> аварійне завершення програми.
        if getattr(self, 'scanner', None) is not None and self.scanner.isRunning():
            return
        self._mixer_app = self.combo_apps.currentData() or getattr(self, "_mixer_app", None)
        self.combo_apps.clear()
        self.combo_apps.addItem(tr("Сканування…"))
        self.combo_apps.setDisabled(True)
        self.scanner = AudioScannerThread()
        self.scanner.apps_found.connect(self.update_combo)
        self.scanner.start()

    def update_combo(self, apps_info):
        self.combo_apps.clear()
        if not apps_info:
            self.combo_apps.addItem(tr("Програм не знайдено"), "NONE")
        else:
            for item in apps_info:
                app = item["app"]
                path = item["path"]
                clean_name = app.replace(".exe", "").capitalize()
                icon = QIcon()
                if path and os.path.exists(path):
                    icon = self.icon_provider.icon(QFileInfo(path))
                self.combo_apps.addItem(icon, clean_name, app)
            keep = self.combo_apps.findData(getattr(self, "_mixer_app", None))
            if keep >= 0:
                self.combo_apps.setCurrentIndex(keep)
        self.combo_apps.setEnabled(True)

    def update_texts_list(self):
        if not hasattr(self, 'texts_layout'):
            return
        self.clear_layout(self.texts_layout)
        texts = self.config.get("RECENTS", {}).get("TEXT", [])
        for txt in reversed(texts):
            one_line = txt.replace("\n", " ↵ ")
            short_txt = one_line if len(one_line) <= 22 else one_line[:22] + "…"
            val = f"TEXT:{txt}"
            self.add_saved_row(self.texts_layout, short_txt, val, lambda v=val: self.ask_delete_recent(v),
                               on_edit=lambda v=val: self.edit_saved_text(v), staged_name=self.get_fname(val))

    def edit_saved_text(self, val):
        """Зміна збереженого тексту; на кнопках, де він призначений, він теж оновлюється
        (раніше — лише видалити й призначити заново)."""
        from macro_editor import TextStepDialog
        old = val.split(":", 1)[1]
        dlg = TextStepDialog(self, old, editing=True, saved=True)
        if not dlg.exec():
            return
        self.replace_saved_text(old, dlg.text().rstrip("\n"))

    def replace_saved_text(self, old, new):
        texts = self.config["RECENTS"].setdefault("TEXT", [])
        if not new.strip() or new == old or old not in texts:
            return
        if new in texts:
            texts.remove(old)
        else:
            texts[texts.index(old)] = new
        self.replace_action_refs(f"TEXT:{old}", f"TEXT:{new}")
        if self.staged_val == f"TEXT:{old}":
            self.staged_val = f"TEXT:{new}"
            self.staged_name = self.get_fname(self.staged_val)
        self.save_config()
        self.update_texts_list()
        self.update_assign_ui()
        for btn in self.ui_pad_btns.values():
            btn.update()

    def launch_label(self, action):
        return app_catalog.display_name(action, self.config.get("LABELS", {}))

    def launch_icon(self, action):
        """Іконка для програми / файла / сайту у списках запуску."""
        if action.startswith("URL:"):
            return icons.icon("globe", ICON_MUTED)
        if action.startswith("EXE:"):
            path = action.split(":", 1)[1]
            if os.path.exists(path):
                ic = self.icon_provider.icon(QFileInfo(path))
                if ic.isNull():
                    ic = win_icons.icon_for_action(action)
                if not ic.isNull():
                    return ic
                return icons.icon("folder" if os.path.isdir(path) else "app", ICON_MUTED)
            return icons.icon("warning", ICON_DANGER)
        if action.startswith("APP:"):
            ic = win_icons.icon_for_action(action)      # програми з Microsoft Store — як у меню «Пуск»
            if not ic.isNull():
                return ic
        return icons.icon("app", ICON_MUTED)

    def update_recents(self):
        self.clear_layout(self.recents_layout)
        rec = self.config["RECENTS"]
        programs = [f"EXE:{p}" for p in rec.get("EXE", [])] + [f"APP:{a}" for a in rec.get("APP", [])]
        if programs or rec.get("URL"):
            self.add_note(self.recents_layout, tr("Збережені програми, папки та сайти:"))
            # програми, а після них папки — за абеткою (легко знайти), сайти — новіші вгорі
            for act in sorted(programs, key=lambda a: (app_catalog.is_folder(a), self.launch_label(a).lower())):
                self.add_saved_row(self.recents_layout, self.launch_label(act), act,
                                   lambda v=act: self.ask_delete_recent(v), icon=self.launch_icon(act))
            for ru in reversed(rec.get("URL", [])):
                self.add_saved_row(self.recents_layout, ru, f"URL:{ru}",
                                   lambda v=f"URL:{ru}": self.ask_delete_recent(v),
                                   icon=icons.icon("globe", ICON_MUTED))

    def pick_programs(self):
        """Вибір програм зі списку встановлених (меню «Пуск» + Microsoft Store) у збережені."""
        from app_picker import AppPickerDialog
        dlg = AppPickerDialog(self, multi=True, icon_provider=self.icon_provider)
        accepted = dlg.exec()
        picked = dlg.selected_entries()
        dlg.deleteLater()
        if not accepted:
            return
        labels = self.config.setdefault("LABELS", {})
        for e in picked:
            labels[e.action] = e.name
            kind, val = e.action.split(":", 1)
            self.add_recent(kind, val, refresh=False)
        self.save_config()
        self.update_recents()
        if len(picked) == 1:     # одну програму одразу вибрано — лишилось клікнути кнопку макета
            self.stage_saved(picked[0].action)

    def pick_folder(self):
        """Папка, яку кнопка відкриватиме у Провіднику."""
        path = file_dialog.open_folder(self, tr("Виберіть папку"))
        if path:
            self.add_recent("EXE", path)
            self.stage_saved(f"EXE:{path}")

    def add_url_from_field(self):
        """Сайт або посилання; шлях, скопійований з Провідника, стає папкою чи файлом."""
        kind, _, val = app_catalog.action_from_text(self.inp_url.text()).partition(":")
        if val:
            self.add_recent(kind, val)
            self.inp_url.clear()

    def stage_saved(self, action):
        """Щойно збережене одразу вибрано для призначення."""
        btn = next((b for b in self.findChildren(QPushButton, "actionBtn")
                    if getattr(b, "val", None) == action), None)
        self.stage_action(self.launch_label(action), action, btn)

    def clean_dead_links(self, deleted_val):
        changed = False
        for prof in self.config.get("PROFILES", []) + self.history.snapshots():
            actions = prof.get("actions", {})
            for k, v in list(actions.items()):
                if isinstance(v, dict):
                    for slot in ("tap", "dtap", "hold"):
                        if v.get(slot) == deleted_val:
                            v[slot] = "NONE"
                            changed = True
                    if all(val == "NONE" for val in v.values()):
                        del actions[k]
                elif v == deleted_val:
                    del actions[k]
                    changed = True

            enc_modes = prof.get("enc_modes", {})
            for ek, mlist in list(enc_modes.items()):
                if deleted_val in mlist:
                    new_list = [m for m in mlist if m != deleted_val]
                    if new_list:
                        enc_modes[ek] = new_list
                    else:
                        del enc_modes[ek]
                    changed = True

        if changed:
            self.save_config()
            self.sync_hardware_bindings(save_eeprom=True)
            self.update_assign_ui()
            self.refresh_pad_dots()

    def confirm(self, title, text):
        """Питання «Так / Ні» (за замовчуванням — «Ні») перед дією, яку не можна скасувати."""
        answer = QMessageBox.question(self, title, text,
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        return answer == QMessageBox.StandardButton.Yes

    def count_assignments(self, val):
        """На скількох кнопках / зонах (у всіх профілях) призначено дію val."""
        n = 0
        for prof in self.config.get("PROFILES", []):
            for v in prof.get("actions", {}).values():
                if isinstance(v, dict):
                    n += sum(1 for sl in ("tap", "dtap", "hold") if v.get(sl) == val)
                elif v == val:
                    n += 1
            for modes in (prof.get("enc_modes") or {}).values():
                n += modes.count(val)
        return n

    def ask_delete_recent(self, val):
        """Кошик біля тексту / програми / сайту: якщо його призначено на кнопки — спершу питаємо,
        бо разом зі списком він зникне і з кнопок."""
        n = self.count_assignments(val)
        if n and not self.confirm(tr("Видалити"), tr("«{action}» призначено на кнопки ({n}).\n\n"
                                              "Видалити зі збережених і прибрати з цих кнопок?", action=self.get_fname(val), n=n)):
            return
        self.delete_recent(val)

    def ask_delete_macro(self, val):
        n = self.count_assignments(val)
        extra = "\n\n" + tr("Він призначений на кнопки ({n}) — з них його теж буде прибрано.", n=n) if n else ""
        if self.confirm(tr("Видалити макрос"), tr("Видалити макрос «{name}»?", name=val.split(':', 1)[1]) + extra):
            self.delete_macro(val)

    def ask_delete_multi_group(self, name):
        n = self.count_assignments(f"MULTI:{name}")
        extra = "\n\n" + tr("Вона призначена на кнопки ({n}) — з них її теж буде прибрано.", n=n) if n else ""
        if self.confirm(tr("Видалити групу"), tr("Видалити групу запуску «{name}»?", name=name) + extra):
            self.delete_multi_group(name)

    def delete_recent(self, val):
        if val.startswith("URL:"):
            url = val.split(":", 1)[1]
            if url in self.config["RECENTS"]["URL"]:
                self.config["RECENTS"]["URL"].remove(url)
            self.update_recents()
        elif val.startswith(("EXE:", "APP:")):
            kind, item = val.split(":", 1)
            if item in self.config["RECENTS"].get(kind, []):
                self.config["RECENTS"][kind].remove(item)
            self.config.get("LABELS", {}).pop(val, None)
            self.update_recents()
        elif val.startswith("TEXT:"):
            txt = val.split(":", 1)[1]
            if txt in self.config["RECENTS"].get("TEXT", []):
                self.config["RECENTS"]["TEXT"].remove(txt)
            self.update_texts_list()

        self.clean_dead_links(val)
        self.save_config()

    RECENTS_LIMIT = 50

    def add_recent(self, r_type, val, refresh=True):
        val = (val or "").strip() if r_type != "TEXT" else (val or "").rstrip("\n")
        if not val.strip():
            return
        if r_type not in self.config["RECENTS"]:
            self.config["RECENTS"][r_type] = []
        if val not in self.config["RECENTS"][r_type]:
            self.config["RECENTS"][r_type].append(val)
            if len(self.config["RECENTS"][r_type]) > self.RECENTS_LIMIT:
                self.config["RECENTS"][r_type].pop(0)
            self.save_config()
        if not refresh:
            return
        if r_type == "URL":
            self.inp_url.clear()
            self.update_recents()
        elif r_type == "TEXT":
            self.inp_quick_text.clear()
            self.update_texts_list()
        else:
            self.update_recents()

    def create_multi_group(self):
        name = self.inp_multi_name.text().strip()
        if not name:
            self.inp_multi_name.setStyleSheet(f"border: 1px solid {BTN_DANGER};")
            QTimer.singleShot(1000, lambda: self.inp_multi_name.setStyleSheet(f"background-color: {BG_MAIN}; border: 1px solid #333; color: {TEXT_MAIN}; border-radius: 5px; padding: 8px;"))
            return

        if "MULTI_LAUNCH" not in self.config:
            self.config["MULTI_LAUNCH"] = {}
        if name not in self.config["MULTI_LAUNCH"]:
            self.config["MULTI_LAUNCH"][name] = []
            self.save_config()

        self.inp_multi_name.clear()
        self.update_multi_list()
        self.edit_multi_group(name)

    def update_multi_list(self):
        if not hasattr(self, 'multi_layout'):
            return
        self.clear_layout(self.multi_layout)
        editing = getattr(getattr(self, 'multi_editor', None), 'current_group', None)
        for g_name in self.config.get("MULTI_LAUNCH", {}).keys():
            self.add_saved_row(self.multi_layout, g_name, f"MULTI:{g_name}",
                               lambda n=g_name: self.ask_delete_multi_group(n),
                               on_edit=lambda n=g_name: self.toggle_multi_group(n),
                               icon=icons.icon("layers", ICON_MUTED),
                               staged_name=tr("Група: {name}", name=g_name),
                               edit_tip=tr("Редагувати групу"), editing=editing == g_name)

    def rename_multi_group(self, old, new):
        """-> (успіх, пояснення помилки); усі кнопки з цією групою отримують нову назву."""
        new = (new or "").strip()
        groups = self.config.get("MULTI_LAUNCH", {})
        if old not in groups:
            return False, ""
        if not new:
            return False, tr("Назва не може бути порожньою")
        if new == old:
            return True, ""
        if new in groups:
            return False, tr("Група «{name}» уже є — виберіть іншу назву", name=new)
        self.config["MULTI_LAUNCH"] = {(new if k == old else k): v for k, v in groups.items()}
        self.replace_action_refs(f"MULTI:{old}", f"MULTI:{new}")
        if self.staged_val == f"MULTI:{old}":
            self.staged_val = f"MULTI:{new}"
            self.staged_name = tr("Група: {name}", name=new)
        self.save_config()
        self.update_assign_ui()
        for btn in self.ui_pad_btns.values():
            btn.update()
        return True, ""

    def edit_multi_group(self, name):
        self.macro_editor.close_editor()
        self.set_vkb_visible(False)
        self.multi_editor.load(name)

    def toggle_multi_group(self, name):
        if hasattr(self, 'multi_editor') and self.multi_editor.current_group == name:
            self.multi_editor.hide_editor()
        else:
            self.edit_multi_group(name)
        self.update_multi_list()

    def delete_multi_group(self, name):
        if "MULTI_LAUNCH" in self.config and name in self.config["MULTI_LAUNCH"]:
            del self.config["MULTI_LAUNCH"][name]
            self.clean_dead_links(f"MULTI:{name}")
            self.save_config()
            self.update_multi_list()
            if hasattr(self, 'multi_editor') and self.multi_editor.current_group == name:
                self.multi_editor.hide_editor()

    def unique_macro_name(self, base=None):
        names = set(self.config.get("MACROS", {}))
        if base and base not in names:
            return base
        base = base or tr("Макрос")
        n = 1
        while f"{base} {n}" in names:
            n += 1
        return f"{base} {n}"

    def create_new_macro(self, name=None, mode="One Shot", open_editor=True):
        """Новий порожній макрос; одразу відкривається редактор з виділеною назвою —
        можна просто почати друкувати свою."""
        name = (name or "").strip() or self.unique_macro_name()
        if name in self.config.setdefault("MACROS", {}):
            name = self.unique_macro_name(name)
        self.config["MACROS"][name] = json.dumps({"mode": mode, "cycle_delay": 100, "events": []})
        self.save_config()
        self.update_macros_list()
        if open_editor:
            self.open_macro_editor(name)
            self.macro_editor.inp_name.setFocus()
            self.macro_editor.inp_name.selectAll()
        return name

    def open_macro_editor(self, name):
        if name not in self.config.get("MACROS", {}):
            return
        if hasattr(self, 'multi_editor'):
            self.multi_editor.hide_editor()
        self.set_vkb_visible(False)
        self.macro_editor.open(name)
        self.update_dynamic_layout()
        self.update_macros_list()

    def _on_macro_editor_closed(self, name="", done=False):
        self.update_macros_list()
        self.update_dynamic_layout()
        # «Готово» — макрос одразу вибрано: лишилось клацнути кнопку макета й «Призначити»
        if done and name in self.config.get("MACROS", {}):
            val = f"MACRO:{name}"
            btn = next((b for b in self.all_action_btns if getattr(b, "val", None) == val), None)
            self.stage_action(tr("Макрос: {name}", name=name), val, btn)

    def rename_macro(self, old, new):
        """Перейменування з оновленням усіх кнопок і режимів крутилок, де він призначений.
        -> (успіх, пояснення помилки)."""
        new = (new or "").strip()
        macros = self.config.get("MACROS", {})
        if old not in macros:
            return False, ""
        if not new:
            return False, tr("Назва не може бути порожньою")
        if new == old:
            return True, ""
        if new in macros:
            return False, tr("Макрос «{name}» уже є — виберіть іншу назву", name=new)
        self.config["MACROS"] = {(new if k == old else k): v for k, v in macros.items()}
        self.replace_action_refs(f"MACRO:{old}", f"MACRO:{new}")
        if self.staged_val == f"MACRO:{old}":
            self.staged_val = f"MACRO:{new}"
            self.staged_name = tr("Макрос: {name}", name=new)
        self.save_config()
        self.update_macros_list()
        self.update_assign_ui()
        for btn in self.ui_pad_btns.values():
            btn.update()
        if self.count_assignments(f"MACRO:{new}"):
            self.sync_hardware_bindings(save_eeprom=True)
        return True, ""

    def replace_action_refs(self, old_val, new_val, profiles=None):
        if profiles is None:
            profiles = self.config.get("PROFILES", []) + self.history.snapshots()
        for prof in profiles:
            actions = prof.get("actions", {})
            for k, v in list(actions.items()):
                if isinstance(v, dict):
                    for slot in ("tap", "dtap", "hold"):
                        if v.get(slot) == old_val:
                            v[slot] = new_val
                elif v == old_val:
                    actions[k] = new_val
            for ek, mlist in (prof.get("enc_modes") or {}).items():
                prof["enc_modes"][ek] = [new_val if m == old_val else m for m in mlist]

    def duplicate_macro(self, name):
        raw = self.config.get("MACROS", {}).get(name)
        if raw is None:
            return None
        new = self.unique_macro_name(tr("{name} (копія)", name=name))
        self.config["MACROS"][new] = raw
        self.save_config()
        self.open_macro_editor(new)
        return new

    def update_macros_list(self):
        if not hasattr(self, 'macros_layout'):
            return
        self.clear_layout(self.macros_layout)
        macros = self.config.get("MACROS", {})
        editing = self.macro_editor.name if getattr(self, 'macro_editor', None) is not None and \
            self.macro_editor.isVisible() else None
        for m_name, m_json in macros.items():
            data = load_macro(m_json)
            mode_label = tr(MACRO_MODE_LABELS.get(data["mode"], data["mode"]))
            n = action_count(data["events"])
            self.add_saved_row(self.macros_layout, f"{m_name}  ·  {mode_label}", f"MACRO:{m_name}",
                               lambda v=f"MACRO:{m_name}": self.ask_delete_macro(v),
                               on_edit=lambda nm=m_name: self.open_macro_editor(nm),
                               staged_name=tr("Макрос: {name}", name=m_name),
                               edit_tip=(tr("Редагувати: {steps}", steps=plural_steps(n)) if n
                                         else tr("Редагувати (макрос ще порожній)")),
                               editing=editing == m_name)

        if hasattr(self, 'lbl_macros_note'):
            if macros:
                self.lbl_macros_note.setText(tr("Клік по макросу — вибрати, щоб призначити на кнопку. "
                                             "Подвійний клік або олівець — відкрити редактор."))
            else:
                self.lbl_macros_note.setText(tr("Макрос — це послідовність натискань клавіш, кліків, пауз і тексту, "
                                             "яку виконує одна кнопка. Створіть перший — його можна просто записати."))

    def delete_macro(self, val):
        m_name = val.split(":", 1)[1]
        if m_name in self.config["MACROS"]:
            if self.macro_editor.name == m_name:
                self.macro_editor.close_editor()
            del self.config["MACROS"][m_name]
            if self.staged_val == val:
                self.deselect_action()
            self.clean_dead_links(val)
            self.save_config()
            self.update_macros_list()

    def switch_tab(self, name):
        for t, b in self.tab_btns.items():
            b.setProperty("active", str(t == name).lower())
            b.style().unpolish(b)
            b.style().polish(b)
        idx = list(self.tab_btns.keys()).index(name)
        self.stacked.setCurrentIndex(idx)

    def on_trigger_clicked(self, mode_key):
        # вибір режиму ще до вибору кнопки — для неї і зберігається
        self._trigger_pending = self.selected_btn is None
        self.set_trigger_mode(mode_key)

    def select_pad(self, bid):
        if bid != self.selected_btn:
            # нова кнопка — знову «Клік», щоб не призначити випадково на утримання з попередньої
            if not getattr(self, "_trigger_pending", False):
                self.set_trigger_mode("tap")
            self._trigger_pending = False
        self.selected_btn = bid
        # Крутилка сама фокуса не бере: інакше Del після кліку по ній правив би текст у полі
        field = self.focusWidget()
        if isinstance(field, (QLineEdit, QPlainTextEdit)):
            field.clearFocus()
        self.update_trigger_area()
        for id_key, btn in self.ui_pad_btns.items():
            if isinstance(btn, EncoderCompoundWidget):
                btn.update()
            else:
                btn.setProperty("active", str(id_key == bid).lower())
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        self.update_assign_ui()

    def update_trigger_area(self):
        """Перемикач «Клік / Подвійний / Утримання» — лише для кнопок і натискання крутилки."""
        bid = self.selected_btn
        presses = bid is None or bid.startswith("BTN_") or bid.endswith("_SW")
        if hasattr(self, "trigger_area"):
            self.trigger_area.setCurrentIndex(0 if presses else 1)

    def deselect_pad(self):
        self.selected_btn = None
        self.update_trigger_area()
        for bid, btn in self.ui_pad_btns.items():
            if isinstance(btn, EncoderCompoundWidget):
                btn.update()
            else:
                btn.setProperty("active", "false")
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        self.update_assign_ui()

    def clear_btn_assignment(self, bid):
        prof = self.active_profile()
        if prof is None:
            return
        with self.history.change(prof, lambda: tr("{part}: призначення прибрано", part=self.part_title(bid)),
                                 bid) as change:
            if bid.startswith("BTN_") or bid.endswith("_SW"):
                keep = self._keeps_mode_toggle(bid)
                for slot in ("tap", "dtap", "hold"):
                    if not (keep and self.get_action(bid, slot) == "ENC:MODE_TOGGLE"):    # інакше режими не перемкнути
                        self.set_action(bid, "NONE", trigger=slot, commit=False)
                self.save_config()
                self.sync_hardware_bindings(save_eeprom=True)
            else:
                self.set_action(bid, "NONE")
        self._announce(change)
        self.refresh_pad_dots()
        if self.selected_btn == bid:
            self.update_assign_ui()

    def stage_action(self, name, val, btn_obj=None):
        self.staged_name = name
        self.staged_val = val

        self._mark_staged(btn_obj)

        # Щоб призначити дію, потрібен макет — редактор макросу (поверх нього) закриваємо
        if self.macro_editor.isVisible():
            self.macro_editor.close_editor()
        # У вузькому вікні редактор групи теж лежить поверх макета
        if self.multi_editor.current_group is not None and self.multi_editor.geometry().intersects(self.pad_frame.geometry()):
            self.multi_editor.hide_editor()

        self.update_assign_ui()

    def update_assign_ui(self):
        if not hasattr(self, 'lbl_assign_info') or not hasattr(self, 'btn_assign'):
            return

        if self.selected_btn and self.staged_val:
            bn = self.selected_btn
            is_multi_btn = bn.startswith("BTN_") or bn.endswith("_SW")
            trig_names = {"tap": tr("клік"), "dtap": tr("подвійний"), "hold": tr("утримання")}
            bn = self.part_title(bn) + (f" · {trig_names.get(self.current_trigger_type, tr('клік'))}" if is_multi_btn else "")

            is_btn = self.selected_btn.startswith("BTN_")
            is_center_encoder = (self.selected_btn.startswith("ENC_") and not any(self.selected_btn.endswith(sfx) for sfx in ["_SW", "_L", "_R"]))
            is_sw_encoder = self.selected_btn.endswith("_SW")
            is_encoder_action = self.staged_val.startswith("ENC:") and self.staged_val != "ENC:MODE_TOGGLE"

            self.lbl_assign_info.setText(f"{bn} ➔ {self.staged_name}")
            pulse_actions = []

            if (is_btn or is_sw_encoder) and is_encoder_action:
                self.lbl_assign_info.setText(tr("Ця дія — для обертання: виберіть центр крутилки"))
                if is_btn:
                    pulse_actions.append((self.selected_btn, BTN_DANGER))
                for i in range(1, 4):
                    pulse_actions.append((f"ENC_{i}", {"center": ACCENT}))
                self.btn_assign.setText(tr("НЕ СУМІСНО"))

            elif is_center_encoder and not is_encoder_action:
                self.lbl_assign_info.setText(tr("Центр крутилки — лише для дій зі значком крутилки"))
                base_enc = self.selected_btn.split("_")[0] + "_" + self.selected_btn.split("_")[1]
                pulse_actions.append((base_enc, {"center": BTN_DANGER, "outer": ACCENT}))
                for i in range(1, 10):
                    pulse_actions.append((f"BTN_{i}", ACCENT))
                self.btn_assign.setText(tr("НЕ СУМІСНО"))

            else:
                self.btn_assign.setText(tr("ПРИЗНАЧИТИ"))
                self.btn_assign.setDisabled(False)
                self.btn_assign.setProperty("ready", "true")
                self.btn_assign.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

            if pulse_actions:
                self.btn_assign.setDisabled(True)
                self.btn_assign.setProperty("ready", "false")
                self.btn_assign.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
                for bid, args in pulse_actions:
                    if bid in self.ui_pad_btns:
                        self.ui_pad_btns[bid].trigger_pulse(args)
        else:
            self.lbl_assign_info.setText(" ")
            self.btn_assign.setText(tr("ПРИЗНАЧИТИ"))
            self.btn_assign.setDisabled(True)
            self.btn_assign.setProperty("ready", "false")
            self.btn_assign.setCursor(QCursor(Qt.CursorShape.ArrowCursor))

        self.btn_assign.style().unpolish(self.btn_assign)
        self.btn_assign.style().polish(self.btn_assign)

    def commit_assignment(self):
        if not self.selected_btn or not self.staged_val:
            return
        if not self._may_replace_mode_toggle(self.selected_btn, self.current_trigger_type):
            return
        self._assign(self.selected_btn, self.staged_val)
        self.update_assign_ui()
        # Раніше update_assign_ui() викликався ПІСЛЯ і одразу перезаписував "ЗБЕРЕЖЕНО"
        self.btn_assign.setText(tr("ЗБЕРЕЖЕНО"))
        self.btn_assign.setIcon(icons.icon("check", "#0a0a0a"))
        self.btn_assign.setIconSize(QSize(20, 20))
        self.btn_assign.setStyleSheet("background-color: #00ff66; color: black;")
        self.btn_assign.setCursor(QCursor(Qt.CursorShape.ArrowCursor))

        def _restore():
            self.btn_assign.setIcon(QIcon())
            self.btn_assign.setStyleSheet("")
            self.update_assign_ui()
        QTimer.singleShot(1500, _restore)

    LINK_STATES = {
        "searching": (N_("Пошук…"), "#888888"),
        "connected": (N_("Підключено"), "#00ff66"),
        "disconnected": (N_("Відключено"), "#ff3366"),
        "busy": (N_("Порт зайнятий"), "#ffaa00"),
        "resuming": (N_("Відновлення…"), "#888888"),
    }

    def update_status(self, state):
        """Стан зв'язку з потоку порту: "connected" / "disconnected" / "busy"."""
        changed = state != self._link_state
        self._link_state = state
        # Під час прошивки плата штатно «зникає» — не перетираємо «Прошивка плати…»
        if self._flashing or (self._status_hold and state != "connected"):
            return
        self._status_hold = False
        if changed or not self.lbl_status.text():
            self._apply_link_state()

    def _apply_link_state(self):
        text, color = self.LINK_STATES.get(self._link_state, self.LINK_STATES["searching"])
        self.lbl_status.set_state(tr(text), color)
        if self._link_state == "connected":
            tip = tr("Прошивка: {fw}  •  протокол v{proto}", fw=self.fw_version or "≤ 1.0", proto=self.hw_proto)
            if self.hw_proto >= 3:
                tip += "\n" + tr("У пам'яті макропада: {n} з {total} профілів, макроси, режими крутилок",
                                 n=min(len(self.config.get("PROFILES", [])), BOARD_MAX_PROFILES),
                                 total=BOARD_MAX_PROFILES)
            if getattr(self, "last_board_reset", ""):
                tip += "\n" + tr("Плата перезапускалась після зависання (watchdog), {time}",
                                 time=self.last_board_reset)
            self.lbl_status.setToolTip(tip)
        elif self._link_state == "busy":
            self.lbl_status.setToolTip(tr(
                "Макропад підключено, але його порт зайняла інша програма (напр. монітор порту в Arduino IDE).\n"
                "Закрийте її — з'єднання відновиться само."))
        elif self._link_state == "disconnected":
            self.lbl_status.setToolTip(tr(
                "Макропад не знайдено. Підключіть його USB-кабелем — програма побачить його сама.\n"
                "Уже підключено? Спробуйте інший порт або кабель: деякі кабелі лише заряджають."))
        else:
            self.lbl_status.setToolTip("")

    def _show_status_message(self, text, color="#ffaa00", ms=0):
        """Тимчасове повідомлення на місці стану зв'язку; ms — за скільки повернути стан (0 — не повертати)."""
        self._status_hold = True
        self.lbl_status.set_state(text, color)
        if ms:
            def back():
                if self._status_hold and not self._flashing:
                    self._status_hold = False
                    self._apply_link_state()
            QTimer.singleShot(ms, back)

    def setup_tray(self):
        self.tray_icon = QSystemTrayIcon(self)

        icon_path = os.path.join(ASSETS_DIR, "icon.ico")
        custom_icon = QIcon(icon_path)

        self.setWindowIcon(custom_icon)

        self.tray_icon.setIcon(custom_icon)
        self.tray_icon.setToolTip("VPT | Pad")
        self._build_tray_menu()
        self.tray_icon.activated.connect(self.tray_activated)
        self.tray_icon.show()

    def _build_tray_menu(self):
        if not hasattr(self, "tray_icon"):
            return
        old = self.tray_icon.contextMenu()
        tray_menu = QMenu()
        self._tray_menu = tray_menu

        show_act = QAction(tr("Відкрити VPT | Pad"), tray_menu)
        show_act.triggered.connect(self.show_window)
        tray_menu.addAction(show_act)

        # Перемикання профілю прямо з трею; список будується при кожному відкритті меню
        self.tray_profiles_menu = tray_menu.addMenu(tr("Профіль"))
        self.tray_profiles_menu.aboutToShow.connect(self._fill_tray_profiles_menu)
        self._fill_tray_profiles_menu()

        tray_menu.addSeparator()

        quit_act = QAction(tr("Вихід"), tray_menu)
        quit_act.triggered.connect(self.quit_app)
        tray_menu.addAction(quit_act)

        self.tray_icon.setContextMenu(tray_menu)
        if old is not None:
            old.deleteLater()

    def _fill_tray_profiles_menu(self):
        menu = self.tray_profiles_menu
        menu.clear()
        for i, prof in enumerate(self.config.get("PROFILES", [])):
            act = menu.addAction(f"{i + 1}. {prof.get('name') or tr('Профіль')}")
            act.setCheckable(True)
            act.setChecked(i == self.active_profile_idx)
            act.triggered.connect(lambda checked=False, idx=i: self.switch_profile(idx, from_hotkey=True))

    def tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def show_window(self):
        # Згорнуте на панель завдань вікно show() не розгортає — клік по значку в треї «не працював»
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()
        self.maybe_start_first_run_tour()

    def quit_app(self):
        log.info("quit requested from the tray menu / updater")
        self._remember_window_size()
        self.restore_board_standalone()
        self.tray_icon.hide()
        self.cleanup_threads()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_dynamic_layout()

        if hasattr(self, 'drag_overlay') and self.drag_overlay:
            self.drag_overlay.resize(self.centralWidget().size())

    def closeEvent(self, event):
        event.ignore()
        self._remember_window_size()
        self.hide()
        log.info("window hidden to tray (tray available: %s, icon visible: %s)",
                 QSystemTrayIcon.isSystemTrayAvailable(), self.tray_icon.isVisible())
        # Один раз пояснюємо, що програма не закрилась, а працює у фоні
        if not self.config.get("tray_hint_shown", False):
            self.config["tray_hint_shown"] = True
            self.save_config()
            try:
                self.tray_icon.showMessage(
                    tr("VPT | Pad працює у фоні"),
                    tr("Значок програми — у треї біля годинника (можливо, під стрілкою ˄). "
                    "Через нього можна відкрити вікно, змінити профіль або вийти."),
                    QSystemTrayIcon.MessageIcon.Information, 6000)
            except Exception:
                pass

    def nativeEvent(self, eventType, message):
        try:
            if eventType == b"windows_generic_MSG" or eventType == "windows_generic_MSG":
                msg = ctypes.wintypes.MSG.from_address(int(message))
                # 0x0218 = WM_POWERBROADCAST (0x0012 = PBT_APMRESUMEAUTOMATIC, 0x0007 = PBT_APMRESUMESUSPEND)
                if msg.message == 0x0218 and msg.wParam in (0x0012, 0x0007, 0x0006):
                    if hasattr(self, 'serial_thread'):
                        self.update_status("resuming")
                        self.serial_thread.force_reconnect()
        except Exception:
            pass
        return super().nativeEvent(eventType, message)
