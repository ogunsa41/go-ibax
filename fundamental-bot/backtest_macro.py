"""Piyasa rejimi bileşenlerinin BTC/ETH üzerindeki etkisini geçmiş günlük veride test eder.

Her sinyal bir günün kapanışında hesaplanır ve ertesi günün getirisine uygulanır (ileriye bakma yok).
Kurallar 2018-2022'de bakılarak seçilmedi; sabit, yaygın eşikler kullanıldı. 2023 sonrası ayrıca raporlanır.
"""
import json, urllib.request, math
import pandas as pd, numpy as np

UA = {"User-Agent": "Mozilla/5.0"}

def yahoo(sym, rng="10y"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval=1d"
    d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))["chart"]["result"][0]
    s = pd.Series(d["indicators"]["quote"][0]["close"], index=pd.to_datetime(d["timestamp"], unit="s").normalize())
    return s[~s.index.duplicated(keep="last")].dropna()

def fng():
    d = json.load(urllib.request.urlopen(urllib.request.Request("https://api.alternative.me/fng/?limit=0", headers=UA), timeout=30))["data"]
    return pd.Series({pd.to_datetime(int(x["timestamp"]), unit="s").normalize(): int(x["value"]) for x in d}).sort_index()

import urllib.parse
def load():
    px = {k: yahoo(v) for k, v in {"BTC": "BTC-USD", "ETH": "ETH-USD", "SPX": "^GSPC", "VIX": "^VIX", "DXY": "DX-Y.NYB", "US10Y": "^TNX", "GOLD": "GC=F"}.items()}
    df = pd.DataFrame(px)
    df["FNG"] = fng()
    df = df.loc["2018-03-01":]
    macro = ["SPX", "VIX", "DXY", "US10Y", "GOLD"]
    df[macro] = df[macro].ffill()          # hafta sonu: son bilinen makro değer (kripto 7/24)
    df["FNG"] = df["FNG"].ffill()
    return df.dropna(subset=["BTC", "SPX", "VIX", "DXY", "US10Y"])

def signals(df):
    s = pd.DataFrame(index=df.index)
    s["spx_trend"] = np.where(df.SPX > df.SPX.rolling(50).mean(), 1, -1)
    s["vix_calm"] = np.where(df.VIX < 20, 1, np.where(df.VIX > 28, -1, 0))
    s["dxy_weak"] = np.where(df.DXY < df.DXY.rolling(50).mean(), 1, -1)
    s["yield_fall"] = np.where(df.US10Y.diff(20) < 0, 1, -1)
    s["fng_contra"] = np.where(df.FNG <= 20, 1, np.where(df.FNG >= 80, -1, 0))
    s["btc_trend"] = np.where(df.BTC > df.BTC.rolling(50).mean(), 1, -1)
    s["macro_score"] = s[["spx_trend", "vix_calm", "dxy_weak", "yield_fall"]].sum(axis=1)
    return s

def stats(r):
    r = r.dropna()
    if len(r) < 30: return dict(n=len(r))
    eq = (1 + r).cumprod(); yrs = len(r) / 365
    return dict(n=len(r), cagr=eq.iloc[-1] ** (1 / yrs) - 1, sharpe=r.mean() / r.std() * math.sqrt(365) if r.std() else 0,
                maxdd=(eq / eq.cummax() - 1).min(), hit=(r[r != 0] > 0).mean() if (r != 0).any() else float("nan"))

def run():
    df = load(); s = signals(df)
    cost = 0.001
    out = []
    for coin in ["BTC", "ETH"]:
        ret = df[coin].pct_change().shift(-1)            # yarının getirisi
        rules = {
            "al-tut": pd.Series(1, index=df.index),
            "SPX trendi": (s.spx_trend > 0).astype(int),
            "VIX sakin (<20)": (s.vix_calm > 0).astype(int),
            "VIX > 28 değil": (s.vix_calm >= 0).astype(int),
            "DXY zayıf": (s.dxy_weak > 0).astype(int),
            "Faiz düşüyor": (s.yield_fall > 0).astype(int),
            "Makro skor >= 1": (s.macro_score >= 1).astype(int),
            "Makro skor >= 2": (s.macro_score >= 2).astype(int),
            "Korku <=20 al (kontra)": (s.fng_contra > 0).astype(int),
            "Coin trendi": (s.btc_trend > 0).astype(int) if coin == "BTC" else (df.ETH > df.ETH.rolling(50).mean()).astype(int),
            "Coin trendi + makro >= 0": ((df[coin] > df[coin].rolling(50).mean()) & (s.macro_score >= 0)).astype(int),
        }
        for name, pos in rules.items():
            pnl = pos * ret - pos.diff().abs().fillna(0) * cost
            for per, a, b in [("2018-2022", "2018-06-01", "2022-12-31"), ("2023-2026", "2023-01-01", None)]:
                st = stats(pnl.loc[a:b]); st.update(coin=coin, kural=name, donem=per, maruz=pos.loc[a:b].mean())
                out.append(st)
    t = pd.DataFrame(out)
    pd.set_option("display.width", 200)
    for coin in ["BTC", "ETH"]:
        for per in ["2018-2022", "2023-2026"]:
            x = t[(t.coin == coin) & (t.donem == per)].set_index("kural")[["cagr", "sharpe", "maxdd", "maruz"]]
            print(f"\n== {coin} {per} ==\n" + x.round(3).to_string())
    # durum: bugünkü göstergeler
    print("\nSon değerler:\n", df.tail(1).T.round(2).to_string(), "\n", s.tail(1).T.to_string())
    return t

if __name__ == "__main__":
    run()
