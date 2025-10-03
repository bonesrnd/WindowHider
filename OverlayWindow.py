"""
Click-through Translucent Overlay Window
Hotkeys:
- Ctrl+H (x3 quickly): toggle overlay on/off
- Ctrl+Enter: increase opacity
- Ctrl+Backspace: decrease opacity
- Ctrl+Arrow keys: nudge overlay by 10px
- Ctrl+. : increase size (scale up by 20%)
- Ctrl+- : decrease size (scale down by ~16.7%)
- Esc: hide

Install:
    pip install pyqt5 keyboard
"""

import sys
import threading
import time

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import pyqtSlot
import keyboard

# Movement & visual tuning
NUDGE_PIXELS = 10
ALPHA_MIN = 20
ALPHA_MAX = 255
ALPHA_STEP = 15
SCALE_UP = 1.2
SCALE_DOWN = 1.0 / SCALE_UP
MIN_W, MIN_H = 80, 50  # sensible minimum size so it doesn't vanish


class OverlayWindow(QtWidgets.QWidget):
    def __init__(self):
        super().__init__(None, QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        # Make overlay click-through so underlying apps receive mouse events
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        # Avoid stealing focus from games
        self.setWindowFlag(QtCore.Qt.WindowDoesNotAcceptFocus, True)

        self.resize(400, 200)
        self.color = QtGui.QColor(0, 0, 0, 180)

        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.center_on_screen()

    def center_on_screen(self):
        screen = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.move((screen.width() - self.width()) // 2,
                  (screen.height() - self.height()) // 2)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.HighQualityAntialiasing)
        brush = QtGui.QBrush(self.color)
        rect = QtCore.QRectF(self.rect())
        r = 12
        path = QtGui.QPainterPath()
        path.addRoundedRect(rect, r, r)
        p.fillPath(path, brush)

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.hide_overlay()
        else:
            super().keyPressEvent(event)

    @pyqtSlot()
    def show_overlay(self):
        if not self.isVisible():
            self.show()
            self.raise_()

    @pyqtSlot()
    def hide_overlay(self):
        if self.isVisible():
            self.hide()

    @pyqtSlot(int)
    def adjust_opacity(self, delta):
        new_alpha = max(ALPHA_MIN, min(ALPHA_MAX, self.color.alpha() + int(delta)))
        if new_alpha != self.color.alpha():
            self.color.setAlpha(new_alpha)
            self.update()

    @pyqtSlot(int, int)
    def nudge(self, dx, dy):
        self.move(self.x() + int(dx), self.y() + int(dy))

    @pyqtSlot()
    def increase_size(self):
        w, h = self.width(), self.height()
        new_w, new_h = int(w * SCALE_UP), int(h * SCALE_UP)
        self.resize(new_w, new_h)
        self.update()

    @pyqtSlot()
    def decrease_size(self):
        w, h = self.width(), self.height()
        new_w, new_h = max(MIN_W, int(w * SCALE_DOWN)), max(MIN_H, int(h * SCALE_DOWN))
        self.resize(new_w, new_h)
        self.update()


class TripleHotkeyWatcher(threading.Thread):
    """Watches for Ctrl+H pressed three times quickly and calls callback()."""
    def __init__(self, callback, max_interval=1.0):
        super().__init__(daemon=True)
        self.callback = callback
        self.max_interval = max_interval
        self._count = 0
        self._last_time = 0.0
        self.running = True

    def _on_ctrl_h(self, e):
        if e.event_type != 'down':
            return
        if keyboard.is_pressed('ctrl'):
            now = time.monotonic()
            if now - self._last_time > self.max_interval:
                self._count = 0
            self._count += 1
            self._last_time = now
            if self._count >= 3:
                self._count = 0
                try:
                    self.callback()
                except Exception:
                    pass

    def run(self):
        keyboard.hook_key('h', self._on_ctrl_h)
        while self.running:
            time.sleep(0.1)

    def stop(self):
        self.running = False
        try:
            keyboard.unhook_all()
        except Exception:
            pass


class GlobalHotkeys(threading.Thread):
    """
    Global hotkeys:
      - Ctrl+Enter / Ctrl+Backspace for opacity +/- (no conflict with arrows)
      - Ctrl+Arrow keys for nudging
      - Ctrl+. / Ctrl+- for size up/down
    """
    def __init__(self, on_opacity_delta, on_nudge, on_increase_size, on_decrease_size):
        super().__init__(daemon=True)
        self.on_opacity_delta = on_opacity_delta
        self.on_nudge = on_nudge
        self.on_increase_size = on_increase_size
        self.on_decrease_size = on_decrease_size
        self.running = True

    def run(self):
        # Opacity
        keyboard.add_hotkey('ctrl+enter',     lambda: self.on_opacity_delta(+ALPHA_STEP))
        keyboard.add_hotkey('ctrl+backspace', lambda: self.on_opacity_delta(-ALPHA_STEP))

        # Nudge position (no overlap with opacity anymore)
        keyboard.add_hotkey('ctrl+left',  lambda: self.on_nudge(-NUDGE_PIXELS, 0))
        keyboard.add_hotkey('ctrl+right', lambda: self.on_nudge(+NUDGE_PIXELS, 0))
        keyboard.add_hotkey('ctrl+up',    lambda: self.on_nudge(0, -NUDGE_PIXELS))
        keyboard.add_hotkey('ctrl+down',  lambda: self.on_nudge(0, +NUDGE_PIXELS))

        # Size
        keyboard.add_hotkey('ctrl+.', self.on_increase_size)
        keyboard.add_hotkey('ctrl+-', self.on_decrease_size)

        while self.running:
            time.sleep(0.1)

    def stop(self):
        self.running = False
        try:
            keyboard.unhook_all_hotkeys()
        except Exception:
            pass


def main():
    app = QtWidgets.QApplication(sys.argv)
    overlay = OverlayWindow()
    overlay.hide()

    # Thread-safe invocations to Qt slots
    def toggle_overlay():
        QtCore.QMetaObject.invokeMethod(
            overlay,
            "show_overlay" if not overlay.isVisible() else "hide_overlay",
            QtCore.Qt.QueuedConnection,
        )

    def opacity_delta(delta):
        QtCore.QMetaObject.invokeMethod(
            overlay, "adjust_opacity", QtCore.Qt.QueuedConnection, QtCore.Q_ARG(int, delta)
        )

    def nudge(dx, dy):
        QtCore.QMetaObject.invokeMethod(
            overlay, "nudge", QtCore.Qt.QueuedConnection,
            QtCore.Q_ARG(int, dx), QtCore.Q_ARG(int, dy)
        )

    def increase_size():
        QtCore.QMetaObject.invokeMethod(
            overlay, "increase_size", QtCore.Qt.QueuedConnection
        )

    def decrease_size():
        QtCore.QMetaObject.invokeMethod(
            overlay, "decrease_size", QtCore.Qt.QueuedConnection
        )

    triple = TripleHotkeyWatcher(callback=toggle_overlay, max_interval=1.0)
    triple.start()

    hotkeys = GlobalHotkeys(
        on_opacity_delta=opacity_delta,
        on_nudge=nudge,
        on_increase_size=increase_size,
        on_decrease_size=decrease_size
    )
    hotkeys.start()

    def on_quit():
        triple.stop()
        hotkeys.stop()

    app.aboutToQuit.connect(on_quit)
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
