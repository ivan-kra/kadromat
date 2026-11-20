"""Generates resources/icon.ico (an open book split by a dashed line)."""
import os

from PIL import Image, ImageDraw

root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
out = os.path.join(root, "resources", "icon.ico")
os.makedirs(os.path.dirname(out), exist_ok=True)

S = 256
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle([8, 8, S - 8, S - 8], radius=40, fill=(48, 52, 60, 255))
d.rectangle([40, 60, 124, 196], fill=(240, 228, 200, 255), outline=(227, 38, 43, 255), width=8)
d.rectangle([132, 60, 216, 196], fill=(240, 228, 200, 255), outline=(31, 191, 58, 255), width=8)
for y in range(84, 180, 18):
    d.line([56, y, 108, y], fill=(90, 80, 70, 255), width=5)
    d.line([148, y, 200, y], fill=(90, 80, 70, 255), width=5)
for y in range(36, 222, 22):
    d.line([128, y, 128, y + 12], fill=(255, 255, 255, 255), width=6)
im.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(out)
# macOS app icon (used by build_mac.sh)
icns = os.path.join(root, "resources", "icon.icns")
im.resize((512, 512), Image.LANCZOS).save(icns)
print(icns)
