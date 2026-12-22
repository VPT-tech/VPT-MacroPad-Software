# threads.py
import gc
import os
import json
import logging
import math
import time
import threading
import serial
import serial.tools.list_ports
import asyncio
import websockets
from PySide6.QtCore import QThread, Signal
from comtypes import CoInitialize, CoUninitialize
from pycaw.pycaw import AudioUtilities
from utils import get_app_path, get_foreground_pid, get_process_exe_name

log = logging.getLogger("vpt")

# Версія протоколу, яку запитує програма (прошивка відповідає PROTO_OK:<n>:FW=<версія>).
# v2: прошивка позначає апаратно виконані події суфіксом ":HW".
# v3 (прошивка ≥ 1.3): уся конфігурація (до 8 профілів, макроси, Smart Dial) зберігається в платі.
HOST_PROTO_VERSION = 3

# Браузер дозволяє БУДЬ-ЯКОМУ сайту відкрити WebSocket на localhost, тому сервер приймає
# лише розширення браузера та сторінки YouTube (якщо розширення підключається з content script).
WS_ALLOWED_ORIGINS = frozenset({
    "https://www.youtube.com",
    "https://youtube.com",
    "https://m.youtube.com",
    "https://music.youtube.com",
})
WS_ALLOWED_ORIGIN_PREFIXES = ("chrome-extension://", "moz-extension://")


def is_allowed_ws_origin(origin):
    """Origin відсутній лише у не-браузерних клієнтів (локальні програми), їх дозволяємо."""
    if origin is None:
        return True
    o = str(origin).strip().lower().rstrip("/")
    if not o or o == "null":
        return False
    return o in WS_ALLOWED_ORIGINS or o.startswith(WS_ALLOWED_ORIGIN_PREFIXES)


def _ws_request_origin(websocket):
    """Origin з рукостискання (підтримка старого і нового API бібліотеки websockets)."""
    req = getattr(websocket, "request", None)
    headers = getattr(req, "headers", None) if req is not None else None
    if headers is None:
        headers = getattr(websocket, "request_headers", None)
    if headers is None:
        return None
    try:
        return headers.get("Origin")
    except Exception:
        return None


def sanitize_yt_feedback(msg):
    """Відповідь розширення -> словник лише з очікуваними полями й типами.
    Дані приходять з браузера, тому нічому не довіряємо: обрізаємо рядки, перевіряємо числа."""
    def _s(key, limit):
        v = msg.get(key)
        return v[:limit] if isinstance(v, str) else ""

    def _f(key, lo, hi, default=0.0):
        v = msg.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return default
        v = float(v)
        if not math.isfinite(v):
            return default
        return max(lo, min(hi, v))

    return {
        "cmd": _s("cmd", 24),
        "ok": msg.get("ok") is True,
        "err": _s("err", 24),
        "note": _s("note", 24),
        "site": _s("site", 12),
        "title": " ".join(_s("title", 200).split())[:120],
        "paused": msg.get("paused") is True,
        "muted": msg.get("muted") is True,
        "live": msg.get("live") is True,
        "time": _f("time", 0.0, 1e7),
        "dur": _f("dur", 0.0, 1e7),
        "vol": _f("vol", 0.0, 100.0),
        "rate": _f("rate", 0.0, 16.0, 1.0),
    }


