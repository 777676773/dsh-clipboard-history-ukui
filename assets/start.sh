#!/bin/bash
# 启动剪贴板历史 daemon，并把 Win+V 脚本载入 UKUI KWin。
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export CLIPBOARD_HISTORY_DIR="${CLIPBOARD_HISTORY_DIR:-$DIR}"
export DISPLAY="${DISPLAY:-:0}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export QT_QPA_PLATFORM=xcb

# 1) daemon（已运行则不重复启动）
if ! pgrep -u "$USER" -f "$DIR/cliphistd.py" >/dev/null 2>&1; then
    nohup python3 "$DIR/cliphistd.py" >>"$DIR/daemon.log" 2>&1 < /dev/null &
    disown 2>/dev/null || true
fi

# 2) KWin 脚本（等待 KWin 的 D-Bus 服务就绪）
for _ in $(seq 1 40); do
    loaded=$(gdbus call --session --dest org.ukui.KWin --object-path /Scripting \
        --method org.ukui.kwin.Scripting.isScriptLoaded dshclip 2>/dev/null || true)
    case "$loaded" in
        *true*) exit 0 ;;
    esac
    if gdbus call --session --dest org.ukui.KWin --object-path /Scripting \
        --method org.ukui.kwin.Scripting.loadScript "$DIR/kwin-shortcut.js" dshclip >/dev/null 2>&1; then
        gdbus call --session --dest org.ukui.KWin --object-path /Scripting \
            --method org.ukui.kwin.Scripting.start >/dev/null 2>&1
        exit 0
    fi
    sleep 0.5
done
exit 0
