"""Hand check for the cross-asset runs: one hold-out day's stack P&L rebuilt from the raw CSVs in
data/xasset/<SYM>/ with numpy only (independent of eval.load()/pnl() and strategy.py's pandas code),
matched to runs/xasset/<SYM>/holdout_daily.csv.   Usage: python handcheck_xasset.py ETHUSDT 2026-06-06
Same arithmetic as handcheck.py (the BTC check); only paths are parameterised.
"""
import csv, math, sys, datetime as dt
import numpy as np

SYM = sys.argv[1]
DAY = sys.argv[2] if len(sys.argv) > 2 else "2026-06-06"
D = dt.date.fromisoformat(DAY)
P = f"data/xasset/{SYM}"


def rows(path):
    with open(path) as fh:
        return list(csv.DictReader(fh))


spot = {r["date"]: float(r["close"]) for r in rows(f"{P}/spot_1d.csv")}
perp = {r["date"]: float(r["close"]) for r in rows(f"{P}/perp_1d.csv")}
prints = {r["time"]: float(r["fundingRate"]) for r in rows(f"{P}/funding.csv")}
iso = lambda d: d.isoformat()


def fund_day(d):
    keys = [f"{iso(d)} 08:00:00", f"{iso(d)} 16:00:00", f"{iso(d + dt.timedelta(days=1))} 00:00:00"]
    return [prints[k] for k in keys]


def position(t, verbose=False):
    c = spot[iso(t)]
    c42 = spot[iso(t - dt.timedelta(days=42))]
    trend = float(np.sign(c / c42 - 1))
    f = np.array([sum(fund_day(t - dt.timedelta(days=k))) for k in range(59, -1, -1)])
    f3 = f[-3:].mean()
    m60, sd60 = f.mean(), f.std(ddof=1)
    carry = -math.tanh((f3 - m60) / sd60)
    cal = 1.0 if (t + dt.timedelta(days=1)).weekday() >= 5 else 0.0
    closes = np.array([spot[iso(t - dt.timedelta(days=k))] for k in range(60, -1, -1)])
    vol = np.diff(np.log(closes)).std(ddof=1) * math.sqrt(365)
    scale = min(1.0, 0.2 / vol)
    raw = (trend + carry + cal) / 3
    pos = max(-1.0, min(1.0, raw * scale))
    if verbose:
        print(f"  close {iso(t)} = {c:.2f}, close 42d earlier = {c42:.2f} -> trend {trend:+.0f}")
        print(f"  funding: 3d mean {f3*1e4:.3f} bp/day, 60d mean {m60*1e4:.3f}, sd {sd60*1e4:.3f} "
              f"-> z {(f3-m60)/sd60:+.4f} -> carry {carry:+.5f}")
        print(f"  calendar (next day {(t + dt.timedelta(days=1)).strftime('%a')}) {cal:.0f}")
        print(f"  vol60 {vol:.4f} -> scale 0.2/vol = {scale:.5f}")
        print(f"  raw = ({trend:+.0f} {carry:+.5f} {cal:+.0f})/3 = {raw:+.5f}; position = raw x scale = {pos:+.6f}")
    return pos


print(f"{SYM} P&L day {DAY}: position set at close of {D - dt.timedelta(days=1)}")
p1 = position(D - dt.timedelta(days=1), verbose=True)
print(f"previous position (close of {D - dt.timedelta(days=2)}):")
p0 = position(D - dt.timedelta(days=2), verbose=True)
r = perp[iso(D)] / perp[iso(D - dt.timedelta(days=1))] - 1
fp = fund_day(D)
fund = sum(fp)
gross, fpnl, cost = p1 * r, -p1 * fund, -0.0005 * abs(p1 - p0)
net = gross + fpnl + cost
print(f"perp close {D - dt.timedelta(days=1)} {perp[iso(D - dt.timedelta(days=1))]:.2f} -> {DAY} {perp[iso(D)]:.2f}: ret {r:+.6f}")
print(f"funding prints {[f'{x*1e4:.3f}bp' for x in fp]} sum {fund*1e4:.4f} bp")
print(f"gross   = {p1:+.6f} x {r:+.6f} = {gross*1e4:+.4f} bp")
print(f"funding = -{p1:+.6f} x {fund:+.8f} = {fpnl*1e4:+.4f} bp")
print(f"cost    = -5bp x |{p1:+.6f} - {p0:+.6f}| = {cost*1e4:+.4f} bp")
print(f"net     = {net*1e4:+.4f} bp of notional")
code = {r_["date"]: r_ for r_ in rows(f"runs/xasset/{SYM}/holdout_daily.csv")}[DAY]
cn = float(code["net"])
print(f"code: pos_held {float(code['pos_held']):+.6f} net {cn*1e4:+.4f} bp; diff {abs(cn-net)*1e4:.2e} bp -> "
      f"{'MATCH' if abs(cn-net) < 1e-10 else 'MISMATCH'}")
