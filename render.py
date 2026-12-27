"""
AVMATİK SHORTS ÜRETİCİ (ücretsiz, GitHub Actions'ta her sabah çalışır)

- avmatik.com ürün feed'inden stokta olan ürün seçer (günde 1 video: Akvaryum / Balık Avı gün aşırı)
- Ürün sayfasındaki "Hızlı Bakış" maddelerini okur (sitede yayınlanan doğrulanmış bilgi)
- 1080x1920 dikey video üretir: ürün fotoğrafı, özellikler, Türkçe seslendirme, kapanış kartı
- cikti/<tarih>/ içine 1.mp4.. + manifest.json yazar

Fiyat YAZILMAZ, siteye hiçbir şey YAZILMAZ; yalnızca okunur.
Kullanım: python render.py [adet]   (varsayılan 1)
"""
import array
import asyncio
import datetime as dt
import math
import html
import io
import json
import os
import random
import re
import subprocess
import sys
import urllib.request
import wave

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

import zengin

KOK = os.path.dirname(os.path.abspath(__file__))
FEED = 'https://www.avmatik.com/xmlexport/export.php?id=9&source=softtr'
SES = os.environ.get('SES', 'tr-TR-EmelNeural')
HIZ = os.environ.get('HIZ', '+10%')
W, H, FPS = 1080, 1920, 30
TEKRAR_GUN = 120          # aynı ürün en erken kaç gün sonra tekrar videoya girer
GECMIS = os.path.join(KOK, 'gecmis.json')
UA = {'User-Agent': 'Mozilla/5.0 (AvmatikShorts; +https://www.avmatik.com)'}

FONT_B = os.path.join(KOK, 'fonts', 'Poppins-Bold.ttf')
FONT_S = os.path.join(KOK, 'fonts', 'Poppins-SemiBold.ttf')
TURUNCU = (255, 138, 0)
MAVI = (0, 120, 215)


def ffmpeg_yolu():
    if os.environ.get('FFMPEG'):
        return os.environ['FFMPEG']
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


FF = ffmpeg_yolu()


def indir(url, zaman=60):
    istek = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(istek, timeout=zaman) as r:
        return r.read()


# ---------------------------------------------------------------- veri
def etiket(blok, ad):
    m = re.search(r'<' + ad + r'>\s*(?:<!\[CDATA\[)?([\s\S]*?)(?:\]\]>)?\s*</' + ad + '>', blok)
    return html.unescape(m.group(1).strip()) if m else ''


def feed_oku():
    xml = indir(FEED, 120).decode('utf-8', 'replace')
    liste, gorulen = [], set()
    for b in re.findall(r'<item>([\s\S]*?)</item>', xml):
        i = etiket(b, 'g:id')
        if not i or i in gorulen:
            continue
        gorulen.add(i)
        st = etiket(b, 'g:availability').lower().replace(' ', '_')
        liste.append({
            'id': i, 'ad': etiket(b, 'title'), 'link': etiket(b, 'link'),
            'stokta': st in ('in_stock', 'limited_availability'),
            'gorsel': etiket(b, 'g:image_link'),
            'kategori': etiket(b, 'g:custom_label_0'),
            'marka': etiket(b, 'g:brand'),
            'kod': etiket(b, 'g:mpn'),
        })
    if len(liste) < 100:
        raise SystemExit('Feed eksik geldi (%d ürün), video üretilmedi' % len(liste))
    return liste


def gtin_gecerli(k):
    if not re.fullmatch(r'\d{8}|\d{12,14}', k or ''):
        return False
    d = [int(c) for c in k]
    toplam = sum(x * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d[:-1])))
    return (10 - toplam % 10) % 10 == d[-1]


def html_metin(s):
    s = re.sub(r'<br\s*/?>|</p>|</li>|</h\d>|</div>', '\n', s or '', flags=re.I)
    s = html.unescape(re.sub(r'<[^>]+>', ' ', s)).replace('\xa0', ' ')
    return re.sub(r'[ \t]+', ' ', s)


def urun5():
    """SoftTr id=5 feed'i: stok kodu -> {barkod (yalnız geçerli), açıklama metni, ek resimler}. Alınamazsa boş."""
    xml = None
    for _ in range(2):
        try:
            xml = indir('https://www.avmatik.com/xmlexport/export.php?id=5', 300).decode('utf-8', 'replace')
            break
        except Exception as e:
            print('  id=5 feed alınamadı:', e)
    if not xml:
        return {}
    out = {}
    for b in re.findall(r'<Urun>([\s\S]*?)</Urun>', xml):
        kod = etiket(b, 'Kod')
        if not kod:
            continue
        bar = etiket(b, 'Barkod')
        out[kod] = {'barkod': bar if gtin_gecerli(bar) else '',
                    'aciklama': html_metin(etiket(b, 'Aciklama')),
                    'resimler': [r for r in (etiket(b, 'Resim%d' % i) for i in range(1, 6)) if r.startswith('http')]}
    print('  id=5 ürün bilgisi:', len(out))
    return out


