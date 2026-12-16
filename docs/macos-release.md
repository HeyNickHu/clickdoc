# macOS 发行与升级

## 用户如何更新

公开的 Mac 安装包发布后，从项目的 GitHub Releases 获取同一发行渠道、适合本机架构的已公证 DMG。退出 clickdoc，再将新版拖到原安装位置并替换。项目默认保存在 `~/.clickdoc`，更新时无需删除项目、重置权限或自行签名。

首次安装要允许辅助功能和屏幕录制。正常升级时，macOS 可依据一致的代码签名要求识别同一应用。由旧临时签名、本机签名或其他人编译的版本切到正式版时，系统可能需要再次授权。系统策略变更、定期确认、用户撤销权限等也会触发提示。请在「新建录制」中查看当前状态。

## 三种构建用途

| 构建命令参数 | Bundle ID | 产物用途 |
| --- | --- | --- |
| `--local` 或无参数 | `io.github.heynickhu.clickdoc.local` | 本人使用，固定本机证书，见 [README](guide.zh-CN.md#在-mac-上构建本机试用版) |
| `--adhoc` | `io.github.heynickhu.clickdoc.testing` | 临时测试，重新构建可能需要重新授权 |
| `--release` | `io.github.heynickhu.clickdoc` | GitHub 下载版，固定 Apple 团队，使用 Developer ID Application 签名和公证 |

所有构建都使用 `clickdoc.app` 和显示名 **clickdoc**。本地更新请继续使用原签名渠道，在原路径替换应用。源码用户可以按使用手册 建立自己的本机签名身份。请保留原登录钥匙串中的签名密钥。它不可导出，丢失后新生成的身份无法继承旧授权。禁止把签名密钥、证书密码或公证凭据放进仓库或发布包。

## 维护者发布前检查

1. 在 Mac 上按使用手册 创建构建环境。更新 `pyproject.toml` 中的 `project.version` 和递增的 `tool.clickdoc.build`，重新执行可编辑安装。
2. 安装有效的 Developer ID Application 证书和对应私钥。用 `security find-identity -v -p codesigning` 确认团队。若同一团队同时有多张有效证书，用 `CLICKDOC_DEVELOPER_ID_SHA1` 指定本次签名证书。续期时保持同一团队，正式版身份规则不固定某一张证书的指纹。
3. 用 `xcrun notarytool store-credentials clickdoc-notary` 交互式配置钥匙串。下列发布命令会将构建的应用和 DMG 提交给 Apple 公证。录制和编辑无需这些凭据。
4. 从上次正式发布的同架构 DMG 挂载或复制出 `clickdoc.app`，放在构建目录之外。请使用已发布的原件，保留签名。

```bash
export PYTHON=build/macos-env/bin/python
export CLICKDOC_TEAM_ID='<Apple 团队的十位标识>'
export CLICKDOC_NOTARY_PROFILE=clickdoc-notary
CLICKDOC_PREVIOUS_APP='/Volumes/clickdoc/clickdoc.app' packaging/macos/build.sh --release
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

本机包在安装界面提示用 ⇧⌘G 打开 `~/Applications`，避免把个人主目录写进映像。测试包和正式包提供指向系统「应用程序」的拖放快捷方式。卸载时先退出 clickdoc，再把应用移入废纸篓。项目库、已导出的文档和本机签名密钥会保留。

### GitHub Actions

- CI 在 macOS、Windows、Ubuntu 上运行 Python 3.10 和 3.13 测试。Ubuntu 另跑 Chromium、构建和隐私检查。
- 推送 `v*` 标签或手动运行 **Prepare release** 会核对版本，并运行 CI、构建 Python 分发包、计算 SHA-256 和验证临时签名的 Mac DMG。普通分支仅适合手动预检。测试 DMG 不作为附件上传。
- `project.version` 使用 `X.Y.ZrcN` 或 `X.Y.Z`，标签前加 `v`。每次构建递增 `tool.clickdoc.build`。稳定版发布前同步检查首页、更新日志、版本及变更范围。
- 维护者可在仓库设置中为 `release` 环境配置审核人和受保护的版本标签。仅手动选择匹配的正式标签并开启 `draft` 时，工作流才会申请写入权限并生成含 Python 包和校验文件的 GitHub 草稿。候选版本、分支和普通标签推送不能创建草稿。
- 正式 Mac 包仍在持有发行证书的 Mac 上使用 `--release` 单独构建。用 `check_dmg.py --channel release` 校验后，将 `dist/release/` 中匹配版本的 DMG 和校验文件附到草稿。最后由维护者核对并决定是否公开。不要上传 `dist/local/` 或 `dist/testing/`。

隐私扫描检查候选源码、wheel、sdist 和应用内文件，拒绝未审核的截图、项目备份、安装来源记录、常见密钥格式和个人目录。第三方原生库可能含上游编译路径，仍会检查当前构建用户的主目录。扫描无法理解图片内的文字，更新演示素材时应逐帧检查截图、窗口名和导出位置。
