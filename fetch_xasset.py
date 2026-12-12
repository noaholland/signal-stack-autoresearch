"""Fetch public Binance data for another symbol into data/xasset/<SYM>/ (same endpoints and
filters as fetch_data.py, symbol parameterised). Usage: python fetch_xasset.py ETHUSDT
"""
import json, subprocess, sys, time, os
import pandas as pd

SYM = sys.argv[1]
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "xasset", SYM)
os.makedirs(DATA, exist_ok=True)
DAY = 86_400_000


def get(url):
    for attempt in range(4):
        out = subprocess.run(["curl", "-s", "--max-time", "30", url], capture_output=True, text=True).stdout
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"bad body from {url}: {out[:200]}")


def klines(base, limit, start_ms):
    rows, start = [], start_ms
    while True:
        page = get(f"{base}?symbol={SYM}&interval=1d&startTime={start}&limit={limit}")
        if isinstance(page, dict):
            raise RuntimeError(page)
        if not page:
            break
        rows += page
        if len(page) < limit:
            break
        start = page[-1][0] + DAY
        time.sleep(0.3)
    cols = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume",
            "trades", "taker_base", "taker_quote", "ignore"]
    df = pd.DataFrame(rows, columns=cols).drop(columns="ignore")
    for c in ["open", "high", "low", "close", "volume", "quote_volume", "taker_base", "taker_quote"]:
        df[c] = df[c].astype(float)
    now_ms = int(time.time() * 1000)
    df = df[df.close_time < now_ms].drop_duplicates("open_time")
    df["date"] = pd.to_datetime(df.open_time, unit="ms").dt.strftime("%Y-%m-%d")
    return df


def funding(start_ms):
    rows, start = [], start_ms
    while True:
        page = get(f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={SYM}&startTime={start}&limit=1000")
        if isinstance(page, dict):
            raise RuntimeError(page)
        if not page:
            break
        rows += page
        if len(page) < 1000:
            break
        start = page[-1]["fundingTime"] + 1
        time.sleep(0.65)
    df = pd.DataFrame(rows)
    df["fundingRate"] = df.fundingRate.astype(float)
    df["time"] = pd.to_datetime(df.fundingTime, unit="ms").dt.round("h")
    df = df.drop_duplicates("time")[["time", "fundingRate", "markPrice"]]
    return df


if __name__ == "__main__":
    s = klines("https://api.binance.com/api/v3/klines", 1000, 1502928000000)  # 2017-08-17
    s.to_csv(f"{DATA}/spot_1d.csv", index=False)
    print("spot", len(s), s.date.iloc[0], s.date.iloc[-1])
    p = klines("https://fapi.binance.com/fapi/v1/klines", 1500, 1567900800000)  # 2019-09-08
    p.to_csv(f"{DATA}/perp_1d.csv", index=False)
    print("perp", len(p), p.date.iloc[0], p.date.iloc[-1], "zero-vol bars", int((p.quote_volume == 0).sum()))
    f = funding(1567900800000)
    f.to_csv(f"{DATA}/funding.csv", index=False)
    print("funding", len(f), f.time.iloc[0], f.time.iloc[-1])
    print("funding interval counts:\n", f.time.diff().dropna().value_counts().to_string())
    # spot vs perp sanity: |spot ret - perp ret| > 20% on shared days
    m = s.set_index("date").close.pct_change().to_frame("s").join(p.set_index("date").close.pct_change().rename("p"), how="inner")
    big = m[(m.s - m.p).abs() > 0.2]
    print("spot/perp return gaps >20%:", len(big), big.index.tolist()[:10])
