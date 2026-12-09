# Temel analiz botu

Haberleri, ekonomik takvimi, Fed'i ve piyasaları okur; BTC, ETH ve SOL için **yön, risk boyutu ve işlem saatleri** önerir.
Yalnızca analiz içindir, yatırım tavsiyesi değildir.

```
python3 bot.py          # out/rapor.md ve out/durum.json yazar, raporu ekrana basar
python3 bot.py --json   # yalnızca JSON
python3 backtest_macro.py   # makro göstergelerin geçmiş testi
```
Gereken: Python 3.9+, pandas ve numpy (yalnızca backtest için). Anahtar gerekmez.

## Neyi takip ediyor

| Kaynak | Ne alınıyor |
|---|---|
| Forex Factory haftalık beslemesi | Bu haftanın takvimi: kırmızı (yüksek etkili) haberler, beklenti ve önceki değerler |
| BLS (ABD Çalışma İstatistikleri) | Gerçekleşen TÜFE, çekirdek TÜFE, ÜFE, tarım dışı istihdam, işsizlik, saatlik kazanç |
| Federal Reserve RSS + FOMC tutanakları | Son para politikası metni, şahin/güvercin ton |
| Yahoo Finance | S&P 500, VIX, dolar endeksi (DXY), ABD 10 yıllık faiz, altın, petrol, BTC/ETH/SOL |
| alternative.me | Kripto korku-açgözlülük endeksi |
| Cointelegraph, MarketWatch, Investing, BBC Business, ECB, Fed | Son 36 saatin başlıkları |

## Karar kuralları ve dayanakları

1. **Yön = coin trendi.** Fiyat 50 günlük ortalamanın üstündeyse long, altındaysa short aranır.
   `backtest_macro.py`: BTC'de trend kuralı 2018-2022 Sharpe 1.18, 2023-2026 Sharpe 1.38. Her iki dönemde en iyi kural.
2. **Makro rejim = pozisyon boyutu.** S&P trendi, VIX, DXY ve 10 yıllık faiz −4 ile +4 arası puanlanır.
   Skor ≥1 → tam boyut, 0 → ×0.75, −1 → ×0.5, ≤−2 ya da VIX > 28 → ×0.25.
   Makro tek başına 2023 sonrası tutmadı, trendle birlikte düşüşü azalttı; bu yüzden yön değil boyut belirler.
3. **Kırmızı ABD haberi.** Haberden 30 dk önce yeni işlem yok; açıklamadan sonra 15 dk (ilk 15 dk mumu) beklenir.
   FOMC için 60 dk önce, 45 dk sonra (basın toplantısı dahil). Diğer ülkelerin kırmızı haberleri yalnızca bilgi.
   Panel testinde (30 Eki - 8 Ara 2026) kırmızı haber anındaki işlemler +19.4R, haber dışındakiler −11.5R yaptı:
   haber tamamen yasaklanmaz, yalnızca açıklama anı atlanır.
4. **Saat.** Tercih edilen dilim 09:00-13:00 NY (panel testinde en iyi dilim). Dışında yarım boyut, hafta sonu işlem yok.
5. **Veri sürprizi.** Bugün açıklanan ABD verisi beklentiden şahin (yüksek enflasyon, güçlü istihdam) ise kripto için
   olumsuz sayılır. Sürpriz trend yönünün tersineyse o gün boyut yarıya iner.
6. **Fed tonu.** Son FOMC metni trend yönüne terse boyut ×0.75.
7. **Haber şoku.** Coin için ağır olumsuz haber akışı (hack, dava, yasak, iflas) varken long, güçlü olumlu akış varken short yeni açılmaz.
8. **Korku-açgözlülük** yalnızca gösterilir: geçmiş testte kontra alım tutmadı.

Temel risk işlem başına hesabın %1'i; çarpanlar bunu küçültür.

## Sınırlar

- 5, 6 ve 7. kurallar geçmişte test edilmedi (geçmiş haber arşivi yok); yalnızca risk azaltır ya da yeni işlemi engeller.
- Forex Factory beslemesi yalnızca bu haftayı verir ve gerçekleşen değer içermez; gerçekleşen değer BLS'den hesaplanır.
  BLS'de olmayan veriler (ISM, perakende satışlar, GSYH, PCE) için sürprizi ölçmez.
- BLS anahtarsız kullanımda günlük sorgu sınırı var; sonuç 6 saat önbellekte tutulur.
- Haber puanı anahtar kelimeyle çalışır; alaycı ya da bağlamı ters başlıkları yanlış okuyabilir.
