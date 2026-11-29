import ctypes
import json
import multiprocessing
import sys
import threading
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue

if __name__ == "__main__":
    multiprocessing.freeze_support()

import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

from context_translate import ContextWorker, LocalChat
from engine import CaptionEngine, LiveSession, microphone_blocks, microphones, sample_blocks
from model_settings import SMALL_DIR, ModelSettings, install_strong_speech, strong_speech_available

if sys.platform != "darwin":
    from overlay import SubtitleOverlay


BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
if sys.platform == "darwin" and getattr(sys, "frozen", False):
    BASE = BASE.parent / "Resources"

UI_FONT = "PingFang SC" if sys.platform == "darwin" else "Microsoft YaHei UI"
EN_FONT = "Helvetica Neue" if sys.platform == "darwin" else "Segoe UI"
BACKGROUND = "#101318"
PANEL = "#191e26"
EDGE = "#303844"
TEXT = "#f4f6fa"
MUTED = "#aab5c6"
ACCENT = "#ff8b67"
GREEN = "#82e0b2"
RED = "#ff6268"
GAIN_STEPS = (1, 2, 4, 8)


class CaptionApp:
    def __init__(self, root):
        self.root = root
        self.engine = None
        self.session = None
        self.context = None
        self.events = Queue()
        self.records = []
        self.current_record = None
        self.settings = ModelSettings.load()
        self.loading_models = True
        self.speech_download = False
        self.using_strong_speech = False
        self.demo = False
        self.warning = None
        self.stopping = False
        self.input_gain = 1
        self.show_overlay = tk.BooleanVar(value=True)
        self.lock_overlay = tk.BooleanVar()
        self.overlay = None
        self.root.title("现场字幕 · 英语 → 简体中文")
        width = min(1010, root.winfo_screenwidth() - 60)
        height = min(700, root.winfo_screenheight() - 100)
        self.root.geometry(f"{max(width, 660)}x{max(height, 520)}")
        self.root.minsize(660, 520)
        self.root.configure(bg=BACKGROUND)
        self.zh_font = font.Font(family=UI_FONT, size=26, weight="bold")
        self.en_font = font.Font(family=EN_FONT, size=13)
        self.history_zh = font.Font(family=UI_FONT, size=14)
        self.history_en = font.Font(family=EN_FONT, size=11)
        self.build()
        self.refresh_mics()
        self.root.bind("<Control-Return>", lambda _event: self.toggle_mic())
        self.root.bind("<F11>", lambda _event: self.fullscreen())
        self.root.bind("<Escape>", lambda _event: self.fullscreen(False))
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(45, self.poll)
        threading.Thread(target=self.load_models, daemon=True).start()

    def label(self, parent, value, size=11, color=TEXT, bg=BACKGROUND, **options):
        return tk.Label(parent, text=value, bg=bg, fg=color, anchor="w",
                        font=(UI_FONT, size), **options)

    def button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, bd=0, cursor="hand2",
                         padx=13, pady=7, font=(UI_FONT, 10, "bold"),
                         bg=ACCENT if primary else "#272e3a", fg="#201612" if primary else TEXT,
                         activebackground="#ffad92" if primary else EDGE,
                         activeforeground="#201612" if primary else TEXT, disabledforeground="#888c95",
                         highlightthickness=1, highlightbackground=BACKGROUND, highlightcolor=ACCENT)

    def build(self):
        shell = tk.Frame(self.root, bg=BACKGROUND, padx=24, pady=17)
        shell.pack(fill="both", expand=True)
        header = tk.Frame(shell, bg=BACKGROUND)
        header.pack(fill="x")
        self.label(header, "现场字幕", 25).pack(side="left")
        self.label(header, "英语 → 简体中文", 11, MUTED).pack(side="left", padx=14, pady=(7, 0))
        self.pin = tk.BooleanVar()
        tk.Checkbutton(header, text="置顶", variable=self.pin, command=self.pin_window,
                       bg=BACKGROUND, fg=MUTED, font=(UI_FONT, 10), selectcolor=PANEL,
                       activebackground=BACKGROUND, activeforeground=TEXT).pack(side="right")
        self.button(header, "全屏", self.fullscreen).pack(side="right", padx=5)
        self.button(header, "仅看悬浮字幕", self.overlay_only).pack(side="right", padx=5)

        controls = tk.Frame(shell, bg=BACKGROUND)
        controls.pack(fill="x", pady=(17, 8))
        self.start = self.button(controls, "开始听译", self.toggle_mic, primary=True)
        self.start.pack(side="left")
        self.play = self.button(controls, "演示", self.start_demo)
        self.play.pack(side="left", padx=(6, 14))
        self.label(controls, "麦克风", 10, MUTED).pack(side="left", padx=(0, 6))
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Mic.TCombobox", fieldbackground=PANEL, background=EDGE,
                        foreground=TEXT, arrowcolor=TEXT, padding=7)
        style.map("Mic.TCombobox", fieldbackground=[("readonly", PANEL)],
                  foreground=[("readonly", TEXT), ("disabled", MUTED)])
        self.input_list = ttk.Combobox(controls, state="readonly", style="Mic.TCombobox",
                                       font=(UI_FONT, 10), width=21)
        self.input_list.pack(side="left", fill="x", expand=True)
        self.refresh = self.button(controls, "刷新", lambda: self.refresh_mics(refresh=True))
        self.refresh.pack(side="left", padx=(5, 0))
        self.button(controls, "A−", lambda: self.resize_caption(-2)).pack(side="right", padx=(8, 0))
        self.button(controls, "A+", lambda: self.resize_caption(2)).pack(side="right", padx=(9, 0))

        monitor = tk.Frame(shell, bg=BACKGROUND)
        monitor.pack(fill="x", pady=(0, 11))
        self.level = tk.Canvas(monitor, width=66, height=5, bg=EDGE, bd=0, highlightthickness=0)
        self.level.pack(side="right", padx=(8, 0))
        self.level_fill = self.level.create_rectangle(0, 0, 0, 5, fill=GREEN, width=0)
        self.level_label = self.label(monitor, "输入音量", 9, MUTED)
        self.level_label.pack(side="right")
        self.gain_control = ttk.Combobox(monitor, state="readonly", style="Mic.TCombobox",
                                        values=[f"×{gain}" for gain in GAIN_STEPS],
                                        font=(UI_FONT, 9), width=3)
        self.gain_control.current(0)
        self.gain_control.pack(side="right", padx=(4, 12))
        self.gain_control.bind("<<ComboboxSelected>>", self.update_gain)
        self.label(monitor, "麦克风增益", 9, MUTED).pack(side="right")
        for label, variable, command in (("锁定穿透", self.lock_overlay, self.apply_overlay_lock),
                                          ("桌面字幕", self.show_overlay, self.apply_overlay_visibility)):
            tk.Checkbutton(monitor, text=label, variable=variable, command=command,
                           bg=BACKGROUND, fg=MUTED, font=(UI_FONT, 9), selectcolor=PANEL,
                           activebackground=BACKGROUND, activeforeground=TEXT).pack(side="right", padx=(0, 8))
        self.status = self.label(monitor, "正在加载本地模型…", 10, MUTED)
        self.status.pack(side="left", fill="x", expand=True)

        current = tk.Frame(shell, bg=PANEL, highlightbackground=EDGE, highlightthickness=1,
                           padx=19, pady=13)
        current.pack(fill="x", pady=(0, 11))
        self.chinese = self.label(current, "点击开始听译", bg=PANEL, justify="left")
        self.chinese.configure(font=self.zh_font)
        self.chinese.pack(fill="x", pady=(4, 6))
        self.english = self.label(current, "也可以先点「演示」看字幕效果。", color=MUTED,
                                  bg=PANEL, justify="left")
        self.english.configure(font=self.en_font)
        self.english.pack(fill="x", pady=(1, 4))
        current.bind("<Configure>", self.wrap_current)

        history_bar = tk.Frame(shell, bg=BACKGROUND)
        history_bar.pack(fill="x", pady=(0, 5))
        self.label(history_bar, "字幕记录", 12).pack(side="left")
        self.save = self.button(history_bar, "保存中英文本", self.export)
        self.save.pack(side="right")
        self.model_button = self.button(history_bar, "模型设置", self.open_model_settings)
        self.model_button.pack(side="right", padx=(0, 6))
        log = tk.Frame(shell, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
        log.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(log)
        scroll.pack(side="right", fill="y")
        self.history = tk.Text(log, wrap="word", bg=PANEL, fg=TEXT, bd=0, highlightthickness=0,
                               padx=15, pady=8, state="disabled", yscrollcommand=scroll.set,
                               selectbackground="#734b42", spacing1=2, height=5)
        self.history.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.history.yview)
        self.history.tag_configure("time", font=(EN_FONT, 9), foreground=ACCENT)
        self.history.tag_configure("zh", font=self.history_zh)
        self.history.tag_configure("en", font=self.history_en, foreground=MUTED)
        self.update_controls()

    def wrap_current(self, event):
        for label in (self.chinese, self.english):
            label.configure(wraplength=max(250, event.width - 40))

    def resize_caption(self, delta):
        size = min(42, max(16, self.zh_font.cget("size") + delta))
        self.zh_font.configure(size=size)
        self.en_font.configure(size=max(10, size // 2))
        self.history_zh.configure(size=max(11, size // 2 + 1))
        self.history_en.configure(size=max(9, size // 3 + 3))
        if self.overlay and self.overlay.visible:
            self.overlay.redraw()

    def pin_window(self):
        self.root.attributes("-topmost", self.pin.get())

    def fullscreen(self, enabled=None):
        current = bool(self.root.attributes("-fullscreen"))
        self.root.attributes("-fullscreen", not current if enabled is None else enabled)

    def apply_overlay_visibility(self):
        if not self.show_overlay.get():
            if self.overlay:
                self.overlay.hide()
            return
        if self.overlay is None:
            if sys.platform == "darwin":
                from overlay_macos import SubtitleOverlay as NativeOverlay
            else:
                NativeOverlay = SubtitleOverlay
            self.overlay = NativeOverlay(self.root, self.zh_font, self.en_font, self.change_overlay_lock,
                                         self.hide_overlay, self.restore_controls)
            self.apply_overlay_lock()
        chinese = self.chinese.cget("text")
        english = self.english.cget("text") if self.records or self.session else ""
        self.overlay.set_caption(chinese, english)
        self.overlay.show()

    def apply_overlay_lock(self):
        if self.overlay:
            self.overlay.set_locked(self.lock_overlay.get())

    def change_overlay_lock(self, enabled):
        self.lock_overlay.set(enabled)
        self.apply_overlay_lock()

    def hide_overlay(self):
        self.show_overlay.set(False)
        self.apply_overlay_visibility()

    def restore_controls(self):
        self.root.deiconify()
        self.root.lift()

    def overlay_only(self):
        self.show_overlay.set(True)
        self.apply_overlay_visibility()
        self.root.iconify()

    def refresh_mics(self, refresh=False):
        previous = self.input_list.get()
        try:
            self.devices, default = microphones(refresh)
        except Exception:
            self.devices, default = [], None
        labels = [label for _, label in self.devices]
        self.input_list.configure(values=labels)
        if labels:
            index = next((i for i, (device, _) in enumerate(self.devices) if device == default), 0)
            self.input_list.current(labels.index(previous) if previous in labels else index)
        else:
            self.input_list.set("未找到麦克风")
        self.update_controls()
        if self.engine:
            self.set_status("离线就绪" if self.devices else "离线就绪 · 未找到麦克风", GREEN)

    def load_models(self):
        native = (BASE / "native" / "whisper-cli").is_file()
        strong = self.settings.strong_speech and strong_speech_available(native)
        try:
            try:
                engine = CaptionEngine(BASE / "models", SMALL_DIR if strong else None)
            except Exception:
                if not strong:
                    raise
                engine = CaptionEngine(BASE / "models")
                strong = False
            self.events.put(("loaded", (engine, strong)))
        except Exception as error:
            self.events.put(("model_failed", None))
            self.events.put(("error", f"无法启动本地模型。{error}"))

    def update_controls(self):
        busy = self.session is not None
        can_stop = busy and not self.stopping
        self.start.configure(text="停止" if busy and not self.demo else "开始听译",
                             state="normal" if (can_stop and not self.demo) or
                             (not busy and self.engine and self.input_list.current() >= 0) else "disabled")
        self.play.configure(text="停止演示" if busy and self.demo else "演示",
                            state="normal" if (can_stop and self.demo) or
                            (not busy and self.engine) else "disabled")
        self.input_list.configure(state="disabled" if busy else "readonly")
        self.gain_control.configure(state="disabled" if busy and self.demo else "readonly")
        self.refresh.configure(state="disabled" if busy else "normal")
        self.save.configure(state="normal" if self.records else "disabled")
        self.model_button.configure(state="disabled" if busy or self.loading_models else "normal")

    def set_status(self, text, color=MUTED):
        self.status.configure(text=text, fg=color)

    def update_gain(self, _event):
        self.input_gain = GAIN_STEPS[self.gain_control.current()]

    def show_level(self, level, clipping):
        self.level.coords(self.level_fill, 0, 0, level * 66, 5)
        self.level.itemconfigure(self.level_fill, fill=RED if clipping else GREEN)
        self.level_label.configure(text="输入过大" if clipping else "输入音量", fg=RED if clipping else MUTED)

    def open_model_settings(self):
        dialog = tk.Toplevel(self.root, bg=BACKGROUND)
        dialog.title("模型设置")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        body = tk.Frame(dialog, bg=BACKGROUND, padx=18, pady=14)
        body.pack(fill="both", expand=True)
        use_model = tk.BooleanVar(dialog, self.settings.local_translation)
        address = tk.StringVar(dialog, self.settings.url)
        model = tk.StringVar(dialog, self.settings.model)
        strong = tk.BooleanVar(dialog, self.settings.strong_speech)
        native = (BASE / "native" / "whisper-cli").is_file()
        result = Queue()
        state = self.label(body, "", 10, MUTED, wraplength=410)

        def check(text, var):
            widget = tk.Checkbutton(body, text=text, variable=var, bg=BACKGROUND, fg=TEXT,
                                    activebackground=BACKGROUND, activeforeground=TEXT, selectcolor=PANEL,
                                    font=(UI_FONT, 11))
            widget.pack(anchor="w", pady=(8, 2))
            return widget

        check("使用本机大模型结合前 3 句润色", use_model)
        self.label(body, "适用 llama.cpp、Ollama 等本机兼容接口。只发送英文字幕文本。", 10, MUTED).pack(anchor="w")
        for title, variable in (("本机 API 地址", address), ("模型名称（留空使用服务器第一个模型）", model)):
            self.label(body, title, 10, MUTED).pack(anchor="w", pady=(9, 2))
            tk.Entry(body, textvariable=variable, width=53, bg=PANEL, fg=TEXT,
                     insertbackground=TEXT, relief="flat", font=(EN_FONT, 11)).pack(fill="x", ipady=5)

        def test_api():
            try:
                client = LocalChat(address.get(), model.get())
            except ValueError as error:
                state.configure(text=str(error))
                return
            state.configure(text="正在测试本机模型…")
            test.configure(state="disabled")

            def work():
                try:
                    translated = client.translate("AMD uses ROCm to run the model.", ())
                    result.put(("test", f"连接成功 · {translated}"))
                except Exception:
                    result.put(("test", "测试失败。检查本机服务、端口和模型名称。"))

            threading.Thread(target=work, daemon=True).start()

        test = self.button(body, "测试连接", test_api)
        test.pack(anchor="w", pady=(8, 5))
        strong_check = check("用 Whisper small.en 识别英语口音", strong)

        def download():
            if self.speech_download:
                return
            self.speech_download = True
            download_button.configure(state="disabled")
            state.configure(text="正在下载高准确识别模型…")

            def work():
                try:
                    install_strong_speech(native)
                    result.put(("download", "识别模型已下载并校验，可以勾选并保存。"))
                except Exception:
                    result.put(("download", "模型下载失败，请检查网络后重试。"))
                finally:
                    self.speech_download = False

            threading.Thread(target=work, daemon=True).start()

        download_button = self.button(body, f"下载识别模型（约 {'190' if native else '486'} MB）", download)
        download_button.pack(anchor="w", pady=(4, 7))
        state.pack(fill="x", pady=(1, 9))

        def refresh():
            try:
                while True:
                    kind, message = result.get_nowait()
                    state.configure(text=message)
                    if kind == "test":
                        test.configure(state="normal")
            except Empty:
                pass
            ready = strong_speech_available(native)
            strong_check.configure(state="normal" if ready else "disabled")
            download_button.configure(state="disabled" if ready or self.speech_download else "normal")
            dialog.after(300, refresh)

        def save():
            chosen = ModelSettings(use_model.get(), address.get().strip(), model.get().strip(),
                                   strong.get() and strong_speech_available(native))
            try:
                if chosen.local_translation:
                    LocalChat(chosen.url, chosen.model)
                chosen.save()
            except (OSError, ValueError) as error:
                state.configure(text=str(error))
                return
            reload_model = chosen.strong_speech != self.settings.strong_speech
            self.settings = chosen
            if self.context:
                self.context.close()
                self.context = None
            dialog.destroy()
            if reload_model:
                self.engine = None
                self.loading_models = True
                self.set_status("正在切换语音识别模型…")
                self.update_controls()
                threading.Thread(target=self.load_models, daemon=True).start()

        self.button(body, "保存设置", save, primary=True).pack(anchor="e")
        dialog.grab_set()
        dialog.focus_set()
        refresh()

    def toggle_mic(self):
        if self.session and not self.demo:
            self.stop()
        elif not self.session and self.engine and self.input_list.current() >= 0:
            device = self.devices[self.input_list.current()][0]
            self.begin(lambda stop, ready: microphone_blocks(device, stop, ready), False)

    def start_demo(self):
        if self.session and self.demo:
            self.stop()
        elif not self.session and self.engine:
            self.begin(lambda stop, ready: sample_blocks(BASE / "演示音频.wav", stop, ready), True)

    def begin(self, source, demo):
        if self.context:
            self.context.close()
        self.context = None
        if self.settings.local_translation:
            try:
                client = LocalChat(self.settings.url, self.settings.model)
            except ValueError:
                pass
            else:
                self.context = ContextWorker(client, lambda *event: self.events.put(("refinement", event)))
        self.current_record = None
        self.demo = demo
        self.warning = None
        self.stopping = False
        self.set_status("正在打开麦克风…" if not demo else "正在加载演示…")
        self.chinese.configure(text="等待英语语音…")
        self.english.configure(text="听到一段后先显示字幕，句子说完后补全。")
        read_gain = (lambda: self.input_gain) if not demo else None
        self.session = LiveSession(self.engine, source, lambda *event: self.events.put(event), read_gain)
        if self.show_overlay.get():
            self.apply_overlay_visibility()
        self.update_controls()
        self.session.start()

    def stop(self):
        if self.session and not self.stopping:
            self.stopping = True
            self.session.stop.set()
            self.set_status("正在处理最后一段语音…")
            self.update_controls()

    def show_caption(self, caption, final=True):
        _, english, chinese, _ = caption
        if not final:
            english = english.rstrip(" .!?…") + "…"
            if chinese:
                chinese = chinese.rstrip(" .。！？!?…") + "…"
        self.display_caption(chinese, english)
        self.current_record = None
        if not final:
            return
        now = datetime.now().strftime("%H:%M:%S")
        source = "  演示" if self.demo else ""
        self.records.append((now + source, chinese, english))
        index = len(self.records) - 1
        self.current_record = index
        follow = self.history.yview()[1] >= 0.98
        self.history.configure(state="normal")
        self.insert_record(index, "end")
        self.history.configure(state="disabled")
        if follow:
            self.history.see("end")
        self.save.configure(state="normal")
        if self.context:
            self.context.submit(index, english)

    def display_caption(self, chinese, english):
        self.chinese.configure(text=chinese or "中文暂未生成")
        self.english.configure(text=english)
        if self.overlay:
            self.overlay.set_caption(chinese, english)

    def insert_record(self, index, position):
        at, chinese, english = self.records[index]
        tag = f"caption-{index}"
        self.history.insert(position, at + "\n", (tag, "time"),
                            chinese + "\n" if chinese else "", (tag, "zh"),
                            english + "\n\n", (tag, "en"))

    def refine_caption(self, worker, index, chinese):
        if worker is not self.context:
            return
        if self.session and not self.stopping and not self.warning:
            label = "本机大模型润色" if chinese else "暂用离线译文 · 本机模型未返回有效译文"
            self.set_status(label, GREEN if chinese else ACCENT)
        if not chinese:
            return
        at, _, english = self.records[index]
        self.records[index] = at, chinese, english
        first, last = map(str, self.history.tag_ranges(f"caption-{index}"))
        self.history.configure(state="normal")
        self.history.delete(first, last)
        self.insert_record(index, first)
        self.history.configure(state="disabled")
        if self.current_record == index:
            self.display_caption(chinese, english)

    def poll(self):
        try:
            while True:
                event, value = self.events.get_nowait()
                if event == "loaded":
                    self.engine, self.using_strong_speech = value
                    self.loading_models = False
                    self.update_controls()
                    label = "离线就绪 · small.en" if self.using_strong_speech else "离线就绪"
                    if self.settings.strong_speech and not self.using_strong_speech:
                        label = "small.en 未就绪 · 使用标准识别"
                    self.set_status(label if self.devices else label + " · 未找到麦克风", GREEN)
                elif event == "model_failed":
                    self.loading_models = False
                    self.update_controls()
                elif event == "ready" and not self.stopping:
                    self.set_status("正在识别演示音频" if self.demo else "正在听译 · 离线", GREEN)
                elif event == "level" and not self.stopping:
                    self.show_level(*value)
                elif event in ("caption", "draft_caption"):
                    self.show_caption(value, final=event == "caption")
                elif event == "refinement":
                    self.refine_caption(*value)
                elif event in ("warning", "error"):
                    self.warning = value
                    self.set_status(value, ACCENT)
                    if event == "error":
                        messagebox.showerror("现场字幕", value, parent=self.root)
                elif event == "done":
                    self.session = None
                    self.show_level(0, False)
                    self.update_controls()
                    if not self.warning:
                        self.set_status("演示完成 · 离线就绪" if self.demo else "已停止 · 离线就绪", GREEN)
        except Empty:
            pass
        self.root.after(45, self.poll)

    def export(self):
        filename = filedialog.asksaveasfilename(parent=self.root, defaultextension=".txt",
                                                filetypes=[("中英字幕文本", "*.txt")],
                                                initialfile=f"字幕-{datetime.now():%Y%m%d-%H%M%S}.txt")
        if filename:
            try:
                doc = "\n\n".join("\n".join(line for line in entry if line) for entry in self.records)
                Path(filename).write_text(doc + "\n", encoding="utf-8-sig")
            except OSError as error:
                messagebox.showerror("保存失败", str(error), parent=self.root)

    def close(self):
        if self.session:
            self.session.stop.set()
        if self.context:
            self.context.close()
        if self.overlay:
            self.overlay.hide()
        self.root.destroy()


def self_test(report):
    report = Path(report)
    events = Queue()
    entries = []
    errors = []
    try:
        if sys.platform == "darwin":
            from overlay_macos import SubtitleOverlay as _MacOverlay
        engine = CaptionEngine(BASE / "models")
        source = lambda stop, ready: sample_blocks(BASE / "演示音频.wav", stop, ready, False)
        LiveSession(engine, source, lambda *event: events.put(event)).start()
        while True:
            event, value = events.get(timeout=30)
            if event == "caption":
                entries.append(value)
            elif event in ("error", "warning"):
                errors.append(value)
            elif event == "done":
                break
    except Exception as error:
        errors.append(repr(error))
    report.write_text(json.dumps({"captions": entries, "errors": errors}, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    return int(bool(errors) or not entries or not all(entry[2] for entry in entries))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    if sys.platform == "win32":
        ctypes.windll.user32.SetProcessDPIAware()
    window = tk.Tk()
    CaptionApp(window)
    window.mainloop()
