# file_dialog_helper.py
"""Системне вікно вибору файла / папки — окремий короткий процес (його запускає file_dialog.py).

Вікно «Відкрити» Windows — це сам провідник: він завантажує у процес, що його показав, розширення
оболонки всіх встановлених програм (хмарні диски, архіватори, відеокодеки, антивіруси). Помилка в
будь-якому з них закриває весь цей процес. Тому, як і в Chrome та Firefox, процес для вікна окремий:
програма, її з'єднання з макропадом і незбережена робота від провідника не залежать.

Запит — JSON у параметрі, відповідь — у stdout: рядок "ready" перед показом вікна і JSON
{"path": "..."} після (порожній шлях — користувач скасував). Qt тут не потрібен — процес легкий.
"""
import ctypes
import json
import os
import sys
import threading

CANCELLED = -2147023673            # HRESULT_FROM_WIN32(ERROR_CANCELLED)

FOS_OVERWRITEPROMPT = 0x2
FOS_NOCHANGEDIR = 0x8
FOS_PICKFOLDERS = 0x20
FOS_FORCEFILESYSTEM = 0x40
FOS_PATHMUSTEXIST = 0x800
FOS_FILEMUSTEXIST = 0x1000
FOS_NODEREFERENCELINKS = 0x100000  # ярлик повертається ярликом, а не файлом, на який він вказує
SIGDN_FILESYSPATH = -2147123200    # 0x80058000

# За цими ідентифікаторами Windows пам'ятає останню теку окремо для кожного призначення вікна
CLIENT_GUIDS = {
    "program": "{6B1F0F1E-6E0B-4C39-9A61-0D9C2E5B7A11}",
    "folder": "{6B1F0F1E-6E0B-4C39-9A61-0D9C2E5B7A12}",
    "profile": "{6B1F0F1E-6E0B-4C39-9A61-0D9C2E5B7A13}",
    "firmware": "{6B1F0F1E-6E0B-4C39-9A61-0D9C2E5B7A14}",
}


def _send(text):
    # У програмі без консолі (pythonw, зібраний .exe) sys.stdout немає, а канал від батьківського процесу є
    os.write(1, (text + "\n").encode("utf-8"))


def _prepare_process():
    """Чітке вікно на моніторах з масштабом і темна тема, якщо вона ввімкнена у Windows."""
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))     # per-monitor v2
    except Exception:
        pass
    try:
        if sys.getwindowsversion().build >= 17763:
            ctypes.WinDLL("uxtheme")[135](1)         # SetPreferredAppMode(AllowDark) — так само робить Qt
    except Exception:
        pass


def _exit_with_app(app_pid):
    """Програму закрили або вона завершилась — вікно без неї не має сенсу."""
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.argtypes, k32.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    app = k32.OpenProcess(0x00100000, False, app_pid)      # SYNCHRONIZE
    if not app:
        return

    def wait():
        if k32.WaitForSingleObject(app, 0xFFFFFFFF) == 0:
            os._exit(1)
    threading.Thread(target=wait, daemon=True).start()


def _interfaces():
    from ctypes import HRESULT, POINTER, c_int, c_uint, c_ulong, c_void_p, c_wchar_p
    from ctypes.wintypes import HWND
    from comtypes import COMMETHOD, GUID, IUnknown

    class FILTERSPEC(ctypes.Structure):
        _fields_ = [("name", c_wchar_p), ("spec", c_wchar_p)]

    class IShellItem(IUnknown):
        _iid_ = GUID("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")
        _methods_ = [
            COMMETHOD([], HRESULT, "BindToHandler", (["in"], c_void_p), (["in"], POINTER(GUID)),
                      (["in"], POINTER(GUID)), (["in"], POINTER(c_void_p))),
            COMMETHOD([], HRESULT, "GetParent", (["in"], POINTER(c_void_p))),
            COMMETHOD([], HRESULT, "GetDisplayName", (["in"], c_int), (["in"], POINTER(c_void_p))),
        ]

    class IFileDialog(IUnknown):         # спільна основа IFileOpenDialog і IFileSaveDialog
        _iid_ = GUID("{42F85136-DB7E-439C-85F1-E4075D135FC8}")
        _methods_ = [
            COMMETHOD([], HRESULT, "Show", (["in"], HWND)),
            COMMETHOD([], HRESULT, "SetFileTypes", (["in"], c_uint), (["in"], POINTER(FILTERSPEC))),
            COMMETHOD([], HRESULT, "SetFileTypeIndex", (["in"], c_uint)),
            COMMETHOD([], HRESULT, "GetFileTypeIndex", (["in"], POINTER(c_uint))),
            COMMETHOD([], HRESULT, "Advise", (["in"], c_void_p), (["in"], POINTER(c_ulong))),
            COMMETHOD([], HRESULT, "Unadvise", (["in"], c_ulong)),
            COMMETHOD([], HRESULT, "SetOptions", (["in"], c_ulong)),
            COMMETHOD([], HRESULT, "GetOptions", (["in"], POINTER(c_ulong))),
            COMMETHOD([], HRESULT, "SetDefaultFolder", (["in"], POINTER(IShellItem))),
            COMMETHOD([], HRESULT, "SetFolder", (["in"], POINTER(IShellItem))),
            COMMETHOD([], HRESULT, "GetFolder", (["in"], POINTER(c_void_p))),
            COMMETHOD([], HRESULT, "GetCurrentSelection", (["in"], POINTER(c_void_p))),
            COMMETHOD([], HRESULT, "SetFileName", (["in"], c_wchar_p)),
            COMMETHOD([], HRESULT, "GetFileName", (["in"], POINTER(c_void_p))),
            COMMETHOD([], HRESULT, "SetTitle", (["in"], c_wchar_p)),
            COMMETHOD([], HRESULT, "SetOkButtonLabel", (["in"], c_wchar_p)),
            COMMETHOD([], HRESULT, "SetFileNameLabel", (["in"], c_wchar_p)),
            COMMETHOD([], HRESULT, "GetResult", (["out"], POINTER(POINTER(IShellItem)))),
            COMMETHOD([], HRESULT, "AddPlace", (["in"], POINTER(IShellItem)), (["in"], c_int)),
            COMMETHOD([], HRESULT, "SetDefaultExtension", (["in"], c_wchar_p)),
            COMMETHOD([], HRESULT, "Close", (["in"], HRESULT)),
            COMMETHOD([], HRESULT, "SetClientGuid", (["in"], POINTER(GUID))),
        ]
    return IShellItem, IFileDialog, FILTERSPEC


