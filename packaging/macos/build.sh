#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
python="${PYTHON:-python3}"
export CLICKDOC_BUILD_MODE="${1:---local}"
CLICKDOC_BUILD_MODE="${CLICKDOC_BUILD_MODE#--}"
# Keep old build commands working without creating a second app.
if [[ "$CLICKDOC_BUILD_MODE" == preview ]]; then CLICKDOC_BUILD_MODE=local; fi
version=$("$python" packaging/version.py)
dist=build/bundle
name=ClickDoc.app
case "$CLICKDOC_BUILD_MODE" in
  local)
    "$python" packaging/macos/local_sign.py check
    dist=build/local
    ;;
  release)
    export CLICKDOC_RELEASE_CERT
    CLICKDOC_RELEASE_CERT="$("$python" packaging/macos/release.py identity)"
    dist=build/release
    ;;
  community) dist=build/community ;;
  adhoc) ;;
  *) echo "Usage: $0 [--local | --community | --release | --adhoc]" >&2; exit 2 ;;
esac
mkdir -p build
"$python" packaging/macos/icon.py build/clickdoc.iconset
iconutil -c icns build/clickdoc.iconset -o build/clickdoc.icns
"$python" -m PyInstaller --noconfirm --clean --distpath "$dist" --workpath build/pyinstaller packaging/macos/clickdoc.spec
app="$dist/$name"
case "$CLICKDOC_BUILD_MODE" in
  local) "$python" packaging/macos/local_sign.py sign ;;
  release) "$python" packaging/macos/release.py verify ;;
  community|adhoc)
    identifier="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$app/Contents/Info.plist")"
    codesign --force --sign - --identifier "$identifier" "$app"
    ;;
esac
codesign --verify --deep --strict --verbose=1 "$app"
"$python" packaging/audit.py "$app"
"$app/Contents/MacOS/clickdoc" --smoke-test
if [[ "${APP_ONLY:-0}" == 1 ]]; then exit 0; fi
"$python" packaging/macos/background.py "$version"
if [[ "$CLICKDOC_BUILD_MODE" == release ]]; then
  exec "$python" packaging/macos/release.py package
fi
channel="$CLICKDOC_BUILD_MODE"
suffix="-$channel"
case "$channel" in
  adhoc) channel=testing ;;
  community) suffix="" ;;
esac
mkdir -p "dist/$channel"
out="dist/$channel/clickdoc-$version-macos-$(uname -m)$suffix.dmg"
"$python" -m dmgbuild -s packaging/macos/dmg.py "ClickDoc" "$out"
hdiutil verify "$out"
(cd "dist/$channel" && shasum -a 256 "${out##*/}" > "${out##*/}.sha256" && shasum -a 256 -c "${out##*/}.sha256")
echo "$out"
