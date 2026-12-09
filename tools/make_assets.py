"""Make every image from ONE logo: assets/defaults/logo.png -> icon.ico + installer wizard pictures.

    python tools/make_assets.py              (uses assets/defaults/logo.png; makes a placeholder logo if there is none)
    python tools/make_assets.py --placeholder   (overwrite the logo with the placeholder)

To use your own logo: copy it over assets/defaults/logo.png (square PNG, 512 px or bigger) and rebuild.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "assets" / "defaults" / "logo.png"
ICON = ROOT / "assets" / "defaults" / "icon.ico"
WIZ = ROOT / "installer"
NAVY, ORANGE, YELLOW, WHITE = (11, 16, 32), (255, 122, 24), (255, 210, 63), (255, 255, 255)


def placeholder_logo(size=512):
    """A simple flame over a robot-wheel ring. Original artwork, free to replace."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=s // 5, fill=NAVY)
    d.ellipse((s * .16, s * .50, s * .84, s * 1.0 - s * .04), outline=(77, 159, 255), width=int(s * .05))
    flame = [(.50, .08), (.66, .30), (.74, .46), (.70, .62), (.60, .72), (.50, .76), (.40, .72), (.30, .62),
             (.28, .46), (.36, .36), (.42, .44), (.44, .30)]
    d.polygon([(x * s, y * s) for x, y in flame], fill=ORANGE)
    inner = [(.50, .34), (.58, .48), (.60, .60), (.50, .70), (.40, .60), (.42, .48)]
    d.polygon([(x * s, y * s) for x, y in inner], fill=YELLOW)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(s * .13))
    except OSError:
        font = ImageFont.load_default()
    d.text((s / 2, s * .895), "PPI", fill=WHITE, font=font, anchor="mm")
    return img


def build(placeholder=False):
    LOGO.parent.mkdir(parents=True, exist_ok=True)
    if placeholder or not LOGO.exists():
        placeholder_logo().save(LOGO)
    logo = Image.open(LOGO).convert("RGBA")
    logo.save(ICON, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    WIZ.mkdir(exist_ok=True)
    # Inno Setup wizard pictures: large 164x314 (left panel), small 55x58 (top right) as 24-bit BMP.
    large = Image.new("RGB", (164, 314), NAVY)
    big = logo.resize((128, 128), Image.LANCZOS)
    large.paste(big, (18, 60), big)
    d = ImageDraw.Draw(large)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    d.text((82, 215), "PPI FireBot", fill=WHITE, font=font, anchor="mm")
    d.text((82, 238), "Studio", fill=ORANGE, font=font, anchor="mm")
    large.save(WIZ / "wizard_large.bmp")
    small = Image.new("RGB", (55, 58), WHITE)
    sm = logo.resize((50, 50), Image.LANCZOS)
    small.paste(sm, (2, 4), sm)
    small.save(WIZ / "wizard_small.bmp")
    return [LOGO, ICON, WIZ / "wizard_large.bmp", WIZ / "wizard_small.bmp"]


if __name__ == "__main__":
    for path in build("--placeholder" in sys.argv):
        print("made", path.relative_to(ROOT))
