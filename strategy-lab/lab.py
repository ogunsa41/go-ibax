"""Strategy lab: strategy library + realistic backtester + walk-forward validation.

Rules that keep results honest:
  * signal computed on bar t's close, position held from bar t+1 (no look-ahead)
  * every change in position pays COST (fee + slippage) per unit traded
  * parameters are chosen ONLY on past data (walk-forward); reported numbers are out-of-sample
"""
import glob, itertools, os
import numpy as np, pandas as pd

COST = 0.0010          # 0.10% per side (taker fee ~0.075% + slippage)
BARS = {"1D": 365, "4h": 6 * 365}

def load(tf="1D"):
    out = {}
    for f in sorted(glob.glob(f"data/*_{tf}.csv")):
        out[os.path.basename(f).split(f"_{tf}")[0]] = pd.read_csv(f, index_col=0, parse_dates=True)
    return out

# ---------- indicators ----------
def ema(s, n): return s.ewm(span=n, adjust=False).mean()
def rsi(c, n):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)
def atr(df, n):
    pc = df.close.shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

# ---------- strategies: return target position series (1 long, 0 flat, -1 short) ----------
def s_buyhold(df): return pd.Series(1.0, df.index)

def s_sma_cross(df, fast=20, slow=100):
    return (df.close.rolling(fast).mean() > df.close.rolling(slow).mean()).astype(float)

def s_ema_cross(df, fast=12, slow=50):
    return (ema(df.close, fast) > ema(df.close, slow)).astype(float)

def s_price_sma(df, n=100):
    return (df.close > df.close.rolling(n).mean()).astype(float)

def s_donchian(df, entry=55, exit=20):          # Turtle-style breakout
    hi = df.high.rolling(entry).max().shift(); lo = df.low.rolling(exit).min().shift()
    pos = pd.Series(np.nan, df.index)
    pos[df.close > hi] = 1; pos[df.close < lo] = 0
    return pos.ffill().fillna(0)

def s_tsmom(df, n=30):                          # time-series momentum
    return (df.close.pct_change(n) > 0).astype(float)

def s_macd(df, f=12, s=26, sig=9):
    m = ema(df.close, f) - ema(df.close, s)
    return (m > ema(m, sig)).astype(float)

def s_rsi_mr(df, n=14, lo=30, hi=55):           # mean reversion: buy oversold, exit on recovery
    r = rsi(df.close, n); pos = pd.Series(np.nan, df.index)
    pos[r < lo] = 1; pos[r > hi] = 0
    return pos.ffill().fillna(0)

def s_bb_mr(df, n=20, k=2.0):                   # Bollinger mean reversion
    m = df.close.rolling(n).mean(); sd = df.close.rolling(n).std()
    pos = pd.Series(np.nan, df.index)
    pos[df.close < m - k * sd] = 1; pos[df.close > m] = 0
    return pos.ffill().fillna(0)

def s_supertrend(df, n=10, mult=3.0):
    a = atr(df, n); mid = (df.high + df.low) / 2
    up, dn = (mid - mult * a).values, (mid + mult * a).values
    c = df.close.values; trend = np.zeros(len(c)); fu, fd = up.copy(), dn.copy()
    for i in range(1, len(c)):
        if np.isnan(up[i]): continue
        fu[i] = max(up[i], fu[i-1]) if c[i-1] > fu[i-1] else up[i]
        fd[i] = min(dn[i], fd[i-1]) if c[i-1] < fd[i-1] else dn[i]
        trend[i] = 1 if c[i] > fd[i-1] else (0 if c[i] < fu[i-1] else trend[i-1])
    return pd.Series(trend, df.index)

def s_trend_voltarget(df, n=50, target=0.5):    # trend filter + volatility-scaled size (max 1x)
    vol = df.close.pct_change().rolling(20).std() * np.sqrt(365)
    return ((df.close > ema(df.close, n)).astype(float) * (target / vol).clip(upper=1)).fillna(0)

def s_long_short(df, fast=20, slow=100):        # SMA cross, long AND short
    return np.sign(df.close.rolling(fast).mean() - df.close.rolling(slow).mean()).fillna(0)

STRATS = {
    "buy_hold":      (s_buyhold, {}),
    "sma_cross":     (s_sma_cross, {"fast": [10, 20, 50], "slow": [50, 100, 200]}),
    "ema_cross":     (s_ema_cross, {"fast": [8, 12, 21], "slow": [34, 50, 100]}),
    "price>sma":     (s_price_sma, {"n": [20, 50, 100, 200]}),
    "donchian":      (s_donchian, {"entry": [20, 55, 100], "exit": [10, 20, 50]}),
    "tsmom":         (s_tsmom, {"n": [10, 30, 60, 90]}),
    "macd":          (s_macd, {"f": [8, 12], "s": [26, 50], "sig": [9]}),
    "rsi_meanrev":   (s_rsi_mr, {"n": [2, 14], "lo": [10, 20, 30], "hi": [50, 70]}),
    "bb_meanrev":    (s_bb_mr, {"n": [20, 50], "k": [1.5, 2.0, 2.5]}),
    "supertrend":    (s_supertrend, {"n": [10, 20], "mult": [2.0, 3.0, 4.0]}),
    "trend_voltgt":  (s_trend_voltarget, {"n": [20, 50, 100], "target": [0.4, 0.6]}),
    "sma_longshort": (s_long_short, {"fast": [10, 20, 50], "slow": [50, 100, 200]}),
}

def grid(params):
    keys = list(params)
    return [dict(zip(keys, v)) for v in itertools.product(*params.values())] or [{}]

# ---------- backtest ----------
def returns(df, pos):
    held = pos.shift().fillna(0)                      # trade at next bar
    r = held * df.close.pct_change().fillna(0)
    return r - held.diff().abs().fillna(held.abs()) * COST

def stats(r, ann):
    r = r.dropna()
    if len(r) < 2 or r.std() == 0: return dict(CAGR=0, Sharpe=0, MaxDD=0, Calmar=0)
    eq = (1 + r).cumprod(); yrs = len(r) / ann
    cagr = eq.iloc[-1] ** (1 / yrs) - 1; dd = (eq / eq.cummax() - 1).min()
    return dict(CAGR=cagr, Sharpe=r.mean() / r.std() * np.sqrt(ann), MaxDD=dd,
                Calmar=cagr / abs(dd) if dd else 0)

def sharpe(r, ann):
    s = r.std(); return 0 if s == 0 or np.isnan(s) else r.mean() / s * np.sqrt(ann)

# ---------- walk-forward ----------
def walk_forward(df, fn, params, ann, train=730, test=182):
    """Re-optimise every `test` days on the previous `train` days; return stitched OOS returns."""
    train, test = int(train * ann / 365), int(test * ann / 365)
    cands = [(p, returns(df, fn(df, **p))) for p in grid(params)]   # signals are causal, so precompute
    oos, chosen = [], []
    for start in range(train, len(df), test):
        tr = slice(start - train, start); te = slice(start, start + test)
        best = max(cands, key=lambda c: sharpe(c[1].iloc[tr], ann))
        oos.append(best[1].iloc[te]); chosen.append(best[0])
    return pd.concat(oos), chosen
