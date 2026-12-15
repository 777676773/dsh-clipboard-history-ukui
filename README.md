# 剪贴板历史（Win+V）— dsh-clipboard-history-ukui

DeepSeek Harness 插件：在银河麒麟 / UKUI Wayland 桌面按 **Win+V** 打开可搜索的剪贴板历史，选中条目即可粘贴。

![剪贴板历史弹窗示意](docs/preview.svg)

## 功能

- 常驻守护进程监听 XWayland 的 X11 剪贴板（与原生 Wayland 应用双向同步），最多保存最近 100 条文本记录。
- KWin 脚本注册全局快捷键 **Meta+V**，调用守护进程的 D-Bus `Show` 方法弹出历史窗口。
- 弹窗内可搜索；`↑` `↓` 选择、`Enter` 粘贴、`Delete` / `Ctrl+Delete` 删除、`Esc` 关闭。
- 选择条目后内容会写回系统剪贴板。对于 X11 / XWayland 应用会尝试自动发送 Ctrl+V；原生 Wayland 窗口无法注入按键，内容已就绪，再手动按一次 Ctrl+V 即可。
- 在 DSH 中可用 `/clipboard` 命令调出同一个弹窗。

## 环境要求

- 银河麒麟 / UKUI 桌面，使用 UKUI KWin（Wayland 会话 + XWayland）。
- 系统自带 `python3`、PyQt5（`PyQt5.QtWidgets`、`PyQt5.QtDBus`）、`gdbus`、`libX11`、`libXtst`。
- DeepSeek Harness `^0.3.0-rc.2`。

## 安装

从 GitHub 安装：

```bash
dsh plugin --profile web add github:777676773/dsh-clipboard-history-ukui
```

也可以在 DSH 插件管理器中添加本目录安装（`plugin_manager action: install_bundle target: <本目录绝对路径>`）。

启用插件后，它会把运行时文件安装到 `~/.local/share/dsh-clipboard-history-ukui/`，写入自启动项 `~/.config/autostart/dsh-clipboard-history-ukui.desktop`，并启动守护进程、加载 KWin 快捷键脚本。插件也会自动接管早期独立脚本版（`~/.local/share/clipboard-history/`）留下的历史与快捷键。

## 数据与卸载

- 历史文件：`~/.local/share/dsh-clipboard-history-ukui/history.json`（权限 0600，仅本机文本）。
- 日志：同目录 `daemon.log`。
- 如需彻底卸载，先禁用/移除插件，再删除上述数据目录、自启动文件，并在 KWin 中卸载 `dshclip` 脚本、注销 `ukui-kwin` 的 `DshClipboardHistoryWinV` 动作。

## 已知限制

- 仅支持 UKUI KWin 桌面；其他桌面环境会跳过启动。
- 只记录文本，不支持图片/文件。
- 原生 Wayland 窗口不能自动发送 Ctrl+V，需手动确认粘贴。
- 快捷键与 DSH 一样依赖当前图形会话；在不同机器上由各自桌面环境配置。

MIT License.
