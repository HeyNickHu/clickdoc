<div align="center">
  <h1><img src="src/clickdoc/reviewer/app.png" width="42" align="middle" alt=""> ClickDoc</h1>
  <p><strong>操作一遍，自动生成图文教程。</strong></p>
  <p>每次有效点击自动截图、圈出位置并编号。全程在本机处理，无需账号或 AI 服务。</p>
  <a href="https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-0.5.1-macos-arm64.dmg"><img src="docs/download-mac.svg" width="180" alt="下载 ClickDoc v0.5.1 Mac 版 DMG"></a>
  <p>Apple 芯片 · macOS 13+ · v0.5.1 · <a href="#安装-mac-版">首次打开说明</a></p>
  <p><a href="README.en.md">English</a> · <a href="#命令行安装">跨平台 CLI</a> · <a href="https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example.pdf">示例 PDF</a> · <a href="docs/guide.zh-CN.md">使用手册</a> · <a href="CHANGELOG.md">更新日志</a> · <a href="LICENSE">MIT</a></p>
</div>

**30 秒演示**　从新建录制到导出指南，看板上的三次点击变成三个带编号的步骤。

![选择 Orbit 窗口，倒计时后创建任务，用悬浮条结束录制，修改步骤标题、添加箭头，预览并导出 Markdown、HTML 和 PDF](docs/walkthrough.gif)

**下载演示成品**　[PDF（3 页）](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example.pdf) · [单文件 HTML](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example.html) · [Markdown 和配图（ZIP）](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example-markdown.zip)

任选一种即可查看《如何在看板中创建任务》，无需安装 ClickDoc。解压 Markdown 版后，请将 `README.md` 和 `assets/` 放在一起。

演示使用虚构的 Orbit 看板和示例目录，倒计时与悬浮条按 Mac 版界面还原。

[查看完整动图](docs/walkthrough.gif) · [浅色编辑器](docs/editor.png) · [深色编辑器](docs/editor-dark.png) · [PDF 预览](docs/pdf-preview.png)

## 安装 Mac 版

适用于 **Apple 芯片（M 系列）和 macOS 13 或更高版本**。在  →「关于本机」中查看芯片类型。安装包内置 Python，全程可用图形界面完成。Intel Mac 请使用下方的命令行版本。

**1. 下载并安装**

**[⬇ 下载 ClickDoc v0.5.1 DMG](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-0.5.1-macos-arm64.dmg)**

打开下载的 DMG，将左侧的 **ClickDoc** 拖到右侧的 **Applications（应用程序）**。复制完成后推出磁盘映像，从「应用程序」打开 ClickDoc。

从旧版升级时，请先退出 `clickdoc.app`，在原安装位置替换它，避免同时保留两份应用。更新后 macOS 可能会要求重新授权。

<p align="center"><img src="docs/mac-install.png" width="560" alt="安装示意图，将 ClickDoc 图标拖到右侧的应用程序文件夹"></p>

