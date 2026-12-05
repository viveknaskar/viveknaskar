"""Generate the animated tech-icon GIFs in assets/ from devicons SVG logos.

Each logo gets the hand-drawn "boil" of assets/js.gif: 4 frames at 110ms, each
slightly tilted, shifted and warped so the outline wobbles. The GIFs are 160x160
with a transparent background to match the other icons.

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
import random
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image

DEVICONS = "https://raw.githubusercontent.com/devicons/devicon/master/icons/{}.svg"
DEFAULT_ICONS = ["jquery", "html5", "css3", "tailwindcss"]

SIZE = 160      # canvas, px (the README shows icons at 80px, so this is 2x)
LOGO = 128      # logo height inside the canvas, px
FRAMES = 4      # same as js.gif
FRAME_MS = 110  # same as js.gif
TILT = 2.5      # max rotation per frame, degrees
SHIFT = 2       # max offset per frame, px
WOBBLE = 2.5    # max warp of the outline, px
GRID = 4        # warp mesh cells per side
SEED = 7        # fixed, so every run gives the same GIF


def render_logo(icon, workdir):
    path = icon if "/" in icon else f"{icon}/{icon}-original"
    svg = workdir / "logo.svg"
    png = workdir / "logo.png"
    urllib.request.urlretrieve(DEVICONS.format(path), svg)
    subprocess.run(["rsvg-convert", "-h", str(LOGO), "-a", str(svg), "-o", str(png)], check=True)
    logo = Image.open(png).convert("RGBA")
    if logo.width > LOGO:  # very wide logos: fit the width instead
        logo = logo.resize((LOGO, round(logo.height * LOGO / logo.width)), Image.LANCZOS)
    return logo


def wobble(img, rng):
    """Warp the image with a jittered mesh so straight edges look hand-drawn."""
    step = SIZE / GRID
    pts = [[(x * step + (rng.uniform(-WOBBLE, WOBBLE) if 0 < x < GRID else 0),
             y * step + (rng.uniform(-WOBBLE, WOBBLE) if 0 < y < GRID else 0))
            for x in range(GRID + 1)] for y in range(GRID + 1)]
    mesh = []
    for y in range(GRID):
        for x in range(GRID):
            box = (round(x * step), round(y * step), round((x + 1) * step), round((y + 1) * step))
            (a, b), (c, d) = pts[y][x], pts[y + 1][x]
            (e, f), (g, h) = pts[y + 1][x + 1], pts[y][x + 1]
            mesh.append((box, (a, b, c, d, e, f, g, h)))
    return img.transform(img.size, Image.MESH, mesh, Image.BICUBIC)


def build_frames(logo):
    rng = random.Random(SEED)
    frames = []
    for _ in range(FRAMES):
        canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        canvas.alpha_composite(logo, ((SIZE - logo.width) // 2 + rng.randint(-SHIFT, SHIFT),
                                      (SIZE - logo.height) // 2 + rng.randint(-SHIFT, SHIFT)))
        canvas = canvas.rotate(rng.uniform(-TILT, TILT), Image.BICUBIC)
        canvas = wobble(canvas, rng)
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
