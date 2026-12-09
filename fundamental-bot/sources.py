"""Veri kaynakları. Her fonksiyon hata olursa boş sonuç döner ve hatayı `errors` listesine yazar;
bir kaynağın çökmesi botu durdurmaz."""
import json, os, re, html, time, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

UA = {"User-Agent": "Mozilla/5.0 (fundamental-bot)"}
errors = []


def _get(url, data=None, headers=None, timeout=25):
    h = dict(UA, **(headers or {}))
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _safe(name, fn, default):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        errors.append(f"{name}: {type(e).__name__}: {e}")
        return default


# ---------- Ekonomik takvim (Forex Factory haftalık beslemesi) ----------
def ff_calendar():
    def f():
        d = json.loads(_get("https://nfs.faireconomy.media/ff_calendar_thisweek.json"))
        out = []
        for e in d:
            out.append({"time": datetime.fromisoformat(e["date"]), "cur": e["country"], "title": e["title"],
                        "impact": e["impact"], "forecast": e.get("forecast") or "", "previous": e.get("previous") or ""})
        return sorted(out, key=lambda x: x["time"])
    return _safe("Forex Factory takvimi", f, [])


# ---------- ABD makro verileri (BLS, gerçekleşen değerler) ----------
BLS_SERIES = {"CUSR0000SA0": "CPI", "CUSR0000SA0L1E": "Core CPI", "CES0000000001": "NFP",
              "LNS14000000": "Unemployment Rate", "WPSFD4": "PPI", "CES0500000003": "Avg Hourly Earnings"}


BLS_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "bls_cache.json")


def bls():
    """BLS anahtarsız kullanımda günlük sorgu sınırı var: sonuç 6 saat diskte tutulur, hata olursa son önbellek kullanılır."""
    cached = None
    try:
        cached = json.load(open(BLS_CACHE))
        if time.time() - cached["at"] < 6 * 3600:
            return {k: [tuple(x) for x in v] for k, v in cached["data"].items()}
    except Exception:  # noqa: BLE001
        pass

    def f():
        y = datetime.now(timezone.utc).year
        body = json.dumps({"seriesid": list(BLS_SERIES), "startyear": str(y - 1), "endyear": str(y)}).encode()
        for _ in range(3):
            d = json.loads(_get("https://api.bls.gov/publicAPI/v2/timeseries/data/", data=body, headers={"Content-Type": "application/json"}))
            if d.get("status") == "REQUEST_SUCCEEDED" and d.get("Results", {}).get("series"):
                break
            time.sleep(2)
        else:
            raise RuntimeError("; ".join(d.get("message") or ["yanıt boş"]))
        out = {}
        for s in d["Results"]["series"]:
            pts = [(int(x["year"]), int(x["period"][1:]), float(x["value"])) for x in s["data"]
                   if x["period"].startswith("M") and x["period"] != "M13" and re.fullmatch(r"-?\d+(\.\d+)?", x["value"].strip())]
            out[BLS_SERIES[s["seriesID"]]] = sorted(pts)
        os.makedirs(os.path.dirname(BLS_CACHE), exist_ok=True)
        json.dump({"at": time.time(), "data": out}, open(BLS_CACHE, "w"))
        return out
    res = _safe("BLS", f, None)
    if res is None and cached:
        errors.append("BLS: önbellekteki son veri kullanıldı.")
        return {k: [tuple(x) for x in v] for k, v in cached["data"].items()}
    return res or {}


# ---------- Piyasalar (Yahoo günlük) ----------
YAHOO = {"SPX": "^GSPC", "VIX": "^VIX", "DXY": "DX-Y.NYB", "US10Y": "^TNX", "GOLD": "GC=F", "OIL": "CL=F",
         "BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD"}


def yahoo(sym, rng="1y"):
    def f():
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval=1d"
        r = json.loads(_get(url))["chart"]["result"][0]
        closes = r["indicators"]["quote"][0]["close"]
        return [(datetime.fromtimestamp(t, timezone.utc), c) for t, c in zip(r["timestamp"], closes) if c is not None]
    return _safe(f"Yahoo {sym}", f, [])


def markets():
    return {k: yahoo(v) for k, v in YAHOO.items()}


# ---------- Kripto duyarlılık ----------
def fear_greed():
    def f():
        d = json.loads(_get("https://api.alternative.me/fng/?limit=8"))["data"]
        return [(int(x["value"]), x["value_classification"]) for x in d]
    return _safe("Korku-Açgözlülük", f, [])


# ---------- Haberler (RSS) ----------
FEEDS = {
    "Fed": "https://www.federalreserve.gov/feeds/press_all.xml",
    "ECB": "https://www.ecb.europa.eu/rss/press.html",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "Investing": "https://www.investing.com/rss/news_25.rss",
    "BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
}


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def rss(name, url):
    def f():
        root = ET.fromstring(_get(url))
        out = []
        for it in root.iter("item"):
            t = _clean(it.findtext("title"))
            d = it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date")
            try:
                ts = parsedate_to_datetime(d.strip()) if d else None
            except Exception:  # noqa: BLE001
                ts = None
            if ts and ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            out.append({"src": name, "title": t, "desc": _clean(it.findtext("description"))[:400],
                        "link": (it.findtext("link") or "").strip(), "time": ts, "cat": _clean(it.findtext("category"))})
        return out
    return _safe(f"RSS {name}", f, [])


def news(hours=36):
    cut = datetime.now(timezone.utc) - timedelta(hours=hours)
    items = []
    for n, u in FEEDS.items():
        items += [x for x in rss(n, u) if x["time"] is None or x["time"] >= cut]
    return items


def fed_releases():
    """Para politikası duyuruları (FOMC açıklaması, tutanaklar) — tarih sırasıyla en yenisi başta."""
    items = [x for x in rss("Fed", FEEDS["Fed"]) if "Monetary Policy" in x["cat"]]
    items.sort(key=lambda x: x["time"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    fomc = [x for x in items if re.search(r"FOMC|Federal Open Market Committee", x["title"])]
    return fomc + [x for x in items if x not in fomc]


def page_text(url):
    return _safe("Sayfa " + url, lambda: _clean(_get(url).decode("utf-8", "ignore")), "")


def full_fed_doc(url):
    """Tutanak duyurusu yalnızca bağlantı içerir: asıl tutanak sayfasına geç."""
    def f():
        raw = _get(url).decode("utf-8", "ignore")
        m = re.search(r'href="([^"]*fomcminutes\d+\.htm)"', raw)
        if m:
            return urllib.parse.urljoin(url, m.group(1))
        return url
    return _safe("Fed tutanak bağlantısı", f, url)
