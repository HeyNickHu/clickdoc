"""clickdoc command line."""

import math
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

import typer
from mss import ScreenShotError
from rich.console import Console

from .exporter import Step, check_output, export_guide
from .recorder import Recorder
from .reviewer.server import review
from .window import active_window, prepare_desktop

app = typer.Typer(add_completion=False, no_args_is_help=True)
console = Console(markup=False, highlight=False)


@app.callback()
def main():
    """在本机录制窗口点击，制作图文操作指南。"""


@app.command()
def record(
    output: Annotated[Path, typer.Option("--output", "-o", help="输出目录")] = Path(
        "./clickdoc-out"
    ),
    title: Annotated[str, typer.Option("--title", "-t", help="指南标题")] = "操作指南",
    debounce: Annotated[
        float, typer.Option("--debounce", "-d", min=0, help="防抖间隔（秒）")
    ] = 0.8,
    no_review: Annotated[bool, typer.Option("--no-review", help="跳过审核，直接导出")] = False,
):
    """锁定倒计时结束时的前台窗口，录制鼠标左键点击。"""
    if not math.isfinite(debounce):
        raise typer.BadParameter("防抖间隔必须为有限数值")
    output = output.expanduser().resolve()
    try:
        check_output(output)
        prepare_desktop()
        # Initialize platform bridges before starting the countdown.
        from pynput import mouse  # noqa: F401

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
            recorder = Recorder(target, Path(temp), debounce)
            recorder.run(console.print)
            captures = recorder.captures
            if not captures:
                console.print("\n没有记录到有效点击，未生成文档。", style="yellow")
                return
            console.print(f"\n录制结束，共 {len(captures)} 步。")
            if no_review:
                export_guide(output, title, [Step(c) for c in captures])
            else:
                review(output, title, captures, console.print)
        console.print(
            f"已导出至 {output}（README.md、assets/、guide.html）", style="bold green"
        )
    except KeyboardInterrupt:
        console.print("\n已取消。", style="yellow")
        raise typer.Exit(130)
    except (RuntimeError, ImportError, OSError, ValueError, ScreenShotError) as exc:
        console.print(f"无法完成录制：{exc}", style="bold red")
        raise typer.Exit(1) from exc
