"""Toplanan verileri puanlar ve her coin için alım-satım kararı üretir.

Ağırlıkların dayanağı (backtest_macro.py, günlük veri 2018-2026, ertesi gün getirisi):
  * Coin trendi (fiyat > 50 günlük ortalama) iki dönemde de en güçlü sinyal → YÖN buradan gelir.
  * Makro göstergeler (S&P trendi, VIX, DXY, 10 yıllık faiz) tek başına 2023 sonrasında tutmadı,
    trendle birlikte düşüşü azalttı → yalnızca POZİSYON BOYUTU / risk filtresi.
  * Korku-açgözlülük kontra alımı tutmadı → yalnızca bilgi.
  * Panel testinde (30 Eki - 8 Ara 2026) kırmızı haber anındaki işlemler kârlıydı, 09:00-13:00 NY en iyi dilimdi
    → haberi yasaklamak yerine: haberden ÖNCE yeni işlem yok, açıklamadan sonra ilk 15 dk kapanışı beklenir.
Haber başlığı puanı ve veri sürprizi kuralları geçmişte test edilmedi: küçük ağırlıkla, risk azaltıcı olarak kullanılır.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import re

NY = ZoneInfo("America/New_York")
COINS = ["BTC", "ETH", "SOL"]
COIN_WORDS = {"BTC": ["bitcoin", "btc"], "ETH": ["ether", "ethereum", "eth"], "SOL": ["solana", "sol "]}
BASE_RISK = 1.0          # işlem başı hesap riski, %
PREFERRED = (9, 13)      # NY saat aralığı (panel testinde en iyi dilim)
PRE_NEWS_MIN = 30        # haberden önce yeni işlem yok
POST_NEWS_WAIT = 15      # açıklamadan sonra ilk 15 dk mumunun kapanışını bekle
FOMC_WORDS = ("FOMC", "Federal Funds Rate", "Fed Chair", "Powell")


def sma(vals, n):
    return sum(vals[-n:]) / n if len(vals) >= n else None


# ---------------- Takvim ve haber riski ----------------
def red_events(cal):
    return [e for e in cal if e["impact"] == "High"]


def event_window(e):
    pre, post = PRE_NEWS_MIN, POST_NEWS_WAIT
    if any(w in e["title"] for w in FOMC_WORDS):
        pre, post = 60, 45   # karar + basın toplantısı (karardan 30 dk sonra)
    return e["time"] - timedelta(minutes=pre), e["time"] + timedelta(minutes=post)


BLOCKING = {"USD"}        # kriptoda işlem yasağı yalnızca ABD kırmızı haberlerinde; diğerleri bilgi


def calendar_state(cal, now):
    reds = [e for e in red_events(cal) if e["cur"] in BLOCKING]
    info = [e for e in red_events(cal) if e["cur"] not in BLOCKING]
    usd = [e for e in reds if e["cur"] == "USD"]
    other = [e for e in reds if e["cur"] != "USD"]
    active = []
    for e in reds:
        a, b = event_window(e)
        if a <= now <= b:
            active.append((e, a, b))
    mode, note = "SERBEST", "Yakında kırmızı haber yok."
    usd_active = [x for x in active if x[0]["cur"] == "USD"]
    pick = usd_active[0] if usd_active else (active[0] if active else None)
    if pick:
        e, a, b = pick
        if now < e["time"]:
            mode, note = "HABER ÖNCESİ", f"{e['cur']} {e['title']} {e['time'].astimezone(NY):%H:%M} NY'de. Yeni işlem açma; açık işlemde stop'u kontrol et."
        else:
            mode, note = "HABER SONRASI BEKLE", f"{e['cur']} {e['title']} açıklandı. {b.astimezone(NY):%H:%M} NY'ye kadar ilk mum kapanışını bekle, sonra yön tarafındaki kurulum alınabilir."
    nxt = [e for e in reds if e["time"] > now][:12]
    nxt_info = [e for e in info if e["time"] > now][:8]
    return {"mode": mode, "note": note, "upcoming": nxt, "upcoming_info": nxt_info, "usd_count": len(usd), "other_count": len(other)}


# ---------------- Veri sürprizleri (Forex Factory beklentisi vs BLS gerçekleşen) ----------------
def _num(s):
    m = re.search(r"-?\d+(\.\d+)?", s or "")
    if not m:
        return None
    v = float(m.group())
    return v * (1000 if s.strip().upper().endswith("M") else 1)


def _mm(pts):
    if len(pts) < 2:
        return None, None
    (y, m, v), (_, _, p) = pts[-1], pts[-2]
    return (y, m), (v / p - 1) * 100


def _yy(pts):
    if len(pts) < 13:
        return None, None
    return (pts[-1][0], pts[-1][1]), (pts[-1][2] / pts[-13][2] - 1) * 100


# FF başlığı → (BLS serisi, hesap, şahin yön: gerçekleşen > beklenti iken +1 = şahin, ondalık)
MAP = {
    "CPI m/m": ("CPI", _mm, 1, 1), "Core CPI m/m": ("Core CPI", _mm, 1, 1),
    "CPI y/y": ("CPI", _yy, 1, 1), "Core CPI y/y": ("Core CPI", _yy, 1, 1),
    "PPI m/m": ("PPI", _mm, 1, 1),
    "Non-Farm Employment Change": ("NFP", lambda p: ((p[-1][0], p[-1][1]), p[-1][2] - p[-2][2]) if len(p) > 1 else (None, None), 1, 0),
    "Unemployment Rate": ("Unemployment Rate", lambda p: ((p[-1][0], p[-1][1]), p[-1][2]) if p else (None, None), -1, 1),
    "Average Hourly Earnings m/m": ("Avg Hourly Earnings", _mm, 1, 1),
}


def surprises(cal, blsd, now):
    out = []
    for e in red_events(cal):
        if e["cur"] != "USD" or e["time"] > now or e["title"] not in MAP or not e["forecast"]:
            continue
        ser, fn, hawk, dec = MAP[e["title"]]
        pts = blsd.get(ser) or []
        per, actual = fn(pts)
        if per is None:
            continue
        ev = e["time"].astimezone(NY)
        want = (ev.year, ev.month - 1) if ev.month > 1 else (ev.year - 1, 12)
        if per != want:     # BLS henüz güncellenmediyse ya da ay uyuşmuyorsa sürprizi sayma
            continue
        actual = round(actual, dec)
        fc = _num(e["forecast"])
        if fc is None:
            continue
        diff = actual - fc
        sign = 0 if abs(diff) < (0.05 if dec else 20) else (1 if diff > 0 else -1)
        out.append({"title": e["title"], "time": e["time"], "actual": actual, "forecast": fc,
                    "hawkish": sign * hawk})
    return out


def macro_context(blsd):
    ctx = {}
    c = blsd.get("CPI") or []
    if len(c) >= 13:
        ctx["TÜFE yıllık"] = round((c[-1][2] / c[-13][2] - 1) * 100, 2)
        ctx["TÜFE 3 ay yıllıklandırılmış"] = round(((c[-1][2] / c[-4][2]) ** 4 - 1) * 100, 2)
    u = blsd.get("Unemployment Rate") or []
    if len(u) >= 4:
        ctx["İşsizlik"] = u[-1][2]
        ctx["İşsizlik 3 ay değişim"] = round(u[-1][2] - u[-4][2], 2)
    n = blsd.get("NFP") or []
    if len(n) >= 4:
        ctx["İstihdam artışı 3 ay ort. (bin)"] = round((n[-1][2] - n[-4][2]) / 3, 1)
    return ctx


# ---------------- Fed tonu ----------------
HAWK = {"upside risks to inflation": 2, "inflation remains elevated": 2, "elevated": 0.25, "additional policy firming": 3,
        "firming": 1, "raise the target range": 3, "increase the target range": 3, "restrictive": 1, "higher for longer": 2,
        "maintain the target range": 0.5}
DOVE = {"lower the target range": 3, "reduce the target range": 3, "downside risks to employment": 2, "downside risks": 1,
        "easing": 1, "labor market has softened": 2, "unemployment rate has moved up": 2, "inflation has eased": 2,
        "reduction": 0.5, "rate cut": 2}


def fed_tone(text):
    t = (text or "").lower()
    h = sum(t.count(w) * v for w, v in HAWK.items())
    d = sum(t.count(w) * v for w, v in DOVE.items())
    score = 1 if h > 1.3 * d and h >= 2 else (-1 if d > 1.3 * h and d >= 2 else 0)   # +1 şahin, -1 güvercin
    return {"score": score, "hawk_hits": round(h, 1), "dove_hits": round(d, 1)}


# ---------------- Piyasa rejimi ----------------
def regime(mk):
    c = {k: [x[1] for x in v] for k, v in mk.items()}
    sig, detail = {}, {}
    if len(c.get("SPX", [])) >= 50:
        sig["S&P 500 trendi"] = 1 if c["SPX"][-1] > sma(c["SPX"], 50) else -1
    if c.get("VIX"):
        v = c["VIX"][-1]; sig["VIX"] = 1 if v < 20 else (-1 if v > 28 else 0); detail["VIX"] = round(v, 2)
    if len(c.get("DXY", [])) >= 50:
        sig["Dolar endeksi (DXY)"] = 1 if c["DXY"][-1] < sma(c["DXY"], 50) else -1
    if len(c.get("US10Y", [])) >= 21:
        sig["ABD 10 yıllık faiz"] = 1 if c["US10Y"][-1] < c["US10Y"][-21] else -1
    score = sum(sig.values())
    mult = 1.0 if score >= 1 else 0.75 if score == 0 else 0.5 if score == -1 else 0.25
    if detail.get("VIX", 0) > 28:
        mult = min(mult, 0.25)
    for k in ["SPX", "DXY", "US10Y", "GOLD", "OIL"]:
        if c.get(k):
            detail[k] = round(c[k][-1], 2)
            if len(c[k]) > 5:
                detail[k + " 5g %"] = round((c[k][-1] / c[k][-6] - 1) * 100, 2)
    return {"signals": sig, "score": score, "mult": mult, "detail": detail}


def coin_trend(mk, coin):
    v = [x[1] for x in mk.get(coin, [])]
    if len(v) < 50:
        return None
    s50, s200 = sma(v, 50), sma(v, 200)
    return {"price": v[-1], "sma50": s50, "sma200": s200, "dir": 1 if v[-1] > s50 else -1,
            "chg7": (v[-1] / v[-8] - 1) * 100 if len(v) > 8 else None}


# ---------------- Haber başlıkları ----------------
LEX = [  # (regex, puan, etiket) — kripto için olumlu +, olumsuz −
    (r"\b(hack|hacked|exploit|drained|breach|stolen|theft)\b", -3, "hack/hırsızlık"),
    (r"\b(sec (sues|charges)|lawsuit|indict|arrest|crackdown|ban(s|ned)?)\b", -2, "düzenleyici baskı"),
    (r"\b(liquidat\w+|capitulat\w+|plunge|crash|sell-?off|tumble|slump)\b", -1, "sert düşüş"),
    (r"\b(outflow\w*|withdrawals? halted|insolven\w+|bankrupt\w*|delist\w*)\b", -2, "çıkış/iflas"),
    (r"\b(tariff\w*|recession|default|war|missile|sanction\w*)\b", -1, "makro/jeopolitik risk"),
    (r"\b(hot(ter)? inflation|rate hike|hawkish|higher for longer)\b", -1, "şahin"),
    (r"\b(etf (approval|approved|inflows?)|inflows?|record high|all-time high|rall(y|ies)|surge|soar)\b", 1, "giriş/yükseliş"),
    (r"\b(rate cut|cuts rates|dovish|easing|stimulus|liquidity injection)\b", 1, "güvercin"),
    (r"\b(approv\w+|adopt\w+|partnership|launch\w*|upgrade)\b", 0.5, "olumlu gelişme"),
]


MARKET = re.compile(r"crypto|bitcoin|ether|solana|stablecoin|defi|token|blockchain|\bfed\b|federal reserve|fomc|rate|inflation|"
                    r"treasur|yield|dollar|stock|market|s&p|nasdaq|dow|economy|recession|tariff|oil|sanction|war|bank|ecb|boj|china")


def headline_scores(items):
    res = {"global": 0.0, "coins": {c: 0.0 for c in COINS}, "hits": []}
    for it in items:
        txt = (it["title"] + " " + it["desc"]).lower()
        if it["src"] != "Cointelegraph" and not MARKET.search(it["title"].lower()):
            continue   # piyasayla ilgisiz haber (ör. genel gündem)
        pts, tags = 0.0, []
        for rx, p, tag in LEX:
            if re.search(rx, txt):
                pts += p; tags.append(tag)
        if not tags:
            continue
        crypto = it["src"] == "Cointelegraph" or any(w in txt for ws in COIN_WORDS.values() for w in ws) or "crypto" in txt
        w = 1.0 if crypto else 0.5
        res["global"] += pts * w
        for c, ws in COIN_WORDS.items():
            if any(x in txt for x in ws):
                res["coins"][c] += pts
        res["hits"].append({"src": it["src"], "title": it["title"], "pts": pts, "tags": tags, "time": it["time"]})
    res["hits"].sort(key=lambda h: -abs(h["pts"]))
    return res


# ---------------- Karar ----------------
def decide(now, cal_state, surp, tone, reg, trends, heads, fng):
    nyt = now.astimezone(NY)
    weekend = nyt.weekday() >= 5
    in_pref = PREFERRED[0] <= nyt.hour < PREFERRED[1]
    surp_today = [s for s in surp if s["time"].astimezone(NY).date() == nyt.date() and s["hawkish"]]
    hawk_today = sum(s["hawkish"] for s in surp_today)
    out = {}
    for c in COINS:
        t = trends.get(c)
        reasons, size = [], reg["mult"]
        if not t:
            out[c] = {"karar": "VERİ YOK", "yon": 0, "risk": 0, "gerekce": ["Fiyat verisi alınamadı."]}
            continue
        d = t["dir"]
        reasons.append(f"Trend {'yukarı' if d > 0 else 'aşağı'}: fiyat {t['price']:.2f}, 50 günlük ort. {t['sma50']:.2f}.")
        reasons.append(f"Makro rejim skoru {reg['score']:+d} → pozisyon çarpanı {reg['mult']}.")
        # veri sürprizi: şahin (+) kriptoya olumsuz
        if hawk_today and (d > 0) == (hawk_today > 0):
            size *= 0.5; reasons.append("Bugünkü ABD verisi trend yönünün tersine sürpriz yaptı: boyut yarıya.")
        elif hawk_today:
            reasons.append("Bugünkü ABD verisi trend yönünü destekledi.")
        if tone["score"] and (d > 0) == (tone["score"] > 0):
            size *= 0.75; reasons.append(f"Son Fed metni {'şahin' if tone['score'] > 0 else 'güvercin'}: trende ters, boyut ×0.75.")
        elif tone["score"]:
            reasons.append(f"Son Fed metni {'şahin' if tone['score'] > 0 else 'güvercin'}: trend yönünü destekliyor.")
        # haber şoku
        hs = heads["coins"][c] + 0.3 * heads["global"]
        block = False
        if hs <= -4 and d > 0:
            block = True; reasons.append(f"Son 36 saatte {c} için ağır olumsuz haber akışı (puan {hs:.1f}): long yeni açılmaz.")
        elif hs >= 4 and d < 0:
            block = True; reasons.append(f"Son 36 saatte {c} için güçlü olumlu haber akışı (puan {hs:.1f}): short yeni açılmaz.")
        elif abs(hs) >= 2:
            reasons.append(f"Haber akışı puanı {hs:+.1f} (bilgi amaçlı).")
        if fng:
            reasons.append(f"Korku-Açgözlülük {fng[0][0]} ({fng[0][1]}); geçmiş testte kontra sinyal tutmadı, yön kararına katılmadı.")
        # zaman
        gate = None
        if weekend:
            gate = "Hafta sonu: işlem yok."
        elif cal_state["mode"] == "HABER ÖNCESİ":
            gate = cal_state["note"]
        elif cal_state["mode"] == "HABER SONRASI BEKLE":
            gate = cal_state["note"]
        elif not in_pref:
            gate = f"Tercih edilen saat {PREFERRED[0]:02d}:00-{PREFERRED[1]:02d}:00 NY dışında; sadece A+ kurulum, yarım boyut."
            size *= 0.5
        risk = round(BASE_RISK * size, 2)
        if block:
            karar = "BEKLE"
        elif gate and ("yok" in gate or cal_state["mode"] != "SERBEST"):
            karar = ("LONG" if d > 0 else "SHORT") + " ARA · ŞİMDİ BEKLE"
        else:
            karar = ("LONG" if d > 0 else "SHORT") + " ARA"
        if gate:
            reasons.append(gate)
        out[c] = {"karar": karar, "yon": 0 if block else d, "risk": 0 if block else risk, "gerekce": reasons,
                  "trend": t, "haber_puani": round(hs, 1)}
    return out