**2. 首次打开**　社区版使用临时签名，未经 Apple 公证。若 macOS 提示无法验证开发者或无法检查应用，请先确认文件来自[本项目的 GitHub Releases](https://github.com/HeyNickHu/clickdoc/releases/tag/v0.5.1) 且未被篡改。仅在确认可信后，打开 **系统设置 → 隐私与安全性**，找到 ClickDoc，点「仍要打开」并确认。若系统报告恶意软件、文件损坏或校验不一致，请停止安装。[Apple 官方说明](https://support.apple.com/zh-cn/102445)

**3. 开启录制权限**　点击「新建录制」，分别点「前往设置」，为 ClickDoc 开启「辅助功能」和「屏幕录制」（部分系统称为「屏幕与系统音频录制」）。回到应用点「重新检查」，按系统提示退出并重新打开。仅编辑已有项目时可以跳过这一步。

<p align="center"><img src="docs/mac-permissions.png" width="440" alt="新建录制窗口，辅助功能和屏幕录制右侧各有一个前往设置按钮"></p>

**更新**　先退出 ClickDoc，再将新版拖到原安装位置并替换。项目保留在 `~/.clickdoc`。更新后 macOS 可能再次要求确认打开或授权。

## 命令行安装

使用 Python 3.10+ 在源码根目录执行以下命令。也可以[从源码构建固定本机签名的 Mac 版](docs/guide.zh-CN.md#在-mac-上构建本机试用版)。

```bash
python -m pip install -e .
clickdoc record -t "创建第一个项目" -o ./first-guide
```

已安装 uv 时可直接运行 `uv run clickdoc record`。运行 `clickdoc` 可打开项目库，继续上次编辑。

## 制作第一份指南

1. **录制**　倒计时内切到目标窗口。默认只记录该窗口内的左键点击。按 Ctrl+C 停止，或点击悬浮条的「结束」。Mac 应用也可按 ⌃⌥R 开始或结束快速录制。
2. **编辑**　拖动步骤调整顺序，编号随之更新。用「补录」补齐遗漏的操作，插入纯文字说明，裁剪图片、打码或添加箭头。草稿自动保存在本机。
3. **分享**　在预览中核对截图、窗口名和说明。点「保存并导出」，选择格式和文件夹。Mac 应用在独立窗口内完成编辑，CLI 使用本机浏览器。

| 使用场景 | 选择格式 | 需要分享的文件 |
| --- | --- | --- |
| 提交到代码仓库 | Markdown | `README.md` 和同目录的 `assets/` |
| 离线发送给同事 | HTML | `guide.html`，图片已内嵌 |
| 打印或归档 | A4 PDF | `guide.pdf`，支持分页预览 |

## 同类工具对比

| 工具 | 录制方式 | 分享与导出 |
| --- | --- | --- |
| **ClickDoc** | Mac 桌面应用，或在 macOS、Windows、Linux（X11）使用 CLI | 本机生成 Markdown 和配图、单文件 HTML、A4 PDF |
| [Scribe](https://scribe.com/pricing) | Basic 支持网页录制，Pro Personal 支持桌面录制 | 链接分享与嵌入，Pro Personal 可导出 PDF、HTML、Markdown |
| [FlowDoc](https://github.com/avin045/FlowDoc#readme) | Windows 桌面版、Linux 源码构建版或 Chrome、Edge 扩展 | PDF、Word、HTML、Markdown |
| [StepCast](https://github.com/markusleben/StepCast#readme) | macOS 菜单栏应用 | HTML、Markdown、PDF |

如果要给同事发一份内网操作指南，可以在 ClickDoc 里给敏感字段打码，核对预览后只发送 `guide.html`。收件人用浏览器离线打开即可。

## 平台与隐私

- **macOS**　桌面应用面向 macOS 13+，在 Apple 芯片上测试。请为 ClickDoc 开启「辅助功能」和「屏幕录制」。从命令行录制时请授权对应的终端。
- **Windows 与 Linux**　使用 CLI 和图形桌面。Linux 需要 X11，原生 Wayland 会话请切换到 Xorg。[查看平台限制](docs/guide.zh-CN.md#系统支持与权限)
- **本机处理**　录制、编辑、预览和导出无需账号、模型或联网。仅手动检查更新时向 GitHub 查询版本，外部链接由默认浏览器打开。
- **原图保护**　默认项目库 `~/.clickdoc` 和 `.clickdoc` 备份包含未打码原图。对外请分享审核后的成品。一次性录制可用 `clickdoc record --temporary`。

## 开发与反馈

```bash
python -m pip install -e '.[test]'
python -m pytest -q
ruff check src tests packaging
```

[浏览器测试](docs/guide.zh-CN.md#开发和测试) · [macOS 构建与升级](docs/macos-release.md) · [推广素材](docs/media-kit.md) · [报告问题](https://github.com/HeyNickHu/clickdoc/issues) · [MIT 许可](LICENSE)

由 [HeyNickHu](https://github.com/HeyNickHu) 发起，开发与测试得到 [Codex](https://github.com/codex) 协助。

<details>
<summary>高级选项 · 校验 Mac 安装包（可选）</summary>

安装只需下载 DMG。如果想在安装前检查文件完整性，请将 [SHA-256 校验文件](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-0.5.1-macos-arm64.dmg.sha256) 和 DMG 放在同一文件夹中，保留原文件名。在该文件夹打开终端，运行以下命令。

```bash
shasum -a 256 -c clickdoc-0.5.1-macos-arm64.dmg.sha256
```

显示 `OK` 表示校验通过。若校验失败，请停止安装并从 GitHub 重新下载。

</details>
