# 剪贴板历史（Win+V）

![剪贴板历史弹窗示意](preview.svg)

在银河麒麟 / UKUI Wayland 桌面按 **Win+V** 调出可搜索的剪贴板历史，找回之前复制过的文字，选中即可粘贴。

## 主要特性

- 常驻守护进程监听 XWayland 剪贴板，与原生 Wayland 应用双向同步，默认保留最近 100 条文本记录。
- KWin 脚本注册全局快捷键 **Meta+V**，通过 D-Bus 弹出历史窗口。
- 支持关键词搜索、`↑` `↓` 选择、`Enter` 粘贴、`Delete` / `Ctrl+Delete` 删除、`Esc` 关闭。
- 选中条目后写回系统剪贴板；X11 / XWayland 窗口自动发送 Ctrl+V，原生 Wayland 窗口则等待手动按一次 Ctrl+V。
- DSH 内可用 `/clipboard` 命令打开同一个弹窗。

## 环境要求

- 银河麒麟 / UKUI 桌面，UKUI KWin（Wayland 会话 + XWayland）。
- 系统自带 `python3`、PyQt5（`QtWidgets`、`QtDBus`）、`gdbus`、`libX11`、`libXtst`。
- DeepSeek Harness `^0.3.0-rc.2`。

## 安装

```bash
dsh plugin --profile web add github:777676773/dsh-clipboard-history-ukui
```

也可以在 DSH 插件管理器中添加本目录安装（`plugin_manager action: install_bundle target: <本目录绝对路径>`）。

插件会把运行时文件安装到 `~/.local/share/dsh-clipboard-history-ukui/`，写入自启动项 `~/.config/autostart/dsh-clipboard-history-ukui.desktop`，并启动守护进程、加载 KWin 快捷键脚本。插件也会自动接管早期独立脚本版（`~/.local/share/clipboard-history/`）留下的历史与快捷键。

## 数据、隐私与卸载

- 历史文件：`~/.local/share/dsh-clipboard-history-ukui/history.json`（权限 0600，仅保存在本机）。
- 日志：同目录 `daemon.log`。
- 插件不在本地记录之外发送任何剪贴板数据，也不包含遥测。
- 卸载时先禁用/移除插件，再删除上述数据目录、自启动文件，并在 KWin 中卸载 `dshclip` 脚本、注销 `ukui-kwin` 的 `DshClipboardHistoryWinV` 动作。

## 已知限制

- 仅支持 UKUI KWin 桌面；其他桌面环境会跳过启动。
- 只记录文本，不支持图片或文件。
- 原生 Wayland 窗口不能自动发送 Ctrl+V，需要手动确认粘贴。
