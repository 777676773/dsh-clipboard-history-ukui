#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""剪贴板历史（银河麒麟 / UKUI Wayland 兼容）

- 通过 XWayland 的 X11 剪贴板监视复制记录（与原生 Wayland 应用双向同步）。
- 按 Win(Super)+V 通过 UKUI KWin 脚本调用本进程的 D-Bus Show 方法弹出历史列表。
- 选中后把内容放回剪贴板，并尝试用 XTest 向原来的 X11 窗口发送 Ctrl+V；
  原生 Wayland 窗口无法注入按键时，剪贴板内容已就位，手动 Ctrl+V 即可。
"""

import os
import sys
import json
import time
import fcntl
import ctypes
import subprocess
import re

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

from PyQt5.QtCore import Qt, QTimer, QObject, pyqtSlot, pyqtSignal
from PyQt5.QtGui import QClipboard
from PyQt5.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QLabel,
)
from PyQt5.QtDBus import QDBusConnection

HOME = os.path.expanduser("~")
BASE_DIR = os.environ.get(
    "CLIPBOARD_HISTORY_DIR",
    os.path.join(HOME, ".local", "share", "dsh-clipboard-history-ukui"),
)
LEGACY_HISTORY_FILE = os.path.join(HOME, ".local", "share", "clipboard-history", "history.json")
HISTORY_FILE = os.path.join(BASE_DIR, "history.json")
LOCK_FILE = os.path.join(BASE_DIR, "lock")
try:
    MAX_ITEMS = max(1, int(os.environ.get("CLIPBOARD_HISTORY_MAX_ITEMS", "100")))
except ValueError:
    MAX_ITEMS = 100
SERVICE_NAME = os.environ.get("CLIPBOARD_HISTORY_SERVICE_NAME", "org.dsh.ClipboardHistory")
OBJECT_PATH = "/ClipboardHistory"
OBJECT_INTERFACE = "local.ClipboardHistory.ClipService"


def log(msg):
    try:
        with open(os.path.join(BASE_DIR, "daemon.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


class HistoryStore:
    def __init__(self):
        self.entries = []
        self.load()

    def load(self):
        data = []
        for path in (HISTORY_FILE, LEGACY_HISTORY_FILE):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                break
            except Exception:
                continue
        entries = []
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    try:
                        ts = float(item.get("ts", time.time()))
                    except Exception:
                        ts = time.time()
                    entries.append({"text": item["text"], "ts": ts})
        self.entries = entries[:MAX_ITEMS]

    def save(self):
        try:
            os.makedirs(BASE_DIR, exist_ok=True)
            tmp = HISTORY_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.entries, f, ensure_ascii=False)
            os.chmod(tmp, 0o600)
            os.replace(tmp, HISTORY_FILE)
        except Exception:
            pass

    def add(self, text):
        if not text or not text.strip():
            return False
        if len(text) > 1_000_000:
            return False
        now = time.time()
        self.entries = [e for e in self.entries if e["text"] != text]
        self.entries.insert(0, {"text": text, "ts": now})
        if len(self.entries) > MAX_ITEMS:
            self.entries = self.entries[:MAX_ITEMS]
        self.save()
        return True

    def promote(self, text):
        ent = None
        for e in self.entries:
            if e["text"] == text:
                ent = e
                break
        if ent is None:
            return
        self.entries.remove(ent)
        ent["ts"] = time.time()
        self.entries.insert(0, ent)
        self.save()

    def remove(self, text):
        before = len(self.entries)
        self.entries = [e for e in self.entries if e["text"] != text]
        if len(self.entries) != before:
            self.save()


class X11Bridge:
    """很小的一层 ctypes 封装：记录/恢复 X11 焦点并合成 Ctrl+V。"""

    def __init__(self):
        self.dpy = None
        self.x11 = None
        self.xtst = None
        self._handler = None
        try:
            self.x11 = ctypes.CDLL("libX11.so.6")
            self.xtst = ctypes.CDLL("libXtst.so.6")
            self.x11.XOpenDisplay.restype = ctypes.c_void_p
            self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            self.x11.XStringToKeysym.restype = ctypes.c_ulong
            self.x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
            self.x11.XKeysymToKeycode.restype = ctypes.c_uint
            self.x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            self.x11.XFlush.argtypes = [ctypes.c_void_p]
            self.x11.XGetInputFocus.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int)]
            self.x11.XSetInputFocus.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
            self.x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self.x11.XGetGeometry.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
            self.x11.XGetGeometry.restype = ctypes.c_int
            self.x11.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)]
            self.x11.XQueryTree.restype = ctypes.c_int
            self.x11.XFree.argtypes = [ctypes.c_void_p]
            self.xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]

            error_handler_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
            self._handler = error_handler_type(lambda _d, _e: 0)
            self.x11.XSetErrorHandler.argtypes = [error_handler_type]
            self.x11.XSetErrorHandler(self._handler)

            self.dpy = self.x11.XOpenDisplay(None)
        except Exception:
            self.dpy = None

    def input_focus(self):
        if not self.dpy:
            return 0
        try:
            focus = ctypes.c_ulong(0)
            revert = ctypes.c_int(0)
            self.x11.XGetInputFocus(self.dpy, ctypes.byref(focus), ctypes.byref(revert))
            return int(focus.value)
        except Exception:
            return 0

    def set_input_focus(self, window):
        if not self.dpy or not window or window <= 1:
            return
        try:
            # RevertToParent = 2
            self.x11.XSetInputFocus(self.dpy, ctypes.c_ulong(window), 2, 0)
            self.x11.XFlush(self.dpy)
        except Exception:
            pass

    def focus_geometry(self):
        if not self.dpy:
            return None
        try:
            focus = self.input_focus()
            if focus <= 1:
                return None
            # X 焦点可能落在应用自己创建的 1x1 输入法子窗口上；向上找到顶层窗口再比尺寸。
            win = focus
            for _ in range(16):
                root = ctypes.c_ulong(0)
                parent = ctypes.c_ulong(0)
                children = ctypes.POINTER(ctypes.c_ulong)()
                nchildren = ctypes.c_uint(0)
                if not self.x11.XQueryTree(
                        self.dpy, ctypes.c_ulong(win), ctypes.byref(root),
                        ctypes.byref(parent), ctypes.byref(children),
                        ctypes.byref(nchildren)):
                    return None
                if children:
                    self.x11.XFree(children)
                if parent.value == 0 or parent.value == root.value:
                    break
                win = parent.value
            root = ctypes.c_ulong(0)
            x = ctypes.c_int(0)
            y = ctypes.c_int(0)
            w = ctypes.c_uint(0)
            h = ctypes.c_uint(0)
            bw = ctypes.c_uint(0)
            depth = ctypes.c_uint(0)
            ok = self.x11.XGetGeometry(
                self.dpy, ctypes.c_ulong(win), ctypes.byref(root),
                ctypes.byref(x), ctypes.byref(y), ctypes.byref(w),
                ctypes.byref(h), ctypes.byref(bw), ctypes.byref(depth))
            if not ok:
                return None
            return (int(w.value), int(h.value))
        except Exception:
            return None

    def focus_top_level(self):
        if not self.dpy:
            return None
        try:
            focus = self.input_focus()
            if focus <= 1:
                return None
            win = focus
            for _ in range(16):
                root = ctypes.c_ulong(0)
                parent = ctypes.c_ulong(0)
                children = ctypes.POINTER(ctypes.c_ulong)()
                nchildren = ctypes.c_uint(0)
                if not self.x11.XQueryTree(
                        self.dpy, ctypes.c_ulong(win), ctypes.byref(root),
                        ctypes.byref(parent), ctypes.byref(children),
                        ctypes.byref(nchildren)):
                    return None
                if children:
                    self.x11.XFree(children)
                if parent.value == 0 or parent.value == root.value:
                    return int(win)
                win = parent.value
            return None
        except Exception:
            return None

    def ctrl_v(self):
        if not self.dpy:
            return False
        try:
            ctrl = self.x11.XKeysymToKeycode(self.dpy, self.x11.XStringToKeysym(b"Control_L"))
            v = self.x11.XKeysymToKeycode(self.dpy, self.x11.XStringToKeysym(b"v"))
            if not ctrl or not v:
                return False
            for kc, press in ((ctrl, 1), (v, 1), (v, 0), (ctrl, 0)):
                self.xtst.XTestFakeKeyEvent(self.dpy, kc, press, 0)
            self.x11.XFlush(self.dpy)
            return True
        except Exception:
            return False


class SearchEdit(QLineEdit):
    upPressed = pyqtSignal()
    downPressed = pyqtSignal()
    escPressed = pyqtSignal()
    enterPressed = pyqtSignal()
    delPressed = pyqtSignal()

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()
        if key == Qt.Key_Up:
            self.upPressed.emit()
            return
        if key == Qt.Key_Down:
            self.downPressed.emit()
            return
        if key == Qt.Key_Escape:
            self.escPressed.emit()
            return
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self.enterPressed.emit()
            return
        if key == Qt.Key_Delete and (mods & Qt.ControlModifier):
            self.delPressed.emit()
            return
        super().keyPressEvent(event)


class HistoryList(QListWidget):
    enterPressed = pyqtSignal()
    escPressed = pyqtSignal()
    delPressed = pyqtSignal()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self.enterPressed.emit()
            return
        if key == Qt.Key_Escape:
            self.escPressed.emit()
            return
        if key == Qt.Key_Delete:
            self.delPressed.emit()
            return
        super().keyPressEvent(event)


def preview_text(entry):
    text = entry["text"]
    flat = " ".join(text.split())
    if len(flat) > 110:
        flat = flat[:108] + "…"
    stamp = time.strftime("%m-%d %H:%M", time.localtime(entry["ts"]))
    return "%s  %s" % (stamp, flat)


class HistoryDialog(QDialog):
    def __init__(self, store, controller, x11):
        super().__init__()
        self.store = store
        self.controller = controller
        self.x11 = x11
        self.filtered = []

        self.setWindowTitle("剪贴板历史")
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setModal(False)
        self.resize(720, 520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.search = SearchEdit(self)
        self.search.setPlaceholderText("搜索剪贴板历史…")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)

        self.list = HistoryList(self)
        self.list.setSelectionMode(QListWidget.SingleSelection)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        layout.addWidget(self.list, 1)

        self.footer = QLabel("↑↓ 选择 · Enter 粘贴 · Del / Ctrl+Del 删除 · Esc 关闭", self)
        self.footer.setStyleSheet("color:#666; font-size:12px;")
        layout.addWidget(self.footer)

        self.setStyleSheet(
            "QDialog{background:#ffffff;}"
            "QLineEdit{padding:6px 8px;font-size:14px;border:1px solid #c8c8c8;border-radius:4px;}"
            "QListWidget{border:1px solid #dddddd;font-size:13px;background:#ffffff;}"
            "QListWidget::item{padding:7px 8px;border-bottom:1px solid #f0f0f0;}"
            "QListWidget::item:selected{background:#e6f0ff;color:#000000;}"
        )

        self.search.textChanged.connect(self.refresh)
        self.search.upPressed.connect(lambda: self.move_selection(-1))
        self.search.downPressed.connect(lambda: self.move_selection(1))
        self.search.escPressed.connect(self.hide)
        self.search.enterPressed.connect(self.choose_current)
        self.search.delPressed.connect(self.delete_current)

        self.list.enterPressed.connect(self.choose_current)
        self.list.escPressed.connect(self.hide)
        self.list.delPressed.connect(self.delete_current)
        self.list.itemActivated.connect(lambda _item: self.choose_current())
        self.list.itemDoubleClicked.connect(lambda _item: self.choose_current())

    def refresh(self, query=""):
        q = (query or "").lower()
        self.filtered = [
            e for e in self.store.entries
            if not q or q in e["text"].lower()
        ]
        self.list.clear()
        for e in self.filtered:
            item = QListWidgetItem(preview_text(e))
            item.setData(Qt.UserRole, e["text"])
            self.list.addItem(item)
        if self.filtered:
            self.list.setCurrentRow(0)
        else:
            item = QListWidgetItem("（暂无记录）")
            item.setFlags(Qt.NoItemFlags)
            self.list.addItem(item)

    def move_selection(self, delta):
        count = len(self.filtered)
        if count <= 0:
            return
        row = self.list.currentRow()
        if row < 0:
            row = 0
        row = (row + delta) % count
        self.list.setCurrentRow(row)
        self.list.scrollToItem(self.list.item(row))

    def choose_current(self):
        item = self.list.currentItem()
        if item is None:
            return
        text = item.data(Qt.UserRole)
        if not isinstance(text, str) or not text:
            return
        self.hide()
        self.store.promote(text)
        self.controller.copy_and_paste(text)

    def delete_current(self):
        item = self.list.currentItem()
        if item is None:
            return
        text = item.data(Qt.UserRole)
        if not isinstance(text, str) or not text:
            return
        self.store.remove(text)
        self.refresh(self.search.text())

    def on_show(self):
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.refresh("")
        self.list.setCurrentRow(0 if self.filtered else -1)

        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(720, 520)
        x = screen.left() + (screen.width() - self.width()) // 2
        y = screen.top() + max(40, screen.height() // 7)
        self.move(x, y)

        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus()
        QTimer.singleShot(40, self._ensure_focus)

    def _ensure_focus(self):
        try:
            self.activateWindow()
            self.search.setFocus()
        except Exception:
            pass

    def closeEvent(self, event):
        event.ignore()
        self.hide()


class AppController(QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cb = app.clipboard()
        self.x11 = X11Bridge()
        self.store = HistoryStore()
        self._suppress = False
        self._prev_focus = 0
        self.dialog = HistoryDialog(self.store, self, self.x11)
        self.cb.dataChanged.connect(self.on_clipboard_changed)
        self._capture_current()

    def _capture_current(self):
        try:
            md = self.cb.mimeData()
            if md is not None and md.hasText():
                text = self.cb.text(QClipboard.Clipboard)
                if text and text.strip():
                    self.store.add(text)
        except Exception:
            pass

    def on_clipboard_changed(self):
        if self._suppress:
            return
        try:
            md = self.cb.mimeData()
            if md is None or not md.hasText():
                return
            text = self.cb.text(QClipboard.Clipboard)
        except Exception:
            return
        if not text or not text.strip():
            return
        if self.store.entries and self.store.entries[0]["text"] == text:
            return
        self.store.add(text)

    def toggle_show(self):
        dlg = self.dialog
        if dlg.isVisible():
            dlg.hide()
            return
        self._prev_focus = self.x11.input_focus()
        dlg.on_show()

    def copy_and_paste(self, text):
        self._suppress = True
        try:
            self.cb.setText(text, QClipboard.Clipboard)
        except Exception:
            pass
        log("selected %d chars -> clipboard" % len(text))
        QTimer.singleShot(500, self._clear_suppress)
        # 等 KWin 把焦点还给原来的窗口后，再判断能否安全地合成 Ctrl+V。
        QTimer.singleShot(280, self._paste_if_safe)

    def _clear_suppress(self):
        self._suppress = False

    def _active_window_geometry(self):
        try:
            out = subprocess.run(
                ["gdbus", "call", "--session", "--dest", "org.ukui.KWin",
                 "--object-path", "/KWin", "--method", "org.ukui.KWin.queryWindowInfo"],
                capture_output=True, text=True, timeout=2).stdout
            mw = re.search(r"'width': <(\d+)>", out)
            mh = re.search(r"'height': <(\d+)>", out)
            if mw and mh:
                return (int(mw.group(1)), int(mh.group(1)))
        except Exception:
            pass
        return None

    def _paste_if_safe(self):
        if not self.x11.dpy:
            return
        focus_geo = self.x11.focus_geometry()
        active_geo = self._active_window_geometry()
        if focus_geo and active_geo and focus_geo == active_geo:
            top = self.x11.focus_top_level()
            if top:
                self.x11.set_input_focus(top)
                QTimer.singleShot(60, self.x11.ctrl_v)
                log("auto-paste scheduled focus=%s active=%s top=%s" % (focus_geo, active_geo, hex(top)))
            else:
                log("auto-paste skipped: no x11 top-level")
        else:
            # 原生 Wayland 窗口没有可注入的 X11 焦点：不猜窗口，剪贴板已就绪，用户手动 Ctrl+V。
            log("auto-paste skipped focus=%s active=%s" % (focus_geo, active_geo))


class ClipService(QObject):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller

    @pyqtSlot()
    def Show(self):
        log("Show")
        self.controller.toggle_show()


def acquire_lock():
    os.makedirs(BASE_DIR, exist_ok=True)
    f = open(LOCK_FILE, "w")
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    f.write(str(os.getpid()))
    f.flush()
    return f


def main():
    lock = acquire_lock()
    if lock is None:
        print("clipboard-history already running", file=sys.stderr)
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName("ClipboardHistory")
    app.setQuitOnLastWindowClosed(False)

    controller = AppController(app)
    service = ClipService(controller)
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        print("cannot connect to session D-Bus", file=sys.stderr)
        return 1
    bus.registerService(SERVICE_NAME)
    bus.registerObject(OBJECT_PATH, service, QDBusConnection.ExportAllSlots)

    sys.exit(app.exec_())


if __name__ == "__main__":
    sys.exit(main())
