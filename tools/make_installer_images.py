"""Draws the program's icon and the pictures of the installer, in installer/.

    python tools/make_installer_images.py

It needs Pillow. The drawing is our own: an eye in a camera's viewfinder, seen
through a night vision tube. The title uses the console's own block letters.
"""

import os
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "installer")

from console import _LETTERS, _glow, TITLE        # noqa: E402

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
# The sizes Inno Setup asks for, from 100% to 250% display scale.
WIZARD_SIZES = ((202, 386), (269, 515), (336, 643), (430, 824), (534, 1022))
SMALL_SIZES = (58, 77, 97, 124, 159)
RED = (236, 62, 50)
PAPER = (10, 18, 13)        # WizardBackColor in setup.iss
FINE = 4                    # drawn this much larger, then reduced


def glow(light):
    return _glow("night", light)


def radial(size, centre, edge):
    """A square lit from the middle."""
    light = Image.radial_gradient("L").resize((size, size))
    return Image.composite(Image.new("RGB", (size, size), edge),
                           Image.new("RGB", (size, size), centre), light)


def corners(draw, box, length, width, colour):
    """The marks of a viewfinder."""
    left, top, right, bottom = box
    for x, y, dx, dy in ((left, top, 1, 1), (right, top, -1, 1),
                         (left, bottom, 1, -1), (right, bottom, -1, -1)):
        for ex, ey in ((x + dx * length, y + dy * width), (x + dx * width, y + dy * length)):
            draw.rectangle([min(x, ex), min(y, ey), max(x, ex), max(y, ey)], fill=colour)


def eye(image, cx, cy, width, stroke):
    """An almond made of two circles, with a lit iris."""
    size = image.size
    height = width * 0.56
    radius = (width * width / 4 + height * height / 4) / height
    masks = []
    for sign in (1, -1):
        mask = Image.new("L", size)
        y = cy + sign * (radius - height / 2)
        ImageDraw.Draw(mask).ellipse([cx - radius, y - radius, cx + radius, y + radius], fill=255)
        masks.append(mask)
    outer = ImageChops.multiply(*masks)
    inner = outer.filter(ImageFilter.GaussianBlur(stroke / 2)).point(lambda v: 255 if v > 245 else 0)
    image.paste(glow(0.90), mask=outer)
    image.paste(glow(0.10), mask=inner)
    draw = ImageDraw.Draw(image)
    iris = height * 0.40
    lit = radial(int(iris * 2) or 1, glow(1.0), glow(0.55))
    disc = Image.new("L", lit.size)
    ImageDraw.Draw(disc).ellipse([0, 0, lit.width - 1, lit.height - 1], fill=255)
    image.paste(lit, (int(cx - iris), int(cy - iris)), disc)
    pupil = iris * 0.46
    draw.ellipse([cx - pupil, cy - pupil, cx + pupil, cy + pupil], fill=glow(0.02))


