"""clickdoc command line."""

import math
import time
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

import typer
from mss import ScreenShotError
from rich.console import Console

from .exporter import Step, check_output, export_guide
from .hotkeys import parse_hotkeys
from .recorder import Recorder, View
from .reviewer.server import review
from .window import active_window, prepare_desktop

app = typer.Typer(add_completion=False, no_args_is_help=True)
console = Console(markup=False, highlight=False)


@app.callback(invoke_without_command=True)
def main(
    show_version: Annotated[
        bool, typer.Option("--version", help="显示版本号", is_eager=True)
    ] = False,
):
    """在本机录制窗口点击，制作图文操作指南。"""
    if show_version:
        console.print(f"clickdoc {version('clickdoc')}")
        raise typer.Exit()


@app.command()
def record(
    output: Annotated[Path, typer.Option("--output", "-o", help="输出目录")] = Path(
        "./clickdoc-out"
    ),
    title: Annotated[str, typer.Option("--title", "-t", help="指南标题")] = "操作指南",
    debounce: Annotated[
        float, typer.Option("--debounce", "-d", min=0, help="防抖间隔（秒）")
    ] = 0.8,
    view: Annotated[View, typer.Option("--view", help="导出全图、点击特写或两者")] = View.FULL,
    pre_click: Annotated[
        bool, typer.Option("--pre-click/--no-pre-click", help="短暂缓存点击前的窗口画面")
    ] = True,
    dedup: Annotated[
        bool, typer.Option("--dedup/--no-dedup", help="跳过同位置的相似画面")
    ] = True,
    screen_region: Annotated[
        bool, typer.Option("--screen-region", help="macOS 改用屏幕区域截图，可能包含遮挡物")
    ] = False,
    hotkeys: Annotated[
        bool, typer.Option("--hotkeys", help="启用全局快捷键 Ctrl+Alt+P/S/Z/C")
    ] = False,
    hotkey: Annotated[
        list[str] | None,
        typer.Option("--hotkey", help="启用并改绑快捷键，可重复，如 stop=ctrl+shift+s"),
    ] = None,
    no_review: Annotated[bool, typer.Option("--no-review", help="跳过审核，直接导出")] = False,
):
    """锁定倒计时结束时的前台窗口，录制鼠标左键点击。"""
    if not math.isfinite(debounce):
        raise typer.BadParameter("防抖间隔必须为有限数值")
    try:
        bindings = parse_hotkeys(hotkey or []) if hotkeys or hotkey else None
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--hotkey") from exc
    output = output.expanduser().resolve()
    try:
        check_output(output)
        prepare_desktop()
        # Initialize platform bridges before starting the countdown.
        from pynput import mouse  # noqa: F401

        if bindings:
            console.print(
                f"全局快捷键（Mac 上 Alt 为 Option）：暂停/继续 {bindings['pause']}，"
                f"停止 {bindings['stop']}，撤销 {bindings['undo']}，补截 {bindings['capture']}"
            )
        if pre_click:
            console.print("点击前缓冲已开启，最多在内存中保留两帧。")
        if screen_region:
            console.print("使用屏幕可见区域，注意遮挡和通知。", style="yellow")
        console.print(
            "请在 5 秒内切换到目标窗口。仅录制该窗口内的左键点击。", style="bold cyan"
        )
        console.print("切回终端输入 p 并回车可暂停或继续，按 Ctrl+C 结束录制。")
        for n in range(5, 0, -1):
            console.print(f"{n}… ", end="")
            time.sleep(1)
        target = active_window()
        if not target:
            raise RuntimeError("未找到可录制的前台窗口，请将目标窗口置顶后重试。")
        console.print(f"\n已锁定 {target.app}，开始录制", style="bold green")
        with TemporaryDirectory(prefix=".clickdoc-", dir=output) as temp:
            recorder = Recorder(
                target,
                Path(temp),
                debounce,
                pre_click=pre_click,
                dedup=dedup,
                region=screen_region,
                bindings=bindings,
            )
            recorder.run(console.print)
            captures = recorder.captures
            if not captures:
                console.print("\n没有记录到有效点击，未生成文档。", style="yellow")
                return
            console.print(f"\n录制结束，共 {len(captures)} 步。")
            if no_review:
                export_guide(output, title, [Step(c, view=view) for c in captures])
            else:
                review(output, title, captures, console.print, view=view)
        console.print(
            f"已导出至 {output}（README.md、assets/、guide.html）", style="bold green"
        )
    except KeyboardInterrupt:
        console.print("\n已取消。", style="yellow")
        raise typer.Exit(130)
    except (RuntimeError, ImportError, OSError, ValueError, ScreenShotError) as exc:
        console.print(f"无法完成录制：{exc}", style="bold red")
        raise typer.Exit(1) from exc
