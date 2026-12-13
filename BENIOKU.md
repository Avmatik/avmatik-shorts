# Avmatik Shorts (otomatik, ücretsiz)

Her gün bilgisayar kapalıyken de çalışır:

1. **06:00** — GitHub Actions (`.github/workflows/gunluk-shorts.yml`) `render.py`'yi çalıştırır:
   avmatik.com feed'inden stokta 4 ürün seçer (Akvaryum / Balık Avı sırayla, aynı ürün 120 gün tekrar etmez),
   ürün sayfasındaki "Hızlı Bakış" maddeleriyle 1080x1920 dikey video + Türkçe seslendirme üretir,
   videoları `gun-YYYY-MM-DD` sürümüne (Releases) koyar. 10 günden eski sürümler silinir.
2. **10:00, 13:00, 17:00, 20:00** — Google E-Tablo "Avmatik Yerel Envanter (otomatik)" içindeki
   Apps Script görevi `youtube` sıradaki videoyu indirip YouTube kanalına yükler, ardından aynı videoyu
   Instagram Reels (@avmatik) ve Facebook Sayfası Reels olarak paylaşır. Kayıtlar "YouTube" sayfasında
   (14. sütun Instagram Reels, 15. sütun Facebook Reels linki).

Fiyat yazılmaz; siteye hiçbir şey yazılmaz.

- Elle video üretmek: GitHub → Actions → "Günlük Shorts videoları" → Run workflow
- Bir videoyu durdurmak: E-tablo "YouTube" sayfasında Durum hücresine "Bekliyor" dışında bir şey yazın
- `kanal/` : kanal profil ve kapak görselleri (`kanal_gorselleri.py`)
- Yazı tipi: Poppins (SIL Open Font License, `fonts/OFL.txt`)
