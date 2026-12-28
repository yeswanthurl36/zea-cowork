"""Draws the app icon (a white Z on Zea green) as zea.ico. Used by build.ps1."""

from PIL import Image, ImageDraw, ImageFont

image = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle([8, 8, 248, 248], radius=52, fill=(23, 62, 51, 255))
try:
    font = ImageFont.truetype('arialbd.ttf', 170)
except OSError:
    font = ImageFont.load_default()
draw.text((128, 132), 'Z', font=font, fill=(255, 255, 255, 255), anchor='mm')
image.save('zea.ico', sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print('icon written')
