"""Current signal per coin for the dashboard: writes signals.json ({rows, meta})."""
import json, sys, datetime as dt
import numpy as np, pandas as pd
from lab import load, stats
from system4h import score, build, ANN

data = load("4h"); rows = []
for c, df in data.items():
    s = score(df); r = df.close.pct_change()
    vol = r.rolling(180).std() * np.sqrt(ANN)
    pos = float((s * (0.5 / vol).clip(upper=1)).iloc[-1])
    sysr = build({c: df})[0]["2021-10-01":]; bh = r.fillna(0)["2021-10-01":]
    sc = float(s.iloc[-1])
    rows.append({
        "coin": c.replace("_USDT", ""), "instrument": c,
        "direction": "LONG" if sc >= 0.5 else "SHORT",
        "score": round(sc, 2), "rules_up": int(round(sc * 10)),
        "position_pct": round(pos * 100, 1),
        "close": float(df.close.iloc[-1]),
        "change_7d_pct": round(float(df.close.iloc[-1] / df.close.iloc[-43] - 1) * 100, 1),
        "bar_time": df.index[-1].isoformat(),
        "system_sharpe": round(stats(sysr, ANN)["Sharpe"], 2),
        "bh_sharpe": round(stats(bh, ANN)["Sharpe"], 2),
        "in_original_test": c in ("BTC_USDT", "ETH_USDT", "SOL_USDT"),
    })
rows.sort(key=lambda x: -x["score"])
code = "".join(open(f).read() for f in ("signals.py",))
meta = [{"label": "signals.py", "value": code, "type": "code", "lang": "python"},
        {"label": "Uses", "value": "lab.py, system4h.py (github ogunsa41/go-ibax, branch claude/gracious-goodall-wqxbc6, strategy-lab/)"},
        {"label": "Input", "value": "Crypto.com Exchange public 4h candles, 2021-07 → " + max(r["bar_time"] for r in rows)},
        {"label": "Computed at", "value": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}]
json.dump({"rows": rows, "meta": meta}, open(sys.argv[1] if len(sys.argv) > 1 else "signals.json", "w"))
print(pd.DataFrame(rows)[["coin","direction","score","position_pct","close","change_7d_pct","bar_time","system_sharpe","bh_sharpe"]].to_string())
