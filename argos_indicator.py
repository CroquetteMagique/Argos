"""
Témoin d'Argos : un mini noyau animé, toujours visible dans un coin de l'écran.

  Même dessin que le noyau de l'interface : sphère de points reliés, impulsions, cœur gyroscope.
  Couleur : saphir en veille, sarcelle à l'écoute, violet quand il réfléchit, or quand il parle
  (les couleurs de l'interface). Les planches sont générées par un rendu du même dessin.
  Survol  : rappelle comment réveiller Argos.
  Clic gauche : ouvre l'interface. Clic droit : menu (interface, éteindre).

Les images viennent des planches temoin_<taille>.bgra (une ligne par état, 60 images,
pixels BGRA prémultipliés). Elles sont affichées dans une fenêtre « en couches » de Windows
(UpdateLayeredWindow) : la transparence est réelle, pixel par pixel, sans bord crénelé.
"""
import ctypes
import ctypes.wintypes as wt
import os

HERE = os.path.dirname(os.path.abspath(__file__))
POSITION = os.getenv("ARGOS_INDICATOR_POS", "haut-gauche")   # haut-gauche, haut-droite, bas-gauche, bas-droite
LOGICAL_SIZE = int(os.getenv("ARGOS_INDICATOR_SIZE", "26"))   # taille à l'échelle 100 %

STATES = ["idle", "listening", "thinking", "speaking"]
FRAMES = 60
SIZES = (26, 32, 40, 52, 64)
# millisecondes par image : rotation lente en veille, plus vive quand il travaille
SPEED = {"idle": 110, "listening": 50, "thinking": 33, "speaking": 40}

GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_EX_APPWINDOW = 0x80000, 0x80, 0x8, 0x40000
ULW_ALPHA, AC_SRC_OVER, AC_SRC_ALPHA = 2, 0, 1
HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


def _win32():
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    H = ctypes.c_void_p
    gdi32.CreateCompatibleDC.restype = H
    gdi32.CreateCompatibleDC.argtypes = [H]
    gdi32.CreateDIBSection.restype = H
    gdi32.CreateDIBSection.argtypes = [H, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), H, wt.DWORD]
    gdi32.SelectObject.restype = H
    gdi32.SelectObject.argtypes = [H, H]
    gdi32.DeleteObject.argtypes = [H]
    gdi32.DeleteDC.argtypes = [H]
    user32.UpdateLayeredWindow.argtypes = [wt.HWND, H, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
                                           H, ctypes.POINTER(wt.POINT), wt.DWORD,
                                           ctypes.POINTER(BLENDFUNCTION), wt.DWORD]
    user32.UpdateLayeredWindow.restype = wt.BOOL
    user32.GetWindowLongW.restype = wt.LONG
    user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
    return user32, gdi32


