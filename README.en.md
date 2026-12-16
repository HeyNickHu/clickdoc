<div align="center">
  <h1><img src="src/clickdoc/reviewer/app.png" width="42" align="middle" alt=""> ClickDoc</h1>
  <p><strong>Turn clicks into step-by-step guides.</strong></p>
  <p>Each recorded click gets a screenshot, a red ring and a step number. Everything runs locally, without an account or AI service.</p>
  <a href="https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-0.5.1-macos-arm64.dmg"><img src="docs/download-mac-en.svg" width="220" alt="Download ClickDoc v0.5.1 for Mac (DMG)"></a>
  <p>Apple silicon · macOS 13+ · v0.5.1 · <a href="#install-on-mac">First launch</a></p>
  <p><a href="README.md">简体中文</a> · <a href="#cli-installation">Cross-platform CLI</a> · <a href="https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example.pdf">Sample PDF</a> · <a href="docs/guide.zh-CN.md">Manual (Chinese)</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="LICENSE">MIT</a></p>
</div>

**30-second demo** · Watch three clicks on a task board turn into three numbered steps, then edit and export the guide.

![Select the Orbit window, create a task after the countdown, stop recording from the floating toolbar, rename a step, draw an arrow, preview the guide and export Markdown, HTML and PDF](docs/walkthrough.gif)

**Download the sample guide** · [PDF (3 pages)](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example.pdf) · [Standalone HTML](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example.html) · [Markdown and images (ZIP)](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-example-markdown.zip)

Pick any format to see the finished task creation guide in Chinese. No installation required. For Markdown, unzip the archive and keep `README.md` next to `assets/`.

The demo includes English captions over the Chinese interface. It uses a fictional Orbit board, a sample folder and recreations of the Mac countdown and floating toolbar.

[View the full GIF](docs/walkthrough.gif) · [Light editor](docs/editor.png) · [Dark editor](docs/editor-dark.png) · [PDF preview](docs/pdf-preview.png)

## Install on Mac

Requires **Apple silicon (M series) and macOS 13 or later**. Check your chip in  → About This Mac. Python is bundled. Intel Mac users can use the CLI below.

**1. Download and install**

**[⬇ Download the ClickDoc v0.5.1 DMG](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-0.5.1-macos-arm64.dmg)**

Open the DMG and drag **ClickDoc** onto **Applications**. Once copying finishes, eject the disk image and launch ClickDoc from Applications.

To upgrade, quit `clickdoc.app` and replace it in the same folder. Keep only one copy. macOS may ask you to grant permissions again.

<p align="center"><img src="docs/mac-install.png" width="560" alt="Installation diagram showing ClickDoc on the left and Applications on the right"></p>