class WebSocketServerThread(QThread):
    """Локальний WebSocket-сервер для розширення браузера (керування YouTube).

    Програма -> розширення: текстові команди (YT_PLAYPAUSE, YT_FWD:10, YT_VOL:-5 ...).
    Розширення -> програма: JSON {"t": "hello"|"ping"|"active"|"result", ...}.
    Якщо розширення стоїть у кількох браузерах, команду отримує лише один з них —
    той, де YouTube був активний останнім; якщо там немає відео, пробуємо наступний.
    """
    yt_feedback = Signal(dict)

    RETRY_WINDOW_SEC = 1.5
    MAX_MESSAGE_BYTES = 8192

    def __init__(self, host="localhost", port=8765):
        super().__init__()
        self.host = host
        self.port = port
        self.clients = set()
        self.loop = None
        self.server = None
        self.is_running = True
        self.rejected_origins = []
        self.client_versions = {}      # websocket -> версія розширення ("" для старого)
        self._conn_order = []          # клієнти в порядку підключення
        self._preferred = None         # браузер, де YouTube був активний останнім
        self._last_cmd = None          # (команда, час, {клієнти, яким уже надсилали})

    @property
    def has_clients(self):
        return bool(self.clients)

    async def start_server(self):
        self.loop = asyncio.get_running_loop()
        try:
            async with websockets.serve(self.handler, self.host, self.port,
                                        max_size=self.MAX_MESSAGE_BYTES) as server:
                self.server = server
                while self.is_running:
                    await asyncio.sleep(0.2)
        except OSError as e:
            # Порт зайнятий (інша копія програми чи стороння) — без цього запису YouTube «мовчки» не працював
            log.warning("YouTube extension server not started on port %s: %s", self.port, e)
        except Exception:
            log.warning("YouTube extension server stopped", exc_info=True)

    def run(self):
        try:
            asyncio.run(self.start_server())
        except Exception:
            pass

    async def handler(self, websocket, *args):
        origin = _ws_request_origin(websocket)
        if not is_allowed_ws_origin(origin):
            self.rejected_origins.append(origin)
            try:
                await websocket.close(code=1008, reason="origin not allowed")
            except Exception:
                pass
            return
        self.clients.add(websocket)
        self.client_versions[websocket] = ""
        self._conn_order.append(websocket)
        try:
            async for raw in websocket:
                try:
                    await self._on_message(websocket, raw)
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self.clients.discard(websocket)
            self.client_versions.pop(websocket, None)
            if websocket in self._conn_order:
                self._conn_order.remove(websocket)
            if self._preferred is websocket:
                self._preferred = None

    async def _on_message(self, websocket, raw):
        if not isinstance(raw, str):
            return
        try:
            msg = json.loads(raw)
        except ValueError:
            return
        if not isinstance(msg, dict):
            return
        kind = msg.get("t")
        if kind == "hello":
            v = msg.get("v")
            self.client_versions[websocket] = v[:16] if isinstance(v, str) else "?"
        elif kind == "active":
            # У цьому браузері щойно заграло відео YouTube — він стає ціллю команд
            self._preferred = websocket
        elif kind == "result":
            fb = sanitize_yt_feedback(msg)
            if fb["ok"]:
                self._preferred = websocket
            elif fb["err"] in ("no_tab", "no_video") and await self._retry_on_other_client(websocket):
                return   # спитали інший браузер — чекаємо його відповідь
            self.yt_feedback.emit(fb)

    async def _retry_on_other_client(self, failed_ws):
        last = self._last_cmd
        if not last or (time.monotonic() - last[1]) > self.RETRY_WINDOW_SEC:
            return False
        cmd, _, tried = last
        tried.add(failed_ws)
        for ws in reversed(self._conn_order):
            if ws not in tried:
                tried.add(ws)
                try:
                    await ws.send(cmd)
                    return True
                except Exception:
                    continue
        return False

    def send_command(self, cmd):
        """Надсилає команду розширенню. Повертає False, якщо жодне розширення не підключене."""
        loop = self.loop
        if not loop or not self.clients or not loop.is_running():
            return False

        async def _send():
            target = self._preferred if self._preferred in self.clients else None
            if target is None:
                # Нових розширень, що повідомили про активність, немає. Старе розширення (без версії)
                # не відповідає на команди, тож надсилаємо всім, як раніше.
                modern = [ws for ws in self._conn_order if self.client_versions.get(ws)]
                targets = modern[-1:] if modern else list(self.clients)
            else:
                targets = [target]
            self._last_cmd = (cmd, time.monotonic(), set(targets))
            for ws in targets:
                try:
                    await ws.send(cmd)
                except Exception:
                    pass
        try:
            asyncio.run_coroutine_threadsafe(_send(), loop)
        except RuntimeError:
            return False
        return True

    def stop(self):
        self.is_running = False