def hizli_bakis(link):
    try:
        h = indir(link).decode('utf-8', 'replace')
    except Exception:
        return []
    m = re.search(r'class="avm-hizli"[\s\S]*?<ul[^>]*>([\s\S]*?)</ul>', h)
    if not m:
        return []
    out = []
    for li in re.findall(r'<li>([\s\S]*?)</li>', m.group(1)):
        t = html.unescape(re.sub(r'<[^>]+>', '', li)).replace('\xa0', ' ').strip()
        if t:
            out.append(t)
    return out[:4]


def gorsel_ac(url):
    try:
        im = Image.open(io.BytesIO(indir(url))).convert('RGB')
    except Exception:
        return None
    return im if min(im.size) >= 350 else None


def urun_sec(adet, d5=None, gun=None):
    d5 = d5 or {}
    gun = gun or dt.date.today().isoformat()
    gecmis = json.load(open(GECMIS, encoding='utf-8')) if os.path.exists(GECMIS) else {}
    sinir = (dt.date.fromisoformat(gun) - dt.timedelta(days=TEKRAR_GUN)).isoformat()
    feed = feed_oku()
    tum = [u for u in feed if u['stokta'] and u['link'] and u['gorsel']
           and gecmis.get(u['id'], '0000') < sinir]
    random.seed(gun)                                  # ileri tarihli üretimde de her gün farklı ürünler
    random.shuffle(tum)
    kume = {'Akvaryum': [u for u in tum if u['kategori'].startswith('Akvaryum')],
            'Balık Avı': [u for u in tum if u['kategori'].startswith('Balık Avı')]}   # Kuş vb. paylaşılmaz
    katlar = ['Akvaryum', 'Balık Avı']
    if dt.date.fromisoformat(gun).toordinal() % 2:    # günde tek video: kategori gün aşırı değişir
        katlar.reverse()
    secilen, sira = [], katlar * adet
    for kat in sira:
        if len(secilen) >= adet:
            break
        while kume[kat]:
            u = kume[kat].pop()
            maddeler = hizli_bakis(u['link'])
            if len(maddeler) < 2 and u['kategori'].startswith('Balık Avı > Suni Yemler'):
                # suni yemlerde Hızlı Bakış yoksa: açıklamadaki teknik bilgiler + av türleri
                ack = d5.get(u.get('kod', ''), {}).get('aciklama', '')
                maddeler = zengin.suni_yem_ozellik(u, ack)
                tur = zengin.av_bilgisi(u, ack)
                if len(maddeler) + bool(tur[0]) + bool(tur[1]) < 2:
                    continue
            elif len(maddeler) < 2:
                continue
            im = gorsel_ac(u['gorsel'])
            if im is None:
                continue
            u['maddeler'], u['im'] = maddeler, im
            secilen.append(u)
            break
    return secilen, gecmis, feed


def ayni_resim(a, b):
    """İki görsel neredeyse aynı mı (ana resim ek resimlerde tekrar edebiliyor)."""
    x, y = a.convert('L').resize((16, 16)), b.convert('L').resize((16, 16))
    return sum(abs(p - q) for p, q in zip(x.getdata(), y.getdata())) / 256 < 6


def ek_resimler(u, urls):
    out = []
    for url in urls:
        if len(out) >= 3:
            break
        if url == u['gorsel']:
            continue
        im = gorsel_ac(url)
        if im is None or ayni_resim(im, u['im']) or any(ayni_resim(im, o) for o in out):
            continue
        out.append(im)
    return out


# ---------------------------------------------------------------- seslendirme
BIRIM = [
    (r'(\d)\s*(?:L|lt|Lt)\s*/\s*(?:H|h|saat)\b', r'\1 litre saat'),
    (r'(\d)\s*(?:L|lt|Lt)\s*/\s*(?:d|dk|Dk|dak)\b\.?', r'\1 litre dakika'),
    (r'(\d)\s*W\b', r'\1 vat'),
    (r'(\d)\s*mm\b', r'\1 milimetre'),
    (r'(\d)\s*cm\b', r'\1 santim'),
    (r'(\d)\s*(?:Mt|mt|m)\b\.?', r'\1 metre'),
    (r'(\d)\s*kg\b', r'\1 kilo'),
    (r'(\d)\s*(?:gr|g)\b\.?', r'\1 gram'),
    (r'(\d)\s*ml\b', r'\1 mililitre'),
    (r'(\d)\s*(?:Lt|lt|L)\b\.?', r'\1 litre'),
    (r'(\d)\s*lb\b', r'\1 libre'),
    (r'(\d)\s*[’\']', r'\1 fit'),
    (r'(\d)\s*[xX×]\s*(\d)', r'\1 çarpı \2'),
    (r'(\d)\s*[-–]\s*(\d)', r'\1 ile \2'),
    (r'\s*&\s*', ' ve '),
    (r'[/|•✅🐠🎣]', ' '),
]


