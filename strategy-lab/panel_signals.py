"""Trend-system signal (LONG/SHORT) for every coin of the CRT panel.
Writes JSON {asOf, rows:{SYMBOL:{...}}} for the panel's db doc `trend/latest`.
Sources (public, no key): Binance spot 4h candles (data-api.binance.vision); Kraken for XMR and Crypto.com perps for gold/silver (not on Binance spot)."""
import json, sys, time, urllib.request, datetime as dt
import numpy as np, pandas as pd
from system4h import score
import fetch as cdc

TESTED = {"BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"}   # coins the audit covered
SRC = {s: ("binance", s) for s in ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT",
                                    "TRXUSDT", "ZECUSDT", "HYPEUSDT"]}
SRC.update({"XMRUSDT": ("kraken", "XMRUSD"), "XAUUSDT": ("cdc", "XAUUSD-PERP"), "XAGUSDT": ("cdc", "XAGUSD-PERP")})

def get(url):
    for a in range(4):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 strategy-lab"}), timeout=20))
        except Exception: time.sleep(2 ** a)
    raise RuntimeError(url)

def binance(sym):
    k = get(f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval=4h&limit=1000")
    df = pd.DataFrame([x[:6] for x in k], columns=["t", "open", "high", "low", "close", "volume"]).astype(float)
    df["t"] = pd.to_datetime(df.t, unit="ms", utc=True)
    return df.set_index("t").sort_index()

def okx(inst, bars=800):
    rows, after = [], ""
    while len(rows) < bars:
        d = get(f"https://www.okx.com/api/v5/market/history-candles?instId={inst}&bar=4H&limit=100{after}")["data"]
        if not d: break
        rows += d; after = f"&after={d[-1][0]}"; time.sleep(0.15)
    df = pd.DataFrame([r[:6] for r in rows], columns=["t", "open", "high", "low", "close", "volume"]).astype(float)
    df["t"] = pd.to_datetime(df.t, unit="ms", utc=True)
    return df.drop_duplicates("t").set_index("t").sort_index()

def kraken(pair):
    r = get(f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=240")["result"]
    k = [v for key, v in r.items() if key != "last"][0]
    df = pd.DataFrame([x[:5] + [x[6]] for x in k], columns=["t", "open", "high", "low", "close", "volume"]).astype(float)
    df["t"] = pd.to_datetime(df.t, unit="s", utc=True)
    return df.set_index("t").sort_index()

def load(sym):
    kind, inst = SRC[sym]
    if kind == "binance": return binance(inst)
    if kind == "okx": return okx(inst)
    if kind == "kraken": return kraken(inst)
    start = int((time.time() - 200 * 86400) * 1000)
    return cdc.fetch(inst, "4h", start)

out = {}
for sym in SRC:
    try:
        df = load(sym)
        df = df[df.index < pd.Timestamp.now(tz="UTC").floor("4h")]          # closed candles only
        if len(df) < 400: raise ValueError(f"only {len(df)} bars")
        if df.index[-1] < pd.Timestamp.now(tz="UTC") - pd.Timedelta("1D"): raise ValueError(f"stale data, last bar {df.index[-1]}")
        sc = float(score(df).iloc[-1])
        out[sym] = {"dir": 1 if sc >= 0.5 else -1, "score": round(sc, 2), "rulesUp": int(round(sc * 10)),
                    "bar": df.index[-1].isoformat(), "bars": len(df), "src": SRC[sym][0], "tested": sym in TESTED}
    except Exception as e:
        out[sym] = {"dir": 0, "error": str(e)[:120], "src": SRC[sym][0], "tested": sym in TESTED}
    print(sym, out[sym])
doc = {"asOf": int(time.time() * 1000), "rows": out,
       "method": "4S trend topluluğu: 10 kural (fiyat>SMA 50/100/200/400, momentum 30/90/180, EMA 12/50, 21/100, 50/200). 5+ kural yükselişte = LONG, altı = SHORT. Kaynak: strategy-lab/system4h.py"}
json.dump(doc, open(sys.argv[1], "w"))
