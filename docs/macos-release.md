# macOS 发行与升级

## 用户如何更新

从 [GitHub Releases](https://github.com/HeyNickHu/clickdoc/releases) 选择与本机架构匹配的 DMG，退出 ClickDoc，再将新版拖到原安装位置并替换。项目默认保存在 `~/.clickdoc`，更新时无需删除项目。首次安装参见[图文指南](../README.md#安装-mac-版)。

社区版采用 Ad-hoc 临时签名，未经 Apple 公证。首次启动可能遇到开发者验证提示，更新后也可能需要重新确认打开或授予辅助功能、屏幕录制权限。即使 Bundle ID 相同，临时签名也无法保证权限继承。切换签名渠道前请退出旧版，避免同时运行多份副本。

## 构建渠道

| 构建命令参数 | Bundle ID | 产物用途 |
| --- | --- | --- |
| `--local` 或无参数 | `io.github.heynickhu.clickdoc.local` | 本人使用，固定本机证书，见 [README](guide.zh-CN.md#在-mac-上构建本机试用版) |
| `--adhoc` | `io.github.heynickhu.clickdoc.testing` | 临时测试，重新构建可能需要重新授权 |
| `--community` | `io.github.heynickhu.clickdoc` | GitHub 社区版，临时签名，无需开发者证书 |
| `--release` | `io.github.heynickhu.clickdoc` | Apple 公证版，固定 Apple 团队，使用 Developer ID Application 签名和公证 |

当前构建使用 `ClickDoc.app` 和显示名 **ClickDoc**。可执行文件仍为 `Contents/MacOS/clickdoc`。v0.5.0 安装包中的旧名称为 `clickdoc.app`。在区分大小写的磁盘上更新时，请先退出旧版，将旧应用改名为 `ClickDoc.app` 再原位替换，避免同时保留两份应用。本地更新请继续使用原签名渠道，在原路径替换应用。源码用户可以按使用手册建立自己的本机签名身份。请保留原登录钥匙串中的签名密钥。它不可导出，丢失后新生成的身份无法继承旧授权。禁止把签名密钥、证书密码或公证凭据放进仓库或发布包。

## 维护者构建社区版

在安装有 Xcode Command Line Tools 和 uv 的 Mac 上，登录图形桌面，从仓库根目录执行以下命令。打包使用当前 Python 所在的架构，上传前要核对文件名与实际架构。

```bash
uv venv --managed-python --python 3.11 build/macos-env
export PYTHON=build/macos-env/bin/python
uv pip install --python "$PYTHON" -r packaging/macos/requirements.txt -e .
version=$("$PYTHON" packaging/version.py --stable)
bash packaging/macos/build.sh --community
image="clickdoc-$version-macos-$(uname -m).dmg"
"$PYTHON" packaging/macos/check_dmg.py --channel community "dist/community/$image"
(cd dist/community && shasum -a 256 -c "$image.sha256")
```

仅将验证通过的 DMG 和同名 `.dmg.sha256` 上传到对应的 GitHub Release。更新中英文首页的下载链接，说明支持的芯片、最低系统版本、临时签名和未公证状态。临时目录中的安装测试不会模拟浏览器为下载文件添加的系统标记，发布前还应通过浏览器下载，在干净的 Mac 上检查首次打开和录制权限。

v0.5.0 社区包使用原标签的应用源码和 wheel，配合标签发布后新增的 `--community` 打包脚本制作。原标签保留不动，后续版本直接使用包含本流程的标签。

## 维护者构建 Apple 公证版

1. 在 Mac 上按使用手册 创建构建环境。更新 `pyproject.toml` 中的 `project.version` 和递增的 `tool.clickdoc.build`，重新执行可编辑安装。
2. 安装有效的 Developer ID Application 证书和对应私钥。用 `security find-identity -v -p codesigning` 确认团队。若同一团队同时有多张有效证书，用 `CLICKDOC_DEVELOPER_ID_SHA1` 指定本次签名证书。续期时保持同一团队，正式版身份规则不固定某一张证书的指纹。
3. 用 `xcrun notarytool store-credentials clickdoc-notary` 交互式配置钥匙串。下列发布命令会将构建的应用和 DMG 提交给 Apple 公证。录制和编辑无需这些凭据。
4. 从上次正式发布的同架构 DMG 挂载或复制出 `ClickDoc.app`（旧版为 `clickdoc.app`），放在构建目录之外。请使用已发布的原件，保留签名。

```bash
export PYTHON=build/macos-env/bin/python
export CLICKDOC_TEAM_ID='<Apple 团队的十位标识>'
export CLICKDOC_NOTARY_PROFILE=clickdoc-notary
CLICKDOC_PREVIOUS_APP='/Volumes/ClickDoc/ClickDoc.app' packaging/macos/build.sh --release
```

仅首次发行 Developer ID 版时，没有上一个公开签名版本可供对照。上面最后一行改为 `CLICKDOC_FIRST_RELEASE=1 packaging/macos/build.sh --release`，不要将此标志持久化。后续构建会核对团队、应用标识、强化运行时、安全时间戳，并要求新旧应用能双向满足对方的指定要求。任何检查失败都应先排查原因，避免切换签名渠道。

脚本依次完成应用测试、应用公证、DMG 签名及公证、票据装订与系统评估。仅发布 `dist/release/<版本与架构>/` 中通过检查的 DMG 和 SHA-256 文件。脚本不会创建 GitHub Release。设置 `APP_ONLY=1` 会在公证前结束，不能用于分发。

发布前在测试 Mac 上实测一次覆盖升级。先为上一个正式版本开启辅助功能和屏幕录制，录制并保存一份项目，再退出并覆盖安装新版本。确认项目能打开、点击可捕获、截图正常、导出成功，并记录系统版本和权限提示。签名检查不能替代这一步。

参考 [Apple 代码签名要求](https://developer.apple.com/documentation/technotes/tn3127-inside-code-signing-requirements) 和 [macOS 软件公证](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)。

## 验收候选包

打包工具使用 Python 3.11+。在仓库根目录执行下列命令。更新版本后先重新安装项目，构建会拒绝不一致的包元数据。

```bash
export PYTHON=build/macos-env/bin/python
"$PYTHON" packaging/version.py
"$PYTHON" packaging/audit.py sources
bash packaging/macos/build.sh --local
version=$("$PYTHON" packaging/version.py)
"$PYTHON" packaging/macos/check_dmg.py --channel local "dist/local/clickdoc-$version-macos-$(uname -m)-local.dmg"
```

验证脚本读取同名 SHA-256 文件，校验映像并以只读方式挂载。它把应用复制到临时目录，核对版本、签名和包内文件，在独立项目库中执行应用内测试。移除测试副本后，会重新打开临时项目并卸载映像。脚本不会替换已安装的应用，也不会重置系统权限。

本机包在安装界面提示用 ⇧⌘G 打开 `~/Applications`，避免把个人主目录写进映像。社区包、测试包和公证包提供指向系统「应用程序」的拖放快捷方式。卸载时先退出 ClickDoc，再把应用移入废纸篓。项目库、已导出的文档和本机签名密钥会保留。

### GitHub Actions

- CI 在 macOS、Windows、Ubuntu 上运行 Python 3.10 和 3.13 测试。macOS 上两个 Python 版本的测试共用一台运行器，分别安装依赖并执行完整测试。Ubuntu 另跑 Chromium、构建和隐私检查。
- 推送 `v*` 标签或手动运行 **Prepare release** 时，发布流程核对版本并调用一次完整 CI。通过 macOS 测试后，在同一台 Mac 上使用 uv 管理的独立 CPython 3.11.15 构建并验证社区版 DMG。全部回归检查通过后再构建 Python 分发包并计算 SHA-256。工作流在 Actions 中暂存社区版 DMG 和校验文件 7 天。普通分支可用于手动预检。
- `project.version` 使用 `X.Y.ZrcN` 或 `X.Y.Z`，标签前加 `v`。每次构建递增 `tool.clickdoc.build`。稳定版发布前同步检查首页、更新日志、版本及变更范围。
- 维护者可在仓库设置中为 `release` 环境配置审核人和受保护的版本标签。仅手动选择匹配的正式标签并开启 `draft` 时，工作流才会申请写入权限并生成含 Python 包、社区版 DMG 和校验文件的 GitHub 草稿。候选版本、分支和普通标签推送不能创建草稿。
- Apple 公证版在持有发行证书的 Mac 上使用 `--release` 单独构建。用 `check_dmg.py --channel release` 校验后，使用 `dist/release/` 中匹配版本的 DMG 和校验文件替换草稿内的社区版，并相应更新发布说明。最后由维护者核对并决定是否公开。不要上传 `dist/local/` 或 `dist/testing/`。

隐私扫描检查候选源码、wheel、sdist 和应用内文件，拒绝未审核的截图、项目备份、安装来源记录、常见密钥格式和个人目录。打包时，PyInstaller 在签名前用 `strip -S` 移除第三方原生库中的调试符号，避免夹带上游构建路径。隐私扫描会检查所有原生库的用户目录路径。扫描无法理解图片内的文字，更新演示素材时应逐帧检查截图、窗口名和导出位置。
