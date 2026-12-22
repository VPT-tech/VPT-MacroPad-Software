"""COM-об'єкти звільняються рівно один раз.

ctypes.cast(<COM-вказівник>, POINTER(інтерфейс)) створює другий Python-об'єкт на той самий
вказівник без AddRef — при збиранні сміття Release() викликався двічі, і програма падала з
access violation у comtypes.__del__ (FATAL_CRASH.txt користувача). Тепер лише QueryInterface."""
import os
import re

import action_executor
import threads
from conftest import ROOT


class FakeVolume:
    def __init__(self):
        self.muted = 0

    def GetMute(self):
        return self.muted

    def SetMute(self, v, ctx):
        self.muted = v

    def GetMasterVolumeLevelScalar(self):
        return 0.5


class FakeActivated:
    def __init__(self, vol):
        self.vol = vol
        self.qi = []

    def QueryInterface(self, iface):
        self.qi.append(iface)
        return self.vol


class FakeDevice:
    def __init__(self, act):
        self.act = act

    def Activate(self, iid, ctx, params):
        return self.act


class FakeEnumerator:
    def __init__(self, dev):
        self.dev = dev

    def GetDefaultAudioEndpoint(self, flow, role):
        return self.dev


class Iface:
    _iid_ = "iid"


def _forbid_cast(monkeypatch, module):
    def boom(*a, **k):
        raise AssertionError("ctypes.cast на COM-вказівнику — подвійний Release()")
    import ctypes
    monkeypatch.setattr(ctypes, "cast", boom)     # модуль спільний — діє й на перевірений файл


def test_endpoint_is_opened_with_query_interface(monkeypatch):
    _forbid_cast(monkeypatch, threads)
    vol = FakeVolume()
    act = FakeActivated(vol)
    got = threads.MutePollerThread._open_endpoint(FakeEnumerator(FakeDevice(act)), 0, 1, Iface, 23)
    assert got is vol and act.qi == [Iface]


def test_mic_toggle_uses_query_interface(monkeypatch):
    _forbid_cast(monkeypatch, action_executor)
    vol = FakeVolume()
    act = FakeActivated(vol)
    monkeypatch.setattr(action_executor.AudioUtilities, "GetDeviceEnumerator",
                        staticmethod(lambda: FakeEnumerator(FakeDevice(act))), raising=False)

    class App:
        mute_states = {}
        osd = []

        def trigger_osd(self, *a, **k):
            self.osd.append(a)

    ex = action_executor.ActionExecutor.__new__(action_executor.ActionExecutor)
    ex.app = App()
    ex._toggle_mic_mute()
    assert vol.muted == 1 and ex.app.mute_states["mic"] is True and act.qi


def test_no_ctypes_cast_on_com_pointers_in_sources():
    for name in ("threads.py", "action_executor.py", "main_window.py", "utils.py", "widgets.py"):
        src = open(os.path.join(ROOT, name), encoding="utf-8").read()
        assert not re.search(r"ctypes\.cast\([^)]*POINTER\(I[A-Z]", src), name
