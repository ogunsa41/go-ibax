"""The combined system ("Trend Ensemble Rotation").

1. Per-coin trend score in [0,1] = average of 11 trend rules over many lookbacks
   (price>SMA, time-series momentum, Donchian breakout). No parameter is optimised:
   averaging many lookbacks removes the need to pick 'the best' one.
2. Regime filter: altcoins are only held when BTC's own trend score >= 0.5.
3. Rotation: each rebalance, hold the TOP_K coins by 90-day momentum among those with score > 0.
4. Sizing: weight = score / volatility, then the whole book is scaled to TARGET_VOL
   annualised volatility, gross exposure capped at 100% (no leverage, long-only, spot).
5. Rebalance every REBAL days; costs charged on every unit of turnover.
"""
import warnings; warnings.filterwarnings("ignore")
import sys, numpy as np, pandas as pd
from lab import load, stats, COST, s_price_sma, s_tsmom, s_donchian

TOP_K, TARGET_VOL, REBAL = 4, 0.40, 7

def trend_score(df):
    rules = [s_price_sma(df, n) for n in (20, 50, 100, 200)] + \
            [s_tsmom(df, n) for n in (10, 30, 60, 90)] + \
            [s_donchian(df, e, x) for e, x in ((20, 10), (55, 20), (100, 50))]
    return pd.concat(rules, axis=1).mean(axis=1)

def build(data, top_k=TOP_K, target_vol=TARGET_VOL, rebal=REBAL, cost=COST, regime=True):
    close = pd.DataFrame({k: v.close for k, v in data.items()})
    rets = close.pct_change()
    score = pd.DataFrame({k: trend_score(v) for k, v in data.items()}).reindex(close.index)
    score[close.isna()] = 0
    if regime:
        btc_on = (score["BTC_USDT"] >= 0.5).astype(float)
        for c in score:
            if c != "BTC_USDT": score[c] *= btc_on
    mom = close.pct_change(90)
    vol = rets.rolling(30).std() * np.sqrt(365)
    rank = mom.where(score > 0).rank(axis=1, ascending=False)
    raw = (score / vol).where(rank <= top_k).fillna(0)
    w = raw.div(raw.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
    # scale book to target vol using trailing covariance proxy (vol of the weighted basket)
    port_vol = (w.shift() * rets).sum(axis=1).rolling(30).std() * np.sqrt(365)
    basket_vol = (w * vol).sum(axis=1)                         # conservative (corr=1) estimate
    scale = (target_vol / basket_vol.replace(0, np.nan)).clip(upper=1).fillna(0)
    w = w.mul(scale, axis=0)
    # rebalance only every `rebal` days
    mask = pd.Series(np.arange(len(w)) % rebal == 0, w.index)
    w = w.where(mask).ffill().fillna(0)
    held = w.shift().fillna(0)
    gross = (held * rets.fillna(0)).sum(axis=1)
    turnover = held.diff().abs().sum(axis=1).fillna(held.abs().sum(axis=1))
    return gross - turnover * cost, held

if __name__ == "__main__":
    data = load("1D")
    start = sys.argv[1] if len(sys.argv) > 1 else "2021-06-01"   # after 200-day warm-up
    def show(label, r):
        s = stats(r[start:], 365); print(f"{label:42s} CAGR {s['CAGR']:7.1%}  Sharpe {s['Sharpe']:5.2f}  MaxDD {s['MaxDD']:7.1%}  Calmar {s['Calmar']:5.2f}")
    r, held = build(data)
    close = pd.DataFrame({k: v.close for k, v in data.items()})
    print(f"Period {start} -> {close.index[-1].date()}\n")
    show("SYSTEM (default)", r)
    show("Benchmark: BTC buy&hold", close.BTC_USDT.pct_change().fillna(0))
    show("Benchmark: equal-weight all coins B&H", close.pct_change().mean(axis=1).fillna(0))
    print("\n-- robustness: change one knob at a time --")
    for k in (2, 3, 5, 10): show(f"top_k={k}", build(data, top_k=k)[0])
    for v in (0.25, 0.6, 1.0): show(f"target_vol={v}", build(data, target_vol=v)[0])
    for d in (1, 3, 14): show(f"rebal every {d}d", build(data, rebal=d)[0])
    show("no BTC regime filter", build(data, regime=False)[0])
    show("costs x3 (0.30%/side)", build(data, cost=0.003)[0])
    print("\n-- calendar years --")
    yr = r[start:].groupby(r[start:].index.year).apply(lambda x: (1 + x).prod() - 1)
    bh = close.BTC_USDT.pct_change()[start:]; bhy = bh.groupby(bh.index.year).apply(lambda x: (1 + x).prod() - 1)
    print(pd.DataFrame({"system": yr, "BTC_BH": bhy}).map(lambda x: f"{x:.1%}").to_string())
    print(f"\navg gross exposure: {held[start:].sum(axis=1).mean():.0%}")
    print("current target weights:", held.iloc[-1][held.iloc[-1] > 0].round(3).to_dict() or "CASH")
    r.to_csv("results_system_returns.csv")