class AudioScannerThread(QThread):
    apps_found = Signal(list)

    def run(self):
        apps_pids = {
            "discord.exe": None,
            "spotify.exe": None,
            "chrome.exe": None,
            "telegram.exe": None,
            "obs64.exe": None
        }
        try:
            CoInitialize()
            sessions = AudioUtilities.GetAllSessions()
            for s in sessions:
                try:
                    if s.Process and s.Process.name():
                        name = s.Process.name().lower()
                        apps_pids[name] = s.Process.pid
                except Exception:
                    pass
            # COM-об'єкти мають бути звільнені ДО CoUninitialize, інакше Release()
            # викличеться вже на деініціалізованому COM і процес може впасти.
            s = None
            sessions = None
            gc.collect()
        except Exception:
            pass
        finally:
            try: CoUninitialize()
            except Exception: pass

        results = []
        for app in sorted(apps_pids.keys()):
            results.append({"app": app, "path": get_app_path(app, apps_pids[app])})

        self.apps_found.emit(results)


class SerialThread(QThread):
    # (рядок події, версія протоколу, на якій її отримано)
    macro_signal = Signal(str, int)
    # стан зв'язку: "connected" | "disconnected" | "busy" (порт плати зайняла інша програма)
    status_signal = Signal(str)
    # (підключено, версія протоколу, версія прошивки, причина останнього ресету плати: "" | "WDT",
    #  можливості плати v3: {"P": профілів у пам'яті, "M": байт макросів, "C": активний профіль})
    link_signal = Signal(bool, int, str, str, object)

    # Службові відповіді прошивки, які не є подіями кнопок
    _CONTROL_PREFIXES = ("PONG_VPT_MACROPAD", "EEPROM_SAVED", "CFG_SAVED", "PROTO_OK:")

    # Скільки чекати на байти з порту за один прохід: дані приходять одразу (без опитування
    # кожні 5 мс), а черга команд на плату перевіряється не рідше ніж раз на 20 мс
    READ_TIMEOUT = 0.02
    # Чужий RP2040 (не відповів на PING) — не «пінгуємо» його щоразу
    FOREIGN_RETRY_SEC = 10.0

    def __init__(self):
        super().__init__()
        self.cmd_queue = []
        self.queue_lock = threading.Lock()
        self.is_running = True
        self._force_reconnect = False
        self._connected = False
        self.proto = 1
        self.fw_version = ""
        self.reset_reason = ""
        self.caps = {}
        self._skip_until = {}

    @property
    def is_connected(self):
        return self._connected

    def send_command(self, cmd):
        self.send_commands([cmd])

    def send_commands(self, cmds):
        # Поки плата відключена, команди не накопичуються: після підключення
        # програма все одно робить повну синхронізацію. Раніше черга росла без меж
        # (кожне автоперемикання профілю додавало ~45 команд) і потім вивантажувалась на плату.
        if not cmds or not self._connected:
            return
        with self.queue_lock:
            self.cmd_queue.extend(cmds)

    def clear_queue(self):
        with self.queue_lock:
            self.cmd_queue.clear()

    def force_reconnect(self):
        """Примусово скидає COM-з'єднання (викликається після виходу ПК зі сну/гібернації)."""
        self._force_reconnect = True

    def stop(self):
        self.is_running = False

    def _set_disconnected(self, conn):
        if conn:
            try: conn.close()
            except Exception: pass
        was = self._connected
        self._connected = False
        self.clear_queue()
        if was:
            self.link_signal.emit(False, self.proto, self.fw_version, "", {})

    @staticmethod
    def _readline(conn):
        return conn.readline(256).decode('utf-8', errors='ignore').strip()

    def _handshake(self, port_device):
        """Відкриває порт і перевіряє, що це саме VPT MacroPad.
        Повертає (conn, proto, fw, reset_reason, caps, early_lines)."""
        # write_timeout з запасом: повна конфігурація плати (v3) — кілька КБ за раз
        temp_conn = serial.Serial(port_device, 115200, timeout=0.35, write_timeout=2.0)
        try:
            temp_conn.dtr = False
            temp_conn.rts = False
            time.sleep(0.05)
            temp_conn.dtr = True
            temp_conn.rts = True
            time.sleep(0.08)

            temp_conn.reset_input_buffer()
            temp_conn.reset_output_buffer()
            temp_conn.write(b"PING_VPT_MACROPAD\n")
            temp_conn.flush()

            # Читаємо кілька рядків на випадок, якщо в буфері була подія кнопки
            found_pong = False
            deadline = time.time() + 0.45
            while time.time() < deadline:
                line = self._readline(temp_conn)
                if line == "PONG_VPT_MACROPAD_V1":
                    found_pong = True
                    break
                if not line:
                    break
            if not found_pong:
                temp_conn.close()
                return None, 1, "", "", {}, []

            # Узгодження версії протоколу. Стара прошивка мовчки ігнорує PROTO:x → лишаємось на v1.
            proto, fw, rst, caps, early = 1, "", "", {}, []
            temp_conn.write(f"PROTO:{HOST_PROTO_VERSION}\n".encode())
            temp_conn.flush()
            deadline = time.time() + 0.4
            while time.time() < deadline:
                line = self._readline(temp_conn)
                if not line:
                    break
                if line.startswith("PROTO_OK:"):
                    parts = line.split(":")
                    try:
                        proto = max(1, min(HOST_PROTO_VERSION, int(parts[1])))
                    except (IndexError, ValueError):
                        proto = 1
                    for p in parts[2:]:
                        if p.startswith("FW="):
                            fw = p[3:]
                        elif p.startswith("RST="):
                            rst = p[4:]
                        elif len(p) > 2 and p[1] == "=" and p[0] in "PMC":
                            try:
                                caps[p[0]] = int(p[2:])
                            except ValueError:
                                pass
                    break
                if not line.startswith(self._CONTROL_PREFIXES):
                    early.append(line)
            return temp_conn, proto, fw, rst, caps, early
        except Exception:
            try: temp_conn.close()
            except Exception: pass
            raise

    def run(self):
        conn = None
        last_rx_or_ping = 0.0
        awaiting_pong = False
        ping_sent_at = 0.0
        rx = b""

        while self.is_running:
            if self._force_reconnect and conn:
                self._force_reconnect = False
                self._set_disconnected(conn)
                conn = None
                time.sleep(0.5)

            if not conn or not conn.is_open:
                if conn is not None:
                    self._set_disconnected(conn)
                    conn = None
                self._force_reconnect = False
                ports = list(serial.tools.list_ports.comports())
                # Спершу порти з нашою назвою продукту, потім інші RP2040
                ports.sort(key=lambda p: 0 if (p.product and "VPT MacroPad" in p.product) else 1)
                busy = False
                for port in ports:
                    is_vpt = bool(port.product and "VPT MacroPad" in port.product)
                    is_rp2040 = (port.vid == 0x2E8A)
                    if not (is_vpt or is_rp2040):
                        continue
                    if not is_vpt and time.monotonic() < self._skip_until.get(port.device, 0.0):
                        continue
                    try:
                        c, proto, fw, rst, caps, early = self._handshake(port.device)
                    except Exception as e:
                        if "PermissionError" in repr(e) or "Access is denied" in str(e):
                            busy = True
                        continue
                    if c is None:
                        self._skip_until[port.device] = time.monotonic() + self.FOREIGN_RETRY_SEC
                        continue
                    conn = c
                    conn.timeout = self.READ_TIMEOUT
                    rx = b""
                    self.proto = proto
                    self.fw_version = fw
                    self.reset_reason = rst
                    self.caps = dict(caps)
                    last_rx_or_ping = time.time()
                    awaiting_pong = False
                    self.clear_queue()
                    self._connected = True
                    self.link_signal.emit(True, proto, fw, rst, dict(caps))
                    self.status_signal.emit("connected")
                    for line in early:
                        self.macro_signal.emit(line, proto)
                    break

                if not conn:
                    self.status_signal.emit("busy" if busy else "disconnected")
                    for _ in range(15):
                        if not self.is_running or self._force_reconnect:
                            break
                        time.sleep(0.1)
                    continue

            # Пакетне вивантаження черги команд
            with self.queue_lock:
                pending_cmds = list(self.cmd_queue)
                self.cmd_queue.clear()

            if pending_cmds:
                try:
                    payload = "".join(f"{c}\n" for c in pending_cmds).encode('utf-8')
                    conn.write(payload)
                    conn.flush()
                except Exception:
                    self._set_disconnected(conn)
                    conn = None
                    continue

            # Watchdog перевірки живого порту після гібернації / сну
            now = time.time()
            if not awaiting_pong and (now - last_rx_or_ping) > 2.5:
                try:
                    conn.write(b"PING_VPT_MACROPAD\n")
                    conn.flush()
                    awaiting_pong = True
                    ping_sent_at = now
                except Exception:
                    self._set_disconnected(conn)
                    conn = None
                    continue
            elif awaiting_pong and (now - ping_sent_at) > 1.2:
                # Плата не відповіла на PING (зомбі-порт після гібернації) — перепідключаємось
                self._set_disconnected(conn)
                conn = None
                awaiting_pong = False
                continue

            try:
                data = conn.read(max(1, conn.in_waiting))     # чекає на дані до READ_TIMEOUT
                if data:
                    last_rx_or_ping = time.time()
                    awaiting_pong = False
                    rx += data
                    while b"\n" in rx:
                        line, rx = rx.split(b"\n", 1)
                        msg = line.decode('utf-8', errors='ignore').strip()
                        if msg and not msg.startswith(self._CONTROL_PREFIXES):
                            self.macro_signal.emit(msg, self.proto)
                    if len(rx) > 1024:
                        rx = b""        # сміття без кінця рядка — не накопичуємо
            except Exception:
                self._set_disconnected(conn)
                conn = None
                awaiting_pong = False
                time.sleep(0.5)

        if conn:
            # Останні команди (напр. повернення плати до профілю "без програми" перед виходом)
            # мають дійти до плати, навіть якщо потік зупинили одразу після них
            with self.queue_lock:
                pending_cmds = list(self.cmd_queue)
                self.cmd_queue.clear()
            if pending_cmds:
                try:
                    conn.write("".join(f"{c}\n" for c in pending_cmds).encode('utf-8'))
                    conn.flush()
                except Exception:
                    pass
            try: conn.close()
            except Exception: pass
        self._connected = False


