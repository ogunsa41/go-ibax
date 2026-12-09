"""Fetch historical OHLCV candles from Crypto.com Exchange public API (no key needed)."""
import json, sys, time, urllib.request
import pandas as pd

API = "https://api.crypto.com/exchange/v1/public/get-candlestick"
TF_MS = {"1h": 3600_000, "4h": 4 * 3600_000, "1D": 86400_000}

def fetch(inst, tf, start_ms):
    rows, end = {}, int(time.time() * 1000)
    while end > start_ms:
        url = f"{API}?instrument_name={inst}&timeframe={tf}&count=300&end_ts={end}"
        for attempt in range(4):
            try:
                d = json.load(urllib.request.urlopen(url, timeout=20))["result"]["data"]
                break
            except Exception as e:
                time.sleep(2 ** attempt)
        else:
            raise RuntimeError(url)
        if not d:
            break
        for c in d:
            rows[c["t"]] = c
        new_end = min(c["t"] for c in d) - 1
        if new_end >= end:
            break
        end = new_end
        time.sleep(0.12)
    df = pd.DataFrame(rows.values())
    df["t"] = pd.to_datetime(df["t"], unit="ms", utc=True)
    df = df.set_index("t").sort_index()[["o", "h", "l", "c", "v"]].astype(float)
    df.columns = ["open", "high", "low", "close", "volume"]
    return df[df.index >= pd.Timestamp(start_ms, unit="ms", tz="UTC")]

if __name__ == "__main__":
    tf = sys.argv[1]
    start = int(pd.Timestamp(sys.argv[2], tz="UTC").timestamp() * 1000)
    for inst in sys.argv[3:]:
        df = fetch(inst, tf, start)
        df.to_csv(f"data/{inst}_{tf}.csv")
        print(inst, tf, len(df), df.index[0], df.index[-1])