def konus_metni(t):
    # çok sayılı teknik satırlar (ör. "Kapasite: 0,20/230 – 0,25/150 mm") seslendirmede kısaltılır; ekranda tam görünür
    if len(re.findall(r'\d+(?:[.,]\d+)?', t)) > 3:
        return ''
    t = re.sub(r'(\d)\s*\+\s*(\d)', r'\1 artı \2', t)
    t = re.sub(r'\bBB\b', 'bilya', t)
    t = re.sub(r'(\d)[.,](\d)\s*:\s*1\b', r'\1 virgül \2 e bir', t)
    t = t.replace('+', ' ve ')
    for a, b in BIRIM:
        t = re.sub(a, b, t)
    return re.sub(r'\s+', ' ', t).strip(' .') + '.'


SLOGAN = 'Avmatik, avcılıktan daha fazlası!'
GONDERIM = 'Stoktan aynı gün gönderim'          # kullanıcı bilgisi (2026-12-13); videodaki ürünler hep stokta seçilir
# Fiyat iddiası yalnızca mağazada gerçekten karşılığı varsa: workflow'da FIYAT_SATIRI ile açılır (boşsa kullanılmaz)
FIYAT_SATIRI = os.environ.get('FIYAT_SATIRI', '').strip()
TAKIP = 'Kampanya ve indirimlerden haberdar olmak için bizi takip edin'
TAKIP_ARALIK = 12                                 # kullanıcı isteği: 10-15 videoda bir
KAPANIS = ['Detaylar ve sipariş için avmatik nokta com.',
           'Tüm detaylar avmatik nokta com\'da.',
           'İncelemek ve sipariş vermek için avmatik nokta com.']


def kisa_ad(ad):
    """Ürün adının teknik değerlerden önceki kısmı (seslendirmede akıcılık için)."""
    w, out = ad.split(), []
    for i, k in enumerate(w):
        if i >= 2 and re.match(r'^\d', k):
            break
        out.append(k)
    return ' '.join(out[:7])


def kucuk_bas(t):
    if not t or t[0].isdigit():
        return t
    return {'I': 'ı', 'İ': 'i'}.get(t[0], t[0].lower()) + t[1:]


def konus_ozel(x):
    """Kategoriye özel ek maddeleri doğal cümleye çevirir (ekranda kısa, seste akıcı)."""
    m = re.match(r'(Deniz|Tatlı su): (.+)$', x)
    if m:
        adlar = [a.strip().lower() for a in m.group(2).split(',')]
        yer = 'Denizde' if m.group(1) == 'Deniz' else 'Tatlı suda'
        return yer + ' ' + zengin.liste_metni(adlar) + ' avında kullanılabilir'
    if x.endswith(' seçenekleri'):
        return x.replace(' (açık)', '').replace(' seçenekleri', ' seçenekleriyle satın alabilirsiniz')
    m = re.match(r'(\d+)–(\d+) litre akvaryumlar için$', x)
    if m:
        return '%s ile %s litre arası akvaryumlar için uygundur' % m.groups()
    if re.search(r'(litreye kadar|cm) akvaryumlar için$', x):
        return x.replace('–', ' ile ') + ' uygundur'
    if x.endswith(' için') and not re.search(r'\d', x):
        return x + ' uygundur'
    return x


def senaryo(u):
    """Tek parça, akıcı anlatım metni ve her bölümün metindeki başlangıç konumu."""
    rnd = random.Random(u['id'])
    akv = u['kategori'].startswith('Akvaryum')
    ad = konus_metni(kisa_ad(u['ad'])) or kisa_ad(u['ad']) + '.'
    parcalar = [('Günün ürünü: ' + ad, 'baslik')]   # doğrudan ürünle başlar (kalıp giriş cümlesi yok)
    m = [konus_metni(konus_ozel(x)) for x in u['maddeler']]
    dolu = [i for i, x in enumerate(m) if x]
    for i, x in enumerate(m):
        if not x:
            parcalar.append(('', 'madde'))
            continue
        if len(dolu) > 2 and i == dolu[-1]:
            x = 'Üstelik ' + kucuk_bas(x)
        parcalar.append((x, 'madde'))
    son = [rnd.choice(KAPANIS), GONDERIM + '.']
    if FIYAT_SATIRI:
        son.append(FIYAT_SATIRI.rstrip('.') + '.')
    if u.get('takip'):                              # yalnızca her TAKIP_ARALIK videoda bir
        son.append(TAKIP + '.')
    parcalar.append((' '.join(son + [SLOGAN]), 'kapanis'))
    metin, konum = '', []
    for p, tur in parcalar:
        konum.append(len(metin))
        if p:
            metin += p + ' '
    return metin.strip(), konum


async def _tts_akis(metin, mp3):
    import edge_tts
    c = edge_tts.Communicate(metin, SES, rate=HIZ, boundary='WordBoundary')
    kelimeler = []
    with open(mp3, 'wb') as f:
        async for ch in c.stream():
            if ch['type'] == 'audio':
                f.write(ch['data'])
            elif ch['type'] == 'WordBoundary':
                kelimeler.append((ch['offset'] / 1e7, ch['text']))
    return kelimeler


