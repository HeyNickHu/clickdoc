# -*- mode: python ; coding: utf-8 -*-
import os
import runpy
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, copy_metadata

root = Path(SPECPATH).parents[1]
_, short_version, build_number = runpy.run_path(str(root / "packaging/version.py"))["project_version"]()
mode = os.environ.get("CLICKDOC_BUILD_MODE", "adhoc")
bundle_id = (
    "io.github.heynickhu.clickdoc"
    + {"release": "", "community": "", "local": ".local", "adhoc": ".testing"}[mode]
)
identity = os.environ["CLICKDOC_RELEASE_CERT"] if mode == "release" else None
assets = collect_data_files(
    "clickdoc", includes=["reviewer/*.html", "reviewer/*.css", "reviewer/*.js", "reviewer/*.png"]
)
a = Analysis(
    [str(root / "packaging/macos/launcher.py")],
    pathex=[str(root / "src")],
    datas=assets + copy_metadata("clickdoc"),
    hiddenimports=[
        "pynput.mouse._darwin",
        "pynput.keyboard._darwin",
        "pynput._util.darwin",
        "pynput._util.darwin_vks",
        "mss.darwin",
        "pypdfium2_raw",
        "ApplicationServices",
        "Quartz",
        "AppKit",
        "WebKit",
    ],
    excludes=["tkinter", "pytest", "IPython", "numpy", "matplotlib"],
)
# Analysis also auto-collects metadata via importlib.metadata.version.
# Editable installs can expose the developer's source path in direct_url.json.
a.datas = [
    item for item in a.datas
    if ".dist-info/" not in item[0] or Path(item[0]).name in {"METADATA", "LICENSE"}
]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="clickdoc",
    console=False,
    codesign_identity=identity,
    argv_emulation=False,
)
# On macOS PyInstaller runs strip -S before signing. Pillow and PDFium wheels
# otherwise carry debug paths from the same home used by GitHub-hosted builds.
coll = COLLECT(exe, a.binaries, a.datas, name="clickdoc", strip=True)
app = BUNDLE(
    coll,
    name="ClickDoc.app",
    icon=str(root / "build/clickdoc.icns"),
    bundle_identifier=bundle_id,
    info_plist={
        "CFBundleName": "ClickDoc",
        "CFBundleDisplayName": "ClickDoc",
        "CFBundleShortVersionString": short_version,
        "CFBundleVersion": build_number,
        "LSUIElement": True,
        "LSMultipleInstancesProhibited": True,
        "LSMinimumSystemVersion": "13.0",
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "ClickDoc · MIT License",
        "NSAccessibilityUsageDescription": "仅在录制时识别鼠标点击和控件名称，用于生成本机操作指南。",
        "NSScreenCaptureUsageDescription": "仅在选择来源或录制时获取截图，所有内容保存在本机。",
    },
)
