"""Folder selection never needs a desktop in the test suite."""

from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

import pytest

from clickdoc.reviewer.delivery import Delivery
from clickdoc.reviewer.picker import choose_folder


def test_folder_choice_and_cancel(tmp_path):
    folder = tmp_path.resolve() / "测试 & guide's files"
    folder.mkdir()
    initial = folder / "not created" / "guide"
    with (
        patch("clickdoc.reviewer.picker.shutil.which", return_value=None),
        patch("clickdoc.reviewer.picker.subprocess.run") as run,
    ):
        run.return_value = CompletedProcess([], 0, f"{folder}\n".encode())
        assert choose_folder(initial) == folder
        assert run.call_args.args[0][-1] == str(folder)
        assert not initial.exists()
        run.return_value = CompletedProcess([], 0, b"")
        assert choose_folder(initial) is None
        run.return_value = CompletedProcess([], 0, b"relative/path")
        with pytest.raises(ValueError, match="不可用"):
            choose_folder(initial)
        run.side_effect = TimeoutExpired("picker", 300)
        with pytest.raises(ValueError, match="超时"):
            choose_folder(initial)


def test_folder_collision_and_retry(tmp_path):
    delivery = Delivery()
    folder = tmp_path / "empty"
    folder.mkdir()
    existing = tmp_path / "guide.html"
    existing.write_bytes(b"original")
    with patch("clickdoc.reviewer.delivery.choose_folder", side_effect=[tmp_path, folder]):
        with pytest.raises(FileExistsError, match="已存在"):
            delivery.pick(tmp_path)
        assert delivery.pick(tmp_path) == folder
    assert existing.read_bytes() == b"original"
    assert not list(folder.iterdir())


def test_exit_dismisses_open_folder_picker(tmp_path):
    import threading
    from unittest.mock import Mock

    delivery = Delivery()
    opened = threading.Event()
    dismissed = threading.Event()
    worker = Mock()
    worker.terminate.side_effect = dismissed.set
    delivery.worker = worker

    def dialog(current, helper):
        assert worker is helper
        opened.set()
        assert dismissed.wait(2)

    with patch("clickdoc.reviewer.delivery.choose_folder", dialog):
        thread = threading.Thread(target=delivery.pick, args=(tmp_path,))
        thread.start()
        assert opened.wait(2)
        delivery.close()
        thread.join(2)
        assert not thread.is_alive()
        assert delivery.worker is None
        with pytest.raises(ValueError, match="正在退出"):
            delivery.pick(tmp_path)
