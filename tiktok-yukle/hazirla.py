"""
TikTok Studio web paylaşımı için günlük hazırlık (zamanlanmış Claude görevi kullanır).

  python hazirla.py                 -> bugünün ilk videosunu indirir, açıklamasını hazırlar, liste basar (günde 1 paylaşım)
  python hazirla.py tamam KIMLIK LINK  -> KIMLIK (ör. 2026-12-14/2.mp4) paylaşıldı olarak kaydedilir

Çıktı her video için: <gun>-<n>.mp4, <gun>-<n>.govde.txt (açıklama gövdesi), <gun>-<n>.etiket.txt (hashtag satırı)
Kayıt: gecmis.json  { "2026-12-14/2.mp4": {"zaman": "...", "link": "..."} }
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

KOK = os.path.dirname(os.path.abspath(__file__))
DEPO = 'https://github.com/Avmatik/avmatik-shorts/releases/download/gun-%s/%s'
GECMIS = os.path.join(KOK, 'gecmis.json')
EN_FAZLA = 1          # günde bu kadar TikTok videosu
GONDERIM = '🚚 Stoktan aynı gün gönderim'
SLOGAN = '✨ Avmatik, avcılıktan daha fazlası!'


def oku_gecmis():
    return json.load(open(GECMIS, encoding='utf-8')) if os.path.exists(GECMIS) else {}


def indir(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def tiktok_metni(aciklama):
    t = aciklama.replace('utm_source=youtube&utm_medium=shorts', 'utm_source=tiktok&utm_medium=video')
    t = re.sub(r'#shorts\b', '#keşfet', t)
    satir = [s for s in t.split('\n') if not s.startswith('🛒') and not s.startswith('📸')]
    etiket = ''
    if satir and satir[-1].startswith('#'):
        etiket = satir.pop()
    govde = '\n'.join(satir).strip()
    if 'Stoktan aynı gün' not in govde:
        govde += '\n' + GONDERIM
    if 'avcılıktan daha fazlası' not in govde:
        govde += '\n' + SLOGAN
    govde += '\n🔗 Ürün linki profilimizde'
    govde = re.sub(r'\n{3,}', '\n\n', govde)
    return govde, etiket.strip()


def hazirla():
    gecmis = oku_gecmis()
    bugun = dt.datetime.utcnow() + dt.timedelta(hours=3)
    gunler = [bugun.strftime('%Y-%m-%d')]          # önceki günlerden kalanlar eklenmez
    paylasilan = sum(1 for k in gecmis.values() if str(k.get('zaman', '')).startswith(gunler[0]))
    kalan = max(0, EN_FAZLA - paylasilan)
    liste = []
    for gun in gunler:
        try:
            m = json.loads(indir(DEPO % (gun, 'manifest.json')).decode('utf-8'))
        except Exception as e:
            print('# %s: manifest yok (%s)' % (gun, e))
            continue
        for v in m.get('videolar', [])[:EN_FAZLA]:
            kimlik = '%s/%s' % (gun, v['dosya'])
            if kimlik in gecmis:
                continue
            liste.append((gun, v))
    liste = liste[:kalan]
    for gun, v in liste:
        ad = '%s-%s' % (gun, v['dosya'].replace('.mp4', ''))
        mp4 = os.path.join(KOK, ad + '.mp4')
        if not os.path.exists(mp4):
            open(mp4, 'wb').write(indir(DEPO % (gun, v['dosya'])))
        govde, etiket = tiktok_metni(v['aciklama'])
        open(os.path.join(KOK, ad + '.govde.txt'), 'w', encoding='utf-8').write(govde)
        open(os.path.join(KOK, ad + '.etiket.txt'), 'w', encoding='utf-8').write(etiket)
        print('VIDEO\t%s/%s\t%s\t%s' % (gun, v['dosya'], mp4, v['ad']))
    if not liste:
        print('# Paylaşılacak yeni video yok')


def tamam(kimlik, link):
    g = oku_gecmis()
    g[kimlik] = {'zaman': (dt.datetime.utcnow() + dt.timedelta(hours=3)).strftime('%Y-%m-%d %H:%M'), 'link': link}
    json.dump(g, open(GECMIS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    gun, dosya = kimlik.split('/')
    for uz in ('.mp4', '.govde.txt', '.etiket.txt'):
        p = os.path.join(KOK, '%s-%s%s' % (gun, dosya.replace('.mp4', ''), uz))
        if os.path.exists(p):
            os.remove(p)
    print('kaydedildi', kimlik)


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'tamam':
        tamam(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else '')
    else:
        hazirla()
