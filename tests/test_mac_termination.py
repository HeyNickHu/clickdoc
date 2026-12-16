"""System quit replies must reach the requester, including Quit & Reopen."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="AppKit lifecycle")


@pytest.fixture
def host():
    pytest.importorskip("WebKit")
    from clickdoc.mac_app import MenuDelegate
    from clickdoc.mac_window import ProjectWindow

    delegate = MenuDelegate.alloc().init()
    delegate.runtime = SimpleNamespace(current=None, events=Mock())
    project = ProjectWindow.alloc().init()
    project.runtime = delegate.runtime
    project.base = "http://127.0.0.1:8080/session/"
    project.view = Mock()
    project.window = Mock()
    project.view.URL.return_value.absoluteString.return_value = project.base
    delegate.project = project
    return delegate


def test_system_quit_from_permissions_allows_relaunch(host):
    import AppKit

    assert host.applicationShouldTerminate_(Mock()) == AppKit.NSTerminateNow
    host.runtime.events.put.assert_not_called()


@pytest.mark.parametrize("saved", [True, False])
def test_system_quit_waits_for_editor_save(host, monkeypatch, saved):
    import AppKit

    page = host.project
    monkeypatch.setattr(type(page), "restore", lambda self: None)
    page.view.URL.return_value.absoluteString.return_value = page.base + "p/123456789abc/"
    app = Mock()
    assert host.applicationShouldTerminate_(app) == AppKit.NSTerminateLater
    app.replyToApplicationShouldTerminate_.assert_not_called()
    evaluate = page.view.callAsyncJavaScript_arguments_inFrame_inContentWorld_completionHandler_
    finished = evaluate.call_args.args[-1]
    finished(saved, None)
    app.replyToApplicationShouldTerminate_.assert_called_once_with(saved)


def test_system_quit_respects_cancel_during_recording(host, monkeypatch):
    import AppKit

    host.runtime.current = object()
    monkeypatch.setattr("clickdoc.mac_app.alert", lambda *args: False)
    assert host.applicationShouldTerminate_(Mock()) == AppKit.NSTerminateCancel
    host.runtime.events.put.assert_not_called()
