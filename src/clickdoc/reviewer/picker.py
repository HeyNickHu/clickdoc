"""Run native dialogs on a dedicated main thread outside the HTTP server."""

import shutil
import subprocess
import sys
from pathlib import Path


def _dialog(directory):
    if sys.platform == "darwin":
        from AppKit import (
            NSURL,
            NSApplication,
            NSApplicationActivationPolicyAccessory,
            NSModalResponseOK,
            NSOpenPanel,
        )

        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        # Load AppKit and the native panel before the click, without activating
        # the helper or showing a window while the user is still editing.
        panel = NSOpenPanel.openPanel()
        panel.setCanChooseFiles_(False)
        panel.setCanChooseDirectories_(True)
        panel.setAllowsMultipleSelection_(False)
        panel.setCanCreateDirectories_(True)
        if directory is None:
            directory = sys.stdin.buffer.read().decode("utf-8")
            if not directory:
                return ""
        panel.setDirectoryURL_(NSURL.fileURLWithPath_isDirectory_(directory, True))
        panel.setMessage_("选择 clickdoc 文档的保存位置")
        panel.setPrompt_("选择文件夹")
        app.activateIgnoringOtherApps_(True)
        return panel.URL().path() if panel.runModal() == NSModalResponseOK else ""

    # Tk uses the Windows system folder picker. It's also a fallback on Linux.
    from tkinter import Tk, filedialog

    root = Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        return filedialog.askdirectory(
            parent=root, initialdir=directory, title="选择导出文件夹"
        )
    finally:
        root.destroy()


def _command(argument):
    if getattr(sys, "frozen", False):
        return [sys.executable, "--picker-helper", argument]
    return [sys.executable, "-I", __file__, argument]


def prepare_picker():
    if sys.platform == "darwin":
        return subprocess.Popen(
            _command("--prepare"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    return None


def choose_folder(current: Path, worker=None) -> Path | None:
    directory = next((p for p in (current, *current.parents) if p.is_dir()), Path.home())
    command = _command(str(directory))
    if sys.platform.startswith("linux"):
        if zenity := shutil.which("zenity"):
            command = [
                zenity,
                "--file-selection",
                "--directory",
                "--title=选择导出文件夹",
                f"--filename={directory}/",
            ]
        elif kdialog := shutil.which("kdialog"):
            command = [
                kdialog,
                "--getexistingdirectory",
                str(directory),
                "--title",
                "选择导出文件夹",
            ]
    try:
        if worker is not None and worker.poll() is None:
            output, _ = worker.communicate(str(directory).encode("utf-8"), timeout=300)
            result = subprocess.CompletedProcess(worker.args, worker.returncode, output)
        else:
            result = subprocess.run(command, check=False, capture_output=True, timeout=300)
    except subprocess.TimeoutExpired as exc:
        if worker is not None:
            worker.kill()
            worker.wait()
        raise ValueError("选择文件夹超时，请重试") from exc
    if result.returncode == 1 and command[0] != sys.executable and not result.stderr:
        return None
    if result.returncode:
        raise ValueError("无法打开系统文件夹选择器，请检查桌面环境或使用 -o 指定目录")
    path = result.stdout.decode("utf-8").removesuffix("\n")
    if not path:
        return None
    folder = Path(path)
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("所选文件夹不可用，请重新选择")
    return folder.resolve()


def run_helper(argument):
    selected = _dialog(None if argument == "--prepare" else argument)
    if selected:
        sys.stdout.buffer.write((selected + "\n").encode("utf-8"))


if __name__ == "__main__":
    run_helper(sys.argv[1])
