"""Adversarial audit of system4h: try to prove the result is an artefact."""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from scipy import stats as st
import lab, system4h
from lab import load, stats
from system4h import score, build, ANN

START = "2021-10-01"
ORIG = ["BTC_USDT", "ETH_USDT", "SOL_USDT"]
data = load("4h")
NEW = [c for c in data if c not in ORIG]
def sh(r): r = r[START:]; return r.mean() / r.std() * np.sqrt(ANN)
def line(label, r):
    s = stats(r[START:], ANN); print(f"  {label:40s} CAGR {s['CAGR']:7.1%}  Sharpe {s['Sharpe']:5.2f}  MaxDD {s['MaxDD']:7.1%}")

print("A. DATA INTEGRITY")
for c, df in data.items():
    d = df.index.to_series().diff().dt.total_seconds().div(3600)
    print(f"  {c:10s} bars {len(df)}  dup {df.index.duplicated().sum()}  gaps>4h {(d > 4).sum()}  "
          f"bad OHLC {((df.high < df[['open','close']].max(axis=1)) | (df.low > df[['open','close']].min(axis=1)) | (df.close <= 0)).sum()}  "
          f"max|ret| {df.close.pct_change().abs().max():.1%}")

print("\nB. LOOK-AHEAD / CAUSALITY")
df = data["BTC_USDT"]; full = score(df); bad = 0
for n in (3000, 6000, 9000):
    bad += (score(df.iloc[:n]) - full.iloc[:n]).abs().gt(1e-12).sum()
print(f"  score on truncated history differs from full-history score at {bad} bars (0 = no future leakage)")

base, per = build(data, coins=ORIG)
print("\nC. EXECUTION REALISM (original 3 coins)")
line("as reported (close->close, 0.10%)", base)
# enter/exit at NEXT bar's OPEN instead of the signal bar's close
def build_open(coins, delay=0, cost=lab.COST):
    out = {}
    for c in coins:
        d = data[c]; _, p = build({c: d}, cost=0); 
        pos = per_pos(c, d).shift(delay)
        r_oo = d.open.shift(-1) / d.open - 1          # return from open t to open t+1
        held = pos.shift().fillna(0)                  # decided at close t-1, filled at open t
        out[c] = (held * r_oo).fillna(0) - held.diff().abs().fillna(0) * cost
    return pd.DataFrame(out).mean(axis=1)
def per_pos(c, d):
    r = d.close.pct_change(); vol = r.rolling(180).std() * np.sqrt(ANN)
    tgt = (score(d) * (0.5 / vol).clip(upper=1)).fillna(0).values; pos = np.zeros(len(tgt)); cur = 0.0
    for i, t in enumerate(tgt):
        if abs(t - cur) > 0.10 or (t == 0 and cur != 0): cur = t
        pos[i] = cur
    return pd.Series(pos, d.index)
line("fill at next-bar OPEN", build_open(ORIG))
line("fill one full bar (4h) LATE", build_open(ORIG, delay=1))
line("fill one day (6 bars) LATE", build_open(ORIG, delay=6))

print("\nD. COINS THE SYSTEM NEVER SAW (survivorship / selection test)")
newr, newper = build(data, coins=NEW)
bh_new = pd.DataFrame({c: data[c].close.pct_change() for c in NEW}).fillna(0).mean(axis=1)
line("SYSTEM on 7 unseen coins", newr); line("B&H on 7 unseen coins", bh_new)
for c in NEW:
    print(f"    {c:10s} system Sharpe {sh(newper[c]):5.2f} | B&H Sharpe {sh(data[c].close.pct_change().fillna(0)):5.2f}")
allr = build(data)[0]; line("SYSTEM on all 10 coins", allr)

print("\nE. IS IT JUST LESS EXPOSURE? (exposure- and vol-matched benchmarks)")
pos = pd.DataFrame({c: per_pos(c, data[c]) for c in ORIG})[START:]
expo = pos.mean().mean(); bh = pd.DataFrame({c: data[c].close.pct_change() for c in ORIG}).fillna(0).mean(axis=1)
volm = base[START:].std() / bh[START:].std()
print(f"  average exposure {expo:.0%}")
line(f"B&H scaled to {expo:.0%} exposure", bh * expo); line(f"B&H scaled to same vol ({volm:.0%})", bh * volm)

print("\nF. RANDOM-TIMING TEST (same positions, shifted in time -> keeps exposure & turnover, kills timing)")
rng = np.random.default_rng(0); rets = {c: data[c].close.pct_change().fillna(0) for c in ORIG}
fullpos = {c: per_pos(c, data[c]) for c in ORIG}; sims = []
for _ in range(1000):
    o = {}
    for c in ORIG:
        p = fullpos[c].values; k = rng.integers(180, len(p) - 180)
        held = pd.Series(np.roll(p, k), fullpos[c].index).shift().fillna(0)
        o[c] = held * rets[c] - held.diff().abs().fillna(0) * lab.COST
    sims.append(sh(pd.DataFrame(o).mean(axis=1)))
sims = np.array(sims); real = sh(base)
print(f"  real Sharpe {real:.2f} | random-timing Sharpe mean {sims.mean():.2f}, 95th pct {np.percentile(sims,95):.2f} | p-value {(sims >= real).mean():.3f}")

print("\nG. HOW CONFIDENT? (block-bootstrap 95% interval, 30-day blocks)")
r = base[START:].values; B = 180; nb = len(r) // B; bs = []
for _ in range(2000):
    idx = np.concatenate([np.arange(s, s + B) for s in rng.integers(0, len(r) - B, nb)])
    x = r[idx]; bs.append(x.mean() / x.std() * np.sqrt(ANN))
lo, hi = np.percentile(bs, [2.5, 97.5]); print(f"  Sharpe {real:.2f}, 95% CI [{lo:.2f}, {hi:.2f}],  P(Sharpe<=0) = {(np.array(bs) <= 0).mean():.1%}")

print("\nH. MULTIPLE-TESTING PENALTY (Deflated Sharpe Ratio, Bailey & Lopez de Prado)")
n = len(r); sk = st.skew(r); ku = st.kurtosis(r, fisher=False); srb = r.mean() / r.std()  # per-bar
for N in (10, 50, 150):
    # expected max Sharpe of N unskilled trials (per-bar), using cross-trial SR std ~ sqrt(1/n)
    emax = np.sqrt(1 / n) * ((1 - np.euler_gamma) * st.norm.ppf(1 - 1 / N) + np.euler_gamma * st.norm.ppf(1 - 1 / (N * np.e)))
    z = (srb - emax) * np.sqrt(n - 1) / np.sqrt(1 - sk * srb + (ku - 1) / 4 * srb ** 2)
    print(f"  if {N:3d} variants were tried: DSR = {st.norm.cdf(z):.1%} probability the true Sharpe > 0")

print("\nI. START-DATE SENSITIVITY (system vs B&H Sharpe, start each quarter)")
for s in pd.date_range("2021-10-01", "2025-01-01", freq="QS", tz="UTC"):
    a, b = base[s:], bh[s:]
    print(f"  from {s.date()}: system {a.mean()/a.std()*np.sqrt(ANN):5.2f} | B&H {b.mean()/b.std()*np.sqrt(ANN):5.2f} | system CAGR {((1+a).prod())**(ANN/len(a))-1:6.1%}")