def seslendir(metin, konum, wav):
    """Metni tek seferde seslendirir. (süre, bölüm başlangıç saniyeleri) ya da hata olursa None."""
    for _ in range(3):
        try:
            kelimeler = asyncio.run(_tts_akis(metin, wav + '.mp3'))
            subprocess.run([FF, '-y', '-loglevel', 'error', '-i', wav + '.mp3', '-ar', '24000', '-ac', '1', wav], check=True)
            with wave.open(wav) as w:
                sure = w.getnframes() / w.getframerate()
            # kelime zamanlarını metindeki konumlara eşle
            zaman, imlec = [], 0
            for t, k in kelimeler:
                j = metin.find(k, imlec)
                if j >= 0:
                    zaman.append((j, t)); imlec = j + len(k)
            baslar = []
            for b in konum:
                aday = [t for j, t in zaman if j >= b]
                baslar.append(aday[0] if aday else (baslar[-1] + 2 if baslar else 0))
            baslar[0] = 0.0
            return sure, baslar
        except Exception as e:
            print('  ses hatası:', e)
    return None


def muzik(sure, sr=24000):
    """Telifsiz, kod ile üretilen hafif ve neşeli fon müziği (pad + arpej + yumuşak vuruş)."""
    bpm, n = 104.0, int(sure * sr)
    vurus = 60.0 / bpm
    akorlar = [(261.63, 329.63, 392.00), (196.00, 246.94, 293.66), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63)]
    out = [0.0] * n
    tau = 2 * math.pi
    for i in range(n):
        t = i / sr
        olcu = int(t / (vurus * 4)) % 4
        a = akorlar[olcu]
        # pad
        v = sum(math.sin(tau * f * 0.5 * t) for f in a) * 0.035
        # arpej (sekizlik notalar)
        sekiz = t / (vurus / 2)
        nota = a[int(sekiz) % 3] * (2 if int(sekiz) % 6 >= 3 else 1)
        dt = (sekiz - int(sekiz)) * vurus / 2
        v += (math.sin(tau * nota * t) + 0.25 * math.sin(tau * nota * 2 * t)) * 0.07 * math.exp(-dt * 9)
        # yumuşak vuruş (1. ve 3. vuruş)
        dv = (t % (vurus * 2))
        if dv < 0.15:
            v += math.sin(tau * (110 - 300 * dv) * dv) * 0.18 * math.exp(-dv * 25)
        out[i] = v
    gir, cik = int(0.6 * sr), int(1.2 * sr)
    for i in range(min(gir, n)):
        out[i] *= i / gir
    for i in range(min(cik, n)):
        out[n - 1 - i] *= i / cik
    return out


def ses_izi(ses_wav, sure, yol, sesli):
    """Konuşma + fon müziğini karıştırıp yol'a yazar (24 kHz mono)."""
    sr = 24000
    n = int(sure * sr)
    fon = muzik(sure, sr)
    konusma = [0.0] * n
    if sesli:
        with wave.open(ses_wav) as w:
            ham = w.readframes(w.getnframes())
        arr = array.array('h', ham)
        bas = int(0.25 * sr)
        for i, s in enumerate(arr):
            if bas + i < n:
                konusma[bas + i] = s / 32768.0
    fon_seviye = 0.55 if sesli else 1.0
    with wave.open(yol, 'wb') as c:
        c.setnchannels(1); c.setsampwidth(2); c.setframerate(sr)
        c.writeframes(array.array('h', (max(-32767, min(32767, int((konusma[i] + fon[i] * fon_seviye) * 30000)))
                                        for i in range(n))).tobytes())


# ---------------------------------------------------------------- görsel
def font(yol, boy):
    return ImageFont.truetype(yol, boy)


def sar(ciz, metin, fnt, genislik, en_fazla):
    kelimeler, satirlar, s = metin.split(), [], ''
    for k in kelimeler:
        dene = (s + ' ' + k).strip()
        if ciz.textlength(dene, font=fnt) <= genislik:
            s = dene
        else:
            if s:
                satirlar.append(s)
            s = k
    if s:
        satirlar.append(s)
    if len(satirlar) > en_fazla:
        satirlar = satirlar[:en_fazla]
        satirlar[-1] = satirlar[-1].rstrip('.,') + '…'
    return satirlar


def logo_yukle(en):
    lg = Image.open(os.path.join(KOK, 'logo.webp')).convert('RGBA')
    return lg.resize((en, int(lg.height * en / lg.width)), Image.LANCZOS)


def arka_plan(im):
    oran = max(W / im.width, H / im.height)
    bg = im.resize((int(im.width * oran) + 1, int(im.height * oran) + 1), Image.LANCZOS)
    x, y = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((x, y, x + W, y + H)).filter(ImageFilter.GaussianBlur(45))
    bg = ImageEnhance.Brightness(bg).enhance(0.42)
    # alttan koyulaşan geçiş (yazılar okunaklı olsun)
    gec = Image.new('L', (1, H))
    for j in range(H):
        gec.putpixel((0, j), int(max(0, (j - H * 0.45) / (H * 0.55)) * 170))
    siyah = Image.new('RGB', (W, H), (8, 14, 24))
    return Image.composite(siyah, bg, gec.resize((W, H)))


