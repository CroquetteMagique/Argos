"""
Une seule icône Argos dans la barre des tâches.

L'interface est une fenêtre Edge (--app) : sans réglage, Windows lui donne son propre bouton,
avec un globe. On donne le même identifiant d'application (AppUserModelID) à cette fenêtre et
aux raccourcis Argos (bureau, menu Démarrer, barre des tâches) : Windows les range alors sous
le même bouton, avec l'icône d'Argos.

Tout passe par les interfaces COM de Windows, appelées avec ctypes (aucune dépendance).
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys

APP_ID = "Argos.Panoptes"
HERE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(HERE, "argos.ico")
LAUNCHER = os.path.join(HERE, "Argos.vbs")

VT_LPWSTR = 31
STGM_READWRITE = 2
CLSCTX_INPROC_SERVER = 1
HR = ctypes.c_long


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wt.DWORD)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("pwszVal", ctypes.c_void_p), ("pad", ctypes.c_void_p)]


def _guid(text):
    g = GUID()
    ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
    return g


def _pkey(pid):
    return PROPERTYKEY(_guid("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), pid)


PKEY_RELAUNCH_COMMAND, PKEY_RELAUNCH_ICON, PKEY_RELAUNCH_NAME, PKEY_APP_ID = 2, 3, 4, 5
IID_IPropertyStore = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"
IID_IPersistFile = "{0000010B-0000-0000-C000-000000000046}"
IID_IShellLinkW = "{000214F9-0000-0000-C000-000000000046}"
CLSID_ShellLink = "{00021401-0000-0000-C000-000000000046}"


def _method(ptr, index, *argtypes):
    """Méthode numéro `index` de la table virtuelle d'un objet COM."""
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(HR, ctypes.c_void_p, *argtypes)(vtbl[index])
    return lambda *args: fn(ptr, *args)


def _release(ptr):
    if ptr:
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(vtbl[2])(ptr)


def _qi(ptr, iid):
    out = ctypes.c_void_p()
    hr = _method(ptr, 0, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
        ctypes.byref(_guid(iid)), ctypes.byref(out))
    if hr < 0:
        raise OSError(f"QueryInterface {iid} : {hr:#x}")
    return out


def _get_string(store, pid):
    pv = PROPVARIANT()
    hr = _method(store, 5, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))(
        ctypes.byref(_pkey(pid)), ctypes.byref(pv))
    value = ctypes.wstring_at(pv.pwszVal) if hr >= 0 and pv.vt == VT_LPWSTR and pv.pwszVal else None
    ctypes.windll.ole32.PropVariantClear(ctypes.byref(pv))
    return value


def _set_string(store, pid, text):
    buf = ctypes.create_unicode_buffer(text)
    pv = PROPVARIANT(VT_LPWSTR, 0, 0, 0, ctypes.cast(buf, ctypes.c_void_p), None)
    hr = _method(store, 6, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))(
        ctypes.byref(_pkey(pid)), ctypes.byref(pv))
    if hr < 0:
        raise OSError(f"SetValue {pid} : {hr:#x}")


def _com():
    ctypes.windll.ole32.CoInitializeEx(None, 2)      # appartement : sans effet si déjà fait


def tag_window(hwnd):
    """Range la fenêtre de l'interface sous le bouton Argos."""
    _com()
    store = ctypes.c_void_p()
    hr = ctypes.windll.shell32.SHGetPropertyStoreForWindow(
        wt.HWND(hwnd), ctypes.byref(_guid(IID_IPropertyStore)), ctypes.byref(store))
    if hr < 0:
        raise OSError(f"SHGetPropertyStoreForWindow : {hr:#x}")
    try:
        if _get_string(store, PKEY_APP_ID) == APP_ID:
            return False
        wscript = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "wscript.exe")
        _set_string(store, PKEY_RELAUNCH_COMMAND, f'"{wscript}" "{LAUNCHER}"')
        _set_string(store, PKEY_RELAUNCH_ICON, ICON)
        _set_string(store, PKEY_RELAUNCH_NAME, "Argos")
        _set_string(store, PKEY_APP_ID, APP_ID)
        _method(store, 7)()                            # Commit
        return True
    finally:
        _release(store)


def _tag_shortcut(path):
    link = ctypes.c_void_p()
    hr = ctypes.windll.ole32.CoCreateInstance(ctypes.byref(_guid(CLSID_ShellLink)), None, CLSCTX_INPROC_SERVER,
                                              ctypes.byref(_guid(IID_IShellLinkW)), ctypes.byref(link))
    if hr < 0:
        raise OSError(f"CoCreateInstance : {hr:#x}")
    persist = store = None
    try:
        persist = _qi(link, IID_IPersistFile)
        if _method(persist, 5, ctypes.c_wchar_p, wt.DWORD)(path, STGM_READWRITE) < 0:   # Load
            return False
        store = _qi(link, IID_IPropertyStore)
        if _get_string(store, PKEY_APP_ID) == APP_ID:
            return False
        _set_string(store, PKEY_APP_ID, APP_ID)
        _method(store, 7)()                                                        # Commit
        _method(persist, 6, ctypes.c_wchar_p, wt.BOOL)(path, True)                 # Save
        return True
    finally:
        _release(store)
        _release(persist)
        _release(link)


def _shortcut_dirs():
    appdata = os.environ.get("APPDATA", "")
    dirs = [os.path.join(appdata, r"Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar"),
            os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs")]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as k:
            dirs.append(winreg.QueryValueEx(k, "Desktop")[0])
    except OSError:
        dirs.append(os.path.join(os.path.expanduser("~"), "Desktop"))
    return dirs


def tag_shortcuts(log=print):
    """Donne l'identifiant d'Argos à tous ses raccourcis (bureau, menu Démarrer, barre des tâches)."""
    if sys.platform != "win32":
        return
    _com()
    changed = []
    for d in _shortcut_dirs():
        try:
            names = [n for n in os.listdir(d) if n.lower().endswith(".lnk") and "argos" in n.lower()]
        except OSError:
            continue
        for n in names:
            path = os.path.join(d, n)
            try:
                if _tag_shortcut(path):
                    changed.append(path)
            except Exception as e:
                log(f"[barre des tâches] raccourci {path} : {e}")
    for p in changed:
        log(f"[barre des tâches] raccourci rattaché à Argos : {p}")
    if changed:
        # prévient l'explorateur que des raccourcis ont changé
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)            # SHCNE_ASSOCCHANGED
