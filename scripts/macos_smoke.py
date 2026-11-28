import sys
import time
import tkinter as tk
from pathlib import Path

from AppKit import NSFloatingWindowLevel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import CaptionApp


def wait_for(root, condition, timeout):
    deadline = time.monotonic() + timeout
    while not condition():
        root.update()
        if time.monotonic() >= deadline:
            raise TimeoutError("The expected interface state was not reached")
        time.sleep(0.025)


root = tk.Tk()
app = CaptionApp(root)
try:
    wait_for(root, lambda: app.engine is not None, 30)
    app.start_demo()
    app.overlay_only()
    wait_for(root, lambda: app.session is None, 35)
    overlay = app.overlay
    assert len(app.records) == 3 and "ROCm" in app.records[1][2]
    assert "推理性能" in overlay.caption[0] and "inference performance" in overlay.caption[1]
    assert overlay.window.isVisible() and overlay.window.level() == NSFloatingWindowLevel
    assert not overlay.window.isOpaque() and len(overlay.view.subviews()) == 2
    app.change_overlay_lock(True)
    assert overlay.window.ignoresMouseEvents()
    app.change_overlay_lock(False)
    assert not overlay.window.ignoresMouseEvents()
    app.hide_overlay()
    assert not overlay.window.isVisible()
    print("Cocoa overlay rendered both lines, remained visible after minimize, and toggled click-through.")
finally:
    app.close()
