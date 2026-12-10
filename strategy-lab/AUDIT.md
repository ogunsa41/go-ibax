# Denetim: system4h gerçekten işe yarıyor mu?

`python3 audit.py` ile tekrar üretilebilir. Amaç: sonucun bir hata, şans ya da seçim yanlılığı olduğunu kanıtlamaya çalışmak.

| # | Test | Sonuç | Hüküm |
|---|---|---|---|
| A | Veri bütünlüğü | Tekrar eden mum yok, bozuk OHLC yok. Her coinde tek boşluk var (2022-01-01, 28 saat, borsa kaynaklı) | ✅ Önemsiz |
| B | Geleceği görme (look-ahead) | Skor kısaltılmış geçmişle hesaplandığında birebir aynı (0 fark) | ✅ Sızıntı yok |
| C | Gerçekçi işlem | Sonraki mumun açılışından dolum: Sharpe 0.76 (0.77 yerine). 4 saat geç: 0.72. 1 gün geç: 0.65 | ✅ Dayanıklı |
| D | **Hiç görmediği 7 coin** | Sharpe **0.45**, yıllık %8.4, maks. düşüş −%42 (al-tut: Sharpe 0.00, −%86). 6/7 coinde al-tut'tan iyi, LTC'de biraz kötü | ⚠️ Çalışıyor ama **daha zayıf** |
| E | "Sadece daha az pozisyon mu?" | Ortalama pozisyon %38. Al-tut'u %38'e küçültünce Sharpe 0.25 | ✅ Avantaj zamanlamadan geliyor |
| F | Rastgele zamanlama (1000 simülasyon) | Gerçek 0.77, rastgele ortalama 0.04, p = 0.001 | ✅ Zamanlama şans değil |
| G | Güven aralığı (blok bootstrap) | Sharpe 95% aralığı [−0.30, 1.74]; gerçek Sharpe ≤ 0 olasılığı %9 | ⚠️ Belirsizlik yüksek |
| H | Çoklu deneme cezası (Deflated Sharpe) | 10 deneme varsayımıyla %57, 50 denemeyle %30 olasılıkla gerçek Sharpe > 0 | ❌ İstatistiksel olarak kanıtlanmış değil |
| I | Başlangıç tarihi | Her başlangıçta al-tut'tan iyi. Ama 2024-04 sonrası başlayınca yıllık sadece %2–11 | ⚠️ Kazancın çoğu 2022–2023'ten |

## Sonuç
- **Mekanizma gerçek:** Hata yok, geleceği görmüyor, zamanlaması rastgele zamanlamadan anlamlı derecede iyi,
  daha önce görmediği coinlerde de düşüşleri kesiyor.
- **Rakam iyimser:** %17.6 / Sharpe 0.77 kısmen BTC/ETH/SOL'u seçmemden geliyor. Görülmemiş coinlerde Sharpe 0.45.
  Gerçekçi beklenti: yılda **%5–10**, al-tut'tan çok daha küçük düşüşler.
- **Kanıtlanmış değil:** ~5 yıllık veri ve denenen strateji sayısı düşünüldüğünde, gerçek avantajın sıfır olma ihtimali dışlanamıyor.
- **Asıl değeri:** Para basan bir makine değil, **risk yönetimi katmanı**. Çöküşlerde kripto'dan çıkarıyor (2022: −%25 vs −%80).
- **Test edilemeyen risk:** Ölmüş coinler (LUNA, FTT) veride yok. Trend sistemi bunlardan muhtemelen çıkardı, ama doğrulanamadı.
