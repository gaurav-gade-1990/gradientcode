"""Draws the app icon: a glassy nabla (the gradient operator) over a violet-pink-orange mesh gradient.

    ~/.venvs/gradientcode/bin/python ios/scripts/make_icon.py   (needs numpy and pillow)

Writes ios/GradientCode/Assets.xcassets/AppIcon.appiconset/{icon.png, icon-dark.png}. iOS rounds the corners itself.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "GradientCode/Assets.xcassets/AppIcon.appiconset"
S = 2048  # drawn at 2x, then downsampled to 1024 for clean edges


def hex_rgb(h):
    return np.array([int(h[i : i + 2], 16) for i in (1, 3, 5)], dtype=np.float32)


def mesh(base, blobs):
    """A base colour with soft radial colour blobs, like a mesh gradient."""
    y, x = np.mgrid[0:S, 0:S].astype(np.float32) / S
    img = np.ones((S, S, 3), np.float32) * hex_rgb(base)
    for cx, cy, r, color, strength in blobs:
        d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
        w = (np.clip(1 - d, 0, 1) ** 2 * (3 - 2 * np.clip(1 - d, 0, 1)) * strength)[..., None]  # smoothstep falloff
        img = img * (1 - w) + hex_rgb(color) * w
    # Fine noise so the gradient does not band.
    img += np.random.default_rng(7).normal(0, 1.2, img.shape)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def nabla_points():
    """An inverted equilateral triangle, centred slightly high so it reads optically centred."""
    cx, r = S / 2, S * 0.33
    cy = S / 2 - r / 4  # centres the bounding box: top edge at cy - r/2, bottom vertex at cy + r
    return [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in (-150, -30, 90)]


def rounded_triangle(pts, width, fill=None):
    layer = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(layer)
    if fill is not None:
        d.polygon(pts, fill=fill)
    d.line(pts + [pts[0]], fill=255, width=width, joint="curve")
    for x, y in pts:
        d.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=255)
    return layer


def icon(dark):
    if dark:
        bg = mesh("#07040f", [(0.15, 0.1, 0.9, "#1e1b4b", 0.9), (0.95, 0.95, 0.9, "#7c2d12", 0.8), (0.75, 0.35, 0.6, "#581c87", 0.7)])
    else:
        bg = mesh(
            "#1a0b3d",
            [
                (0.05, 0.0, 0.95, "#3b5bfd", 0.85),  # blue, top left
                (0.85, 0.25, 0.75, "#d6336c", 0.9),  # pink, right
                (0.9, 1.0, 0.95, "#ffa116", 1.0),  # the site's orange, bottom right
                (0.2, 0.95, 0.7, "#7c3aed", 0.8),  # violet, bottom left
            ],
        )
    pts = nabla_points()
    stroke = int(S * 0.085)

    # Soft drop shadow under the glyph.
    shadow = rounded_triangle([(x, y + S * 0.025) for x, y in pts], stroke).filter(ImageFilter.GaussianBlur(S * 0.03))
    bg = Image.composite(Image.new("RGB", (S, S), (10, 4, 30)), bg, shadow.point(lambda v: int(v * 0.55)))

    # Outer glow, warm.
    glow = rounded_triangle(pts, stroke).filter(ImageFilter.GaussianBlur(S * 0.045))
    bg = Image.composite(Image.new("RGB", (S, S), (255, 190, 120)), bg, glow.point(lambda v: int(v * 0.6)))

    # Frosted glass fill inside the triangle.
    inner = Image.new("L", (S, S), 0)
    ImageDraw.Draw(inner).polygon(pts, fill=255)
    bg = Image.composite(Image.new("RGB", (S, S), (255, 255, 255)), bg, inner.point(lambda v: int(v * 0.13)))

    # A glowing orange orb low inside the triangle: the minimum that gradient descent finds.
    x, y = pts[2]
    ox, oy, rr = x, y - S * 0.215, S * 0.055
    orb = Image.new("L", (S, S), 0)
    ImageDraw.Draw(orb).ellipse([ox - rr, oy - rr, ox + rr, oy + rr], fill=255)
    bg = Image.composite(Image.new("RGB", (S, S), (255, 170, 60)), bg, orb.filter(ImageFilter.GaussianBlur(S * 0.05)).point(lambda v: int(v * 0.9)))
    bg = Image.composite(Image.new("RGB", (S, S), (255, 161, 22)), bg, orb)
    hl = Image.new("L", (S, S), 0)
    ImageDraw.Draw(hl).ellipse([ox - rr * 0.55, oy - rr * 0.7, ox - rr * 0.05, oy - rr * 0.25], fill=255)
    bg = Image.composite(Image.new("RGB", (S, S), (255, 236, 200)), bg, hl.filter(ImageFilter.GaussianBlur(S * 0.006)))

    # The stroke: white at the top, warming to gold at the bottom vertex.
    ring = rounded_triangle(pts, stroke)
    t = np.linspace(0, 1, S, dtype=np.float32)[:, None, None]
    top, bottom = hex_rgb("#ffffff"), hex_rgb("#ffd08a")
    grad = np.broadcast_to(top * (1 - t) + bottom * t, (S, S, 3))
    bg = Image.composite(Image.fromarray(grad.astype(np.uint8)), bg, ring)

    return bg.resize((1024, 1024), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    icon(False).save(OUT / "icon.png")
    icon(True).save(OUT / "icon-dark.png")
    (OUT / "Contents.json").write_text(
        """{
  "images" : [
    { "filename" : "icon.png", "idiom" : "universal", "platform" : "ios", "size" : "1024x1024" },
    { "appearances" : [ { "appearance" : "luminosity", "value" : "dark" } ], "filename" : "icon-dark.png", "idiom" : "universal", "platform" : "ios", "size" : "1024x1024" }
  ],
  "info" : { "author" : "xcode", "version" : 1 }
}
"""
    )
    (OUT.parent / "Contents.json").write_text('{\n  "info" : { "author" : "xcode", "version" : 1 }\n}\n')
    print("wrote", OUT)
