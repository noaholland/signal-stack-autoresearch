"""Data audit for data/xasset/<SYM>: non-8h funding prints, days with != 3 prints, big spot/perp gaps."""
import sys
import pandas as pd

SYM = sys.argv[1]
D = f"data/xasset/{SYM}"
f = pd.read_csv(f"{D}/funding.csv", parse_dates=["time"])
dt_ = f.time.diff()
odd = f[dt_ != pd.Timedelta(hours=8)].iloc[1:]
print("non-8h prints:", len(odd))
if len(odd):
    print("  first", odd.time.iloc[0], "last", odd.time.iloc[-1])
    print("  by month:", odd.time.dt.strftime("%Y-%m").value_counts().sort_index().to_dict())
f["day"] = (f.time - pd.Timedelta(seconds=1)).dt.strftime("%Y-%m-%d")
c = f.groupby("day").size()
bad = c[c != 3]
print("days with !=3 prints:", len(bad), bad.to_dict() if len(bad) < 40 else bad.index[[0, -1]].tolist())
s = pd.read_csv(f"{D}/spot_1d.csv").set_index("date").close
p = pd.read_csv(f"{D}/perp_1d.csv").set_index("date").close
m = pd.DataFrame({"spot": s, "perp": p}).dropna()
for d in ["2022-11-08", "2022-11-09", "2022-11-10", "2022-11-11"]:
    if d in m.index:
        print(d, m.loc[d].to_dict())
print("max |spot/perp-1|:", (m.spot / m.perp - 1).abs().max(), (m.spot / m.perp - 1).abs().idxmax())
