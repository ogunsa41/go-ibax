"""Candidate system: 4h trend ensemble on BTC/ETH/SOL, long-only spot, vol-scaled.
No optimised parameters: signal = average of trend rules over a fixed spread of lookbacks."""
import warnings; warnings.filterwarnings("ignore")
import sys, numpy as np, pandas as pd
import lab
from lab import load, stats, ema, s_price_sma, s_tsmom, s_ema_cross

ANN = lab.BARS["4h"]

def score(df):
    rules = [s_price_sma(df, n) for n in (50, 100, 200, 400)] + \
            [s_tsmom(df, n) for n in (30, 90, 180)] + \
            [s_ema_cross(df, f, s) for f, s in ((12, 50), (21, 100), (50, 200))]
    return pd.concat(rules, axis=1).mean(axis=1)

def build(data, target_vol=0.5, cost=lab.COST, band=0.10, coins=None):
    coins = coins or list(data)
    out = {}
    for c in coins:
        df = data[c]; r = df.close.pct_change()
        vol = r.rolling(6 * 30).std() * np.sqrt(ANN)
        tgt = (score(df) * (target_vol / vol).clip(upper=1)).fillna(0).values
        pos = np.zeros(len(tgt)); cur = 0.0
        for i, t in enumerate(tgt):                 # no-trade band cuts turnover
            if abs(t - cur) > band or (t == 0 and cur != 0): cur = t
            pos[i] = cur
        held = pd.Series(pos, df.index).shift().fillna(0)
        out[c] = held * r.fillna(0) - held.diff().abs().fillna(0) * cost
    return pd.DataFrame(out).mean(axis=1), pd.DataFrame(out)

if __name__ == "__main__":
    data = load("4h")
    close = pd.DataFrame({k: v.close for k, v in data.items()})
    bh = close.pct_change().fillna(0).mean(axis=1)
    start = "2021-10-01"   # after 400-bar warm-up
    def show(label, r, a=start, b=None):
        s = stats(r[a:b], ANN); print(f"{label:34s} CAGR {s['CAGR']:7.1%}  Sharpe {s['Sharpe']:5.2f}  MaxDD {s['MaxDD']:7.1%}")
    r, per = build(data)
    print(f"{start} -> {close.index[-1].date()}")
    show("SYSTEM 4h trend ensemble", r); show("Equal-weight B&H BTC/ETH/SOL", bh)
    for c in per: show(f"  {c} only", per[c]); show(f"  {c} B&H", close[c].pct_change().fillna(0))
    print("\nsub-periods (system | B&H)")
    for a, b in (("2021-10-01", "2022-12-31"), ("2023-01-01", "2024-12-31"), ("2025-01-01", None)):
        show(f"  sys {a[:4]}-{(b or 'now')[:4]}", r, a, b); show(f"  B&H {a[:4]}-{(b or 'now')[:4]}", bh, a, b)
    print("\nrobustness")
    for v in (0.3, 0.8): show(f"target_vol={v}", build(data, target_vol=v)[0])
    for bd in (0.0, 0.2): show(f"band={bd}", build(data, band=bd)[0])
    show("costs x2 (0.20%)", build(data, cost=0.002)[0]); show("costs x3 (0.30%)", build(data, cost=0.003)[0])
    yr = r[start:].groupby(r[start:].index.year).apply(lambda x: (1+x).prod()-1)
    byr = bh[start:].groupby(bh[start:].index.year).apply(lambda x: (1+x).prod()-1)
    print(pd.DataFrame({"system": yr, "B&H": byr}).map(lambda x: f"{x:.1%}").to_string())
    print("current scores:", {c: round(score(data[c]).iloc[-1], 2) for c in data})
    r.to_csv("results_system4h_returns.csv")