**2. First launch**　This community build uses an ad hoc signature and has not been notarized by Apple. If macOS cannot verify the developer or check the app, first confirm you have an unmodified copy from [this project's GitHub Releases](https://github.com/HeyNickHu/clickdoc/releases/tag/v0.5.1). Only if you trust the download, go to **System Settings → Privacy &amp; Security**, find ClickDoc, select **Open Anyway** and confirm. Stop if macOS reports malware, the file is damaged or the checksum differs. [Apple's instructions](https://support.apple.com/en-us/102445)

**3. Enable recording**　Choose **新建录制** (New recording). Use each **前往设置** button to grant ClickDoc Accessibility and Screen Recording (Screen &amp; System Audio Recording on some versions). Return to ClickDoc and choose **重新检查**. Quit and reopen if prompted. Editing existing projects does not require these permissions.

<p align="center"><img src="docs/mac-permissions.png" width="440" alt="New recording dialog with separate settings buttons for Accessibility and Screen Recording"></p>

**Updates**　Quit ClickDoc and replace the app in its original location. Projects stay in `~/.clickdoc`. macOS may ask again for launch approval or recording permissions.

## CLI installation

Use a graphical desktop with Python 3.10 or later. Run these commands from the repository root, preferably in a virtual environment.

```bash
python -m pip install -e .
clickdoc record -t "Create your first project" -o ./first-guide
```

With uv, run `uv run clickdoc record`. Run `clickdoc` alone to open the project library.

## Create your first guide

1. **Record.** Switch to the target window during the countdown. The default mode records left clicks inside that window while it is active. Press Ctrl+C or choose **结束** on the floating toolbar. In the Mac app, ⌃⌥R starts and stops quick recording.
2. **Edit.** Drag steps to reorder them. Labels renumber automatically. Use **补录** to insert a missing action. Add text-only steps, crop screenshots, mask private information or draw arrows. The editor saves drafts locally. The Mac app has its own window. The CLI opens a loopback page in your browser.
3. **Review and share.** Check the images, window names and captions in **预览文档**. Select **保存并导出** and choose formats and a folder.

| Use | Format | Files to share |
| --- | --- | --- |
| Code repository | Markdown | `README.md` and the adjacent `assets/` directory |
| Offline reading | HTML | `guide.html` with embedded images |
| Printing and archiving | A4 PDF | `guide.pdf` with page previews in the editor |

## Compare documentation tools

| Tool | Capture | Sharing and export |
| --- | --- | --- |
| **ClickDoc** | Mac app or CLI on macOS, Windows and Linux (X11) | Local Markdown with images, standalone HTML and A4 PDF |
| [Scribe](https://scribe.com/pricing) | Web on Basic, desktop on Pro Personal | Links and embeds, plus PDF, HTML and Markdown on Pro Personal |
| [FlowDoc](https://github.com/avin045/FlowDoc#readme) | Windows app, Linux source build or Chrome and Edge extensions | PDF, Word, HTML and Markdown |
| [StepCast](https://github.com/markusleben/StepCast#readme) | macOS menu bar app | HTML, Markdown and PDF |

For an internal walkthrough, mask sensitive fields in ClickDoc, check the preview and send just `guide.html`. Your teammate can open it offline in a browser.

## Working with projects

```bash
clickdoc list
clickdoc edit 0123456789ab
clickdoc export 0123456789ab -f html -f pdf -o ./revised
clickdoc record --temporary
clickdoc record --help
```

Replace the sample ID with one from `clickdoc list`. Drafts and the original images live in `~/.clickdoc` by default. The library can recover interrupted recordings up to the last saved checkpoint. Use temporary recording to skip persistence in the library.

**Project backups contain unredacted originals.** Share reviewed exports. Check notifications and overlapping windows before capturing a full display or region. The recording, editor, preview and export pipelines run locally without an account, model or internet connection. The manual update check contacts GitHub for the latest release. External links open in your default browser.

## Platform notes

- **macOS** targets macOS 13+ and has been tested on Apple silicon. Grant Accessibility and Screen Recording to ClickDoc, or to the terminal for CLI capture. Restart the relevant app if requested.
- **Windows** uses the CLI and an interactive desktop. Protected content and elevated windows may be unavailable.
- **Linux** requires an X11 desktop with an active window manager. Choose an Xorg session if you normally use Wayland.

### Build for your own Mac

With Xcode Command Line Tools and uv installed, run the following in a logged-in desktop session. The initialization step creates a dedicated non-exportable signing key in your login keychain. Keep this key for subsequent upgrades.

```bash
uv venv --managed-python --python 3.11 build/macos-env
uv pip install --python build/macos-env/bin/python -r packaging/macos/requirements.txt -e .
build/macos-env/bin/python packaging/macos/local_sign.py init
PYTHON=build/macos-env/bin/python packaging/macos/build.sh --local
```

Quit ClickDoc. Copy `ClickDoc.app` from the image in `dist/local/` to `~/Applications`. For upgrades, reinstall the updated dependencies and build again with the same key. Replace the app at the same path. To uninstall, quit and remove just the app. Your library and exports remain separate. Switching signing channels may require fresh permission grants.

## Development

```bash
python -m pip install -e '.[test]'
python -m pytest -q
ruff check src tests packaging
```

[Browser tests](docs/guide.zh-CN.md#开发和测试) · [Mac distribution notes](docs/macos-release.md) · [Media kit](docs/media-kit.md) · [Report an issue](https://github.com/HeyNickHu/clickdoc/issues) · [MIT license](LICENSE)

Created by [HeyNickHu](https://github.com/HeyNickHu) with development and testing assistance from [Codex](https://github.com/codex).

<details>
<summary>Advanced options · Verify the Mac installer (optional)</summary>

You only need the DMG to install ClickDoc. To verify the download before installing, save the [SHA-256 checksum file](https://github.com/HeyNickHu/clickdoc/releases/download/v0.5.1/clickdoc-0.5.1-macos-arm64.dmg.sha256) in the same folder as the DMG. Keep both original filenames. Open Terminal in that folder and run the following command.

```bash
shasum -a 256 -c clickdoc-0.5.1-macos-arm64.dmg.sha256
```

`OK` means the checksum matches. If verification fails, stop the installation and download the files again from GitHub.

</details>
