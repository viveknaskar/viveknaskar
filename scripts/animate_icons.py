"""Generate the animated tech-icon GIFs in assets/ from SVG logos.

Animations:
  wobble  the hand-drawn "boil" of assets/js.gif: 4 frames at 110ms, each slightly
          tilted, shifted and warped so the outline wobbles
  leaf    Spring: the leaf cut-out sways back and forth around its stem
  atom    React: an electron travels along each of the three orbits

The GIFs are 160x160 with a transparent background to match the other icons.
An icon can swap colours in its SVG first, e.g. to make a dark-mode version.

Requirements:
    brew install librsvg gifsicle   # rsvg-convert and gifsicle
    pip install pillow

Usage (from the repo root):
    python3 scripts/animate_icons.py                    # every icon in ICONS
    python3 scripts/animate_icons.py react spring       # only these
    python3 scripts/animate_icons.py --out /tmp/preview mongodb

Logos come from https://github.com/devicons/devicon (MIT licence), except Spring,
which uses the same vectorlogo.zone logo the README showed before.
"""
import argparse
import math
import random
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

DEVICONS = "https://raw.githubusercontent.com/devicons/devicon/master/icons/{0}/{0}-original.svg"

# name -> (animation, logo SVG url[, {colour in SVG: replacement}]).
# The GIF is saved as assets/<name>.gif.
ICONS = {
    "jquery": ("wobble", DEVICONS.format("jquery")),
    "html5": ("wobble", DEVICONS.format("html5")),
    "css3": ("wobble", DEVICONS.format("css3")),
    "tailwindcss": ("wobble", DEVICONS.format("tailwindcss")),
    "typescript": ("wobble", DEVICONS.format("typescript")),
    "mongodb": ("wobble", DEVICONS.format("mongodb")),
    "spring": ("leaf", "https://www.vectorlogo.zone/logos/springio/springio-icon.svg"),
    "react": ("atom", DEVICONS.format("react")),
    "gcp": ("wobble", DEVICONS.format("googlecloud")),
    # AWS's "aws" text is dark navy: the README shows aws-dark.gif in dark mode.
    "aws": ("wobble", DEVICONS.format("amazonwebservices")),
    "aws-dark": ("wobble", DEVICONS.format("amazonwebservices"), {"#252f3e": "#ffffff"}),
}

SIZE = 160  # canvas, px (the README shows icons at 80px, so this is 2x)
LOGO = 128  # logo height inside the canvas, px
SS = 4      # leaf and atom are drawn at 4x and scaled down, for smooth edges

# wobble
WOBBLE_FRAMES = 4      # same as js.gif
WOBBLE_MS = 110        # same as js.gif
TILT = 4               # max rotation per frame, degrees
SHIFT = 3              # max offset per frame, px
WOBBLE = 4             # max warp of the outline, px
GRID = 4               # warp mesh cells per side
SEED = 7               # fixed, so every run gives the same GIF

# leaf
LEAF_FRAMES = 40
LEAF_MS = 50           # 40 x 50ms = a 2s sway
LEAF_SWAY = 5          # max rotation of the leaf, degrees
LEAF_OUTLINE = 3       # width of the leaf's green outline, px

# atom (React logo geometry, in the 128px logo's units)
ATOM_FRAMES = 36
ATOM_MS = 40           # 36 x 40ms = 1.44s per orbit
ORBIT_RX, ORBIT_RY = 59.9, 22.9
ELECTRON_R = 7         # cyan electron
ELECTRON_CORE = 3.5    # white centre, so it stands out on the cyan orbit
REACT_BLUE = (97, 218, 251)


def render(url, workdir, height, recolor=None):
    svg = workdir / "logo.svg"
    png = workdir / "logo.png"
    urllib.request.urlretrieve(url, svg)
    if recolor:
        text = svg.read_text()
        for old, new in recolor.items():
            if old not in text:
                raise SystemExit(f"{url}: colour {old} not found in the SVG")
            text = text.replace(old, new)
        svg.write_text(text)
    subprocess.run(["rsvg-convert", "-h", str(height), "-a", str(svg), "-o", str(png)], check=True)
    logo = Image.open(png).convert("RGBA")
    if logo.width > height:  # very wide logos: fit the width instead
        logo = logo.resize((height, round(logo.height * height / logo.width)), Image.LANCZOS)
    return logo


