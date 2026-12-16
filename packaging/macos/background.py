"""Render Finder artwork in points, with matching standard and Retina rasters."""

import os
import sys
from pathlib import Path

import AppKit as a
from icon import color


def paint(scale, version, mode):
    width, height = 640, 360
    bitmap = a.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, width * scale, height * scale, 8, 4, True, False, a.NSDeviceRGBColorSpace, 0, 0
    )
    a.NSGraphicsContext.saveGraphicsState()
    a.NSGraphicsContext.setCurrentContext_(
        a.NSGraphicsContext.graphicsContextWithBitmapImageRep_(bitmap)
    )
    transform = a.NSAffineTransform.transform()
    transform.scaleBy_(scale)
    transform.concat()
    bounds = ((0, 0), (width, height))
    gradient = a.NSGradient.alloc().initWithStartingColor_endingColor_(
        color("fcfdff"), color("e0ebff")
    )
    gradient.drawInRect_angle_(bounds, -85)

    def label(text, y, size, ink="142138", weight=0, x=320):
        line = a.NSAttributedString.alloc().initWithString_attributes_(
            text,
            {
                a.NSFontAttributeName: a.NSFont.systemFontOfSize_weight_(size, weight),
                a.NSForegroundColorAttributeName: color(ink),
            },
        )
        line.drawAtPoint_((x - line.size().width / 2, height - y - line.size().height / 2))

    local = mode == "local"
    channel = {
        "local": "  ·  LOCAL",
        "adhoc": "  ·  TEST",
        "community": "  ·  COMMUNITY",
        "release": "",
    }[mode]
    label("ClickDoc", 39, 27, weight=0.38)
    label(version.replace("rc", " RC") + channel, 69, 12, "486186", 0.2)
    color("2362ed").set()
    arrow = a.NSBezierPath.bezierPath()
    arrow.setLineCapStyle_(a.NSRoundLineCapStyle)
    arrow.setLineJoinStyle_(a.NSRoundLineJoinStyle)
    arrow.setLineWidth_(5)
    arrow.moveToPoint_((287, 191))
    arrow.lineToPoint_((353, 191))
    arrow.moveToPoint_((337, 207))
    arrow.lineToPoint_((353, 191))
    arrow.lineToPoint_((337, 175))
    arrow.stroke()
    if local:
        # Finder symlinks cannot expand ~. Never embed a developer's home path.
        label("⇧⌘G", 148, 31, "2353b5", 0.25, 489)
        label("~/Applications", 188, 17, weight=0.25, x=489)
        label("在访达中打开个人应用程序文件夹，将 ClickDoc 拖入", 287, 16, weight=0.23)
        label("Open ~/Applications in Finder and drag ClickDoc there.", 315, 13, "445775")
    else:
        label("将 ClickDoc 拖到右侧的「应用程序」", 287, 17, weight=0.23)
        label("Drag ClickDoc to Applications to install.", 315, 14, "445775")
    a.NSGraphicsContext.restoreGraphicsState()
    bitmap.setSize_((width, height))
    return bytes(bitmap.representationUsingType_properties_(a.NSBitmapImageFileTypePNG, {}))


if __name__ == "__main__":
    for scale, suffix in ((1, ""), (2, "@2x")):
        Path(f"build/install{suffix}.png").write_bytes(
            paint(scale, sys.argv[1], os.environ["CLICKDOC_BUILD_MODE"])
        )
