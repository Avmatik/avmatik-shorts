"""
Kategoriye göre ek bilgi (yalnızca ürünün KENDİ verisinden, tahmin yok):
- Balık yemleri : sitede stokta olan paket seçenekleri (kutu / kova / kovadan bölme) + açıklamada geçen balık türleri
- Filtre, ısıtıcı: açıklamadaki uygun akvaryum hacmi (litre ya da cm); ısıtıcıda yoksa 1 W ≈ 1 litre genel kuralı
- Suni yemler   : açıklamada geçen av türleri, DENİZ ve TATLI SU ayrı ayrı
"""
import re

# ---------------------------------------------------------------- yardımcılar
EKLER = r'(?:lar|ler|ları|leri|ların|lerin|ı|i|u|ü|a|e|ya|ye|yı|yi|nın|nin|ın|in|da|de)?'


def cumleler(t):
    return [c.strip() for c in re.split(r'(?<=[.!?])\s+|\n+', t or '') if c.strip()]


def bul(sozluk, metin, haric=()):
    """Sözlükteki adlardan metinde geçenleri, metindeki sırayla, tekrarsız döndürür."""
    k = metin.lower()
    out = []
    for anahtar, ad in sozluk:
        if ad in haric:
            continue
        m = re.search(r'(?<![\wçğıöşü])' + re.escape(anahtar) + EKLER + r'(?![\wçğıöşü-])', k)
        if m:
            out.append((m.start(), ad))
    seen, sonuc = set(), []
    for _, ad in sorted(out):
        if ad not in seen:
            seen.add(ad); sonuc.append(ad)
    return sonuc


def liste_metni(adlar):
    if len(adlar) == 1:
        return adlar[0]
    return ', '.join(adlar[:-1]) + ' ve ' + adlar[-1]


# ---------------------------------------------------------------- balık yemleri
AKV_BALIK = [
    ('lepistes', 'Lepistes'), ('guppy', 'Lepistes'), ('plati', 'Plati'), ('platy', 'Plati'),
    ('moli', 'Moli'), ('molly', 'Moli'), ('kılıç', 'Kılıç'), ('neon', 'Neon tetra'),
    ('tetra', 'Tetra'), ('zebra danio', 'Zebra danio'), ('danio', 'Danio'), ('barb', 'Barb'),
    ('beta', 'Beta'), ('betta', 'Beta'), ('gurami', 'Gurami'), ('killifish', 'Killifish'),
    ('japon balığı', 'Japon balığı'), ('japon', 'Japon balığı'), ('goldfish', 'Japon balığı'),
    ('aslanbaş', 'Aslanbaş'), ('oranda', 'Oranda'), ('ranchu', 'Ranchu'), ('teleskop', 'Teleskop'),
    ('koi', 'Koi'), ('malawi', 'Malawi cikletleri'), ('tanganyika', 'Tanganyika cikletleri'),
    ('ciklet', 'Ciklet'), ('cichlid', 'Ciklet'), ('discus', 'Discus'), ('diskus', 'Discus'),
    ('skalar', 'Skalar'), ('melek', 'Skalar'), ('oskar', 'Oskar'), ('oscar', 'Oskar'),
    ('arowana', 'Arowana'), ('flowerhorn', 'Flowerhorn'), ('pleco', 'Pleco (vatoz)'),
    ('vatoz', 'Pleco (vatoz)'), ('ankistrus', 'Ankistrus'), ('corydoras', 'Corydoras'),
    ('botia', 'Botia'), ('kaplumbağa', 'Kaplumbağa'), ('kerevit', 'Kerevit'),
    ('karides', 'Karides'), ('çöpçü', 'Çöpçü balıklar'),
]
# Yem içeriğini anlatan cümleler (balık türü sanılmasın: "karides, kril içerir" gibi)
ICERIK = re.compile(r'ham ?madde|içer|içeriğ|protein|formül|unu\b|kaynak|ekstrakt|karoten|bileşim|analiz', re.I)
UYGUN = re.compile(r'için|uygun|tercih|beslen|önerilir|idealdir|türleri|balıklar', re.I)

PAKET = {'Kutu Yemler': 'kutu', 'Kova Yemler': 'kova', 'Kovadan Bölme Yemler': 'kovadan bölme (açık)'}
DUR = {'kova', 'yem', 'yemi', 'açık', 'acik', 'kutu', 'pul', 'balık', 'balik', 'kovadan', 'bölme', 'bolme', '/'}
NORM = {'medium': 'm', 'small': 's', 'large': 'l', 'xsmall': 'xs', 'xlarge': 'xl', 'mini': 's'}
BIRIM = r'(gr|gram|g|kg|ml|l|lt|litre|adet)\.?'


