"""
Generates icon.ico for Skeez Click.
Uses 4x supersampling so small taskbar sizes stay sharp.
Run:  python create_icon.py
"""
import subprocess, sys
try:
    from PIL import Image, ImageDraw
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pillow"])
    from PIL import Image, ImageDraw


def _draw_at(px: int) -> Image.Image:
    """
    Draw the icon at resolution px×px using 4× supersampling
    (draw at 4× then scale down with LANCZOS for crisp edges).
    """
    SCALE = 4
    S = px * SCALE          # actual draw surface size
    img  = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # ── Background: dark-blue rounded square ──────────────────────────
    PAD = max(1, S // 40)
    RAD = max(2, S // 7)
    draw.rounded_rectangle(
        [PAD, PAD, S - PAD - 1, S - PAD - 1],
        radius=RAD,
        fill=(22, 90, 180, 255),
    )

    # ── Mouse cursor (arrow pointing top-left) ────────────────────────
    cs = S * 0.56           # cursor bounding size
    ox = S * 0.10           # anchor x
    oy = S * 0.08           # anchor y

    cur = [
        (ox,              oy),
        (ox,              oy + cs * 0.80),
        (ox + cs * 0.26,  oy + cs * 0.58),
        (ox + cs * 0.40,  oy + cs * 0.90),
        (ox + cs * 0.53,  oy + cs * 0.83),
        (ox + cs * 0.37,  oy + cs * 0.51),
        (ox + cs * 0.65,  oy + cs * 0.51),
    ]
    cur = [(x, y) for x, y in cur]

    draw.polygon(cur, fill=(255, 255, 255, 255))
    lw = max(2, S // 32)
    draw.line(cur + [cur[0]], fill=(140, 190, 255, 180), width=lw)

    # ── Lightning bolt (gold, bottom-right) ───────────────────────────
    bx = S * 0.46
    by = S * 0.43
    bs = S * 0.47

    bolt = [
        (bx + bs * 0.52,  by),
        (bx + bs * 0.18,  by + bs * 0.46),
        (bx + bs * 0.52,  by + bs * 0.42),
        (bx,              by + bs),
        (bx + bs * 0.80,  by + bs * 0.54),
        (bx + bs * 0.48,  by + bs * 0.57),
    ]
    draw.polygon(bolt, fill=(255, 215, 40, 245))
    draw.line(bolt + [bolt[0]], fill=(190, 145, 0, 160), width=max(2, S // 64))

    # ── Downsample to target size (LANCZOS = best quality) ───────────
    return img.resize((px, px), Image.LANCZOS)


def create_icon(path: str = "icon.ico"):
    sizes  = [256, 128, 64, 48, 32, 16]
    frames = [_draw_at(s) for s in sizes]

    # frames[0] is the base; the rest go in append_images
    frames[0].save(
        path,
        format="ICO",
        append_images=frames[1:],
        sizes=[(s, s) for s in sizes],
    )
    print(f"icon.ico created — sizes: {sizes}")


if __name__ == "__main__":
    create_icon()
