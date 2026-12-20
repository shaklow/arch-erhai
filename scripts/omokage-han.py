"""Rasterize only UniXNU menu characters. Requires Pillow and fonttools."""
import argparse
from pathlib import Path
import re
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("font", type=Path)
parser.add_argument("picker_assets", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
codes = {int(v, 16) for v in re.findall(r"\{0x([A-Fa-f0-9]{4}),", args.picker_assets.read_text())}
han = {cp for cp in codes if 0x3400 <= cp <= 0x9fff}
if not han:
    parser.error("no UniXNU CJK glyphs found")
han.update(map(ord, "返回高级选项"))
with TTFont(args.font) as face:
    missing = han - face.getBestCmap().keys()
if missing:
    parser.error("missing characters: " + "".join(map(chr, sorted(missing))))
font = ImageFont.truetype(str(args.font), 60)
atlas = bytearray()
for cp in sorted(han):
    image = Image.new("L", (64, 64))
    box = font.getbbox(chr(cp))
    x, y = (64 - box[0] - box[2]) // 2, (64 - box[1] - box[3]) // 2
    if x + box[0] < 0 or y + box[1] < 0:
        parser.error("oversized character: " + chr(cp))
    ImageDraw.Draw(image).text((x, y), chr(cp), font=font, fill=255)
    atlas.extend(cp.to_bytes(2, "big"))
    pixels = image.tobytes()
    for i in range(0, len(pixels), 4):
        atlas.append(sum(((v + 42) // 85) << (2*j) for j, v in enumerate(pixels[i:i+4])))
args.output.write_bytes(atlas)
print(f"{len(han)} characters, {len(atlas)} bytes")