class Indicator:
    def __init__(self, get_state, hint_idle, on_open, on_quit):
        import tkinter as tk
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)        # pixels physiques : rendu net
        except Exception:
            pass
        self.user32, self.gdi32 = _win32()
        self.get_state = get_state
        self.hint_idle = hint_idle
        self.on_open, self.on_quit = on_open, on_quit

        root = self.root = tk.Tk()
        root.withdraw()                                            # sert de propriétaire au menu et à la bulle

        # planche la plus proche de la taille voulue à l'échelle de l'écran
        scale = root.winfo_fpixels("1i") / 96.0
        self.size = s = min(SIZES, key=lambda v: abs(v - LOGICAL_SIZE * scale))
        raw = open(os.path.join(HERE, f"temoin_{s}.bgra"), "rb").read()
        row_bytes, frame_row = s * 4 * FRAMES, s * 4
        if len(raw) != row_bytes * s * len(STATES):
            raise ValueError(f"planche temoin_{s}.bgra incomplète")

        # une image GDI par vignette, préparée une fois pour toutes
        self.memdc = self.gdi32.CreateCompatibleDC(None)
        bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), s, -s, 1, 32, 0, 0, 0, 0, 0, 0)
        self.bitmaps = {}
        for r, st in enumerate(STATES):
            frames = []
            for f in range(FRAMES):
                bits = ctypes.c_void_p()
                hbmp = self.gdi32.CreateDIBSection(self.memdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
                if not hbmp:
                    raise OSError("CreateDIBSection a échoué")
                buf = bytearray()
                for y in range(s):
                    start = (r * s + y) * row_bytes + f * frame_row
                    buf += raw[start:start + frame_row]
                ctypes.memmove(bits, bytes(buf), len(buf))
                frames.append(hbmp)
            self.bitmaps[st] = frames

        win = self.win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.configure(bg="black", cursor="hand2")
        self.x, self.y = self._origin()
        win.geometry(f"{s}x{s}+{self.x}+{self.y}")
        win.update_idletasks()
        self.hwnd = wt.HWND(int(win.wm_frame(), 16))
        ex = self.user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        ex = (ex | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST) & ~WS_EX_APPWINDOW
        self.user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, ex)
        self.blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

        # bulle d'aide au survol : petite fenêtre opaque à côté du témoin
        self.tip = tk.Toplevel(root)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        self.tip.withdraw()
        self.label = tk.Label(self.tip, text="", bg="#0b1236", fg="#e2e7fa", font=("Segoe UI", 9),
                              padx=8, pady=3, highlightthickness=1, highlightbackground="#6d8bff")
        self.label.pack()

        win.bind("<Enter>", self._enter)
        win.bind("<Leave>", self._leave)
        win.bind("<Button-1>", lambda e: self.on_open())
        win.bind("<Button-3>", self._menu)

        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_command(label="Ouvrir l'interface", command=self.on_open)
        self.menu.add_separator()
        self.menu.add_command(label="Éteindre Argos", command=self.on_quit)

        self.hover = False
        self.index = 0
        self.ticks = 0
        self._draw("idle")
        self.user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        self._tick()

    def _origin(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        m = int(self.size * 0.4)
        x = sw - self.size - m if POSITION.endswith("droite") else m
        y = sh - self.size - m - int(self.size * 1.6) if POSITION.startswith("bas") else m
        return x, y

    def _draw(self, state):
        hbmp = self.bitmaps[state][self.index]
        self.gdi32.SelectObject(self.memdc, hbmp)
        s = self.size
        self.user32.UpdateLayeredWindow(self.hwnd, None, ctypes.byref(wt.POINT(self.x, self.y)),
                                        ctypes.byref(wt.SIZE(s, s)), self.memdc, ctypes.byref(wt.POINT(0, 0)),
                                        0, ctypes.byref(self.blend), ULW_ALPHA)

    def _hint(self, state):
        return {
            "idle": self.hint_idle,
            "listening": "Argos t'écoute.",
            "thinking": "Argos réfléchit.",
            "speaking": "Argos répond.",
        }.get(state, self.hint_idle)

    def _place_tip(self):
        self.tip.update_idletasks()
        w, h = self.tip.winfo_reqwidth(), self.tip.winfo_reqheight()
        gap = int(self.size * 0.25)
        x = self.x - w - gap if POSITION.endswith("droite") else self.x + self.size + gap
        y = self.y + (self.size - h) // 2
        self.tip.geometry(f"+{x}+{y}")

    def _enter(self, _):
        self.hover = True
        self.label.configure(text=self._hint(self.get_state()))
        self._place_tip()
        self.tip.deiconify()
        self.tip.lift()

    def _leave(self, _):
        self.hover = False
        self.tip.withdraw()

    def _menu(self, e):
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def _tick(self):
        state = self.get_state()
        if state not in self.bitmaps:
            state = "idle"
        self.index = (self.index + 1) % FRAMES
        try:
            self._draw(state)
        except Exception:
            pass
        if self.hover:
            self.label.configure(text=self._hint(state))
        self.ticks += 1
        if self.ticks % 60 == 0:                     # reste au-dessus des autres fenêtres
            self.user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        self.root.after(SPEED.get(state, 60), self._tick)

    def run(self):
        self.root.mainloop()
