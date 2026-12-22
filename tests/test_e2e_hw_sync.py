"""Наскрізний тест HW <-> SW: справжні MacroPadPro + SerialThread + ActionExecutor,
підключені до прошивки, зібраної під хост (tests/firmware_sim/fw_stdio*), яка працює
окремим процесом у реальному часі. Перевіряє рукостискання, повну/диференційну
синхронізацію, відсутність дублювання дій, роботу без програми і реакцію на зникнення плати.
Поточна прошивка (1.3, протокол v3) і старі прошивки 1.2 (v2) та 1.0 (v1) у платах,
які ще не оновили."""
import copy
import os
import queue
import shutil
import subprocess
import threading
import time

import pytest
import serial

import action_executor as ae
import threads as th
from board_sync import profile_to_board_hex
from conftest import ROOT

SIM_DIR = os.path.join(ROOT, "tests", "firmware_sim")
SIM_BINS = {
    "current": "fw_stdio",          # прошивка з firmware/ (1.3, протокол v3)
    "v12": "fw_stdio_v12",          # прошивка 1.2 (один профіль у пам'яті, протокол v2)
    "legacy": "fw_stdio_legacy",    # прошивка v1.0, як у ще не оновлених платах (протокол v1)
}

# Піни з прошивки
PIN_BTN1, PIN_BTN2, PIN_BTN5, PIN_BTN9 = 20, 22, 27, 14
PIN_ENC2_SW, PIN_ENC3_SW = 6, 9

ENC_TARGETS = {f"ENC_{i}_{d}" for i in (1, 2, 3) for d in "LR"}


def board_state(rx):
    """Відтворює стан плати з прийнятих нею команд: (пам'ять, вміст флешу)."""
    ram, saved = {}, None
    for line in rx:
        if line.startswith("SET_KEY:"):
            parts = line[len("SET_KEY:"):].split(":")
            if parts[0] in ENC_TARGETS:
                ram[parts[0]] = ":".join(parts[1:])
            else:
                ram[f"{parts[0]}:{parts[1]}"] = ":".join(parts[2:])
        elif line == "SAVE_EEPROM":
            saved = dict(ram)
        elif line == "LOAD_EEPROM" and saved is not None:
            ram = dict(saved)
    return ram, saved


def board_v3_state(rx):
    """Відтворює пам'ять плати v3 з прийнятих команд: (оперативна, збережена у флеш)."""
    ram = {"count": None, "profiles": {}, "macros": {}, "active": None}
    saved = None
    for line in rx:
        if line.startswith("CFG_COUNT:"):
            ram["count"] = int(line.split(":")[1])
        elif line.startswith("CFG_PROFILE:"):
            _, i, h = line.split(":")
            ram["profiles"][int(i)] = h
        elif line == "CFG_MACROS_BEGIN":
            ram["macros"] = {}
        elif line.startswith("CFG_MACRO:"):
            parts = line.split(":")
            ram["macros"][int(parts[1])] = parts[2:]
        elif line.startswith("CFG_ACTIVE:"):
            ram["active"] = tuple(int(x) for x in line.split(":")[1:])
        elif line == "CFG_SAVE":
            saved = copy.deepcopy(ram)
    return ram, saved


