"""Draw the clickdoc target and pointer from the editor wordmark at iconset sizes."""

import sys
from pathlib import Path

import AppKit as a


def color(value, alpha=1):
    r, g, b = bytes.fromhex(value)
    return a.NSColor.colorWithSRGBRed_green_blue_alpha_(r / 255, g / 255, b / 255, alpha)


def paint(n):
    bitmap = a.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, n, n, 8, 4, True, False, a.NSDeviceRGBColorSpace, 0, 0
    )
    a.NSGraphicsContext.saveGraphicsState()
    a.NSGraphicsContext.setCurrentContext_(
        a.NSGraphicsContext.graphicsContextWithBitmapImageRep_(bitmap)
    )
    t = a.NSAffineTransform.transform()
    t.scaleBy_(n / 1024)
    t.concat()

    def rect(x, y, w, h, radius):
        return a.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((x, y), (w, h)), radius, radius
        )

    def shade(path, top, bottom, angle=-90):
        a.NSGradient.alloc().initWithStartingColor_endingColor_(
            color(top), color(bottom)
        ).drawInBezierPath_angle_(path, angle)

    def depth(blur, drop, opacity):
        shadow = a.NSShadow.alloc().init()
        shadow.setShadowColor_(color("001338", opacity))
        shadow.setShadowOffset_((0, -drop))
        shadow.setShadowBlurRadius_(blur)
        shadow.set()

    # A blue enamel tile, two sheets and a click target. Work in iconset points.
    depth(25, 13, 0.30)
    tile = rect(96, 96, 832, 832, 191)
    color("0846ba").setFill()
    tile.fill()
    depth(0, 0, 0)
    shade(tile, "86deff", "023aca")
    shade(rect(100, 106, 824, 817, 187), "46baff", "0751e7", -68)
    depth(34, 17, 0.30)
    if n >= 48:
        a.NSGraphicsContext.saveGraphicsState()
        spin = a.NSAffineTransform.transform()
        spin.translateXBy_yBy_(505, 517)
        spin.rotateByDegrees_(10)
        spin.concat()
        color("b5deff").set()
        rect(-251, -278, 502, 556, 76).fill()
        a.NSGraphicsContext.restoreGraphicsState()

    card = rect(248, 222, 523, 586, 84)
    color("ffffff").set()
    card.fill()
    depth(0, 0, 0)
    shade(card, "ffffff", "dae8ff")
    shade(rect(252, 235, 515, 568, 80), "ffffff", "f0f6ff")
    if n >= 48:
        for x, length in ((322, 174), (526, 76)):
            shade(rect(x, 307, length, 30, 15), "bed0eb", "d5dff3")
    target = a.NSBezierPath.bezierPathWithOvalInRect_(((307, 393), (338, 338)))
    target.appendBezierPathWithOvalInRect_(((363, 449), (226, 226)))
    target.setWindingRule_(a.NSEvenOddWindingRule)
    shade(target, "ff5765", "ed1840")
    shade(
        a.NSBezierPath.bezierPathWithOvalInRect_(((419, 505), (114, 114))), "ff5460", "e61536"
    )
    pointer = a.NSBezierPath.bezierPath()
    pointer.moveToPoint_((484, 558))
    for xy in ((847, 406), (703, 356), (833, 221), (756, 151), (628, 292), (573, 176)):
        pointer.lineToPoint_(xy)
    pointer.closePath()
    pointer.setLineJoinStyle_(a.NSRoundLineJoinStyle)
    pointer.setLineWidth_(48)
    depth(16, 6, 0.48)
    color("ffffff").set()
    pointer.stroke()
    depth(0, 0, 0)
    color("172036").set()
    pointer.setLineWidth_(13)
    pointer.stroke()
    shade(pointer, "39465d", "0b142a", -62)
    a.NSGraphicsContext.restoreGraphicsState()
    return bytes(bitmap.representationUsingType_properties_(a.NSBitmapImageFileTypePNG, {}))


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)
    for size in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            (folder / f"icon_{size}x{size}{suffix}.png").write_bytes(paint(size * scale))
