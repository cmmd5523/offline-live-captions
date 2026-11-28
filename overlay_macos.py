from math import ceil

import objc
from AppKit import (
    NSAttributedString,
    NSBackingStoreBuffered,
    NSColor,
    NSFloatingWindowLevel,
    NSFont,
    NSFontAttributeName,
    NSForegroundColorAttributeName,
    NSLineBreakByCharWrapping,
    NSLineBreakByWordWrapping,
    NSMakeRect,
    NSMakeSize,
    NSMenu,
    NSMenuItem,
    NSMutableParagraphStyle,
    NSPanel,
    NSParagraphStyleAttributeName,
    NSScreen,
    NSStringDrawingUsesFontLeading,
    NSStringDrawingUsesLineFragmentOrigin,
    NSStrokeColorAttributeName,
    NSStrokeWidthAttributeName,
    NSTextAlignmentCenter,
    NSTextField,
    NSView,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowStyleMaskBorderless,
    NSWindowStyleMaskNonactivatingPanel,
)


class CaptionView(NSView):
    def mouseDown_(self, event):
        self.window().performWindowDragWithEvent_(event)

    def hitTest_(self, _point):
        return self

    @objc.IBAction
    def showControls_(self, _sender):
        self.overlay.show_controls()

    @objc.IBAction
    def lockOverlay_(self, _sender):
        self.overlay.on_lock(True)

    @objc.IBAction
    def resetPosition_(self, _sender):
        self.overlay.reset_position()

    @objc.IBAction
    def hideOverlay_(self, _sender):
        self.overlay.on_hide()


class SubtitleOverlay:
    def __init__(self, _root, zh_font, en_font, on_lock, on_hide, show_controls):
        self.zh_font, self.en_font = zh_font, en_font
        self.on_lock, self.on_hide, self.show_controls = on_lock, on_hide, show_controls
        self.caption = ("", "")
        self.visible = False
        self.positioned = False
        self.width = min(1200, int(NSScreen.mainScreen().visibleFrame().size.width * 0.88))
        frame = NSMakeRect(0, 0, self.width, 1)
        self.window = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered, False,
        )
        self.window.setTitle_("桌面字幕")
        self.window.setReleasedWhenClosed_(False)
        self.window.setOpaque_(False)
        self.window.setBackgroundColor_(NSColor.clearColor())
        self.window.setHasShadow_(False)
        self.window.setLevel_(NSFloatingWindowLevel)
        self.window.setHidesOnDeactivate_(False)
        self.window.setCanHide_(False)
        self.window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces |
                                            NSWindowCollectionBehaviorFullScreenAuxiliary)
        self.view = CaptionView.alloc().initWithFrame_(frame)
        self.view.overlay = self
        self.window.setContentView_(self.view)
        menu = NSMenu.alloc().init()
        for label, action in (("打开控制窗口", "showControls:"), ("锁定并穿透鼠标", "lockOverlay:"),
                              ("回到屏幕底部", "resetPosition:"), ("隐藏桌面字幕", "hideOverlay:")):
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(label, action, "")
            item.setTarget_(self.view)
            menu.addItem_(item)
        self.view.setMenu_(menu)

    def set_locked(self, locked):
        self.window.setIgnoresMouseEvents_(locked)

    def set_caption(self, chinese, english):
        self.caption = chinese, english
        if self.visible:
            self.redraw()

    def text_label(self, text, tk_font, chinese):
        size = tk_font.cget("size")
        native_font = NSFont.fontWithName_size_("PingFangSC-Semibold" if chinese else "HelveticaNeue", size)
        if native_font is None:
            native_font = NSFont.boldSystemFontOfSize_(size) if chinese else NSFont.systemFontOfSize_(size)
        paragraph = NSMutableParagraphStyle.alloc().init()
        paragraph.setAlignment_(NSTextAlignmentCenter)
        paragraph.setLineBreakMode_(NSLineBreakByCharWrapping if chinese else NSLineBreakByWordWrapping)
        attrs = {
            NSFontAttributeName: native_font,
            NSForegroundColorAttributeName: NSColor.whiteColor(),
            NSStrokeColorAttributeName: NSColor.blackColor(),
            NSStrokeWidthAttributeName: -4.0 if chinese else -5.0,
            NSParagraphStyleAttributeName: paragraph,
        }
        caption = NSAttributedString.alloc().initWithString_attributes_(text, attrs)
        bounds = caption.boundingRectWithSize_options_(
            NSMakeSize(self.width - 24, 4096),
            NSStringDrawingUsesLineFragmentOrigin | NSStringDrawingUsesFontLeading,
        )
        label = NSTextField.labelWithAttributedString_(caption)
        label.setMaximumNumberOfLines_(0)
        label.setLineBreakMode_(paragraph.lineBreakMode())
        label.cell().setWraps_(True)
        return label, ceil(bounds.size.height) + 8

    def redraw(self):
        self.view.setSubviews_([])
        chinese, english = self.caption
        y = 8
        for text, font, is_chinese in ((english, self.en_font, False), (chinese, self.zh_font, True)):
            if text:
                label, height = self.text_label(text, font, is_chinese)
                label.setFrame_(NSMakeRect(12, y, self.width - 24, height))
                self.view.addSubview_(label)
                y += height
        origin = self.window.frame().origin
        self.window.setFrame_display_(NSMakeRect(origin.x, origin.y, self.width, y + 8), self.visible)

    def reset_position(self):
        screen = NSScreen.mainScreen().visibleFrame()
        self.window.setFrameOrigin_((screen.origin.x + (screen.size.width - self.width) / 2,
                                     screen.origin.y + 42))
        self.positioned = True

    def show(self):
        if not self.visible:
            if not self.positioned:
                self.reset_position()
            self.visible = True
            self.redraw()
            self.window.orderFrontRegardless()

    def hide(self):
        self.visible = False
        self.window.orderOut_(None)