class SimSerial:
    """pyserial-подібний порт поверх stdin/stdout процесу-симулятора прошивки."""

    def __init__(self, proc):
        self.proc = proc
        self.lines = queue.Queue()
        self.hid = []
        self.rx = []
        self.out = []      # усе, що плата надіслала програмі
        self._eof = False
        self._closed = False
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        for raw in iter(self.proc.stdout.readline, b""):
            s = raw.decode("utf-8", errors="ignore").rstrip("\r\n")
            if s.startswith("@HID "):
                self.hid.append(s[5:])
            elif s.startswith("@RX "):
                self.rx.append(s[4:])
            else:
                self.out.append(s)
                self.lines.put(raw)
        self._eof = True

    @property
    def is_open(self):
        return not self._closed and not self._eof

    def _ctl(self, line):
        self.write((line + "\n").encode())

    @property
    def dtr(self):
        return True

    @dtr.setter
    def dtr(self, v):
        self._ctl(f"#dtr {int(bool(v))}")

    @property
    def rts(self):
        return True

    @rts.setter
    def rts(self, v):
        pass

    def write(self, data):
        if not self.is_open:
            raise serial.SerialException("device gone")
        try:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError, OSError) as e:
            raise serial.SerialException(str(e))
        return len(data)

    def flush(self):
        pass

    def reset_input_buffer(self):
        while not self.lines.empty():
            self.lines.get_nowait()

    def reset_output_buffer(self):
        pass

    @property
    def in_waiting(self):
        if self._eof and self.lines.empty():
            raise serial.SerialException("device gone")
        return self.lines.qsize()

    def readline(self, size=-1):
        try:
            return self.lines.get(timeout=0.35)
        except queue.Empty:
            if self._eof:
                raise serial.SerialException("device gone")
            return b""

    timeout = 0.35

    def read(self, size=1):
        """Як pyserial: чекає на перші байти до timeout, далі віддає, що є."""
        try:
            return self.lines.get(timeout=self.timeout)
        except queue.Empty:
            if self._eof:
                raise serial.SerialException("device gone")
            return b""

    def close(self):
        self._closed = True

    def reopen(self):
        """serial.Serial(...) ще раз — той самий кабель (плата не перезавантажується)."""
        self._closed = False
        return self


class FakePort:
    device = "SIM0"
    product = "VPT MacroPad"
    vid = 0x2E8A


