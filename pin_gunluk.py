"""Günde 1 Pinterest pini: ürün seçer, 1000x1500 görsel çizer, RSS akışını günceller.

Pinterest bu akışları okuyup pini kendisi yayınlar (Ayarlar > Toplu pin oluşturma > Otomatik yayınlama):
  pinterest/akvaryum.xml -> "Akvaryum Malzemeleri" panosu
  pinterest/balik.xml    -> "Balıkçılık Malzemeleri" panosu
Kategori gün aşırı değişir. Bugünün pini varsa hiçbir şey yapmaz.
Kullanım: python pin_gunluk.py            (bugün)
          python pin_gunluk.py --deneme N KLASOR   (N örnek çizer, kayıt tutmaz)
"""
import datetime as dt, email.utils, html, json, os, random, re, sys
import xml.etree.ElementTree as ET
from PIL import Image, ImageChops, ImageDraw
import render as R
import zengin

DIZIN = os.path.join(R.KOK, 'pinterest')
KAYIT = os.path.join(DIZIN, 'gecmis.json')
CDN = 'https://cdn.jsdelivr.net/gh/Avmatik/avmatik-shorts@main/pinterest/'
AKIS = {'Akvaryum': ('akvaryum.xml', 'Avmatik Akvaryum Malzemeleri'),
        'Balık Avı': ('balik.xml', 'Avmatik Balıkçılık Malzemeleri')}
AKIS_BOYU = 5            # akışta kalan son pin sayısı
TEKRAR_GUN = 180         # aynı ürün
BENZER_GUN = 45          # aynı ürünün başka rengi/boyu
HARIC_ID = {'2666', '5501', '5827', '5828', '5829', '5830', '5831'}       # adı hatalı kamış (2666), kısa tarihli ürünler
HARIC_KOD = {'710', '60478-25', 'st977'}                          # 28.12.2026'da elle paylaşılanlar
# Fotoğrafı boylar arasında ortak ama üstünde yanlış ölçü yazmayanlar (28.12.2026'da tek tek bakıldı)
ORTAK_FOTO_UYGUN = set('''
    383 2776 2778 2994 2995 2996 3102 3311 3424 3518 3639 3888 3891 3892 3893 3894 3896 3899
    3905 3907 3908 3910 3912 3913 3918 3919 3925 3969 4090 4091 4095 4321 4322 4327 4380 4526
    4528 4529 4530 4531 4532 4533 4534 4536 4537 4541 4542 4543 4544 4546 4550 4551 4553 4554
    4555 4556 4557 4561 4563 4564 4565 4568 4569 4570 4571 4573 4574 4575 4576 4577 4578 4579
    4580 4581 4582 4583 4585 4586 4587 4588 4590 4591 4592 4593 4594 4595 4596 4597 4598 4601
    4602 4603 4604 4605 4606 4607 4608 4610 4611 4612 4613 4614 4615 4616 4620 4621 4622 4623
    4624 4665 4667 4668 4669 4670 4671 4672 4673 4674 4675 4676 4677 4678 4679 4680 4681 4682
'''.split())
# misina: bobin fotoğrafında başka kalınlık yazıyor; Aqua Boutique: fotoğraftaki akvaryum başka boy
HARIC_AD = r'bıçak|çakı|zıpkın|kısa tarih|skt|misina|aqua boutique'
NAVY, BLUE, INK = (8, 45, 99), (0, 122, 204), (40, 52, 70)


def kirp(m, tol=12):
    m = m.convert('RGB')
    fark = ImageChops.difference(m, Image.new('RGB', m.size, 'white')).convert('L')
    b = fark.point(lambda v: 255 if v > tol else 0).getbbox()
    return m.crop(b) if b else m


def sigdir(d, metin, yol, boylar, genislik, en_fazla):
    """Metni kesmeden sığdıran en büyük punto: (font, satırlar) ya da None."""
    for boy in boylar:
        f = R.font(yol, boy)
        s = R.sar(d, metin, f, genislik, 99)
        if len(s) <= en_fazla and all(d.textlength(t, font=f) <= genislik for t in s):
            return f, s
    return None