def to_gif_frame(canvas):
    """RGBA -> palette frame. GIF transparency is on or off per pixel."""
    alpha = canvas.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
    frame = canvas.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    frame.paste(255, mask=alpha.point(lambda a: 255 if a == 0 else 0))
    return frame


def downscale(big):
    return big.resize((SIZE, SIZE), Image.LANCZOS)


# --- wobble -----------------------------------------------------------------

def warp(img, rng):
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


def wobble_frames(url, workdir, recolor=None):
    logo = render(url, workdir, LOGO, recolor)
    rng = random.Random(SEED)
    frames = []
    for _ in range(WOBBLE_FRAMES):
        canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        canvas.alpha_composite(logo, ((SIZE - logo.width) // 2 + rng.randint(-SHIFT, SHIFT),
                                      (SIZE - logo.height) // 2 + rng.randint(-SHIFT, SHIFT)))
        canvas = canvas.rotate(rng.uniform(-TILT, TILT), Image.BICUBIC)
        frames.append(to_gif_frame(warp(canvas, rng)))
    return frames, WOBBLE_MS


# --- leaf -------------------------------------------------------------------

def regions(mask):
    """Split a binary L mask into its connected regions, largest first."""
    w, h = mask.size
    px = mask.load()
    seen = set()
    found = []
    for y in range(h):
        for x in range(w):
            if px[x, y] and (x, y) not in seen:
                region, stack = Image.new("L", mask.size, 0), [(x, y)]
                rp = region.load()
                while stack:
                    cx, cy = stack.pop()
                    if (cx, cy) in seen or not (0 <= cx < w and 0 <= cy < h) or not px[cx, cy]:
                        continue
                    seen.add((cx, cy))
                    rp[cx, cy] = 255
                    stack += [(cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)]
                found.append(region)
    return sorted(found, key=lambda r: -r.histogram()[255])


def union(*masks):
    out = masks[0]
    for m in masks[1:]:
        out = Image.composite(Image.new("L", out.size, 255), out, m)
    return out


def minus(a, b):
    return Image.composite(Image.new("L", a.size, 0), a, b)


def leaf_frames(url, workdir, recolor=None):
    """Spring logo = a green circle + a leaf (a cut-out with a green outline and a
    tip poking out of the circle). The leaf rotates around its stem over the circle."""
    big = SIZE * SS
    logo = render(url, workdir, LOGO * SS, recolor)
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    canvas.alpha_composite(logo, ((big - logo.width) // 2, (big - logo.height) // 2))
    solid = canvas.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
    edge = next((x, big // 2) for x in range(big) if solid.getpixel((x, big // 2)))
    color = Image.new("RGBA", (big, big), canvas.getpixel((edge[0] + SS * 4, edge[1]))[:3] + (255,))

    # Silhouette = the logo's outer shape.
    outside = solid.point(lambda a: 0 if a else 255)
    ImageDraw.floodfill(outside, (0, 0), 128)
    silhouette = outside.point(lambda a: 0 if a == 128 else 255)

    # The circle: its top, bottom and left edges are the silhouette's (the tip pokes out top-right).
    left, top, _, bottom = silhouette.getbbox()
    r = (bottom - top) / 2
    disc = Image.new("L", (big, big), 0)
    ImageDraw.Draw(disc).ellipse((left, top, left + 2 * r, bottom), fill=255)

    # Holes = the leaf cut-out and the stem dot. The dot nearly touches the circle's edge,
    # so look for holes inside the circle (shrunk by a pixel), not only enclosed ones.
    inside = union(silhouette, disc.filter(ImageFilter.MinFilter(SS * 2 + 1)))
    holes = minus(inside, solid)
    # The dot also touches the leaf cut-out through a thin anti-aliased gap: shrink the
    # holes to split them, then grow the smaller part back within the original holes.
    parts = regions(holes.filter(ImageFilter.MinFilter(SS * 2 + 1)))
    if len(parts) > 1:
        dot = Image.composite(holes, Image.new("L", holes.size, 0),
                              union(*parts[1:]).filter(ImageFilter.MaxFilter(SS * 4 + 1)))
    else:
        dot = Image.new("L", holes.size, 0)
    leaf_hole = minus(holes, dot)

    # The leaf layer: the cut-out, its outline, and the part of the logo outside the circle.
    outline = leaf_hole.filter(ImageFilter.MaxFilter(LEAF_OUTLINE * SS * 2 + 1))
    leaf_area = union(outline, minus(silhouette, disc))
    leaf_green = minus(leaf_area, leaf_hole)

    bx = dot.getbbox() or leaf_hole.getbbox()
    pivot = ((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2)  # the stem dot

    frames = []
    for i in range(LEAF_FRAMES):
        angle = LEAF_SWAY * math.sin(2 * math.pi * i / LEAF_FRAMES)
        area = leaf_area.rotate(angle, Image.BICUBIC, center=pivot)
        green = leaf_green.rotate(angle, Image.BICUBIC, center=pivot)
        alpha = minus(union(minus(disc, area), green), dot)
        frame = color.copy()
        frame.putalpha(alpha)
        frames.append(to_gif_frame(downscale(frame)))
    return frames, LEAF_MS


# --- atom -------------------------------------------------------------------

def atom_frames(url, workdir, recolor=None):
    big = SIZE * SS
    logo = render(url, workdir, LOGO * SS, recolor)
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    base.alpha_composite(logo, ((big - logo.width) // 2, (big - logo.height) // 2))
    cx = cy = big / 2
    s = SS * LOGO / 128

    def on_orbit(orbit, t):
        tilt = math.radians(60 * orbit)
        x, y = ORBIT_RX * math.cos(t), ORBIT_RY * math.sin(t)
        return (cx + s * (x * math.cos(tilt) - y * math.sin(tilt)),
                cy + s * (x * math.sin(tilt) + y * math.cos(tilt)))

    frames = []
    for i in range(ATOM_FRAMES):
        frame = base.copy()
        draw = ImageDraw.Draw(frame)
        for orbit in range(3):
            x, y = on_orbit(orbit, 2 * math.pi * (i / ATOM_FRAMES + orbit / 3))
            for radius, fill in ((ELECTRON_R, REACT_BLUE), (ELECTRON_CORE, (255, 255, 255))):
                r = s * radius
                draw.ellipse((x - r, y - r, x + r, y + r), fill=fill + (255,))
        frames.append(to_gif_frame(downscale(frame)))
    return frames, ATOM_MS


ANIMATIONS = {"wobble": wobble_frames, "leaf": leaf_frames, "atom": atom_frames}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("icons", nargs="*", metavar="icon", help="one or more of: " + ", ".join(ICONS))
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "assets"),
                        help="output folder (default: assets/)")
    args = parser.parse_args()
    unknown = [i for i in args.icons if i not in ICONS]
    if unknown:
        parser.error(f"unknown icon(s): {', '.join(unknown)}. Choose from: {', '.join(ICONS)}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name in args.icons or ICONS:
        animation, url, *recolor = ICONS[name]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            frames, ms = ANIMATIONS[animation](url, tmp, *recolor)
            raw = tmp / "raw.gif"
            frames[0].save(raw, save_all=True, append_images=frames[1:], duration=ms,
                           loop=0, transparency=255, disposal=2, optimize=False)
            target = out / f"{name}.gif"
            subprocess.run(["gifsicle", "-O3", "--lossy=30", "--no-warnings", str(raw), "-o", str(target)],
                           check=True)
        print(f"{target}  {target.stat().st_size // 1024} KB  ({animation})")


if __name__ == "__main__":
    main()
