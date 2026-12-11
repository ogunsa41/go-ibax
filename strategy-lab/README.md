# Strategy Lab — kripto trend sistemi araştırması

> **Uyarı:** Bu bir araştırmadır, yatırım tavsiyesi değildir. Geçmiş performans geleceği garanti etmez.
> Aşağıdaki tüm sonuçlar backtesttir; gerçek işlemde kayma (slippage), likidite ve disiplin farkları olur.

## Ne yapıldı
1. **Veri:** Crypto.com Exchange herkese açık API'sinden (anahtar gerekmez)
   10 coin günlük (2020-09 → 2026-12) ve BTC/ETH/SOL 4 saatlik (2021-07 → 2026-12) mum verisi.
2. **12 strateji** (`lab.py`): al-tut, SMA/EMA kesişimi, fiyat>SMA, Donchian (Turtle), zaman-serisi momentum,
   MACD, RSI ortalamaya dönüş, Bollinger ortalamaya dönüş, Supertrend, volatilite-hedefli trend, long/short SMA.
3. **Dürüst test kuralları:** sinyal t kapanışında, işlem t+1'de (ileriye bakma yok); her işlemde %0.10 maliyet;
   parametreler **walk-forward** ile sadece geçmiş 2 yılda seçilip sonraki 6 ayda test edildi.

## Bulgular
| | Sonuç |
|---|---|
| Trend takibi (fiyat>SMA, momentum, Supertrend, EMA kesişimi) | Risk-ayarlı olarak al-tut'u **geçiyor**, özellikle düşüşleri kesiyor |
| Ortalamaya dönüş (RSI, Bollinger) | Maliyet sonrası **kaybettiriyor** (4h: Sharpe −0.3) |
| Long/short trend | Günlükte kaybettiriyor — kripto'da açığa satış zayıf |
| Çok-coinli momentum rotasyonu | **Aşırı uyum:** 2021-23'te Sharpe 1.38, görülmemiş 2024-26'da ~0 → **reddedildi** |

## Seçilen sistem: `system4h.py` — 4 saatlik trend topluluğu (BTC/ETH/SOL)
- Her coin için skor ∈ [0,1] = 10 trend kuralının ortalaması (fiyat>SMA 50/100/200/400, momentum 30/90/180, EMA 12/50, 21/100, 50/200).
  **Hiçbir parametre optimize edilmedi**; çok sayıda periyodun ortalaması "en iyi"yi seçme ihtiyacını ortadan kaldırır.
- Pozisyon = skor × (hedef vol %50 / coin volatilitesi), en fazla %100 — kaldıraç yok, sadece long, spot.
- %10 işlem bandı: küçük değişiklikler için işlem yapılmaz (maliyeti düşürür).

### Sonuçlar (2021-10 → 2026-12, maliyet dahil)
| | Yıllık getiri | Sharpe | Maks. düşüş |
|---|---|---|---|
| **Sistem** | **17.6%** | **0.77** | **−37.9%** |
| Eşit ağırlık al-tut BTC/ETH/SOL | −4.5% | 0.25 | −86.0% |
| Sistem, maliyet ×3 (%0.30) | 9.3% | 0.48 | −41.7% |
| Sistem, hedef vol %30 | 14.4% | 0.90 | −24.5% |

| Yıl | Sistem | Al-tut |
|---|---|---|
| 2021 (Eki–) | 1.9% | 19.8% |
| 2022 | −24.8% | −79.8% |
| 2023 | 96.1% | 292.6% |
| 2024 | 48.0% | 91.0% |
| 2025 | −1.8% | −14.3% |
| 2026 | 6.4% | −49.4% |

**Nasıl yorumlanmalı:** Sistem boğa piyasalarında al-tut'tan daha az kazanır, ama ayı piyasalarında çok daha az kaybeder.
Kazancının kaynağı "çöküşlerden uzak durmak"tır. Yatay piyasalarda (2025) sıfıra yakın kalır.

### Bilinen zayıflıklar
- Sadece 3 coin ve ~5 yıl 4h verisi; tam bir piyasa döngüsünden biraz fazlası.
- Kuralların genel ailesini (trend) günlük testlerin sonucunu gördükten sonra seçtim — hafif seçim yanlılığı var.
  Bunu azaltan şey: trend takibi kripto ve diğer piyasalarda akademik olarak belgelenmiş bir etki ve sistem her coinde ayrı ayrı çalışıyor.
- Backtest gerçek emir defteri derinliğini modellemiyor.

## Denetim
Sistemin kendi denetimi için bkz. [AUDIT.md](AUDIT.md): mekanizma gerçek, ama rakamlar iyimser ve istatistiksel olarak kanıtlanmış değil.

## Çalıştırma
```bash
python3 fetch.py 1D 2019-01-01 BTC_USDT ETH_USDT SOL_USDT ...   # günlük veri
python3 fetch.py 4h 2021-01-01 BTC_USDT ETH_USDT SOL_USDT XRP_USDT ADA_USDT LINK_USDT LTC_USDT DOGE_USDT AVAX_USDT DOT_USDT
python3 run_all.py      # 12 stratejinin walk-forward karşılaştırması
python3 system.py       # reddedilen rotasyon sistemi (karşılaştırma için)
python3 system4h.py     # seçilen sistem + güncel skorlar
python3 audit.py        # denetim testleri (önce diğer 7 coinin 4h verisini çekin)
python3 signals.py      # paneldeki güncel LONG/SHORT sinyallerini signals.json olarak yazar
python3 panel_signals.py out.json   # CRT panelindeki 12 coin için "Haber beklentisi" (Binance spot verisi)
```
Önerilen yol: gerçek para koymadan önce birkaç ay **kağıt üzerinde (paper trading)** takip edin.
