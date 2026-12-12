"""strategy.py -- the ONLY file the autoresearch loop edits.

Contract (see eval.py): signals(df), fit(df_train), positions(model, df).
df columns: open high low close volume quote_volume taker_base (Binance SPOT daily, from 2017-08-17),
perp_close, fund (sum of the day's three funding prints, NaN before 2019-09-10), ret (perp close-to-close).
Every value at row d may use rows <= d only.
"""
import numpy as np
import pandas as pd

CFG = dict(
    stack=["trend", "carry", "calendar"],   # components combined into the stack
    trend_kind="multi",                           # time-series momentum, sign of L-day return
    trend_lb=42,
    carry_win=3,                                  # 7d mean funding ...
    carry_neutral=0.0003,                         # ... vs neutral 0.01%/8h = 3 bp/day
    carry_kind="z",
    carry_zwin=60,                                # z-score lookback (days)
    fit_net=False,                                # fit() scores components net of 5 bp/side
    cal_kind="weekend",                               # turn of month: long over last day .. 3rd day
    mr_lb=1,                                      # short-term reversal (control)
    combiner="equal",
    vol_target=0.2,                              # e.g. 0.5 = 50% annualised, None = off
    vol_win=60,
)


def _sign(x):
    return np.sign(x).astype(float)


def sig_trend(df):
    c = df.close
    k, L = CFG["trend_kind"], CFG["trend_lb"]
    if k == "tsmom":
        return _sign(c / c.shift(L) - 1)
    if k == "ma":
        return _sign(c.rolling(L // 4).mean() - c.rolling(L).mean())
    if k == "multi":
        return sum(_sign(c / c.shift(l) - 1) for l in (L // 2, L, 2 * L)) / 3
    if k == "tsmom_cont":
        r = np.log(c).diff()
        z = np.log(c / c.shift(L)) / (r.rolling(90).std() * np.sqrt(L))
        return np.tanh(z)
    raise ValueError(k)


def sig_carry(df):
    f = df.fund.rolling(CFG["carry_win"], min_periods=CFG["carry_win"]).mean()
    if CFG["carry_kind"] == "sign":
        s = -_sign(f - CFG["carry_neutral"])
    elif CFG["carry_kind"] == "z":
        zw = CFG.get("carry_zwin", 180)
        m = df.fund.rolling(zw, min_periods=min(60, zw)).mean()
        sd = df.fund.rolling(zw, min_periods=min(60, zw)).std()
        s = -np.tanh((f - m) / sd)
    else:
        raise ValueError(CFG["carry_kind"])
    return s.fillna(0.0)


def sig_calendar(df):
    d = pd.to_datetime(df.index)
    k = CFG["cal_kind"]
    if k == "tom":
        # position set at close of day d is held over day d+1: long if d+1 is the last day or days 1..3
        nxt = d + pd.Timedelta(days=1)
        last = nxt.is_month_end
        s = ((nxt.day <= 3) | last).astype(float)
        return pd.Series(s, index=df.index)
    if k == "weekend":
        nxt = d + pd.Timedelta(days=1)
        return pd.Series((nxt.dayofweek >= 5).astype(float), index=df.index)
    raise ValueError(k)


def sig_mr(df):
    c = df.close
    return -_sign(c / c.shift(CFG["mr_lb"]) - 1)


SIGNALS = {"trend": sig_trend, "carry": sig_carry, "calendar": sig_calendar, "mr": sig_mr}


def signals(df):
    out = pd.DataFrame({k: f(df) for k, f in SIGNALS.items()}, index=df.index)
    return out.clip(-1, 1).fillna(0.0)


def _component_pnl(sig, df):
    # gross of costs: signal set at close d earns ret and pays funding over d+1
    r = df.ret.shift(-1)
    f = df.fund.shift(-1)
    cost = 0.0005 * sig.diff().abs() if CFG["fit_net"] else 0.0
    return sig.mul(r, axis=0).sub(sig.mul(f, axis=0)).sub(cost).where(r.notna() & f.notna())


def fit(df):
    names = CFG["stack"]
    sig = signals(df)[names]
    comb = CFG["combiner"]
    if comb == "equal":
        w = {n: 1.0 / len(names) for n in names}
    else:
        pnl = _component_pnl(sig, df).dropna()
        if comb == "invvol":
            iv = 1 / pnl.std()
            w = (iv / iv.sum()).to_dict()
        elif comb == "sharpe":
            sr = (pnl.mean() / pnl.std()).clip(lower=0)
            w = (sr / sr.sum()).to_dict() if sr.sum() > 0 else {n: 1.0 / len(names) for n in names}
        else:
            raise ValueError(comb)
    return {"w": {k: float(v) for k, v in w.items()}}


def positions(model, df):
    sig = signals(df)
    pos = sum(model["w"][n] * sig[n] for n in model["w"])
    if CFG["vol_target"]:
        r = np.log(df.close).diff()
        vol = r.rolling(CFG["vol_win"]).std() * np.sqrt(365)
        pos = pos * (CFG["vol_target"] / vol).clip(upper=1.0)
    return pos.clip(-1, 1).fillna(0.0)
