from pathlib import Path
from PIL import Image, ImageDraw
import cairosvg

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "app-icon.svg"
TMP = ROOT / ".app-icon-render.png"

cairosvg.svg2png(url=str(SVG), write_to=str(TMP), output_width=512, output_height=512)
base = Image.open(TMP).convert("RGBA")

def save_square(image, size, path):
    image.resize((size, size), Image.Resampling.LANCZOS).save(ROOT / path, format="PNG", optimize=True)

save_square(base, 512, "app-icon-512.png")
save_square(base, 192, "app-icon-192.png")
save_square(base, 180, "apple-touch-icon.png")
save_square(base, 32, "favicon-32.png")

maskable = Image.new("RGBA", (512, 512), (4, 65, 42, 255))
safe = base.resize((410, 410), Image.Resampling.LANCZOS)
mask = Image.new("L", safe.size, 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, 409, 409), radius=58, fill=255)
safe.putalpha(Image.composite(safe.getchannel("A"), Image.new("L", safe.size, 0), mask))
maskable.alpha_composite(safe, ((512 - 410) // 2, (512 - 410) // 2))
maskable.save(ROOT / "app-icon-512-maskable.png", format="PNG", optimize=True)

Image.open(ROOT / "favicon-32.png").save(
    ROOT / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32)]
)
TMP.unlink(missing_ok=True)
print("Generated premium PWA icons.")
