"""Finder layout for drag-to-install."""

import os
from pathlib import Path

mode = os.environ["CLICKDOC_BUILD_MODE"]
folder = {"local": "local", "adhoc": "bundle", "community": "community", "release": "release"}[
    mode
]
background = "build/install.png"
application = str((Path("build") / folder / "ClickDoc.app").resolve())
files = [application]
symlinks = {} if mode == "local" else {"Applications": "/Applications"}
icon_locations = {"ClickDoc.app": (150, 169), "Applications": (490, 169)}
window_rect = ((200, 140), (640, 360))
icon_size = 104
text_size = 14
show_status_bar = False
show_tab_view = False
show_toolbar = False
show_pathbar = False
show_sidebar = False
default_view = "icon-view"
format = "UDZO"
badge_icon = "build/clickdoc.icns"