def yem_anahtar(ad):
    w = ad.lower().replace('pro novo', 'pronovo').replace('-', ' ').split()
    out = []
    for i, k in enumerate(w):
        if re.fullmatch(r'\d+([.,]\d+)?', k) and i + 1 < len(w) and re.fullmatch(BIRIM, w[i + 1]):
            break
        if re.fullmatch(r'\d+([.,]\d+)?' + BIRIM, k):
            break
        if k in DUR:
            continue
        out.append(NORM.get(k, k))
    return ' '.join(out)


def paket_turu(kategori):
    son = kategori.split('>')[-1].strip()
    return PAKET.get(son)


def yem_bilgisi(u, feed, aciklama):
    ek, aciklama_satir = [], []
    anahtar = yem_anahtar(u['ad'])
    turler, bolme_gr = [], set()
    for x in feed:
        if not x['stokta'] or not x['kategori'].startswith('Akvaryum > Balık Yemleri'):
            continue
        if yem_anahtar(x['ad']) != anahtar:
            continue
        t = paket_turu(x['kategori'])
        if t and t not in turler:
            turler.append(t)
        if t and t.startswith('kovadan'):
            m = re.search(r'(\d+)\s*(?:gr|gram|g)\b', x['ad'], re.I)
            if m:
                bolme_gr.add(int(m.group(1)))
    sira = ['kutu', 'kova', 'kovadan bölme (açık)']
    turler = [t for t in sira if t in turler]
    if len(turler) >= 2:
        ek.append(liste_metni([t.capitalize() if i == 0 else t for i, t in enumerate(turler)]) + ' seçenekleri')
        aciklama_satir.append('📦 Bu yem sitemizde ' + liste_metni(turler) + ' olarak satın alınabilir.')
    elif turler:
        aciklama_satir.append('📦 Sitemizde ' + turler[0] + ' olarak satılmaktadır.')
    if bolme_gr:
        aciklama_satir.append('⚖️ Kovadan bölme gramajları: ' + ', '.join(str(g) for g in sorted(bolme_gr)) + ' gr')
    # balık türleri: yalnızca "... için uygun" türü cümlelerden, içerik cümleleri hariç
    secili = ' '.join(c for c in cumleler(aciklama) if UYGUN.search(c) and not ICERIK.search(c))
    haric = ('Tetra',) if (u.get('marka', '').lower() == 'tetra' or u['ad'].lower().startswith('tetra')) else ()
    baliklar = bul(AKV_BALIK, secili, haric)
    if 'Neon tetra' in baliklar and 'Tetra' in baliklar:
        baliklar.remove('Tetra')
    if 'Malawi cikletleri' in baliklar or 'Tanganyika cikletleri' in baliklar:
        baliklar = [b for b in baliklar if b != 'Ciklet']
    baliklar = baliklar[:5]
    zaten = bul(AKV_BALIK, ' '.join(m for m in (u.get('maddeler') or [])      # Hızlı Bakış'ta tür zaten yazılıysa tekrar etme
                                    if UYGUN.search(m) and not ICERIK.search(m)))
    if baliklar and not zaten:
        ek.append(liste_metni(baliklar[:4]) + ' için')
    if baliklar or zaten:
        aciklama_satir.append('🐟 Uygun balıklar: ' + ', '.join(zaten + [b for b in baliklar if b not in zaten]))
    return ek, aciklama_satir


# ---------------------------------------------------------------- filtre / ısıtıcı
def hacim_bilgisi(u, aciklama, maddeler):
    metin = ' '.join(maddeler) + '. ' + (aciklama or '')
    metin = metin.replace('–', '-').replace('—', '-').replace('’', "'").replace('‘', "'")
    for c in cumleler(metin):
        if 'akvaryum' not in c.lower():
            continue
        m = re.search(r'(\d{1,4})\s*-\s*(\d{1,4})\s*(?:litre|lt\.?|l)\b(?!\s*/)(?!\s*saat)', c, re.I)
        if m and int(m.group(1)) < int(m.group(2)):
            return '%s–%s litre akvaryumlar için' % (m.group(1), m.group(2)), 'açıklama'
        m = re.search(r'(\d{1,4})\s*(?:litre|lt\.?|l)\s*\'?(?:ye|ya|e|a)?\s+kadar', c, re.I) or \
            re.search(r'(\d{1,4})\s*(?:litreye|litreyekadar)\s+kadar', c, re.I)
        if m:
            return '%s litreye kadar akvaryumlar için' % m.group(1), 'açıklama'
        m = re.search(r'(\d{2,3})\s*-\s*(\d{2,3})\s*cm\.?\s+(?:uzunluğundaki\s+|boyundaki\s+)?akvaryum', c, re.I)
        if m:
            return '%s–%s cm akvaryumlar için' % (m.group(1), m.group(2)), 'açıklama'
    if 'Isıtıcı' in u['kategori']:
        m = re.search(r'(\d{2,4})\s*W\b', u['ad'])
        if m:
            return 'Yaklaşık %s litreye kadar akvaryumlar için' % m.group(1), 'kural'
    return '', ''


