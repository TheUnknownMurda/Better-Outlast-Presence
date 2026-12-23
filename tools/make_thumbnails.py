"""Writes thumbnails.py, the console's own copy of the artwork.

Run it after uploading artwork to the Discord application:

    python tools/make_thumbnails.py

It needs Pillow and the internet, which the tool itself never does. Each image
listed in game_constants.artwork is fetched from the application, reduced to
24 x 24 dots of brightness and written down as text, one character per dot. The
console colours them itself. Images that are uploaded but not listed, or the
other way round, are pointed out.
"""

import io
import json
import os
import sys
import urllib.request

from PIL import Image, ImageChops, ImageEnhance, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import config                               # noqa: E402
from game_constants import artwork          # noqa: E402

SIZE = 24
LEVELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
FRAME = 0.066           # the white line most of the artwork is framed with
LOGOS = {"murkoff"}     # shown whole

HEADER = '''"""The artwork of the presence, small enough for a console window.

Written by tools/make_thumbnails.py, not by hand. One character per dot, row by
row, from "A" for black to "/" for white.
"""

SIZE = %d
LEVELS = "%s"

THUMBNAILS = {
'''


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return reply.read()


def reduce(image, whole=False):
    """The brightness of an image on a SIZE x SIZE grid, as text."""
    image = image.convert("RGBA")
    image = Image.alpha_composite(Image.new("RGBA", image.size, "black"), image).convert("L")
    if not whole:
        edge = round(image.width * FRAME)
        image = image.crop((edge, edge, image.width - edge, image.height - edge))
    image = image.resize((SIZE, SIZE), Image.LANCZOS)
    if whole:
        image = ImageOps.autocontrast(image)
    else:
        # Half way to a flat histogram: night scenes would be nearly black,
        # and a full equalisation would lose what the light falls on.
        image = ImageChops.add(ImageOps.autocontrast(image, cutoff=2), ImageOps.equalize(image), 2)
        image = ImageEnhance.Contrast(image).enhance(1.15)
    data = image.tobytes()
    return "".join(LEVELS[value * (len(LEVELS) - 1) // 255] for value in data)


def main(folder=None):
    listing = json.loads(fetch("https://discord.com/api/oauth2/applications/%s/assets" % config.APP_ID))
    # Uploading a name again keeps the old one; the last of them is shown.
    uploaded = {asset["name"]: asset["id"] for asset in listing}
    for name in sorted(set(uploaded) - artwork):
        print("uploaded but not listed in game_constants.artwork: %s" % name)
    for name in sorted(artwork - set(uploaded)):
        print("listed in game_constants.artwork but not uploaded: %s" % name)

    rows = []
    for name in sorted(artwork & set(uploaded)):
        if folder:              # artwork fetched before
            with open(os.path.join(folder, name + ".png"), "rb") as f:
                data = f.read()
        else:
            data = fetch("https://cdn.discordapp.com/app-assets/%s/%s.png?size=160"
                         % (config.APP_ID, uploaded[name]))
        dots = reduce(Image.open(io.BytesIO(data)), whole=name in LOGOS)
        rows.append('    "%s":\n' % name + "".join(
            '        "%s"\n' % dots[i:i + 4 * SIZE] for i in range(0, len(dots), 4 * SIZE)))
    with open(os.path.join(ROOT, "thumbnails.py"), "w", encoding="ascii", newline="\n") as f:
        f.write(HEADER % (SIZE, LEVELS) + ",\n".join(row.rstrip("\n") for row in rows) + ",\n}\n")
    print("%d thumbnails written" % len(rows))


if __name__ == "__main__":
    main(*sys.argv[1:2])