def ciz(u):
    """Pin görseli; başlık ya da en az 2 madde okunur boyda sığmazsa None."""
    P = Image.new('RGB', (1000, 1500), 'white')
    d = ImageDraw.Draw(P)
    m = kirp(u['im'])
    s = min(960 / m.width, 730 / m.height, 2.2)
    m = m.resize((max(1, round(m.width * s)), max(1, round(m.height * s))), Image.LANCZOS)
    P.paste(m, ((1000 - m.width) // 2, 15 + (730 - m.height) // 2))
    d.rectangle((0, 760, 1000, 770), fill=BLUE)
    # sayı ile birimi ("5 Lt", "No: 1") aynı satırda kalsın
    ad = re.sub(r'(?<=\d) (?=(?:lt|l|litre|ml|gr|g|kg|cm|mm|m|w|adet)\b)|(?<=No:) (?=\d)', '~', u['ad'], flags=re.I)
    b = sigdir(d, ad, R.FONT_B, range(92, 63, -4), 900, 3)
    if not b:
        return None
    f, satirlar = b
    y = 790
    for t in satirlar:
        d.text((50, y), t.replace('~', ' '), font=f, fill=NAVY)
        y += round(f.size * 1.18)
    y += 22
    fm, n = R.font(R.FONT_S, 42), 0
    for t in u['maddeler']:
        s = R.sar(d, t, fm, 890, 9)
        if len(s) > 2 or y + 54 * len(s) > 1352:
            continue
        d.ellipse((54, y + 22, 72, y + 40), fill=BLUE)
        for k in s:
            d.text((92, y), k, font=fm, fill=INK)
            y += 54
        y += 14
        n += 1
    if n < 2:
        return None
    d.rectangle((0, 1370, 1000, 1500), fill=NAVY)
    d.rounded_rectangle((40, 1384, 300, 1486), 18, fill='white')
    lg = kirp(Image.open(os.path.join(R.KOK, 'logo.webp')))
    lg.thumbnail((230, 82), Image.LANCZOS)
    P.paste(lg, (170 - lg.width // 2, 1435 - lg.height // 2))
    f = R.font(R.FONT_B, 50)
    d.text((955 - d.textlength('avmatik.com', font=f), 1400), 'avmatik.com', font=f, fill='white')
    return P


def benzer(ad):
    return R.kucuk(' '.join(R.kisa_ad(ad).split()[:4]))


def govde(ad):
    """Adın boy/numara/renk kodu çıkarılmış hali: aynı ürünün boyları aynı gövdeyi verir."""
    return ' '.join(re.sub(r'\S*\d\S*|[#+/.,-]', ' ', R.kucuk(ad)).split())


def ortak_foto(u, hepsi):
    """Fotoğraf başka bir boyla/renkle ortaksa True: etiketinde başka ölçü yazıyor olabilir, pin olmaz."""
    for k in hepsi:
        if k['id'] != u['id'] and k['gorsel'] and (govde(k['ad']) == govde(u['ad']) or benzer(k['ad']) == benzer(u['ad'])):
            im = u['im'] if k['gorsel'] == u['gorsel'] else R.gorsel_ac(k['gorsel'])
            if im is not None and R.ayni_resim(kirp(im), kirp(u['im'])):
                return True
    return False


def alt_kat(u):
    return ' > '.join(p.strip() for p in u['kategori'].split('>')[:2])


def adaylar(gun, kayit, kat, hepsi):
    once = lambda n: (dt.date.fromisoformat(gun) - dt.timedelta(days=n)).isoformat()
    yakin = {benzer(k['ad']) for k in kayit.values() if k['gun'] >= once(BENZER_GUN)}
    video = json.load(open(R.GECMIS, encoding='utf-8')) if os.path.exists(R.GECMIS) else {}
    tum = [u for u in hepsi
           if u['stokta'] and u['link'].startswith('https://www.avmatik.com/') and u['gorsel']
           and R.ana_kategori(u) == kat
           and u['id'] not in HARIC_ID and u['kod'] not in HARIC_KOD
           and not re.search(HARIC_AD, R.kucuk(u['ad'])) and 'Misina' not in u['kategori']
           and kayit.get(u['id'], {'gun': ''})['gun'] < once(TEKRAR_GUN)
           and str(video.get(u['id'], '')) < once(7)          # videosu yeni çıkan ürün hemen pin olmasın
           and benzer(u['ad']) not in yakin]
    rs = random.Random('pin' + gun + kat)
    rs.shuffle(tum)
    # çok ürünlü alt kategoriler (iğne, yem) baskın çıkmasın: en uzun süredir paylaşılmayan alt kategori önce
    son = {}
    for k in kayit.values():
        son[k['kat']] = max(son.get(k['kat'], ''), k['gun'])
    altlar = {}
    for u in tum:
        altlar.setdefault(alt_kat(u), []).append(u)
    sira = sorted(altlar)
    rs.shuffle(sira)
    sira.sort(key=lambda a: son.get(a, ''))
    # her alt kategoriden 8 aday denenir, hiçbiri uymazsa sıradakine geçilir
    return [u for a in sira for u in altlar[a][:8]] + [u for a in sira for u in altlar[a][8:16]]


def sec(gun, kayit, kat, adet=1):
    out, d5, hepsi = [], None, R.feed_oku()
    for u in adaylar(gun, kayit, kat, hepsi):
        u['maddeler'] = R.hizli_bakis(u['link'])
        if len(u['maddeler']) < 2 and u['kategori'].startswith('Balık Avı > Suni Yemler'):
            d5 = R.urun5() if d5 is None else d5
            u['maddeler'] = zengin.suni_yem_ozellik(u, d5.get(u['kod'], {}).get('aciklama', ''))
        if len(u['maddeler']) < 2:
            continue
        u['im'] = R.gorsel_ac(u['gorsel'])
        if u['im'] is None or (u['id'] not in ORTAK_FOTO_UYGUN and ortak_foto(u, hepsi)):
            continue
        u['pin'] = ciz(u)
        if u['pin'] is None:
            continue
        out.append(u)
        if len(out) >= adet:
            break
    return out


def metin(u, kat):
    genel = ['#akvaryum', '#aquarium'] if kat == 'Akvaryum' else ['#balıkavı', '#oltabalıkçılığı']
    e = list(dict.fromkeys(R.ozel_etiketler(u) + genel))[:4]
    cumle = '. '.join(m.rstrip('. ') for m in u['maddeler'])
    return (u['ad'] + '. ' + cumle + '. ' + R.GONDERIM + ', avmatik.com. ' + ' '.join(e))[:490]


def oge_yaz(u, kat, dosya, boyut):
    k = html.escape
    link = u['link'] + ('&' if '?' in u['link'] else '?') + 'utm_source=pinterest&utm_medium=pin&utm_campaign=gunluk_pin'
    return ('<item><title>%s</title><link>%s</link><guid isPermaLink="false">avmatik-pin-%s</guid><pubDate>%s</pubDate>'
            '<description>%s</description><enclosure url="%s" length="%d" type="image/jpeg"/></item>') % (
        k(u['ad'][:100]), k(link), dosya[:-4], email.utils.format_datetime(dt.datetime.now(dt.timezone.utc)),
        k(metin(u, kat)), k(CDN + 'gorsel/' + dosya), boyut)


def akisa_ekle(kat, oge):
    ad, baslik = AKIS[kat]
    yol = os.path.join(DIZIN, ad)
    eski = re.findall(r'<item>[\s\S]*?</item>', open(yol, encoding='utf-8').read()) if os.path.exists(yol) else []
    x = ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>%s</title>'
         '<link>https://www.avmatik.com/</link><description>%s</description><language>tr</language>\n%s\n</channel></rss>\n'
         ) % (baslik, baslik, '\n'.join(([oge] + eski)[:AKIS_BOYU]))
    ET.fromstring(x.encode('utf-8'))         # bozuk akış asla yazılmaz
    open(yol, 'w', encoding='utf-8', newline='\n').write(x)


def main():
    gun = os.environ.get('GUN') or dt.date.today().isoformat()
    kayit = json.load(open(KAYIT, encoding='utf-8')) if os.path.exists(KAYIT) else {}
    if sys.argv[1:2] == ['--deneme']:
        for kat in AKIS:
            for i, u in enumerate(sec(gun, kayit, kat, int(sys.argv[2]))):
                u['pin'].save(os.path.join(sys.argv[3], '%s-%d.jpg' % (kat[:3], i)), quality=88)
                print(u['id'], '|', u['kategori'], '|', metin(u, kat))
        return
    if any(k['gun'] == gun for k in kayit.values()):
        print('Bugünün pini zaten var:', gun)
        return
    katlar = list(AKIS)
    if dt.date.fromisoformat(gun).toordinal() % 2 == 0:       # o günün videosundan farklı kategori
        katlar.reverse()
    for kat in katlar:
        secilen = sec(gun, kayit, kat)
        if secilen:
            break
    else:
        raise SystemExit('Uygun ürün bulunamadı')
    u = secilen[0]
    dosya = '%s-%s.jpg' % (gun, u['id'])
    yol = os.path.join(DIZIN, 'gorsel', dosya)
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    u['pin'].save(yol, quality=88, optimize=True)
    akisa_ekle(kat, oge_yaz(u, kat, dosya, os.path.getsize(yol)))
    kayit[u['id']] = {'gun': gun, 'ad': u['ad'], 'kat': alt_kat(u)}
    json.dump(kayit, open(KAYIT, 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=0, sort_keys=True)
    sinir = (dt.date.fromisoformat(gun) - dt.timedelta(days=60)).isoformat()
    for f in os.listdir(os.path.dirname(yol)):
        if f[:10] < sinir:
            os.remove(os.path.join(os.path.dirname(yol), f))
    print(gun, kat, u['id'], u['ad'])


if __name__ == '__main__':
    main()
