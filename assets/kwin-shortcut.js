// 由 UKUI KWin 在运行时加载：Win+V 调用剪贴板历史 daemon 的 D-Bus Show 方法。
// 动作名带版本，KWin 不会为已存在的同名动作重新绑定快捷键。
registerShortcut("DshClipboardHistoryWinV", "Clipboard History", "Meta+V", function() {
    callDBus("org.dsh.ClipboardHistory", "/ClipboardHistory",
             "local.ClipboardHistory.ClipService", "Show");
});