def kart(im, boy):
    """Ürün fotoğrafını beyaz, yuvarlak köşeli karta yerleştirir."""
    k = Image.new('RGBA', (boy, boy), (255, 255, 255, 255))
    ic = boy - 50
    oran = min(ic / im.width, ic / im.height)
    p = im.resize((max(1, int(im.width * oran)), max(1, int(im.height * oran))), Image.LANCZOS)
    k.paste(p, ((boy - p.width) // 2, (boy - p.height) // 2))
    maske = Image.new('L', (boy, boy), 0)
    ImageDraw.Draw(maske).rounded_rectangle((0, 0, boy - 1, boy - 1), 44, fill=255)
    k.putalpha(maske)
    return k


def madde_gorseli(metin):
    fnt = font(FONT_S, 44)
    tmp = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    satir = sar(tmp, metin, fnt, 780, 2)
    yuk = 30 + 58 * len(satir)
    g = Image.new('RGBA', (900, yuk), (0, 0, 0, 0))
    c = ImageDraw.Draw(g)
    c.rounded_rectangle((0, 0, 899, yuk - 1), 26, fill=(255, 255, 255, 34))
    c.ellipse((22, 24, 72, 74), fill=TURUNCU)
    c.line((34, 50, 44, 61, 61, 38), fill='white', width=7, joint='curve')
    for i, s in enumerate(satir):
        c.text((96, 14 + 58 * i), s, font=fnt, fill='white')
    return g


def kapanis_karti(akvaryum):
    g = Image.new('RGBA', (W, H), (6, 12, 22, 250))
    c = ImageDraw.Draw(g)
    lg = logo_yukle(760)
    beyaz = Image.new('RGBA', (860, lg.height + 80), (255, 255, 255, 255))
    m = Image.new('L', beyaz.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, beyaz.width - 1, beyaz.height - 1), 40, fill=255)
    beyaz.putalpha(m)
    beyaz.alpha_composite(lg, (50, 40))
    g.alpha_composite(beyaz, ((W - beyaz.width) // 2, 470))
    y = 470 + beyaz.height + 80
    for metin, fnt, renk in [
        ('avmatik.com', font(FONT_B, 96), TURUNCU),
        ('Avcılıktan daha fazlası', font(FONT_B, 58), 'white'),
        ('Akvaryum ve balıkçılık malzemeleri' if akvaryum else 'Balıkçılık ve akvaryum malzemeleri', font(FONT_S, 40), (200, 210, 225)),
    ]:
        en = c.textlength(metin, font=fnt)
        c.text(((W - en) / 2, y), metin, font=fnt, fill=renk)
        y += fnt.size + 40
    # gönderim etiketi
    fnt = font(FONT_B, 44)
    en = c.textlength(GONDERIM, font=fnt)
    x0 = (W - en - 90) / 2
    c.rounded_rectangle((x0, y + 10, x0 + en + 90, y + 100), 45, fill=(22, 163, 74))
    c.text((x0 + 45, y + 27), GONDERIM, font=fnt, fill='white')
    y += 110
    # abone ol düğmesi
    fnt = font(FONT_B, 50)
    yazi = 'ABONE OL'
    en = c.textlength(yazi, font=fnt)
    x0 = (W - en - 120) / 2
    c.rounded_rectangle((x0, y + 30, x0 + en + 120, y + 140), 55, fill=(230, 33, 23))
    c.text((x0 + 60, y + 52), yazi, font=fnt, fill='white')
    return g


def video_uret(u, klasor, sira):
    akvaryum = u['kategori'].startswith('Akvaryum')
    metin, konum = senaryo(u)
    print('    anlatım:', metin)
    konusma_wav = os.path.join(klasor, 'tmp_%d_konusma.wav' % sira)
    sonuc = seslendir(metin, konum, konusma_wav)
    sesli = sonuc is not None
    if sesli:
        sure, baslar = sonuc
        baslar = [b + 0.25 for b in baslar]          # konuşma 0,25 sn gecikmeli başlar
        toplam = min(sure + 0.25 + 1.0, 59)
    else:
        baslar, t = [], 0.3
        for d in [2.6] + [3.2] * len(u['maddeler']) + [3.0]:
            baslar.append(t); t += d
        toplam = t + 0.6
    ses_yol = os.path.join(klasor, 'tmp_%d_ses.wav' % sira)
    ses_izi(konusma_wav, toplam, ses_yol, sesli)
    ses_dosyalari = [konusma_wav]

    kare_al = kare_uretici(u, baslar, toplam, akvaryum)
    out = os.path.join(klasor, '%d.mp4' % sira)
    komut = [FF, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H),
             '-r', str(FPS), '-i', '-', '-i', ses_yol, '-c:v', 'libx264', '-preset', 'medium', '-crf', '24',
             '-pix_fmt', 'yuv420p', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', '48000',
             '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', out]
    p = subprocess.Popen(komut, stdin=subprocess.PIPE)
    for f in range(int(toplam * FPS)):
        p.stdin.write(kare_al(f / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError('ffmpeg hata verdi')
    for yol in ses_dosyalari + [ses_yol]:
        for y in (yol, (yol or '') + '.mp3'):
            if y and os.path.exists(y):
                os.remove(y)
    return out, round(toplam, 1), sesli


def kare_uretici(u, baslar, toplam, akvaryum):
    """t (saniye) -> o andaki kare (RGB Image) döndüren fonksiyon."""
    taban = arka_plan(u['im']).convert('RGBA')
    c = ImageDraw.Draw(taban)
    lg = logo_yukle(330)
    rozet = Image.new('RGBA', (lg.width + 50, lg.height + 30), (255, 255, 255, 240))
    m = Image.new('L', rozet.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, rozet.width - 1, rozet.height - 1), 24, fill=255)
    rozet.putalpha(m)
    rozet.alpha_composite(lg, (25, 15))
    taban.alpha_composite(rozet, ((W - rozet.width) // 2, 60))
    fb = font(FONT_B, 58)
    satir = sar(c, u['ad'], fb, 960, 3)
    ty = 1055
    for s in satir:
        en = c.textlength(s, font=fb)
        c.text(((W - en) / 2, ty), s, font=fb, fill='white', stroke_width=2, stroke_fill=(0, 0, 0))
        ty += 72
    taban = taban.convert('RGB')

    kartlar = [kart(im, 780) for im in [u['im']] + list(u.get('ekler') or [])]
    dilim = max(1.0, baslar[-1] / len(kartlar))           # resimler kapanış kartına kadar eşit sürelerle döner
    maddeler = [madde_gorseli(x) for x in u['maddeler']]
    my, konum = ty + 30, []
    for g in maddeler:
        konum.append(my); my += g.height + 18
    kapanis = kapanis_karti(akvaryum)
    kapanis_bas = baslar[-1]
    # "GÜNÜN ÜRÜNÜ" etiketi (ürün kartının üst kenarında)
    fg = font(FONT_B, 40)
    en = int(ImageDraw.Draw(Image.new('RGB', (1, 1))).textlength('GÜNÜN ÜRÜNÜ', font=fg))
    rozet_gun = Image.new('RGBA', (en + 70, 66), (0, 0, 0, 0))
    rc = ImageDraw.Draw(rozet_gun)
    rc.rounded_rectangle((0, 0, en + 69, 65), 33, fill=TURUNCU)
    rc.text((35, 8), 'GÜNÜN ÜRÜNÜ', font=fg, fill='white')

    def kare_al(t):
        kare = taban.copy()
        sira = min(int(t / dilim), len(kartlar) - 1)
        yerel = t - sira * dilim
        z = 1 + 0.06 * min(1.0, yerel / dilim)             # her resimde yavaş yakınlaşma
        boy = int(780 * z)
        kk = kartlar[sira].resize((boy, boy), Image.BILINEAR)
        if sira > 0 and yerel < 0.4:                       # önceki resimden yumuşak geçiş
            onceki = kartlar[sira - 1].resize((boy, boy), Image.BILINEAR)
            kk = Image.blend(onceki, kk, yerel / 0.4)
        kare.paste(kk, ((W - boy) // 2, 635 - boy // 2), kk)
        kare.paste(rozet_gun, ((W - rozet_gun.width) // 2, 205), rozet_gun)
        for i, g in enumerate(maddeler):
            bas = baslar[i + 1]
            if t < bas:
                continue
            a = min(1.0, (t - bas) / 0.35)
            gg = g if a >= 1 else Image.blend(Image.new('RGBA', g.size, (0, 0, 0, 0)), g, a)
            kare.paste(gg, (90, konum[i] + int(30 * (1 - a))), gg)
        if t >= kapanis_bas:
            a = min(1.0, (t - kapanis_bas) / 0.4)
            kk = kapanis if a >= 1 else Image.blend(Image.new('RGBA', kapanis.size, (0, 0, 0, 0)), kapanis, a)
            kare.paste(kk, (0, 0), kk)
        return kare

    return kare_al


# ---------------------------------------------------------------- metinler
def kucuk(m):
    """Türkçe küçük harf: İ→i, I→ı (Python'un lower() 'İ'yi 'i̇' yapıyor, eşleşmeler kaçıyordu)."""
    return m.replace('İ', 'i').replace('I', 'ı').lower()


# Alt kategori → özel etiketler (ilk eşleşen kural kazanır). Kod.gs'deki KAT_ETIKET ile aynı tablo.
AKV_ETIKET = [
    (r'filtre malzeme', ['#akvaryumfiltresi', '#filtremalzemesi']),
    (r'filtre', ['#akvaryumfiltresi', '#akvaryumekipmanları']),
    (r'yemleme', ['#otomatikyemlik', '#akvaryumekipmanları']),
    (r'yem', ['#balıkyemi', '#akvaryumbalıkları']),
    (r'co2', ['#bitkiliakvaryum', '#co2']),
    (r'bitki|toprak|kum|çakıl|kaya', ['#bitkiliakvaryum', '#aquascape']),
    (r'devirdaim|sirkülasyon', ['#akvaryumpompası', '#akvaryumekipmanları']),
    (r'hava|kompres', ['#havamotoru', '#akvaryumekipmanları']),
    (r'ısıtıcı', ['#akvaryumısıtıcı', '#akvaryumekipmanları']),
    (r'test|ph ', ['#sutesti', '#akvaryumbakımı']),
    (r'sağlık|bakım|bakteri|düzenleyici', ['#akvaryumbakımı', '#akvaryumbalıkları']),
    (r'akvaryumlar', ['#akvaryumseti', '#akvaryumbalıkları']),
    (r'', ['#akvaryumekipmanları', '#akvaryumbakımı']),
]
AV_ETIKET = [
    (r'lrf', ['#lrf', '#spinfishing']),
    (r'surf', ['#surfcasting', '#surf']),
    (r'sazan|boilie', ['#sazanavı', '#carpfishing']),
    (r'jig', ['#jigging', '#lrf']),
    (r'makine', ['#oltamakinesi', '#balıkçılık']),
    (r'kamış', ['#oltakamışı', '#balıkçılık']),
    (r'suni yem', ['#suniyem', '#spinfishing']),
    (r'örgü', ['#örgüip', '#misina']),
    (r'misina|çelik tel', ['#misina', '#oltatakımı']),
    (r'iğne', ['#oltaiğnesi', '#oltatakımı']),
    (r'şamandıra|fosfor|stopper', ['#şamandıra', '#oltatakımı']),
    (r'çapari|köstek|takım', ['#çapari', '#oltatakımı']),
    (r'fırdöndü|halka|klips|kurşun', ['#oltatakımı', '#balıkçılık']),
    (r'', ['#balıkçılık', '#oltatakımı']),
]


def ana_kategori(u):
    """'Akvaryum' / 'Balık Avı' / None (iki ana kategori dışındakiler paylaşılmaz)."""
    k = u['kategori']
    return 'Akvaryum' if k.startswith('Akvaryum') else 'Balık Avı' if k.startswith('Balık Avı') else None


def ozel_etiketler(u):
    k = kucuk(u['kategori'])
    tablo = AKV_ETIKET if ana_kategori(u) == 'Akvaryum' else AV_ETIKET
    return next(e for d, e in tablo if re.search(d, k))


def etiketler(u):
    """6 etiket: #shorts #avmatik + alt kategoriye özel 2 + ana kategorinin 2 genel etiketi."""
    genel = ['#akvaryum', '#aquarium'] if ana_kategori(u) == 'Akvaryum' else ['#balıkavı', '#fishing']
    e = ['#shorts', '#avmatik']
    for t in ozel_etiketler(u) + genel:
        if t not in e:
            e.append(t)
    return e[:6]


SORULAR = {
    'filtre': ['Akvaryumunuzda iç filtre mi dış filtre mi kullanıyorsunuz?', 'Filtre süngerini ne sıklıkla yıkıyorsunuz?', 'Kaç litrelik akvaryumunuz var? Yorumlara yazın.'],
    'yem': ['Balıklarınızı günde kaç kez besliyorsunuz?', 'Balıklarınızın en sevdiği yem hangisi?', 'Pul yem mi granül yem mi? Tercihinizi yazın.'],
    'bitki|toprak|kum|çakıl|kaya|co2': ['Bitkili akvaryumunuz var mı?', 'Akvaryumunuzda en sevdiğiniz bitki hangisi?', 'Kum mu bitki toprağı mı? Siz hangisini kullanıyorsunuz?'],
    'test|bakım|bakteri|sağlık|düzenleyici': ['Su değişimini ne sıklıkla yapıyorsunuz?', 'Su değerlerinizi düzenli ölçüyor musunuz?', 'Akvaryum bakımında en çok neyde zorlanıyorsunuz?'],
    'akvaryum': ['Akvaryumunuzda hangi balıklar var? Yorumlara yazın.', 'Kaç litrelik akvaryumunuz var?', 'Akvaryuma ilk ne zaman başladınız?'],
    'surf': ['Surfte kaç gram kurşunla atış yapıyorsunuz?', 'Surf için en sevdiğiniz sahil hangisi? (Şehir yeter 😉)', 'Surfte en çok hangi balığı avlıyorsunuz?'],
    'makine': ['Spinde hangi makine boyunu tercih ediyorsunuz?', 'Makinenizin bakımını ne sıklıkla yapıyorsunuz?', 'Ön fren mi arka fren mi? Tercihinizi yazın.'],
    'kamış': ['Kamış seçerken neye dikkat ediyorsunuz?', 'Kıyıdan mı tekneden mi avlanıyorsunuz?', 'En sevdiğiniz av noktası neresi? (Şehir yeter 😉)'],
    'suni yem': ['LRF’de en çok hangi rengi kullanıyorsunuz?', 'Son avınızı hangi suni yemle aldınız?', 'Levrek için favori sahteniz hangisi?'],
    'misina|çelik tel': ['Spinde örgü ip mi misina mı?', 'Köstekte kaç numara misina kullanıyorsunuz?', 'İpinizi ne sıklıkla yeniliyorsunuz?'],
    'av': ['Bu sezon en çok hangi balığı avladınız?', 'Kıyıdan mı tekneden mi avlanıyorsunuz?', 'Av çantanızda olmazsa olmaz ne var?'],
}


def soru(u):
    """Yorum çağrısı: kategoriye göre soru, ürün adına göre sabit seçim."""
    k, akv = kucuk(u['kategori']), ana_kategori(u) == 'Akvaryum'
    anahtarlar = ['filtre', 'yem', 'bitki|toprak|kum|çakıl|kaya|co2', 'test|bakım|bakteri|sağlık|düzenleyici', 'akvaryum'] if akv else \
        ['surf', 'makine', 'kamış', 'suni yem', 'misina|çelik tel', 'av']
    havuz = next(SORULAR[a] for a in anahtarlar if a in ('akvaryum', 'av') or re.search(a, k))
    h = 0
    for c in u['ad']:
        h = (h * 31 + ord(c)) % 100000
    return havuz[h % len(havuz)]


def youtube_metni(u):
    link = u['link'] + ('&' if '?' in u['link'] else '?') + 'utm_source=youtube&utm_medium=shorts&utm_campaign=gunluk_shorts'
    akvaryum = u['kategori'].startswith('Akvaryum')
    baslik = u['ad'].strip()
    if len(baslik) + 9 <= 100:
        baslik += ' #shorts'
    kimlik = []
    if u.get('marka'):
        kimlik.append('Marka: ' + u['marka'])
    if u.get('kod'):
        kimlik.append('Stok kodu: ' + u['kod'])
    if u.get('barkod'):
        kimlik.append('Barkod: ' + u['barkod'])
    satir = ['🛒 Satın al / incele: ' + link, '', u['ad'], ''] + ['✅ ' + m for m in u['maddeler']] + \
        ([''] + u['bilgi'] if u.get('bilgi') else []) + \
        ([''] + [' | '.join(kimlik)] if kimlik else []) + [
        '', '🛒 Ürün sayfası: ' + link,
        '🌐 avmatik.com — ' + ('akvaryum ve balıkçılık malzemeleri' if akvaryum else 'balıkçılık ve akvaryum malzemeleri'),
        '🚚 ' + GONDERIM] + (['🏷️ ' + FIYAT_SATIRI] if FIYAT_SATIRI else []) + \
        (['🔔 ' + TAKIP + '!'] if u.get('takip') else []) + [
        '💬 ' + soru(u),
        '✨ ' + SLOGAN,
        '📸 Instagram: https://www.instagram.com/avmatik/',
        '', ' '.join(etiketler(u))]
    kelimeler = ['avmatik', 'akvaryum' if akvaryum else 'balık avı']
    kelimeler += [p.strip() for p in u['kategori'].split('>') if p.strip()]
    kelimeler.append(u['ad'][:60])
    for k in (u.get('kod'), u.get('barkod'), (u.get('marka', '') + ' ' + u.get('kod', '')).strip()):
        if k and k not in kelimeler:
            kelimeler.append(k)
    return baslik[:100], '\n'.join(satir)[:4900], [k[:60] for k in kelimeler][:15]


# ---------------------------------------------------------------- ana akış
def main():
    adet = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    gun = os.environ.get('GUN') or dt.datetime.utcnow().strftime('%Y-%m-%d')
    klasor = os.path.join(KOK, 'cikti', gun)
    os.makedirs(klasor, exist_ok=True)
    d5 = urun5()
    secilen, gecmis, feed = urun_sec(adet, d5, gun)
    if not secilen:
        raise SystemExit('Uygun ürün bulunamadı')
    sayac = gecmis.get('_video_sayaci', 0)          # toplam üretilen video sayısı (takip cümlesi aralığı için)
    for i, u in enumerate(secilen):
        u['takip'] = (sayac + i + 1) % TAKIP_ARALIK == 0
    gecmis['_video_sayaci'] = sayac + len(secilen)
    for u in secilen:
        bilgi5 = d5.get(u.get('kod', ''), {})
        u['barkod'] = bilgi5.get('barkod', '')
        ek, u['bilgi'] = zengin.zenginlestir(u, feed, bilgi5.get('aciklama', ''))
        if ek:                                  # ekranda en fazla 4 madde: Hızlı Bakış + kategoriye özel bilgi
            u['maddeler'] = u['maddeler'][:max(2, 4 - len(ek))] + ek[:2]
        u['ekler'] = ek_resimler(u, bilgi5.get('resimler', []))
        print('    ek bilgi:', ek, '| ek resim:', len(u['ekler']))
    manifest = []
    for i, u in enumerate(secilen, 1):
        print('[%d] %s (%s)' % (i, u['ad'], u['id']))
        yol, sure, sesli = video_uret(u, klasor, i)
        baslik, aciklama, kelime = youtube_metni(u)
        manifest.append({'sira': i, 'id': u['id'], 'ad': u['ad'], 'link': u['link'], 'kategori': u['kategori'],
                         'dosya': os.path.basename(yol), 'sure': sure, 'sesli': sesli,
                         'baslik': baslik, 'aciklama': aciklama, 'etiketler': kelime})
        gecmis[u['id']] = gun
        print('    ->', yol, sure, 'sn', 'sesli' if sesli else 'SESSİZ')
    json.dump({'gun': gun, 'videolar': manifest}, open(os.path.join(klasor, 'manifest.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump(gecmis, open(GECMIS, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print('Tamam:', len(manifest), 'video ->', klasor)


if __name__ == '__main__':
    main()
