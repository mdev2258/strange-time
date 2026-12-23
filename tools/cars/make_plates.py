"""Made-up UK-style number plates for the parked and driven cars: an atlas of four registrations, white
(front) and yellow (rear) each. Real registrations never start with I or Z, so these can't be anyone's.

    py -3.13 tools/cars/make_plates.py      (needs pillow; writes tools/cars/plates.png)
"""
import os
from PIL import Image, ImageDraw, ImageFont

REGS = ["ZQ21 KLM", "IZ68 TRW", "ZI19 FOG", "IQ73 MUD"]
W, H = 512, 128      # a plate; drawn on 52 x 11 cm. Power-of-two atlas so it mips
font = ImageFont.truetype("bahnschrift.ttf", 88)
if hasattr(font, "set_variation_by_name"):
    font.set_variation_by_name("Bold Condensed")
atlas = Image.new("RGB", (W, H * 8))
for i, reg in enumerate(REGS):
    for j, back in enumerate(((228, 228, 222), (240, 196, 20))):
        plate = Image.new("RGB", (W, H), back)
        d = ImageDraw.Draw(plate)
        d.rectangle((0, 0, W - 1, H - 1), outline=(20, 20, 20), width=4)
        d.text((W / 2, H / 2), reg, font=font, fill=(12, 12, 14), anchor="mm")
        atlas.paste(plate, (0, H * (2 * i + j)))
atlas.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "plates.png"))