def emblem(size):
    """The icon, at one of its sizes: the smaller, the fewer details."""
    big = size * FINE
    image = radial(big, glow(0.34), glow(0.04))
    small = size <= 24
    stroke = max(FINE, round(big * (0.062 if small else 0.045)))
    edge = big * (0.10 if small else 0.15)
    corners(ImageDraw.Draw(image), (edge, edge, big - 1 - edge, big - 1 - edge),
            big * (0.22 if small else 0.18), stroke, glow(0.72))
    eye(image, big / 2, big * 0.53, big * (0.72 if small else 0.60), stroke * (1.4 if small else 1.1))
    if size >= 48:
        scan(image, max(2, big // 64), 0.20)
    dot = big * (0.10 if small else 0.052)
    x, y = big * (0.80 if small else 0.735), big * (0.20 if small else 0.265)
    ImageDraw.Draw(image).ellipse([x - dot, y - dot, x + dot, y + dot], fill=RED)
    shape = Image.new("L", (big, big))
    ImageDraw.Draw(shape).rounded_rectangle([0, 0, big - 1, big - 1], round(big * 0.19), fill=255)
    image.putalpha(shape)
    return image.resize((size, size), Image.LANCZOS)


def scan(image, step, depth):
    """Darken every other line, as on a cathode ray tube."""
    lines = Image.new("L", image.size, 255)
    draw = ImageDraw.Draw(lines)
    for y in range(0, image.height, 2 * step):
        draw.rectangle([0, y, image.width, y + step - 1], fill=round(255 * (1 - depth)))
    image.paste(ImageChops.multiply(image, Image.merge("RGB", [lines] * 3)))


def letters(draw, word, x, y, dot, light):
    for letter in word:
        rows = _LETTERS[letter].split()
        for row, dots in enumerate(rows):
            for column, lit in enumerate(dots):
                if lit == "#":
                    left, top = x + column * dot, y + row * dot
                    draw.rectangle([left, top, left + dot - 1, top + dot - 1],
                                   fill=glow(light * (1 - 0.055 * row)))
        x += (len(rows[0]) + 1) * dot


def width_of(word):
    return sum(len(_LETTERS[letter].split()[0]) + 1 for letter in word) - 1


def wizard(width, height):
    """The tall picture beside the first and last pages."""
    scale = width / 202
    image = Image.new("RGB", (width, height), glow(0.0))
    light = radial(int(width * 2.1), glow(0.40), glow(0.0))
    image.paste(light, ((width - light.width) // 2, int(height * 0.33) - light.height // 2))
    # The grain of a tube turned all the way up.
    noise = random.Random(7)
    grain_size = (101, 193)
    grain = Image.new("L", grain_size)
    grain.putdata([int(noise.random() ** 5 * 120) for _ in range(grain_size[0] * grain_size[1])])
    grain = grain.resize((width, height), Image.NEAREST)
    image = Image.composite(Image.new("RGB", image.size, glow(0.62)), image, grain)

    big = image.resize((width * 2, height * 2), Image.LANCZOS)
    eye(big, width, height * 2 * 0.33, width * 2 * 0.62, 9 * scale)
    image = big.resize((width, height), Image.LANCZOS)
    draw = ImageDraw.Draw(image)
    edge = round(14 * scale)
    corners(draw, (edge, edge, width - 1 - edge, height - 1 - edge), round(22 * scale),
            max(2, round(2.4 * scale)), glow(0.72))
    dot = round(4 * scale)
    x, y = edge + round(14 * scale), edge + round(14 * scale)
    draw.ellipse([x - dot, y - dot, x + dot, y + dot], fill=RED)

    size = max(3, round(width * 0.78 / max(width_of(word) for word in TITLE)))
    top = round(height * 0.60)
    for word, light in zip(TITLE, (0.62, 1.0, 0.62)):
        letters(draw, word, (width - width_of(word) * size) // 2, top, size, light)
        top += 8 * size
    scan(image, max(1, round(1.4 * scale)), 0.16)
    return image


def main():
    os.makedirs(OUT, exist_ok=True)
    icons = [emblem(size) for size in ICON_SIZES]
    icons[-1].save(os.path.join(OUT, "icon.ico"), append_images=icons[:-1],
                   sizes=[(size, size) for size in ICON_SIZES])
    for width, height in WIZARD_SIZES:
        wizard(width, height).save(os.path.join(OUT, "wizard-%d.png" % width), optimize=True)
    for size in SMALL_SIZES:
        picture, drawn = Image.new("RGB", (size, size), PAPER), emblem(size)
        picture.paste(drawn, mask=drawn)        # Setup does not blend what is transparent
        picture.save(os.path.join(OUT, "small-%d.png" % size), optimize=True)
    print("installer/: icon.ico, %d wizard and %d small pictures" % (len(WIZARD_SIZES), len(SMALL_SIZES)))


if __name__ == "__main__":
    main()
