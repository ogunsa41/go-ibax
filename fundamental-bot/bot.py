"""Temel analiz botu: haberleri, ekonomik takvimi, Fed'i ve piyasaları okur, BTC/ETH/SOL için karar raporu yazar.

Kullanım:  python3 bot.py            → out/rapor.md ve out/durum.json yazar, raporu ekrana basar
           python3 bot.py --json     → sadece JSON basar
"""
import json, os, sys
from datetime import datetime, timezone
import sources as S
import analysis as A

NY = A.NY
HERE = os.path.dirname(os.path.abspath(__file__))


def collect():
    cal = S.ff_calendar()
    blsd = S.bls()
    mk = S.markets()
    fng = S.fear_greed()
    items = S.news()
    fed = S.fed_releases()
    fed_doc = None
    for r in fed[:3]:
        if r["link"]:
            txt = S.page_text(S.full_fed_doc(r["link"]))
            if txt:
                fed_doc = {"title": r["title"], "time": r["time"], "link": r["link"], "text": txt}
                break
    return cal, blsd, mk, fng, items, fed_doc


def build(now=None):
    now = now or datetime.now(timezone.utc)
    cal, blsd, mk, fng, items, fed_doc = collect()
    cs = A.calendar_state(cal, now)
    sp = A.surprises(cal, blsd, now)
    tone = A.fed_tone(fed_doc["text"] if fed_doc else "")
    reg = A.regime(mk)
    trends = {c: A.coin_trend(mk, c) for c in A.COINS}
    heads = A.headline_scores(items)
    dec = A.decide(now, cs, sp, tone, reg, trends, heads, fng)
    return dict(now=now, cal=cs, surprises=sp, tone=tone, fed_doc=fed_doc, regime=reg, trends=trends, heads=heads,
                fng=fng, decisions=dec, macro=A.macro_context(blsd), n_news=len(items), errors=list(S.errors))


def ny(t):
    return t.astimezone(NY).strftime("%a %d %b %H:%M") if t else "—"


def report(R):
    L = []
    L.append(f"# Temel analiz raporu · {ny(R['now'])} NY\n")
    L.append("Yalnızca analiz içindir, yatırım tavsiyesi değildir.\n")
    L.append("## Karar\n")
    L.append("| Coin | Karar | Risk (% hesap) | Fiyat | 50g ort. | Haber puanı |\n|---|---|---|---|---|---|")
    for c, d in R["decisions"].items():
        t = d.get("trend") or {}
        L.append(f"| {c} | **{d['karar']}** | {d['risk']} | {t.get('price', 0):,.2f} | {t.get('sma50', 0):,.2f} | {d.get('haber_puani', '—')} |")
    L.append(f"\n**Takvim durumu:** {R['cal']['mode']} · {R['cal']['note']}\n")
    for c, d in R["decisions"].items():
        L.append(f"**{c}:** " + " ".join(d["gerekce"]))
    L.append("\n## Yaklaşan kırmızı haberler (Forex Factory)\n")
    up = R["cal"]["upcoming"]
    if up:
        L.append("| Zaman (NY) | Para | Olay | Beklenti | Önceki | İşlem yasağı |\n|---|---|---|---|---|---|")
        for e in up:
            a, b = A.event_window(e)
            L.append(f"| {ny(e['time'])} | {e['cur']} | {e['title']} | {e['forecast'] or '—'} | {e['previous'] or '—'} | {a.astimezone(NY):%H:%M}–{b.astimezone(NY):%H:%M} |")
    else:
        L.append("Bu hafta kalan kırmızı ABD haberi yok.")
    if R["cal"].get("upcoming_info"):
        L.append("\nDiğer kırmızı haberler (kriptoda işlem yasağı yok, bilgi): " + "; ".join(
            f"{ny(e['time'])} {e['cur']} {e['title']}" for e in R["cal"]["upcoming_info"]))
    L.append("\n## Veri sürprizleri (bu hafta, BLS gerçekleşen vs FF beklenti)\n")
    if R["surprises"]:
        for s in R["surprises"]:
            yon = {1: "şahin → kripto için olumsuz", -1: "güvercin → kripto için olumlu", 0: "beklentiye yakın"}[s["hawkish"]]
            L.append(f"- {ny(s['time'])} {s['title']}: gerçekleşen {s['actual']}, beklenti {s['forecast']} → {yon}")
    else:
        L.append("Bu hafta açıklanmış ve BLS'de güncellenmiş kırmızı ABD verisi yok.")
    exp = [e for e in R["cal"]["upcoming"] if e["forecast"] and e["previous"] and e["forecast"] != e["previous"]]
    if exp:
        L.append("\nBeklenen değişimler (piyasanın fiyatladığı): " + "; ".join(f"{e['title']} {e['previous']} → {e['forecast']}" for e in exp))
    if R["macro"]:
        L.append("\nMakro bağlam: " + ", ".join(f"{k} {v}" for k, v in R["macro"].items()))
    L.append("\n## Fed\n")
    fd = R["fed_doc"]
    if fd:
        tn = {1: "şahin", -1: "güvercin", 0: "nötr"}[R["tone"]["score"]]
        L.append(f"Son para politikası metni: [{fd['title']}]({fd['link']}) ({ny(fd['time'])}). Ton: **{tn}** "
                 f"(şahin ifade {R['tone']['hawk_hits']}, güvercin ifade {R['tone']['dove_hits']}).")
    else:
        L.append("Fed para politikası metni okunamadı.")
    L.append("\n## Piyasa rejimi\n")
    g = R["regime"]
    for k, v in g["signals"].items():
        L.append(f"- {k}: {'kripto için olumlu' if v > 0 else 'olumsuz' if v < 0 else 'nötr'}")
    L.append(f"- Skor {g['score']:+d} → pozisyon çarpanı **{g['mult']}**")
    L.append("- " + ", ".join(f"{k} {v}" for k, v in g["detail"].items()))
    if R["fng"]:
        L.append(f"- Korku-Açgözlülük: {R['fng'][0][0]} ({R['fng'][0][1]})")
    L.append(f"\n## Haber akışı (son 36 saat, {R['n_news']} haber)\n")
    L.append(f"Genel kripto haber puanı: {R['heads']['global']:+.1f}\n")
    for h in R["heads"]["hits"][:12]:
        L.append(f"- ({h['pts']:+g}) [{h['src']}] {h['title']} — {', '.join(h['tags'])}")
    if R["errors"]:
        L.append("\n## Okunamayan kaynaklar\n" + "\n".join("- " + e for e in R["errors"]))
    L.append("\n---\nKurallar ve dayanakları: README.md. Haber puanı ve veri sürprizi kuralları geçmişte test edilmedi; "
             "yalnızca boyut küçültür ya da yeni işlemi engeller.")
    return "\n".join(L)


def jsonable(o):
    if isinstance(o, datetime):
        return o.isoformat()
    raise TypeError


def main():
    R = build()
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    slim = {k: R[k] for k in ["now", "cal", "surprises", "tone", "regime", "decisions", "macro", "fng", "errors"]}
    slim["fed_doc"] = {k: v for k, v in (R["fed_doc"] or {}).items() if k != "text"}
    slim["top_news"] = R["heads"]["hits"][:20]
    js = json.dumps(slim, default=jsonable, ensure_ascii=False, indent=1)
    md = report(R)
    open(os.path.join(HERE, "out", "durum.json"), "w").write(js)
    open(os.path.join(HERE, "out", "rapor.md"), "w").write(md)
    print(js if "--json" in sys.argv else md)


if __name__ == "__main__":
    main()
