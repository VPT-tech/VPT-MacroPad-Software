# win_icons.py
"""Іконки програм так, як їх показує меню «Пуск» (Windows Shell, IShellItemImageFactory).

Потрібно для програм з Microsoft Store (Spotify, WhatsApp, Claude у вигляді пакета…):
у них немає .exe чи ярлика, тож QFileIconProvider не має з чого взяти іконку.
Працює і для звичайних файлів / ярликів (запасний варіант, якщо Qt не дав іконки).

Виклики COM — через сирі вказівники ctypes з явним Release (без comtypes і його __del__),
щоб не було подвійного звільнення. Потік, що викликає, має мати ініціалізований COM
(головний потік — так; фонові — CoInitializeEx перед викликом).
Повертає «сирі» пікселі (BGRA, premultiplied) — QImage з них збирається в GUI-потоці.
"""
import sys
import uuid

SIIGBF_RESIZETOFIT = 0x00
SIIGBF_BIGGERSIZEOK = 0x01
SIIGBF_ICONONLY = 0x04
_IID_IShellItemImageFactory = "{bcc18b79-ba16-442f-80c4-8a59c30c463b}"

_api = None


def _load_api():
    """Оголошення WinAPI з точними типами (дескриптори в 64-бітному процесі не вміщаються в int)."""
    global _api
    if _api is not None:
        return _api
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                    ("bmWidthBytes", ctypes.c_long), ("bmPlanes", ctypes.c_ushort),
                    ("bmBitsPixel", ctypes.c_ushort), ("bmBits", ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                    ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                    ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                    ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                    ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]

    # Власні екземпляри бібліотек: argtypes нижче не зачіпають ctypes.windll.*, якими
    # користуються інші модулі (pyautogui тощо)
    shell32, gdi32, user32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    shell32.SHCreateItemFromParsingName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                    ctypes.POINTER(ctypes.c_void_p)]
    shell32.SHCreateItemFromParsingName.restype = ctypes.c_long
    gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    gdi32.GetObjectW.restype = ctypes.c_int
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                ctypes.c_void_p, wintypes.UINT]
    gdi32.GetDIBits.restype = ctypes.c_int
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    gdi32.DeleteObject.restype = wintypes.BOOL
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int

    iid = GUID.from_buffer_copy(uuid.UUID(_IID_IShellItemImageFactory).bytes_le)
    get_image_t = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, SIZE, ctypes.c_int,
                                     ctypes.POINTER(wintypes.HBITMAP))
    release_t = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
    _api = dict(ctypes=ctypes, wintypes=wintypes, shell32=shell32, gdi32=gdi32, user32=user32, iid=iid,
                SIZE=SIZE, BITMAP=BITMAP, BITMAPINFOHEADER=BITMAPINFOHEADER,
                get_image_t=get_image_t, release_t=release_t)
    return _api


def shell_icon_pixels(parsing_name, size=48):
    """(ширина, висота, BGRA-байти) іконки елемента оболонки або None.
    parsing_name — шлях до файла / ярлика або "shell:AppsFolder\\<AppID>"."""
    if sys.platform != "win32" or not parsing_name:
        return None
    try:
        a = _load_api()
    except Exception:
        return None
    ctypes, wintypes = a["ctypes"], a["wintypes"]
    factory = ctypes.c_void_p()
    try:
        hr = a["shell32"].SHCreateItemFromParsingName(parsing_name, None, ctypes.byref(a["iid"]),
                                                      ctypes.byref(factory))
    except Exception:
        return None
    if hr != 0 or not factory.value:
        return None
    hbmp = wintypes.HBITMAP()
    try:
        vtable = ctypes.cast(factory, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        get_image = a["get_image_t"](vtable[3])          # IShellItemImageFactory::GetImage
        hr = get_image(factory, a["SIZE"](size, size), SIIGBF_ICONONLY | SIIGBF_BIGGERSIZEOK, ctypes.byref(hbmp))
    except Exception:
        hr = -1
    finally:
        try:
            vtable = ctypes.cast(factory, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
            a["release_t"](vtable[2])(factory)            # IUnknown::Release — рівно один раз
        except Exception:
            pass
    if hr != 0 or not hbmp.value:
        return None
    try:
        return _hbitmap_pixels(a, hbmp)
    finally:
        a["gdi32"].DeleteObject(hbmp)


def _hbitmap_pixels(a, hbmp):
    ctypes = a["ctypes"]
    bm = a["BITMAP"]()
    if not a["gdi32"].GetObjectW(hbmp, ctypes.sizeof(bm), ctypes.byref(bm)):
        return None
    w, h = int(bm.bmWidth), abs(int(bm.bmHeight))
    if w <= 0 or h <= 0 or w > 1024 or h > 1024:
        return None
    bi = a["BITMAPINFOHEADER"](biSize=ctypes.sizeof(a["BITMAPINFOHEADER"]), biWidth=w, biHeight=-h,
                               biPlanes=1, biBitCount=32, biCompression=0)
    buf = ctypes.create_string_buffer(w * h * 4)
    hdc = a["user32"].GetDC(None)
    try:
        lines = a["gdi32"].GetDIBits(hdc, hbmp, 0, h, buf, ctypes.byref(bi), 0)   # DIB_RGB_COLORS
    finally:
        a["user32"].ReleaseDC(None, hdc)
    if lines != h:
        return None
    return w, h, bytes(buf.raw)


def pixels_to_icon(pixels):
    """(w, h, BGRA) -> QIcon (лише в GUI-потоці). Без альфа-каналу (старі іконки) — непрозорий."""
    from PySide6.QtGui import QIcon, QImage, QPixmap
    if not pixels:
        return QIcon()
    w, h, data = pixels
    has_alpha = any(data[i] for i in range(3, len(data), 4))
    fmt = QImage.Format.Format_ARGB32_Premultiplied if has_alpha else QImage.Format.Format_RGB32
    img = QImage(data, w, h, w * 4, fmt).copy()       # copy: QImage не володіє байтами
    return QIcon(QPixmap.fromImage(img))


def apps_folder_name(app_id):
    return f"shell:AppsFolder\\{app_id}"


_icon_cache = {}


def icon_for_action(action, size=48):
    """QIcon для дії APP:<AppID> (або EXE:<шлях>) з кешем; порожній QIcon, якщо не вдалося.
    Викликається в GUI-потоці (COM там ініціалізований)."""
    from PySide6.QtGui import QIcon
    if action in _icon_cache:
        return _icon_cache[action]
    kind, _, value = action.partition(":")
    name = apps_folder_name(value) if kind == "APP" else value
    icon = pixels_to_icon(shell_icon_pixels(name, size)) if kind in ("APP", "EXE") else QIcon()
    _icon_cache[action] = icon
    return icon


def remember_pixels(action, pixels):
    """Іконка, вже отримана у фоні (вікно вибору програм) — у кеш для списків."""
    if pixels and action not in _icon_cache:
        _icon_cache[action] = pixels_to_icon(pixels)
