"""Ephemeral export progress and scoped desktop actions, never a general file opener."""

import io
import os
import secrets
import subprocess
import sys
import threading

from ..exporter import check_output
from ..publication import FORMATS
from .picker import choose_folder, prepare_picker

# PDFium is not thread-safe, even across different documents.
_pdf_lock = threading.Lock()


class Delivery:
    def __init__(self):
        self.lock = threading.Lock()
        self.picker_lock = threading.Lock()
        self.picker_state = threading.Lock()
        self.worker = None
        self.closed = False
        self.jobs = {}
        self.files = {}
        self.proofs = {}
        self.page_cache = {}
        self.render_lock = threading.Lock()

    def pdf(self, title, steps, settings):
        from ..pdf import layout

        # Captures and edits are immutable. A file replacement must invalidate
        # the proof even if the document text and controls have not changed.
        stamps = []
        for step in steps:
            if step.capture:
                stat = step.capture.raw.stat()
                stamps.append((stat.st_ino, stat.st_size, stat.st_mtime_ns))
        signature = title, tuple(steps), settings, stamps
        with self.lock:
            for token, (previous, pages, starts) in self.proofs.items():
                if previous == signature:
                    return {"pdf": token, "count": len(pages), "starts": starts}
        pages, starts = layout(title, steps, settings)
        token = secrets.token_hex(16)
        with self.lock:
            if len(self.proofs) >= 3:
                old = next(iter(self.proofs))
                del self.proofs[old]
                for k in list(self.page_cache):
                    if k[0] == old:
                        del self.page_cache[k]
            self.proofs[token] = (signature, pages, starts)
        return {"pdf": token, "count": len(pages), "starts": starts}

    def page(self, key, number):
        cache_key = (key, number)
        with self.render_lock:
            with self.lock:
                proof = self.proofs.get(key)
                if not proof or not 1 <= number <= len(proof[1]):
                    return None
                if cache_key in self.page_cache:
                    return self.page_cache[cache_key]
            signature, pages, _ = proof
            data = pages[number - 1].preview(signature[2])
            with _pdf_lock:
                import pypdfium2 as pdfium

                with pdfium.PdfDocument(data) as pdf:
                    page = pdf[0]
                    bitmap = page.render(scale=2)
                    try:
                        out = io.BytesIO()
                        bitmap.to_pil().save(out, "PNG", compress_level=2)
                        result = out.getvalue()
                    finally:
                        bitmap.close()
                        page.close()
            with self.lock:
                if key in self.proofs:
                    while (
                        self.page_cache
                        and sum(map(len, self.page_cache.values())) + len(result) > 32 * 1024**2
                    ):
                        self.page_cache.pop(next(iter(self.page_cache)))
                    self.page_cache[cache_key] = result
            return result

    def prepare(self):
        if sys.platform != "darwin" or not self.picker_lock.acquire(blocking=False):
            return
        try:
            with self.picker_state:
                if not self.closed and (self.worker is None or self.worker.poll() is not None):
                    self.worker = prepare_picker()
        except OSError:
            self.worker = None  # The on-demand path can still start a fresh helper.
        finally:
            self.picker_lock.release()

    def close(self):
        # A live panel may be waiting for user input in communicate(). End the
        # helper before waiting for the HTTP request that owns it.
        with self.picker_state:
            self.closed = True
            if self.worker:
                self.worker.terminate()
        with self.picker_lock:
            if self.worker:
                self.worker.communicate()
                self.worker = None

    def pick(self, current, *, allow_existing=False):
        if not self.picker_lock.acquire(blocking=False):
            raise ValueError("已有文件夹选择窗口打开，请先完成选择")
        worker = None
        try:
            with self.picker_state:
                if self.closed:
                    raise ValueError("应用正在退出")
                if (
                    getattr(sys, "frozen", False)
                    and sys.platform == "darwin"
                    and (self.worker is None or self.worker.poll() is not None)
                ):
                    self.worker = prepare_picker()
                worker = self.worker
            try:
                folder = choose_folder(current, worker) if worker else choose_folder(current)
            finally:
                with self.picker_state:
                    self.worker = None
                if worker and worker.poll() is None:
                    worker.terminate()
                    worker.communicate()
            if folder is not None and not allow_existing:
                check_output(folder, create=False)
            return folder
        finally:
            self.picker_lock.release()
            if worker is not None:
                self.prepare()

    def begin(self, job):
        if not isinstance(job, str) or len(job) > 64:
            raise ValueError("导出编号无效")

        def report(done, total, label):
            with self.lock:
                if job not in self.jobs and len(self.jobs) >= 32:
                    self.jobs.pop(next(iter(self.jobs)))
                self.jobs[job] = {"done": done, "total": total, "label": label}

        report(0, 1, "正在准备文档")
        return report

    def status(self, job):
        with self.lock:
            return self.jobs.get(job, {})

    def result(self, directory, formats):
        directory = directory.resolve()
        files = []
        for fmt in formats:
            name = FORMATS[fmt]
            path = directory / name
            stat = path.stat()
            key = secrets.token_urlsafe(18)
            with self.lock:
                if len(self.files) >= 96:
                    self.files.pop(next(iter(self.files)))
                self.files[key] = (path, stat)
            files.append({"name": name, "size": stat.st_size, "key": key})
        size = (
            sum(p.stat().st_size for p in (directory / "assets").iterdir())
            if "markdown" in formats
            else 0
        )
        return {"output": str(directory), "files": files, "assetsSize": size}

    def launch(self, key, action):
        with self.lock:
            item = self.files.get(key)
        if not item or action not in ("open", "reveal"):
            raise ValueError("请从本次导出结果选择文件")
        path, stat = item
        if (
            path.resolve() != path
            or path.is_symlink()
            or not os.path.samestat(path.stat(), stat)
            or path.stat().st_mtime_ns != stat.st_mtime_ns
        ):
            raise ValueError("文件已更改，请手动检查导出目录")
        reveal = action == "reveal"
        if sys.platform == "darwin":
            subprocess.Popen(["/usr/bin/open", *(["-R"] if reveal else []), str(path)])
        elif sys.platform == "win32":
            os.startfile(str(path.parent if reveal else path))
        else:
            subprocess.Popen(["xdg-open", str(path.parent if reveal else path)])