# ---------------------------------------------------------------- suni yemler: deniz / tatlı su
DENIZ = [
    ('levrek yavrusu', 'Levrek'), ('levrek', 'Levrek'), ('lüfer', 'Lüfer'), ('çinekop', 'Çinekop'),
    ('sarıkanat', 'Sarıkanat'), ('kofana', 'Kofana'), ('palamut', 'Palamut'), ('torik', 'Torik'),
    ('istavrit', 'İstavrit'), ('kolyoz', 'Kolyoz'), ('uskumru', 'Uskumru'), ('zargana', 'Zargana'),
    ('mezgit', 'Mezgit'), ('barakuda', 'Barakuda'), ('akya', 'Akya'), ('sinarit', 'Sinarit'),
    ('orfoz', 'Orfoz'), ('lahos', 'Lahos'), ('eşkina', 'Eşkina'), ('mırmır', 'Mırmır'),
    ('karagöz', 'Karagöz'), ('çipura', 'Çipura'), ('isparoz', 'İsparoz'), ('kalamar', 'Kalamar'),
    ('mürekkep balığı', 'Mürekkep balığı'), ('ahtapot', 'Ahtapot'), ('sübye', 'Sübye'),
    ('iskorpit', 'İskorpit'), ('kırlangıç', 'Kırlangıç'), ('mercan', 'Mercan'), ('fangri', 'Fangri'),
    ('minekop', 'Minekop'), ('trança', 'Trança'), ('kupez', 'Kupez'), ('tekir', 'Tekir'),
    ('dil balığı', 'Dil balığı'), ('lagos', 'Lahos'), ('kaya balığı', 'Kaya balığı'),
]
TATLI = [
    ('tatlı su levreği', 'Tatlı su levreği'), ('tatlısu levreği', 'Tatlı su levreği'), ('perka', 'Perka'),
    ('alabalık', 'Alabalık'), ('turna', 'Turna'), ('sudak', 'Sudak'), ('zander', 'Sudak'),
    ('sazan', 'Sazan'), ('yayın', 'Yayın'), ('kasna', 'Kasna'), ('kızılkanat', 'Kızılkanat'),
    ('akbalık', 'Akbalık'), ('karabalık', 'Karabalık'), ('siraz', 'Siraz'), ('bıyıklı balık', 'Bıyıklı balık'),
    ('tatlı su kefali', 'Tatlı su kefali'), ('inci kefali', 'İnci kefali'), ('perch', 'Tatlı su levreği'),
]
ETIKET = re.compile(r'(tatlı\s?su(?:da)?|tuzlu\s?su(?:da)?|deniz(?:de)?)\s*[:：]\s*([^:.\n]+?)(?=(?:tatlı\s?su|tuzlu\s?su|deniz)\s*[:：]|[.\n]|$)', re.I)


def av_bilgisi(u, aciklama):
    metin = (aciklama or '') + '. ' + u['ad']
    deniz, tatli = [], []
    # 1) açıklamada "Tatlı su: ...", "Tuzlu su / Deniz: ..." bölümleri varsa onlara uy
    for etk, liste in ETIKET.findall(metin):
        hedef = tatli if etk.lower().startswith('tatl') else deniz
        for parca in re.split(r',|\bve\b|/', liste):
            p = parca.strip(' .;').lower()
            if not p:
                continue
            ad = (bul(TATLI if hedef is tatli else DENIZ, p) or bul(DENIZ + TATLI, p) or
                  ([p[:1].upper() + p[1:]] if hedef is tatli and p.startswith('kefal') else []))
            for a in ad:
                if a == 'Levrek' and hedef is tatli:
                    continue
                if a not in hedef:
                    hedef.append(a)
    # 2) bölüm yoksa sözlükten sınıflandır (tatlı su levreği önce, kefal belirsiz → kullanılmaz)
    if not deniz and not tatli:
        tatli = bul(TATLI, metin)
        temiz = re.sub(r'tatlı ?su levreğ\w*', ' ', metin.lower())
        deniz = bul(DENIZ, temiz)
        kaynak = 'açıklama'
    else:
        kaynak = 'açıklama'
    # 3) hiç tür yoksa yalnızca çok net durumlar: LRF (kıyıdan hafif deniz avı), kalamar zokası
    if not deniz and not tatli:
        ad_kat = (u['ad'] + ' ' + u['kategori']).lower()
        if re.search(r'kalamar|egi\b|squid', ad_kat):
            deniz, kaynak = ['Kalamar', 'Mürekkep balığı'], 'genel'
        elif re.search(r'\blrf\b', ad_kat):
            deniz, kaynak = ['İstavrit', 'Mırmır', 'Karagöz', 'Levrek'], 'genel'
    if 'Kasna' in tatli and 'Tatlı su kefali' in tatli:          # aynı balık
        tatli.remove('Tatlı su kefali')
        tatli[tatli.index('Kasna')] = 'Kasna (tatlı su kefali)'
    return deniz[:4], tatli[:4], kaynak


