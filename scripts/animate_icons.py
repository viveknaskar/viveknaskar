"""Generate the animated tech-icon GIFs in assets/ from devicons SVG logos.

Each logo holds still for about a second, then does a coin-style spin, looping.
The GIFs are 160x160 with a transparent background to match the other icons.

Requirements:
    brew install librsvg gifsicle   # rsvg-convert and gifsicle
    pip install pillow

Usage (from the repo root):
    python3 scripts/animate_icons.py                     # jquery html5 css3 tailwindcss
    python3 scripts/animate_icons.py docker/docker-original
    python3 scripts/animate_icons.py --out /tmp/preview jquery

An icon is given as a devicons path ("<folder>/<file>" without .svg), or as just
the folder name when the file is "<folder>-original.svg". The GIF is named after
the folder. Logos come from https://github.com/devicons/devicon (MIT licence).
"""
import argparse
import math
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image

DEVICONS = "https://raw.githubusercontent.com/devicons/devicon/master/icons/{}.svg"
DEFAULT_ICONS = ["jquery", "html5", "css3", "tailwindcss"]

SIZE = 160     # canvas, px (the README shows icons at 80px, so this is 2x)
LOGO = 128     # logo height inside the canvas, px
REST = 25      # frames holding still
SPIN = 30      # frames spinning
FRAME_MS = 40  # per frame: 25 x 40ms = 1s still, 30 x 40ms = 1.2s spin


def ease(t):
    """Ease-in-out from 0 to 1."""
    return 0.5 - 0.5 * math.cos(math.pi * t)


def render_logo(icon, workdir):
    path = icon if "/" in icon else f"{icon}/{icon}-original"
    svg = workdir / "logo.svg"
    png = workdir / "logo.png"
    urllib.request.urlretrieve(DEVICONS.format(path), svg)
    subprocess.run(["rsvg-convert", "-h", str(LOGO), "-a", str(svg), "-o", str(png)], check=True)
    logo = Image.open(png).convert("RGBA")
    if logo.width > SIZE:  # very wide logos: fit the width instead
        logo = logo.resize((SIZE, round(logo.height * SIZE / logo.width)), Image.LANCZOS)
    return logo


def build_frames(logo):
    frames = []
    for i in range(REST + SPIN):
        t = 0.0 if i < REST else ease((i - REST) / SPIN)
        w = max(2, round(logo.width * abs(math.cos(2 * math.pi * t))))
        canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        canvas.paste(logo.resize((w, logo.height), Image.LANCZOS),
                     ((SIZE - w) // 2, (SIZE - logo.height) // 2))
        # GIF transparency is on or off per pixel: keep solid pixels, drop faint edges.
        alpha = canvas.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
        frame = canvas.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT)
        frame.paste(255, mask=alpha.point(lambda a: 255 if a == 0 else 0))
        frames.append(frame)
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("icons", nargs="*", default=DEFAULT_ICONS, help="devicons paths or folder names")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "assets"),
                        help="output folder (default: assets/)")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for icon in args.icons:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            frames = build_frames(render_logo(icon, tmp))
            raw = tmp / "raw.gif"
            frames[0].save(raw, save_all=True, append_images=frames[1:], duration=FRAME_MS,
                           loop=0, transparency=255, disposal=2, optimize=False)
            target = out / f"{icon.split('/')[0]}.gif"
            subprocess.run(["gifsicle", "-O3", "--lossy=30", "--no-warnings", str(raw), "-o", str(target)],
                           check=True)
        print(f"{target}  {target.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