class MutePollerThread(QThread):
    states_updated = Signal(dict, dict, dict, dict)

    # Як часто перевідкривати аудіо-ендпоінти (зміна пристрою за замовчуванням,
    # підключення навушників тощо). Раніше вони перевідкривались лише після помилки.
    ENDPOINT_REFRESH_SEC = 3.0

    def __init__(self):
        super().__init__()
        self.is_running = True
        # Чи є в профілях дії мікшера (гучність / мут окремої програми). Без них перебирати
        # аудіосесії всіх програм щосекунди немає сенсу — це найдорожча частина опитування.
        self.apps_needed = True
        self._pid_names = {}

    def stop(self):
        self.is_running = False

    def _session_exe(self, session):
        """Ім'я .exe аудіосесії; ім'я процесу запам'ятовується (раніше — відкривали процес щосекунди)."""
        pid = session.ProcessId
        if not pid:
            return ""
        if pid not in self._pid_names:
            self._pid_names[pid] = session.Process.name().lower() if session.Process else ""
        return self._pid_names[pid]

    @staticmethod
    def _open_endpoint(enumerator, flow, role, iface, clsctx):
        """Інтерфейс гучності пристрою за замовчуванням.
        Лише QueryInterface, а не ctypes.cast: cast створює другий Python-об'єкт на той самий
        COM-вказівник без AddRef, і при збиранні сміття Release() викликався двічі — об'єкт
        звільнявся передчасно, а програма згодом падала з access violation (FATAL_CRASH.txt)."""
        try:
            d = enumerator.GetDefaultAudioEndpoint(flow, role)
            i = d.Activate(iface._iid_, clsctx, None)
            return i.QueryInterface(iface)
        except Exception:
            return None

    def run(self):
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import EDataFlow, ERole, IAudioEndpointVolume

        CoInitialize()
        vc = None
        vc_mic = None
        last_refresh = 0.0
        last_emitted = None
        last_emit_time = 0.0
        try:
            while self.is_running:
                sys_mute = {"sys": False, "mic": False}
                sys_vol = {"sys": 0.0, "mic": 0.0}
                apps_mute = {}
                apps_vol = {}
                try:
                    now = time.time()
                    if vc is None or vc_mic is None or (now - last_refresh) > self.ENDPOINT_REFRESH_SEC:
                        vc = vc_mic = None
                        e = AudioUtilities.GetDeviceEnumerator()
                        vc = self._open_endpoint(e, EDataFlow.eRender.value, ERole.eMultimedia.value, IAudioEndpointVolume, CLSCTX_ALL)
                        vc_mic = self._open_endpoint(e, EDataFlow.eCapture.value, ERole.eMultimedia.value, IAudioEndpointVolume, CLSCTX_ALL)
                        e = None
                        last_refresh = now

                    if vc is not None:
                        sys_mute["sys"] = (vc.GetMute() != 0)
                        sys_vol["sys"] = round(vc.GetMasterVolumeLevelScalar(), 3)
                    if vc_mic is not None:
                        sys_mute["mic"] = (vc_mic.GetMute() != 0)
                        sys_vol["mic"] = round(vc_mic.GetMasterVolumeLevelScalar(), 3)

                    if self.apps_needed:
                        s = None
                        sessions = AudioUtilities.GetAllSessions()
                        pids = set()
                        for s in sessions:
                            try:
                                name = self._session_exe(s)
                                pids.add(s.ProcessId)
                                if name:
                                    apps_mute[name] = (s.SimpleAudioVolume.GetMute() != 0)
                                    apps_vol[name] = round(s.SimpleAudioVolume.GetMasterVolume(), 3)
                            except Exception:
                                pass
                        for pid in [p for p in self._pid_names if p not in pids]:
                            del self._pid_names[pid]       # процес завершився — PID може дістатись іншому
                        s = None
                        sessions = None

                except Exception:
                    vc = None
                    vc_mic = None

                snapshot = (sys_mute, apps_mute, sys_vol, apps_vol)
                # Оновлюємо UI, коли щось змінилось (і не рідше ніж раз на 2 с —
                # щоб скоригувати локально "передбачену" гучність після обертання енкодера)
                now = time.time()
                if snapshot != last_emitted or (now - last_emit_time) > 2.0:
                    last_emitted = snapshot
                    last_emit_time = now
                    self.states_updated.emit(sys_mute, apps_mute, sys_vol, apps_vol)

                for _ in range(10):
                    if not self.is_running: break
                    time.sleep(0.1)
        finally:
            vc = None
            vc_mic = None
            gc.collect()
            try: CoUninitialize()
            except Exception: pass


class ActiveWindowThread(QThread):
    app_changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.is_running = True

    def stop(self):
        self.is_running = False

    def run(self):
        own_pid = os.getpid()
        last_app, last_pid = "", 0

        while self.is_running:
            try:
                pid = get_foreground_pid()
                # Власне вікно налаштувань ігноруємо: інакше при відкритті програми
                # з Photoshop профіль одразу "відкочувався" на базовий.
                # Процес відкриваємо лише коли змінилось активне вікно, а не двічі на секунду.
                if pid and pid != own_pid and pid != last_pid:
                    exe = get_process_exe_name(pid)
                    last_pid = pid
                    if exe and exe != last_app:
                        last_app = exe
                        self.app_changed.emit(exe)
            except Exception:
                pass
            for _ in range(5):
                if not self.is_running: break
                time.sleep(0.1)