def _sayi(x):
    return x.replace('.', ',')


def suni_yem_ozellik(u, aciklama):
    """Hızlı Bakış'ı olmayan suni yemler için açıklama + addan teknik maddeler (yalnızca yazanlar)."""
    t = (aciklama or '')
    ad = u['ad']

    def al(desen, metin):
        m = re.search(desen, metin, re.I)
        return m.group(1) if m else ''
    boy = al(r'uzunluk\s*[:：]?\s*(\d+(?:[.,]\d+)?)\s*(?:-\s*\d+(?:[.,]\d+)?\s*)?cm', t) or \
        al(r'(\d+(?:[.,]\d+)?)\s*cm\b', ad)
    if not boy:
        mm = al(r'(\d{2,3})\s*mm\b', ad) or al(r'uzunluk\s*[:：]?\s*(\d{2,3})\s*mm', t)
        boy = str(int(mm) / 10).rstrip('0').rstrip('.') if mm else ''
    agir = al(r'ağırlık\s*[:：]?\s*(\d+(?:[.,]\d+)?)\s*(?:gr|g)\b', t) or al(r'(\d+(?:[.,]\d+)?)\s*(?:gr|g)\b', ad)
    der = al(r'derinlik\s*[:：]?\s*(\d+(?:[.,]\d+)?)\s*m\b', t)
    adet = al(r'adet\s*[:：]?\s*(\d+)', t) or al(r'(\d+)\s*\'?\s*l[iıuü]\s*paket', ad)
    out = []
    if boy and agir:
        out.append('%s cm boy, %s gr ağırlık' % (_sayi(boy), _sayi(agir)))
    elif boy:
        out.append('%s cm boy' % _sayi(boy))
    elif agir:
        out.append('%s gr ağırlık' % _sayi(agir))
    if der:
        out.append('Çalışma derinliği %s m' % _sayi(der))
    elif re.search(r'\bsinking\b|batan|batar', t, re.I):
        out.append('Batan model')
    elif re.search(r'\bfloating\b|yüzen|su üstü|topwater', t + ' ' + ad, re.I):
        out.append('Yüzen / su üstü model')
    if adet and int(adet) > 1:
        out.append('Pakette %s adet' % adet)
    return out


def zenginlestir(u, feed, aciklama):
    """(ekran/ses için ek maddeler, açıklamaya eklenecek satırlar) döndürür."""
    kat = u['kategori']
    if kat.startswith('Akvaryum > Balık Yemleri'):
        return yem_bilgisi(u, feed, aciklama)
    if kat.startswith('Akvaryum > Filtreler') or 'Isıtıcı' in kat:
        h, kaynak = hacim_bilgisi(u, aciklama, u['maddeler'])
        if not h:
            return [], []
        zaten = any(re.search(r'\d+\s*(?:litre|lt|l)\b.*akvaryum|akvaryum.*\d+\s*(?:litre|lt)', m, re.I) for m in u['maddeler'])
        not_ = ' (genel kural: litre başına yaklaşık 1 W)' if kaynak == 'kural' else ''
        return ([] if zaten else [h]), ['📏 Uygun akvaryum hacmi: ' + h.replace(' akvaryumlar için', '') + not_]
    if kat.startswith('Balık Avı > Suni Yemler'):
        deniz, tatli, kaynak = av_bilgisi(u, aciklama)
        hb = ' '.join(u.get('maddeler') or [])
        if bul(DENIZ + TATLI, hb) and re.search(r'deniz|tatlı', hb, re.I):   # Hızlı Bakış'ta zaten ayrılmışsa ekranda tekrar etme
            ek_gizle = True
        else:
            ek_gizle = False
        ek, satir = [], []
        if deniz:
            ek.append('Deniz: ' + ', '.join(deniz))
            satir.append('🌊 Deniz avı için: ' + ', '.join(deniz))
        if tatli:
            ek.append('Tatlı su: ' + ', '.join(tatli))
            satir.append('🏞️ Tatlı su avı için: ' + ', '.join(tatli))
        if kaynak == 'genel' and satir:
            satir[-1] += ' (bu yem tipiyle yaygın avlanan türler)'
        return ([] if ek_gizle else ek), satir
    return [], []
