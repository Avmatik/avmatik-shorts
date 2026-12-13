"""YouTube kanal görselleri: profil (800x800) ve kapak (2560x1440) — logo ve marka renkleriyle."""
import os
from PIL import Image, ImageDraw, ImageFont

KOK = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(KOK, 'kanal')
os.makedirs(OUT, exist_ok=True)
logo = Image.open(os.path.join(KOK, 'logo.webp')).convert('RGBA')
fb = lambda n: ImageFont.truetype(os.path.join(KOK, 'fonts', 'Poppins-Bold.ttf'), n)
fs = lambda n: ImageFont.truetype(os.path.join(KOK, 'fonts', 'Poppins-SemiBold.ttf'), n)

# Profil: beyaz kare, ortada logo (YouTube daire olarak kırpar -> kenarlarda boşluk)
p = Image.new('RGB', (800, 800), 'white')
en = 720
lg = logo.resize((en, int(logo.height * en / logo.width)), Image.LANCZOS)
p.paste(lg, ((800 - lg.width) // 2, (800 - lg.height) // 2), lg)
p.save(os.path.join(OUT, 'profil.png'))

# Kapak: 2560x1440, güvenli alan ortadaki 1546x423
W, H = 2560, 1440
k = Image.new('RGB', (W, H))
c = ImageDraw.Draw(k)
for y in range(H):
    t = y / H
    c.line((0, y, W, y), fill=(int(6 + 10 * t), int(40 + 60 * t), int(80 + 70 * t)))
# hafif dalga çizgileri (yalnız alt kısımda, yazıların altında)
dalga = Image.new('RGBA', (W, H), (0, 0, 0, 0))
dc = ImageDraw.Draw(dalga)
for i in range(5):
    yy = 1180 + i * 55
    dc.arc((-600, yy - 260, W + 600, yy + 260), 195, 345, fill=(255, 255, 255, 38), width=3)
k = Image.alpha_composite(k.convert('RGBA'), dalga).convert('RGB')
c = ImageDraw.Draw(k)
kutu = Image.new('RGBA', (720, int(720 * logo.height / logo.width) + 60), (255, 255, 255, 255))
m = Image.new('L', kutu.size, 0)
ImageDraw.Draw(m).rounded_rectangle((0, 0, kutu.width - 1, kutu.height - 1), 30, fill=255)
kutu.putalpha(m)
lg = logo.resize((640, int(logo.height * 640 / logo.width)), Image.LANCZOS)
kutu.alpha_composite(lg, (40, 30))
x0 = (W - 1546) // 2
k.paste(kutu, (x0 + 10, (H - kutu.height) // 2), kutu)
tx = x0 + 10 + kutu.width + 60
c.text((tx, 560), 'Akvaryum & Balıkçılık', font=fb(70), fill='white')
c.text((tx, 655), 'Her gün yeni ürün videoları', font=fs(44), fill=(200, 225, 245))
c.text((tx, 730), 'avmatik.com', font=fb(56), fill=(255, 138, 0))
k.save(os.path.join(OUT, 'kapak.png'))
print('ok')