def _shell_item(path, IShellItem):
    item = ctypes.POINTER(IShellItem)()
    fn = ctypes.WinDLL("shell32").SHCreateItemFromParsingName
    fn.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    fn.restype = ctypes.c_long
    hr = fn(path, None, ctypes.byref(IShellItem._iid_), ctypes.byref(item))
    return item if hr == 0 and item else None


def show(req):
    """Показує вікно за запитом і повертає вибраний шлях або ""."""
    import comtypes
    from comtypes import GUID, CoCreateInstance, CLSCTX_INPROC_SERVER
    IShellItem, IFileDialog, FILTERSPEC = _interfaces()
    save, folder = req.get("mode") == "save", req.get("mode") == "folder"
    clsid = "{C0B4E2F3-BA21-4773-8DBA-335EC946EB8B}" if save else "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"
    dlg = CoCreateInstance(GUID(clsid), interface=IFileDialog, clsctx=CLSCTX_INPROC_SERVER)

    guid = CLIENT_GUIDS.get(req.get("purpose"))
    if guid:
        try:
            dlg.SetClientGuid(GUID(guid))
        except comtypes.COMError:
            pass                          # лише зручність: без цього вікно відкриється у стандартній теці
    opts = ctypes.c_ulong()
    dlg.GetOptions(ctypes.byref(opts))
    flags = opts.value | FOS_NOCHANGEDIR | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_NODEREFERENCELINKS
    flags |= FOS_PICKFOLDERS if folder else FOS_OVERWRITEPROMPT if save else FOS_FILEMUSTEXIST
    dlg.SetOptions(flags)
    if req.get("title"):
        dlg.SetTitle(req["title"])
    filters = [] if folder else req.get("filters") or []
    if filters:
        specs = (FILTERSPEC * len(filters))(*[FILTERSPEC(n, s) for n, s in filters])
        dlg.SetFileTypes(len(filters), specs)
        ext = filters[0][1].split(";")[0].lstrip("*.")
        if save and ext:
            dlg.SetDefaultExtension(ext)
    if req.get("name"):
        dlg.SetFileName(req["name"])
    start = req.get("start_dir")
    if start and os.path.isdir(start):
        item = _shell_item(os.path.normpath(start), IShellItem)
        if item is not None:
            dlg.SetDefaultFolder(item)    # лише першого разу: далі — тека, де були минулого

    _send("ready")
    try:
        dlg.Show(int(req.get("owner") or 0))
    except comtypes.COMError as e:
        if e.hresult == CANCELLED:
            return ""
        raise
    name = ctypes.c_void_p()
    dlg.GetResult().GetDisplayName(SIGDN_FILESYSPATH, ctypes.byref(name))
    try:
        return ctypes.wstring_at(name.value)
    finally:
        free = ctypes.WinDLL("ole32").CoTaskMemFree
        free.argtypes, free.restype = [ctypes.c_void_p], None
        free(name)


def main(request):
    sys.coinit_flags = 2                  # COINIT_APARTMENTTHREADED: вікна оболонки працюють лише так
    _prepare_process()
    req = json.loads(request)
    if req.get("app_pid"):
        _exit_with_app(req["app_pid"])
    _send(json.dumps({"path": show(req)}))
    return 0


if __name__ == "__main__":
    code = main(sys.argv[1])
    # Відповідь надіслано. Звичайне завершення Python ще звільняло б COM і розширення провідника —
    # зайва нагода для збою чужого коду, коли все вже зроблено.
    os._exit(code)
