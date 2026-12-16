<div align="center">
  <img src="src/clickdoc/reviewer/app.png" width="88" alt="clickdoc">
  <h1>clickdoc</h1>
  <p><strong>操作一遍，写好一份图文指南。</strong></p>
  <p>macOS 桌面应用 · 跨平台 Python CLI · MIT</p>
  <p><a href="README.en.md">English</a> · <a href="docs/guide.zh-CN.md">完整使用手册</a> · <a href="CHANGELOG.md">更新日志</a></p>
</div>

clickdoc 在每次有效点击时截取目标窗口，自动圈出点击位置并标上步骤编号。去掉多余步骤，补上关键说明，就能把同一次操作整理成团队入门手册、产品教程或客服答复。

![从看板创建任务开始，逐步编辑、预览并导出三种文档](docs/walkthrough.gif)

演示使用虚构的 Orbit 看板和示例目录。查看大图 · [浅色编辑器](docs/editor.png) · [深色编辑器](docs/editor-dark.png) · [PDF 预览](docs/pdf-preview.png)

## 第一次使用

**[下载 v0.5.0](https://github.com/HeyNickHu/clickdoc/releases/tag/v0.5.0)**，本次提供 Python 安装包和源码。Mac 桌面应用暂未提供签名公证的 DMG。可以[在 Mac 上自行构建](docs/guide.zh-CN.md#在-mac-上构建本机试用版)，或在源码根目录用 Python 3.10+ 运行以下命令。

```bash
python -m pip install -e .
clickdoc record -t "创建第一个项目" -o ./first-guide
```

已安装 uv 时可直接运行 `uv run clickdoc record`。运行 `clickdoc` 可打开项目库，继续上次编辑。

1. **录制**　倒计时内切到目标窗口。默认只记录该窗口内的左键点击。按 Ctrl+C 停止，或点击悬浮条的「结束」。Mac 应用也可按 ⌃⌥R 开始或结束快速录制。
2. **编辑**　拖动步骤调整顺序，编号随之更新。用「补录」补齐遗漏的操作，插入纯文字说明，裁剪图片、打码或添加箭头。草稿自动保存在本机。
3. **分享**　在预览中核对截图、窗口名和说明。点「保存并导出」，选择格式和文件夹。Mac 应用在独立窗口内完成编辑，CLI 使用本机浏览器。

| 使用场景 | 选择格式 | 需要分享的文件 |
| --- | --- | --- |
| 提交到代码仓库 | Markdown | `README.md` 和同目录的 `assets/` |
| 离线发送给同事 | HTML | `guide.html`，图片已内嵌 |
| 打印或归档 | A4 PDF | `guide.pdf`，支持分页预览 |

## 平台与隐私

- **macOS**　桌面应用面向 macOS 13+，在 Apple 芯片上测试。请为 clickdoc 开启「辅助功能」和「屏幕录制」。从命令行录制时请授权对应的终端。
- **Windows 与 Linux**　使用 CLI 和图形桌面。Linux 需要 X11，原生 Wayland 会话请切换到 Xorg。[查看平台限制](docs/guide.zh-CN.md#系统支持与权限)
- **本机处理**　录制、编辑、预览和导出无需账号、模型或联网。仅手动检查更新时向 GitHub 查询版本，外部链接由默认浏览器打开。
- **原图保护**　默认项目库 `~/.clickdoc` 和 `.clickdoc` 备份包含未打码原图。对外请分享审核后的成品。一次性录制可用 `clickdoc record --temporary`。

## 开发与反馈

```bash
python -m pip install -e '.[test]'
python -m pytest -q
ruff check src tests packaging
```

[浏览器测试](docs/guide.zh-CN.md#开发和测试) · [macOS 构建与升级](docs/macos-release.md) · [报告问题](https://github.com/HeyNickHu/clickdoc/issues) · [MIT 许可](LICENSE)

由 [HeyNickHu](https://github.com/HeyNickHu) 发起，开发与测试得到 [Codex](https://github.com/codex) 协助。
