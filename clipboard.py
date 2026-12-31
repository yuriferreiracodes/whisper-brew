"""Read, replace and restore the Windows clipboard, whatever it holds."""

import ctypes
import struct
import time
from contextlib import contextmanager
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
for function, result, *arguments in (
        (user32.OpenClipboard, wintypes.BOOL, wintypes.HWND),
        (user32.EnumClipboardFormats, wintypes.UINT, wintypes.UINT),
        (user32.GetClipboardData, wintypes.HANDLE, wintypes.UINT),
        (user32.SetClipboardData, wintypes.HANDLE, wintypes.UINT, wintypes.HANDLE),
        (user32.RegisterClipboardFormatW, wintypes.UINT, wintypes.LPCWSTR),
        (user32.GetClipboardSequenceNumber, wintypes.DWORD),
        (user32.CreateWindowExW, wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
         wintypes.DWORD, *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID),
        (user32.DestroyWindow, wintypes.BOOL, wintypes.HWND),
        (kernel32.GlobalAlloc, wintypes.HGLOBAL, wintypes.UINT, ctypes.c_size_t),
        (kernel32.GlobalFree, wintypes.HGLOBAL, wintypes.HGLOBAL),
        (kernel32.GlobalLock, wintypes.LPVOID, wintypes.HGLOBAL),
        (kernel32.GlobalUnlock, wintypes.BOOL, wintypes.HGLOBAL),
        (kernel32.GlobalSize, ctypes.c_size_t, wintypes.HGLOBAL)):
    function.restype, function.argtypes = result, arguments

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
HWND_MESSAGE = -3

# These formats hold GDI handles, not memory. Windows rebuilds bitmaps from CF_DIB.
_HANDLES = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E, *range(0x200, 0x400)}
# These point to live objects in the app that copied them.
_LIVE = {user32.RegisterClipboardFormatW(name) for name in ("DataObject", "Ole Private Data")}
# Keep dictated text out of the clipboard history (Win+V) and the cloud clipboard.
_PRIVATE = [(user32.RegisterClipboardFormatW(name), struct.pack("<I", 0)) for name in (
    "ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")]


@contextmanager
def _open(timeout=1.0):
    """Open the clipboard. Retry because other apps lock it for short moments."""
    # SetClipboardData needs an owner window that belongs to this thread.
    owner = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
    try:
        deadline = time.monotonic() + timeout
        while not user32.OpenClipboard(owner):
            if time.monotonic() > deadline:
                raise OSError("Another app is locking the clipboard")
            time.sleep(0.01)
        try:
            yield
        finally:
            user32.CloseClipboard()
    finally:
        user32.DestroyWindow(owner)


def _read(fmt):
    handle = user32.GetClipboardData(fmt)
    pointer = kernel32.GlobalLock(handle) if handle else None
    if not pointer:
        return None
    try:
        return ctypes.string_at(pointer, kernel32.GlobalSize(handle))
    finally:
        kernel32.GlobalUnlock(handle)


def _write(fmt, data):
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, max(1, len(data)))
    if not handle:
        raise MemoryError("Could not allocate clipboard memory")
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):  # Windows owns the memory after a success
        kernel32.GlobalFree(handle)
        raise ctypes.WinError(ctypes.get_last_error())


def snapshot():
    """Return every format that can be copied, as (format, bytes)."""
    items = []
    with _open():
        fmt = user32.EnumClipboardFormats(0)
        while fmt:
            if fmt not in _HANDLES and fmt not in _LIVE:
                data = _read(fmt)
                if data is not None:
                    items.append((fmt, data))
            fmt = user32.EnumClipboardFormats(fmt)
    return items


def replace(items):
    """Replace the clipboard and return its sequence number."""
    with _open():
        user32.EmptyClipboard()
        for fmt, data in items:
            _write(fmt, data)
    return sequence()


def sequence():
    """Return a number that changes with every clipboard change."""
    return user32.GetClipboardSequenceNumber()


def set_text(text, private=True):
    data = (text + "\0").encode("utf-16-le", "surrogatepass")
    return replace([(CF_UNICODETEXT, data)] + (_PRIVATE if private else []))


def get_text():
    for fmt, data in snapshot():
        if fmt == CF_UNICODETEXT:
            return data.decode("utf-16-le", "surrogatepass").split("\0", 1)[0]
    return ""
