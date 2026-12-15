import { execFile, spawn } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { access, chmod, copyFile, mkdir, readFile, unlink, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'

const execFileAsync = promisify(execFile)
const PACKAGE_DIR = path.dirname(fileURLToPath(import.meta.url))
const VERSION = JSON.parse(readFileSync(path.join(PACKAGE_DIR, 'package.json'), 'utf8')).version
const HOME = os.homedir()
const DATA_DIR = process.env.CLIPBOARD_HISTORY_DIR
  ?? path.join(HOME, '.local', 'share', 'dsh-clipboard-history-ukui')
const LEGACY_DIR = path.join(HOME, '.local', 'share', 'clipboard-history')
const AUTOSTART_DIR = path.join(HOME, '.config', 'autostart')
const AUTOSTART_FILE = path.join(AUTOSTART_DIR, 'dsh-clipboard-history-ukui.desktop')
const LEGACY_AUTOSTART = path.join(AUTOSTART_DIR, 'clipboard-history.desktop')
const RUNTIME_FILES = [
  ['cliphistd.py', 0o700],
  ['kwin-shortcut.js', 0o644],
  ['start.sh', 0o755],
]

async function run(command, args, timeout = 5000) {
  const { stdout } = await execFileAsync(command, args, { timeout })
  return stdout.trim()
}

async function exists(file) {
  try {
    await access(file)
    return true
  } catch {
    return false
  }
}

async function stopDaemon(dir) {
  try {
    const pid = Number.parseInt((await readFile(path.join(dir, 'lock'), 'utf8')).trim(), 10)
    if (!Number.isInteger(pid) || pid <= 1) return
    const cmdline = await readFile(`/proc/${pid}/cmdline`, 'utf8').catch(() => '')
    if (cmdline.includes(path.join(dir, 'cliphistd.py'))) {
      process.kill(pid, 'SIGTERM')
      await new Promise(resolve => setTimeout(resolve, 300))
    }
  } catch {
    // 没有 lock 或进程已退出
  }
}

/**
 * 兼容从早期独立脚本版剪贴板历史升级：保留历史，停掉旧 daemon/自启动，
 * 卸载旧 KWin 脚本并注销旧全局快捷键，避免 Win+V 绑定冲突。
 */
async function cleanupLegacy() {
  const newHistory = path.join(DATA_DIR, 'history.json')
  const oldHistory = path.join(LEGACY_DIR, 'history.json')
  if (!(await exists(newHistory)) && await exists(oldHistory)) {
    await mkdir(DATA_DIR, { recursive: true })
    await copyFile(oldHistory, newHistory)
    await chmod(newHistory, 0o600)
  }

  await stopDaemon(LEGACY_DIR)
  try {
    const loaded = await run('gdbus', [
      'call', '--session', '--dest', 'org.ukui.KWin', '--object-path', '/Scripting',
      '--method', 'org.ukui.kwin.Scripting.isScriptLoaded', 'cliphist',
    ])
    if (loaded.includes('true')) {
      await run('gdbus', [
        'call', '--session', '--dest', 'org.ukui.KWin', '--object-path', '/Scripting',
        '--method', 'org.ukui.kwin.Scripting.unloadScript', 'cliphist',
      ])
    }
  } catch {
    // 非 UKUI/KWin 环境或 KWin 尚未就绪
  }
  for (const action of ['ClipboardHistoryWinV', 'ClipboardHistoryTest']) {
    try {
      await run('gdbus', [
        'call', '--session', '--dest', 'org.kde.kglobalaccel', '--object-path', '/kglobalaccel',
        '--method', 'org.kde.KGlobalAccel.unregister', 'ukui-kwin', action,
      ])
    } catch {
      // 旧动作不存在
    }
  }
  try {
    await unlink(LEGACY_AUTOSTART)
  } catch {
    // 旧自启动文件不存在
  }
}

async function installRuntime() {
  await mkdir(DATA_DIR, { recursive: true })
  const versionFile = path.join(DATA_DIR, 'plugin-version')
  const installedVersion = await readFile(versionFile, 'utf8').catch(() => '')
  if (installedVersion.trim() && installedVersion.trim() !== VERSION) {
    await stopDaemon(DATA_DIR)
  }

  for (const [name, mode] of RUNTIME_FILES) {
    const dest = path.join(DATA_DIR, name)
    await copyFile(path.join(PACKAGE_DIR, 'assets', name), dest)
    await chmod(dest, mode)
  }
  await writeFile(versionFile, `${VERSION}\n`, { mode: 0o644 })

  await mkdir(AUTOSTART_DIR, { recursive: true })
  const startScript = path.join(DATA_DIR, 'start.sh')
  const desktop = [
    '[Desktop Entry]',
    'Type=Application',
    'Name=剪贴板历史（Win+V）',
    'Comment=由 DeepSeek Harness 插件 dsh-clipboard-history-ukui 提供',
    `Exec=/bin/bash ${startScript}`,
    'Icon=edit-paste',
    'Terminal=false',
    'NoDisplay=true',
    'X-GNOME-Autostart-enabled=true',
    'X-UKUI-Autostart-enabled=true',
    '',
  ].join('\n')
  await writeFile(AUTOSTART_FILE, desktop, { mode: 0o644 })
}

function startRuntime() {
  const child = spawn('/bin/bash', [path.join(DATA_DIR, 'start.sh')], {
    detached: true,
    stdio: 'ignore',
    env: { ...process.env, CLIPBOARD_HISTORY_DIR: DATA_DIR },
  })
  child.unref()
}

async function activate() {
  if (process.platform !== 'linux') return
  const desktop = `${process.env.XDG_CURRENT_DESKTOP ?? ''} ${process.env.DESKTOP_SESSION ?? ''}`.toLowerCase()
  if (!desktop.includes('ukui')) {
    console.warn('[dsh-clipboard-history-ukui] 当前桌面不是 UKUI，跳过剪贴板历史集成')
    return
  }
  if (!process.env.DISPLAY && !process.env.WAYLAND_DISPLAY) {
    console.warn('[dsh-clipboard-history-ukui] 未检测到图形会话，跳过启动')
    return
  }

  await cleanupLegacy()
  await installRuntime()
  startRuntime()
}

function registerCommand(ctx) {
  const commands = typeof ctx.get === 'function' ? ctx.get('commands') : undefined
  if (!commands || typeof commands.register !== 'function') return

  ctx.effect(() => commands.register({
    name: 'clipboard',
    description: '显示系统剪贴板历史（Win+V）',
    input: { hint: '' },
    async handler() {
      if (process.platform !== 'linux') {
        return { kind: 'error', text: '剪贴板历史仅支持银河麒麟 / UKUI Wayland 桌面。' }
      }
      try {
        await run('gdbus', [
          'call', '--session', '--dest', 'org.dsh.ClipboardHistory',
          '--object-path', '/ClipboardHistory',
          '--method', 'local.ClipboardHistory.ClipService.Show',
        ])
        return { kind: 'success', text: '已调出剪贴板历史。↑↓ 选择，Enter 粘贴，Esc 关闭。' }
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error)
        return { kind: 'error', text: `无法调出剪贴板历史：${message}` }
      }
    },
  }), 'dsh-clipboard-history-ukui: /clipboard command')
}

export const name = 'dsh-clipboard-history-ukui'

export function apply(ctx) {
  registerCommand(ctx)
  void activate().catch((error) => {
    const message = error instanceof Error ? error.message : String(error)
    console.warn(`[dsh-clipboard-history-ukui] 初始化失败：${message}`)
  })
}
