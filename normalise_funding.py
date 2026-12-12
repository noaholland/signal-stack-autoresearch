"""Normalise a funding file with non-8h prints to the 8h slot format eval.load() expects.

Each print at time t is assigned to the 8h slot ending at the first of 00:00/08:00/16:00 UTC >= t,
and prints in a slot are summed. Funding paid over the slot = sum of its prints, so every day's
total (and therefore eval's daily `fund`) is unchanged; only the count becomes 3.
Usage: python normalise_funding.py SOLUSDT   (reads funding_raw.csv, writes funding.csv)
"""
import sys
import pandas as pd

D = f"data/xasset/{sys.argv[1]}"
f = pd.read_csv(f"{D}/funding_raw.csv", parse_dates=["time"])
f["slot"] = f.time.dt.ceil("8h")                      # 8h grid is anchored at 00:00 UTC
g = f.groupby("slot").agg(fundingRate=("fundingRate", "sum"), n=("fundingRate", "size"), markPrice=("markPrice", "last")).reset_index()
print("slots with >1 print:", int((g.n > 1).sum()), "prints folded:", int(g.n.sum() - len(g)))
day = lambda t: (t - pd.Timedelta(seconds=1)).dt.strftime("%Y-%m-%d")
a = f.groupby(day(f.time)).fundingRate.sum()
b = g.groupby(day(g.slot)).fundingRate.sum()
print("max |daily total raw - normalised|:", float((a - b).abs().max()))
g.rename(columns={"slot": "time"})[["time", "fundingRate", "markPrice"]].to_csv(f"{D}/funding.csv", index=False)
