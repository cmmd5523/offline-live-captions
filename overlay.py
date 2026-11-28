import ctypes
import tkinter as tk
from ctypes import wintypes


BACKGROUND_KEY = "#010203"
OUTLINE = "#11131a"
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x20
WS_EX_NOACTIVATE = 0x08000000
SWP_KEEP_SIZE_AND_ORDER = 0x0001 | 0x0004 | 0x0010
SPI_GETWORKAREA = 0x0030
GA_ROOT = 2

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
user32.GetAncestor.restype = wintypes.HWND
user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetWindowLongW.restype = wintypes.LONG
user32.SetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.LONG)
user32.SetWindowLongW.restype = wintypes.LONG
user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT)
user32.SetWindowPos.restype = wintypes.BOOL
user32.SystemParametersInfoW.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT)
user32.SystemParametersInfoW.restype = wintypes.BOOL


class SubtitleOverlay:
    def __init__(self, root, zh_font, en_font, on_lock, on_hide, show_controls):
        self.window = tk.Toplevel(root, background=BACKGROUND_KEY, takefocus=False)
        self.window.withdraw()
        self.window.title("桌面字幕")
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True, "-toolwindow", True, "-transparentcolor", BACKGROUND_KEY)
        self.canvas = tk.Canvas(self.window, background=BACKGROUND_KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.zh_font, self.en_font = zh_font, en_font
        self.locked = False
        self.drag_origin = None
        self.position = None
        self.caption = ("", "")
        self.visible = False
        self.on_lock = on_lock
        self.show_controls = show_controls
        self.work = wintypes.RECT(0, 0, root.winfo_screenwidth(), root.winfo_screenheight())
        user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(self.work), 0)
        self.width = min(1200, int((self.work.right - self.work.left) * 0.88))
        self.height = 1
        self.menu = tk.Menu(self.window, tearoff=False)
        self.menu.add_command(label="打开控制窗口", command=self.show_controls)
        self.menu.add_command(label="锁定并穿透鼠标", command=lambda: self.on_lock(True))
        self.menu.add_command(label="回到屏幕底部", command=self.reset_position)
        self.menu.add_command(label="隐藏桌面字幕", command=on_hide)
        self.canvas.bind("<ButtonPress-1>", self.start_drag)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.finish_drag)
        self.canvas.bind("<Button-3>", self.open_menu)
        self.window.update_idletasks()
        self.hwnd = user32.GetAncestor(self.window.winfo_id(), GA_ROOT)
        self.set_locked(False)

    def set_locked(self, locked):
        self.locked = locked
        self.drag_origin = None
        self.canvas.configure(cursor="" if locked else "fleur")
        styles = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE) | WS_EX_NOACTIVATE
        styles = (styles | WS_EX_TRANSPARENT) if locked else (styles & ~WS_EX_TRANSPARENT)
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, styles)

    def set_caption(self, chinese, english):
        self.caption = chinese, english
        if self.visible:
            self.redraw()

    def draw_text(self, text, font, top, color, radius):
        options = dict(text=text, font=font, anchor="n", justify="center", width=self.width - 28)
        center = self.width // 2
        for x, y in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, 1), (1, 1), (-1, -1), (1, -1)):
            self.canvas.create_text(center + x * radius, top + y * radius, fill=OUTLINE, **options)
        item = self.canvas.create_text(center, top, fill=color, tags=("text",), **options)
        return self.canvas.bbox(item)[3]

    def redraw(self):
        self.canvas.delete("all")
        chinese, english = self.caption
        y = 8
        if chinese:
            y = self.draw_text(chinese, self.zh_font, y, "#ffffff", 2) + 1
        if english:
            y = self.draw_text(english, self.en_font, y, "#e3e9f6", 1)
        self.height = y + 10
        self.window.geometry(f"{self.width}x{self.height}")
        self.place()

    def place(self):
        if self.position is None:
            x = (self.work.left + self.work.right - self.width) // 2
            bottom = self.work.bottom - 42
        else:
            x, bottom = self.position
        user32.SetWindowPos(self.hwnd, None, x, bottom - self.height, 0, 0, SWP_KEEP_SIZE_AND_ORDER)

    def show(self):
        if not self.visible:
            self.visible = True
            self.redraw()
            self.window.deiconify()
            self.window.update_idletasks()
            self.set_locked(self.locked)
            self.place()

    def hide(self):
        self.visible = False
        self.window.withdraw()

    def reset_position(self):
        self.position = None
        self.place()

    def start_drag(self, event):
        if not self.locked:
            self.drag_origin = (event.x_root - self.window.winfo_rootx(),
                                event.y_root - self.window.winfo_rooty() - self.height)

    def drag(self, event):
        if self.drag_origin is not None:
            left_offset, bottom_offset = self.drag_origin
            self.position = event.x_root - left_offset, event.y_root - bottom_offset
            self.place()

    def finish_drag(self, _event):
        self.drag_origin = None

    def open_menu(self, event):
        if not self.locked:
            self.menu.tk_popup(event.x_root, event.y_root)
            self.menu.grab_release()