def wait_until(qapp, cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    qapp.processEvents()
    return cond()


def pump(qapp, ms):
    wait_until(qapp, lambda: False, ms / 1000.0)


def _build_sim(kind):
    if shutil.which(os.environ.get("CXX", "g++")) is None or shutil.which("make") is None:
        pytest.skip("немає C++ компілятора/make для збірки симулятора прошивки")
    target = SIM_BINS[kind]
    subprocess.run(["make", "-s", "-C", SIM_DIR, target], check=True)
    return os.path.join(SIM_DIR, target)


@pytest.fixture(params=["v12", "legacy"])
def old_firmware(request):
    return request.param, _build_sim(request.param)


def _start_app(monkeypatch, sim_bin):
    """Запускає симулятор плати і справжнє вікно програми; дії ПК записуються в injected."""
    proc = subprocess.Popen([sim_bin], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    sim = SimSerial(proc)
    monkeypatch.setattr(th.serial, "Serial", lambda *a, **k: sim.reopen())
    monkeypatch.setattr(th.serial.tools.list_ports, "comports", lambda: [FakePort()])

    import updater
    monkeypatch.setattr(updater, "get_latest_release_data", lambda: {})
    injected = []
    lock = threading.Lock()

    def rec(name):
        def _f(*args):
            with lock:
                injected.append((name,) + args)
        return _f

    for fn in ("win_hotkey", "win_hotkey_down", "win_hotkey_up", "win_key_event", "send_unicode_text"):
        monkeypatch.setattr(ae, fn, rec(fn))

    import main_window
    w = main_window.MacroPadPro()
    w.executor._toggle_mic_mute = lambda: injected.append(("mic_mute",))
    return proc, sim, w, injected


def tap(qapp, sim, pin, hold_ms=60):
    sim._ctl(f"#press {pin}")
    pump(qapp, hold_ms)
    sim._ctl(f"#release {pin}")


def test_e2e_old_firmware_sync_and_no_double_execution(qapp, monkeypatch, old_firmware, fresh_config):
    fw_kind, sim_bin = old_firmware
    proc, sim, w, injected = _start_app(monkeypatch, sim_bin)
    try:
        # 1. Рукостискання: прошивка 1.2 — протокол v2; стара прошивка -> v1
        assert wait_until(qapp, lambda: w.device_connected, 6.0), "плата не підключилась"
        n_set = lambda: sum(1 for r in sim.rx if r.startswith("SET_KEY:"))
        if fw_kind == "v12":
            assert (w.hw_proto, w.fw_version) == (2, "1.2.0")
        else:
            assert (w.hw_proto, w.fw_version) == (1, "")

        # 2. Після підключення: у флеш плати записано профіль "без програми", а в пам'ять — активний
        assert wait_until(qapp, lambda: "SAVE_EEPROM" in sim.rx and board_state(sim.rx)[0] == w.compute_hw_specs()), sim.rx
        ram, saved = board_state(sim.rx)
        assert len(ram) == 42                                   # 12 кнопок x 3 слоти + 3 енкодери x 2
        assert saved == w.compute_standalone_specs()
        assert ram["BTN_1:TAP"] == "HID_MEDIA:3"                # Медіа: BTN_1 = попередній трек
        assert ram["BTN_5:TAP"] == "SERIAL"                     # мут мікрофона — лише через програму
        assert saved["BTN_5:TAP"] == "NONE"                     # ...тому без програми кнопка порожня
        assert saved["ENC_3_SW:TAP"] == "HID_MEDIA:4"           # а мут звуку плата вміє сама
        assert ram["ENC_3_SW:TAP"] == "SERIAL"                  # (з програмою — ще й утримання = профіль)

        # 3. Апаратна кнопка: виконує плата, ПК не дублює
        sim._ctl(f"#press {PIN_BTN1}"); pump(qapp, 80); sim._ctl(f"#release {PIN_BTN1}")
        assert wait_until(qapp, lambda: "+c182" in sim.hid)
        pump(qapp, 150)
        assert injected == []

        # 4. Кнопка, якій потрібна програма: виконує ПК, плата не шле HID
        hid_before = len(sim.hid)
        sim._ctl(f"#press {PIN_BTN5}"); pump(qapp, 80); sim._ctl(f"#release {PIN_BTN5}")
        assert wait_until(qapp, lambda: ("mic_mute",) in injected)
        assert len(sim.hid) == hid_before

        # 5. Автоперемикання профілю: лише змінені рядки і без запису у флеш
        saves = sim.rx.count("SAVE_EEPROM")
        before = n_set()
        w.switch_profile(2, persist=False)  # Офіс і браузер
        assert wait_until(qapp, lambda: board_state(sim.rx)[0] == w.compute_hw_specs())
        pump(qapp, 100)
        assert 0 < n_set() - before < 42
        assert sim.rx.count("SAVE_EEPROM") == saves

        # 6. Tap/Hold на платі: ENC_2_SW натискання = нова вкладка (Ctrl+T)
        injected.clear()
        sim._ctl(f"#press {PIN_ENC2_SW}"); pump(qapp, 60); sim._ctl(f"#release {PIN_ENC2_SW}")
        assert wait_until(qapp, lambda: "+116" in sim.hid and "+128" in sim.hid)
        pump(qapp, 100)
        assert injected == []

        # 7. Енкодер: ENC_2 праворуч = наступна вкладка (Ctrl+Tab)
        sim._ctl("#enc 1 1")
        assert wait_until(qapp, lambda: "+179" in sim.hid)
        pump(qapp, 100)
        assert injected == []

        # 8. Інший профіль "без програми" (NumPad): записується у флеш, активний лишається
        w.set_standalone_profile(1)
        assert wait_until(qapp, lambda: sim.rx.count("SAVE_EEPROM") == saves + 1
                          and board_state(sim.rx)[0] == w.compute_hw_specs())
        ram, saved = board_state(sim.rx)
        assert saved == w.compute_standalone_specs()
        assert saved["BTN_1:TAP"] == "HID_KEY:0:231"           # num 7
        assert ram["BTN_1:TAP"] == "HID_KEY:1:99"              # активний профіль: Ctrl+C

        # 9. Вихід з програми: плата переходить на профіль "без програми", як після перепідключення
        w.restore_board_standalone()
        assert wait_until(qapp, lambda: board_state(sim.rx)[0] == w.compute_standalone_specs())
        hid_before = len(sim.hid)
        sim._ctl(f"#press {PIN_BTN1}"); pump(qapp, 80); sim._ctl(f"#release {PIN_BTN1}")
        assert wait_until(qapp, lambda: "+231" in sim.hid[hid_before:])

        # 10. Плата зникла — програма це бачить
        proc.stdin.close()
        proc.wait(timeout=3)
        assert wait_until(qapp, lambda: not w.device_connected, 4.0)
    finally:
        w.cleanup_threads()
        if proc.poll() is None:
            proc.kill()


PIN_ENC1_SW = 2


def test_e2e_board_memory_v3(qapp, monkeypatch, fresh_config):
    """Прошивка 1.3: усі профілі, макроси і Smart Dial — у пам'яті плати; без програми
    макропад працює так само, як налаштовано в програмі."""
    proc, sim, w, injected = _start_app(monkeypatch, _build_sim("current"))
    try:
        # 1. Рукостискання v3: плата повідомляє місткість пам'яті і свій активний профіль
        assert wait_until(qapp, lambda: w.device_connected, 6.0), "плата не підключилась"
        assert (w.hw_proto, w.fw_version) == (3, "1.3.0")
        assert w.board_caps == {"P": 8, "M": 1600, "C": 0}

        # 2. Усі профілі записано у флеш плати
        expected = [profile_to_board_hex(p) for p in w.config["PROFILES"]]
        assert wait_until(qapp, lambda: "CFG_SAVE" in sim.rx and "ENC_MODE:2:0" in sim.rx), sim.rx
        _, saved = board_v3_state(sim.rx)
        assert saved["count"] == 3 and [saved["profiles"][i] for i in range(3)] == expected
        assert saved["active"] == (0, 0)
        assert "PROFILE:0:0" in sim.rx
        assert not any(r.startswith("SET_KEY:") for r in sim.rx)

        # 3. Апаратна кнопка: виконує плата, ПК не дублює
        tap(qapp, sim, PIN_BTN1, 80)
        assert wait_until(qapp, lambda: "+c182" in sim.hid)
        pump(qapp, 150)
        assert injected == []

        # 4. Кнопка, якій потрібен ПК (мут мікрофона): виконує програма, плата не шле HID
        hid_before = len(sim.hid)
        tap(qapp, sim, PIN_BTN5, 80)
        assert wait_until(qapp, lambda: ("mic_mute",) in injected)
        assert len(sim.hid) == hid_before

        # 5. Макрос на кнопці: потрапляє в бібліотеку плати; поки програма працює — виконує вона
        w.config["MACROS"]["Виділити і x"] = {"mode": "One Shot", "events": [
            {"type": "hotkey", "val": "ctrl+a"}, {"type": "delay", "val": 20, "unit": "мс"},
            {"type": "tap", "val": "x"}]}
        n_rx = len(sim.rx)
        w.set_action("BTN_2", "MACRO:Виділити і x", "tap")
        assert wait_until(qapp, lambda: "CFG_SAVE" in sim.rx[n_rx:])
        new = [r for r in sim.rx[n_rx:] if r.startswith("CFG_")]
        assert [r.split(":")[0] for r in new] == ["CFG_MACROS_BEGIN", "CFG_MACRO", "CFG_PROFILE", "CFG_SAVE"]
        assert new[2].startswith("CFG_PROFILE:0:")             # лише змінений профіль
        injected.clear()
        hid_before = len(sim.hid)
        tap(qapp, sim, PIN_BTN2, 80)
        assert wait_until(qapp, lambda: ("win_key_event", "x", "tap") in injected)
        pump(qapp, 100)
        assert len(sim.hid) == hid_before

        # 6. Перемикання профілю вручну: плата перемикається, стартовий профіль — у флеш
        n_rx = len(sim.rx)
        w.switch_profile(1)    # NumPad
        assert wait_until(qapp, lambda: "PROFILE:1:0" in sim.rx[n_rx:] and "CFG_SAVE" in sim.rx[n_rx:])
        assert "CFG_ACTIVE:1:0" in sim.rx[n_rx:]
        assert not any(r.startswith("CFG_PROFILE") for r in sim.rx[n_rx:])
        injected.clear()
        tap(qapp, sim, PIN_BTN1)
        assert wait_until(qapp, lambda: "+231" in sim.hid)       # Num 7 — плата
        pump(qapp, 100)
        assert injected == []
        # автоперемикання (за активною програмою) флеш не чіпає
        n_rx = len(sim.rx)
        w.switch_profile(2, persist=False)
        assert wait_until(qapp, lambda: "PROFILE:2:0" in sim.rx[n_rx:])
        pump(qapp, 100)
        assert "CFG_SAVE" not in sim.rx[n_rx:]

        # 7. Новий профіль зі Smart Dial (гучність -> прокрутка) і переходом на профіль 1
        w.add_profile()
        assert w.active_profile_idx == 3
        w.add_enc_smart_mode("ENC_1", "ENC:VOL")
        w.add_enc_smart_mode("ENC_1", "ENC:SCROLL")
        w.set_action("BTN_9", "SYS:PROFILE_GOTO:0", "tap")
        want = profile_to_board_hex(w.config["PROFILES"][3], w.compute_board_image()["macro_ids"])
        assert wait_until(qapp, lambda: board_v3_state(sim.rx)[1]["count"] == 4
                          and board_v3_state(sim.rx)[1]["profiles"].get(3) == want)
        assert "PROFILE:3:0" in sim.rx
        n_hid = len(sim.hid)
        sim._ctl("#enc 0 1")
        assert wait_until(qapp, lambda: "+c233" in sim.hid[n_hid:])      # гучність + (плата)
        tap(qapp, sim, PIN_ENC1_SW, hold_ms=450)                         # режим крутилки — утриманням (програма)
        assert wait_until(qapp, lambda: "ENC_MODE:0:1" in sim.rx)
        n_hid = len(sim.hid)
        sim._ctl("#enc 0 1")
        assert wait_until(qapp, lambda: "w-1" in sim.hid[n_hid:])        # прокрутка (плата)

        # 8. Програму закрили: плата працює сама — з тими самими налаштуваннями
        w.restore_board_standalone()
        assert wait_until(qapp, lambda: "LOAD_EEPROM" in sim.rx)
        sim._ctl("#dtr 0")
        pump(qapp, 50)
        injected.clear()
        n_hid = len(sim.hid)
        sim._ctl("#enc 0 1")
        assert wait_until(qapp, lambda: "+c233" in sim.hid[n_hid:])      # стартовий профіль 4, режим 1
        tap(qapp, sim, PIN_ENC1_SW, hold_ms=450)                         # режим крутилки без програми — теж утриманням
        pump(qapp, 50)
        n_hid = len(sim.hid)
        sim._ctl("#enc 0 1")
        assert wait_until(qapp, lambda: "w-1" in sim.hid[n_hid:])
        tap(qapp, sim, PIN_BTN9)                                         # перехід на профіль 1 (Медіа)
        pump(qapp, 50)
        n_hid = len(sim.hid)
        tap(qapp, sim, PIN_BTN2)                                         # макрос виконує плата
        assert wait_until(qapp, lambda: "+120" in sim.hid[n_hid:])
        seq = [h for h in sim.hid[n_hid:] if h.startswith("+")]
        assert seq[:3] == ["+128", "+97", "+120"]                        # Ctrl+A, потім x
        n_hid = len(sim.hid)
        tap(qapp, sim, PIN_BTN5)                                         # мут мікрофона — лише з програмою
        pump(qapp, 150)
        assert sim.hid[n_hid:] == [] and injected == []

        # 9. Програма знову підключилась: підхоплює профіль, вибраний на самій платі
        w.serial_thread.force_reconnect()
        assert wait_until(qapp, lambda: w.device_connected and w.active_profile_idx == 0, 8.0)
        assert w.board_caps.get("C") == 0
        assert w.config["last_profile"] == 0

        # 10. Плата зникла — програма це бачить
        proc.stdin.close()
        proc.wait(timeout=3)
        assert wait_until(qapp, lambda: not w.device_connected, 4.0)
    finally:
        w.cleanup_threads()
        if proc.poll() is None:
            proc.kill()
