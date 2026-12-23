"""macOS. Needs pyobjc-framework-Cocoa."""

import threading

import objc
from AppKit import (
    NSApp,
    NSApplication,
    NSBackingStoreBuffered,
    NSColor,
    NSEventModifierFlagCommand,
    NSScreen,
    NSStatusWindowLevel,
    NSTrackingActiveAlways,
    NSTrackingArea,
    NSTrackingInVisibleRect,
    NSTrackingMouseMoved,
    NSView,
    NSWindow,
)
from PyObjCTools import AppHelper

from .window import Window


class CheckView(NSView):
    def acceptsFirstResponder(self):
        return True

    def acceptsFirstMouse_(self, _):
        return True

    @objc.python_method
    def moved(self, event):
        point = event.locationInWindow()
        self.log("move", x=point.x, y=-point.y)

    @objc.python_method
    def clicked(self, kind, button, event):
        self.log(kind, button=button, clicks=event.clickCount())

    def mouseMoved_(self, event):
        self.moved(event)

    mouseDragged_ = rightMouseDragged_ = lambda self, event: self.moved(event)
    mouseDown_ = lambda self, event: self.clicked("press", "left", event)
    mouseUp_ = lambda self, event: self.clicked("release", "left", event)
    rightMouseDown_ = lambda self, event: self.clicked("press", "right", event)
    rightMouseUp_ = lambda self, event: self.clicked("release", "right", event)
    otherMouseDown_ = lambda self, event: self.clicked("press", "middle", event)
    otherMouseUp_ = lambda self, event: self.clicked("release", "middle", event)

    def scrollWheel_(self, event):
        self.log(
            "scroll", dx=event.scrollingDeltaX(), dy=event.scrollingDeltaY(),
            phase=event.phase(), glide=event.momentumPhase(),
        )  # fmt: skip

    def magnifyWithEvent_(self, event):
        self.log("zoom", change=1 + event.magnification())

    def keyDown_(self, event):
        if event.modifierFlags() & NSEventModifierFlagCommand:
            self.log("shortcut", key=event.charactersIgnoringModifiers())
        else:
            self.log("text", characters=event.characters().replace("\r", "\n"))

    def performKeyEquivalent_(self, event):
        if event.modifierFlags() & NSEventModifierFlagCommand:
            self.log("shortcut", key=event.charactersIgnoringModifiers())
            return True
        return False


class CheckWindow(NSWindow):
    def canBecomeKeyWindow(self):
        return True


class CocoaWindow(Window):
    def run(self, script):
        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(0)
        frame = NSScreen.mainScreen().frame()
        window = CheckWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, 0, NSBackingStoreBuffered, False
        )
        window.setLevel_(NSStatusWindowLevel)  # above the menu bar and the Dock
        window.setBackgroundColor_(NSColor.whiteColor())
        view = CheckView.alloc().initWithFrame_(frame)
        view.log = self.log
        options = NSTrackingMouseMoved | NSTrackingActiveAlways | NSTrackingInVisibleRect
        view.addTrackingArea_(
            NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(frame, options, view, None)
        )
        window.setContentView_(view)
        window.setAcceptsMouseMovedEvents_(True)
        window.makeKeyAndOrderFront_(None)
        window.makeFirstResponder_(view)
        app.activateIgnoringOtherApps_(True)

        def work():
            try:
                script()
            finally:
                AppHelper.callAfter(AppHelper.stopEventLoop)

        threading.Thread(target=work, daemon=True).start()
        AppHelper.runEventLoop()
        NSApp.hide_(None)
