import warnings; warnings.filterwarnings("ignore")
import pandas as pd, numpy as np
from lab import *

def run(tf):
    data, ann = load(tf), BARS[tf]
    rows, port = [], {}
    for name, (fn, params) in STRATS.items():
        per = {}
        for coin, df in data.items():
            r, _ = walk_forward(df, fn, params, ann)
            per[coin] = r
            rows.append(dict(tf=tf, strategy=name, coin=coin, **stats(r, ann)))
        p = pd.DataFrame(per).mean(axis=1, skipna=True)   # equal-weight portfolio across coins
        port[name] = p
    return pd.DataFrame(rows), pd.DataFrame(port)

if __name__ == "__main__":
    out = []
    for tf in ["1D", "4h"]:
        rows, port = run(tf)
        port.to_csv(f"results_portfolio_returns_{tf}.csv"); rows.to_csv(f"results_per_coin_{tf}.csv", index=False)
        ann = BARS[tf]
        summ = pd.DataFrame({k: stats(port[k], ann) for k in port}).T
        summ["coins_beating_BH_sharpe"] = [
            f"{(rows[rows.strategy==k].set_index('coin').Sharpe > rows[rows.strategy=='buy_hold'].set_index('coin').Sharpe).sum()}/{rows.coin.nunique()}"
            for k in summ.index]
        print(f"\n=== {tf}  OUT-OF-SAMPLE, equal-weight portfolio, {port.index[0].date()} -> {port.index[-1].date()} ===")
        print(summ.sort_values("Sharpe", ascending=False).round(3).to_string())
