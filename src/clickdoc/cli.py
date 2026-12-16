"""clickdoc command line."""

import math
import time
from contextlib import contextmanager
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer
from mss import ScreenShotError
from rich.console import Console

from .archive import backup as pack
from .archive import restore_file
from .exporter import Step, check_output, export_guide
from .hotkeys import parse_hotkeys
from .preflight import inspect_steps
from .projects import Library, available_output
from .recorder import Recorder, View
from .recovery import recording_workspace
from .reviewer.library import serve
from .reviewer.server import review
from .screen import open_screen
from .sources import region, screens
from .window import active_window, prepare_desktop

app = typer.Typer(add_completion=False, no_args_is_help=False)
console = Console(markup=False, highlight=False)


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    show_version: Annotated[
        bool, typer.Option("--version", help="显示版本号", is_eager=True)
    ] = False,
):
    """在本机录制窗口点击，制作图文操作指南。"""
    if show_version:
        console.print(f"clickdoc {version('clickdoc')}")
        raise typer.Exit()

    if ctx.invoked_subcommand is None:
        with project_errors():
            serve(Library(), console.print)


@contextmanager
def project_errors():
    try:
        yield
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
        console.print(f"无法操作项目：{exc}", style="bold red")
        raise typer.Exit(1) from exc


@app.command("list")
def list_projects():
    """按最近编辑时间列出本机项目。"""
    with project_errors():
        rows = Library().summaries()
        if not rows:
            console.print("还没有项目，使用 clickdoc record 开始录制。")
        for row in rows:
            when = datetime.fromtimestamp(row["updated"]).strftime("%Y-%m-%d %H:%M")
            status = "已导出" if row["exported"] else "草稿"
            console.print(f"{row['id']}  {when}  {row['count']} 步  {status}  {row['title']}")


@app.command()
def backup(
    project_id: str, output: Annotated[Path | None, typer.Option("-o", "--output")] = None
):
    """备份可编辑项目，包含未打码原图，请妥善保管。"""
    with project_errors():
        data = pack(Library(), project_id)
        path = output or Path(project_id + ".clickdoc")
        with path.open("xb") as dest:
            dest.write(data)
        console.print(f"已备份至 {path}，含未打码原图。")


@app.command()
def restore(path: Path):
    """将 .clickdoc 项目包恢复为独立的新项目。"""
    with project_errors():
        console.print(f"已恢复项目，可运行 clickdoc edit {restore_file(Library(), path)}")


@app.command()
def edit(project_id: str):
    """重新打开本地项目。可用 clickdoc list 查看项目 ID。"""
    with project_errors():
        serve(Library(), console.print, project_id)


def _check_document(doc, sources):
    issues = inspect_steps(doc, sources)
    errors = [i for i in issues if i.get("block")]
    if errors:
        item = errors[0]
        raise ValueError(f"第 {item['step']} 步 · {item['message']}")
    if issues:
        console.print(f"导出检查发现 {len(issues)} 项提醒，继续导出。", style="yellow")
        for item in issues[:8]:
            label = f"第 {item['step']} 步" if item["step"] else "指南"
            console.print(f"  {label} · {item['message']}")


def _export_project(lib, pid, output, overrides=None, overwrite=False):
    p = lib.read(pid)
    _check_document(p["draft"]["doc"], lib.sources(p))
    return lib.export(
        pid, output, p["draft"]["revision"], overrides=overrides, overwrite=overwrite
    )


