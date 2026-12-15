# 上架到 dsh-market

仓库：<https://github.com/777676773/dsh-clipboard-history-ukui>

DSH 插件市场（dsh-market）展示的是 [awesome-dsh-plugin](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin) 仓库里的条目。
**上架 = 向该仓库提一个 PR，只新增 `data/plugins/777676773__dsh-clipboard-history-ukui.yml`**；不需要向 dshmarket 仓库提条目。

## 已完成

- 公开仓库 `777676773/dsh-clipboard-history-ukui`（含 `dsh.bundle` 清单、插件代码、`assets/icon-512.png`）。
- GitHub Release `v1.0.0`，附件 `dsh-clipboard-history-ukui-1.0.0.tgz`。
- 投稿条目内容见 [entry.yml](entry.yml)，直接复制为 awesome 仓库的 `data/plugins/777676773__dsh-clipboard-history-ukui.yml`。

## 还需满足 / 操作

1. 仓库创建满 **1 天**，并设置 topic `dsh-plugin`（已添加）。
   仓库创建于 2026-12-15 11:15（Asia/Shanghai），**2026-12-16 11:15 之后**再提交 PR。
2. Fork `awesome-dsh-plugin/awesome-dsh-plugin`。
3. 在 fork 里新增 `data/plugins/777676773__dsh-clipboard-history-ukui.yml`，内容复制 `market/entry.yml`。
4. 向 `awesome-dsh-plugin/awesome-dsh-plugin` 的 `main` 分支提交 PR，一个 PR 只提交这一个 yml。
5. 合并后站点和 dsh-market 会自动收录，通常一天内生效。

## 安装验证

```bash
dsh plugin --profile web add github:777676773/dsh-clipboard-history-ukui
# 或使用 Release 附件
dsh plugin --profile web add https://github.com/777676773/dsh-clipboard-history-ukui/releases/download/v1.0.0/dsh-clipboard-history-ukui-1.0.0.tgz
```