@app.command()
def export(
    project_id: str,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="新的导出目录")] = None,
    formats: Annotated[
        list[str] | None,
        typer.Option("--format", "-f", help="markdown、html 或 pdf，可重复设置"),
    ] = None,
    width: Annotated[
        int | None, typer.Option("--max-width", help="截图最大宽度，0 保留原图")
    ] = None,
    quality: Annotated[
        int | None,
        typer.Option("--quality", min=50, max=100, help="100 为无损 PNG，50–99 为 JPEG"),
    ] = None,
    overwrite: Annotated[
        bool, typer.Option("--overwrite", help="覆盖此项目上次导出的未改动文件")
    ] = False,
):
    """导出已保存的项目，默认另存一份。"""
    with project_errors():
        overrides = {}
        if formats:
            overrides["formats"] = [f.lower() for f in formats]
        if width is not None:
            overrides["width"] = width
        if quality is not None:
            overrides["quality"] = quality
        dest = _export_project(Library(), project_id, output, overrides, overwrite)
        console.print(f"已导出至 {dest}")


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
    display: Annotated[
        int | None,
        typer.Option("--display", min=1, help="录制指定显示器，编号从 1 开始，跨应用"),
    ] = None,
    area: Annotated[
        str | None, typer.Option("--area", help="显示器内的 x,y,宽,高，默认显示器 1")
    ] = None,
    floating: Annotated[
        bool, typer.Option("--toolbar/--no-toolbar", help="显示悬浮录制控制条")
    ] = True,
    auto_title: Annotated[
        bool,
        typer.Option(
            "--auto-title/--no-auto-title", help="尝试使用 macOS 控件名称生成步骤标题"
        ),
    ] = False,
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
    temporary: Annotated[
        bool, typer.Option("--temporary", help="一次性录制，不在项目库保留原图和草稿")
    ] = False,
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
        library = None if temporary else Library()
        if library:
            output = available_output(library.output(output))
            console.print(
                f"本次录制会在 {library.projects} 保留未打码原图和可编辑草稿。敏感内容请用 --temporary。",
                style="yellow",
            )
        elif no_review:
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
        fixed = None
        if display or area:
            with open_screen(True) as screen:
                monitors = screens(screen)
            if (display or 1) > len(monitors):
                raise ValueError("找不到指定显示器")
            fixed = monitors[(display or 1) - 1]
            if area:
                try:
                    x, y, w, h = map(int, area.split(","))
                except ValueError as exc:
                    raise ValueError("请使用 --area x,y,宽,高") from exc
                fixed = region(fixed, [x, y, x + w, y + h])
            console.print(
                f"跨应用录制 {fixed.app} {fixed.width} × {fixed.height}，区域内全部可见内容都会被截取。",
                style="yellow",
            )
        if screen_region:
            console.print("使用屏幕可见区域，注意遮挡和通知。", style="yellow")
        console.print(
            "5 秒后开始录制。请关闭通知，移开不想录入的内容。"
            if fixed
            else "请在 5 秒内切换到目标窗口。仅录制该窗口内的左键点击。",
            style="bold cyan",
        )
        console.print("切回终端输入 p 并回车可暂停或继续，按 Ctrl+C 结束录制。")
        for n in range(5, 0, -1):
            console.print(f"{n}… ", end="")
            time.sleep(1)
        target = fixed or active_window()
        if not target:
            raise RuntimeError("未找到可录制的前台窗口，请将目标窗口置顶后重试。")
        console.print(f"\n已锁定 {target.app}，开始录制", style="bold green")
        with recording_workspace(library, title, view) as (temp, checkpoint):
            recorder = Recorder(
                target,
                Path(temp),
                debounce,
                pre_click=pre_click,
                dedup=dedup,
                region=screen_region,
                bindings=bindings,
                floating=floating,
                auto_title=auto_title,
                checkpoint=checkpoint,
            )
            recorder.run(console.print)
            captures = recorder.captures
            if not captures:
                console.print("\n没有记录到有效点击，未生成文档。", style="yellow")
                return
            console.print(f"\n录制结束，共 {len(captures)} 步。")
            if library:
                pid = library.create(title, captures, view, output)
                console.print(f"已保存项目 {pid}，可用 clickdoc edit {pid} 继续编辑。")
            elif no_review:
                _check_document(
                    {
                        "title": title,
                        "steps": [
                            {"id": i, "title": c.suggestion, "description": ""}
                            for i, c in enumerate(captures)
                        ],
                    },
                    captures,
                )
                export_guide(
                    output, title, [Step(c, title=c.suggestion, view=view) for c in captures]
                )
            else:
                output = review(output, title, captures, console.print, view=view)
        if library:
            if not no_review:
                return serve(library, console.print, pid)
            output = _export_project(library, pid, output)
        console.print(f"已导出至 {output}", style="bold green")
    except KeyboardInterrupt:
        console.print("\n已取消。", style="yellow")
        raise typer.Exit(130)
    except (RuntimeError, ImportError, OSError, ValueError, ScreenShotError) as exc:
        console.print(f"无法完成录制：{exc}", style="bold red")
        raise typer.Exit(1) from exc
