"""FROZEN EVALUATOR. The autoresearch loop may NOT edit this file (see program.md).

Walk-forward, expanding-window evaluation of `strategy.py` on BTCUSDT (Binance).

Instrument and P&L (per unit notional, daily, UTC bars):
    position p_d is set at the close of day d using information up to that close,
    clipped to [-1, +1] (+1 = 1x long the USDT-M perp, -1 = 1x short).
    net_{d+1} = p_d * ret_{d+1}               perp close-to-close return
              - p_d * fund_{d+1}              funding paid by longs (received by shorts)
              - COST * |p_d - p_{d-1}|        5 bp per side on notional traded at close d
    fund_d = sum of the three funding prints in the holding interval of day d:
             d 08:00, d 16:00, d+1 00:00 UTC (all known by the close of day d).

Windows (fixed):
    train-only : 2019-09-10 .. 2021-12-31   (first fit; spot history from 2017-08-17 is warm-up)
    validation : P&L days 2022-01-01 .. 2025-12-11   (the loop's metric)
    hold-out   : P&L days 2025-12-12 .. 2026-12-11   (last 12 months, run ONCE at the end)
Refits: every 91 days the strategy's fit() sees all data up to the close of the block's first
position date (expanding window); fit() must pair signal_d with ret_{d+1} itself. In the validation run the strategy never sees a row after 2025-12-11.

Metric: annualised Sharpe of net daily P&L, mean/std * sqrt(365), on the window's P&L days.

Strategy contract (strategy.py):
    signals(df) -> DataFrame of component positions in [-1, 1] (causal), one column per signal
    fit(df_train) -> model         (any picklable object; repr is logged)
    positions(model, df) -> Series (causal), the stack position
Causality is spot-checked: positions recomputed on data truncated at day d must equal
the value computed on the full window.

Usage:
    python eval.py --split val
    python eval.py --split holdout --final     (refuses to run twice; writes holdout.lock)
"""
import argparse, json, math, os, random, subprocess, sys, datetime as dt
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
COST = 0.0005            # 5 bp per side
ANN = 365
CLIP = 1.0
REFIT_DAYS = 91
TRAIN_START = "2019-09-10"
VAL_START, VAL_END = "2022-01-01", "2025-12-11"
HO_START, HO_END = "2025-12-12", "2026-12-11"
N_CAUSAL_CHECKS = 20
LOCK = os.path.join(ROOT, "holdout.lock")


def load():
    s = pd.read_csv(f"{DATA}/spot_1d.csv").set_index("date")
    p = pd.read_csv(f"{DATA}/perp_1d.csv").set_index("date")
    f = pd.read_csv(f"{DATA}/funding.csv", parse_dates=["time"])
    # assign each print to the holding interval it falls in: 00:00 prints belong to the previous day
    f["day"] = (f.time - pd.Timedelta(seconds=1)).dt.strftime("%Y-%m-%d")
    g = f.groupby("day").fundingRate.agg(["sum", "count"])
    df = pd.DataFrame(index=s.index)
    for c in ["open", "high", "low", "close", "volume", "quote_volume", "taker_base"]:
        df[c] = s[c]
    df["perp_close"] = p["close"]
    df["fund"] = g["sum"].where(g["count"] == 3)
    df["fund_n"] = g["count"]
    df.index.name = "date"
    df = df.loc[: HO_END]
    df["ret"] = df.perp_close.pct_change(fill_method=None)
    return df


def stats(net, pos):
    net = net.dropna()
    n = len(net)
    mu, sd = net.mean(), net.std(ddof=1)
    sr_d = mu / sd if sd > 0 else float("nan")
    sk = float(((net - mu) ** 3).mean() / sd ** 3) if sd > 0 else float("nan")
    ku = float(((net - mu) ** 4).mean() / sd ** 4) if sd > 0 else float("nan")
    # Lo (2002) / Mertens SE of the daily Sharpe, non-normal returns
    se_d = math.sqrt(max((1 + 0.5 * sr_d ** 2 - sk * sr_d + (ku - 3) / 4 * sr_d ** 2) / n, 0)) if n > 1 else float("nan")
    eq = (1 + net).cumprod()
    dd = float((eq / eq.cummax() - 1).min())
    dpos = pos.diff().abs()
    return dict(
        sharpe=round(sr_d * math.sqrt(ANN), 4),
        sharpe_ci95=[round(float((sr_d - 1.96 * se_d) * math.sqrt(ANN)), 3), round(float((sr_d + 1.96 * se_d) * math.sqrt(ANN)), 3)],
        ann_ret=round(mu * ANN, 4), ann_vol=round(sd * math.sqrt(ANN), 4),
        max_dd=round(dd, 4), turnover_ann=round(float(dpos.mean() * ANN), 2),
        avg_gross=round(float(pos.abs().mean()), 3), skew=round(sk, 3), kurt=round(ku, 3),
        sr_daily=sr_d, n_days=n,
    )


def pnl(pos, df, start, end):
    """pos indexed by position date; returns DataFrame indexed by P&L day in [start, end]."""
    pos = pos.reindex(df.index).clip(-CLIP, CLIP)
    p_prev = pos.shift(1)          # position held over day d (set at close d-1)
    p_prev2 = pos.shift(2)
    out = pd.DataFrame({
        "pos_held": p_prev, "pos_before": p_prev2, "ret": df.ret, "fund": df.fund,
    })
    out["gross"] = out.pos_held * out.ret
    out["funding_pnl"] = -out.pos_held * out.fund
    out["trade_cost"] = -COST * (out.pos_held - out.pos_before.fillna(0)).abs()
    out["net"] = out.gross + out.funding_pnl + out.trade_cost
    out = out.loc[start:end]
    if out[["pos_held", "ret", "fund"]].isna().any().any():
        bad = out[out[["pos_held", "ret", "fund"]].isna().any(axis=1)].index[:5].tolist()
        raise ValueError(f"NaN position/return/funding on P&L days, e.g. {bad}")
    return out


def walk_forward(strategy, df, start, end, rng):
    """Expanding-window refits; returns stack positions (by position date), models, causality log."""
    idx = df.index
    pnl_days = idx[(idx >= start) & (idx <= end)]
    pos_dates = idx[idx.get_loc(pnl_days[0]) - 1: idx.get_loc(pnl_days[-1])]
    blocks = [pos_dates[i:i + REFIT_DAYS] for i in range(0, len(pos_dates), REFIT_DAYS)]
    parts, models, checks = [], [], 0
    for b in blocks:
        train = df.loc[:b[0]]                           # data up to and incl. close of first position date
        model = strategy.fit(train.copy())
        full = strategy.positions(model, df.loc[:b[-1]].copy()).reindex(b)
        for d in rng.sample(list(b), min(len(b), max(1, N_CAUSAL_CHECKS // len(blocks) + 1))):
            trunc = strategy.positions(model, df.loc[:d].copy())
            v = trunc.loc[d]
            if not (abs(v - full.loc[d]) < 1e-9 or (np.isnan(v) and np.isnan(full.loc[d]))):
                raise AssertionError(f"LOOKAHEAD: stack position at {d} differs on truncated data ({v} vs {full.loc[d]})")
            checks += 1
        parts.append(full)
        models.append({"fit_through": b[0], "block": [b[0], b[-1]], "model": repr(model)})
    return pd.concat(parts), models, checks


def single_signals(strategy, df, rng, days):
    sig = strategy.signals(df.copy())
    for d in rng.sample(list(days), 5):
        t = strategy.signals(df.loc[:d].copy()).loc[d]
        if not np.allclose(t.values, sig.loc[d].values, equal_nan=True):
            raise AssertionError(f"LOOKAHEAD in signals() at {d}")
    return sig


def git_hash():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        return "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["val", "holdout"], default="val")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.split == "holdout":
        if not a.final:
            sys.exit("hold-out needs --final")
        if os.path.exists(LOCK):
            sys.exit(f"hold-out already used: {open(LOCK).read()}")
    sys.path.insert(0, ROOT)
    import strategy
    rng = random.Random(12345)
    df_all = load()
    start, end = (VAL_START, VAL_END) if a.split == "val" else (HO_START, HO_END)
    df = df_all.loc[:end]                                # the strategy never sees rows after `end`
    if a.split == "holdout":
        with open(LOCK, "w") as fh:
            fh.write(f"{dt.datetime.utcnow().isoformat()}Z commit {git_hash()}\n")
    pos, models, checks = walk_forward(strategy, df, start, end, rng)
    res = {"split": a.split, "window": [start, end], "commit": git_hash(), "tag": a.tag,
           "causal_checks": checks, "models": models}
    stack = pnl(pos, df, start, end)
    res["stack"] = stats(stack.net, stack.pos_held)
    sig = single_signals(strategy, df, rng, stack.index[:-1])
    singles, nets, poss = {}, {}, {}
    for c in sig.columns:
        t = pnl(sig[c], df, start, end)
        singles[c] = stats(t.net, t.pos_held)
        nets[c], poss[c] = t.net, t.pos_held
    bh = pnl(pd.Series(1.0, index=df.index), df, start, end)
    res["singles"] = singles
    res["buy_hold"] = stats(bh.net, bh.pos_held)
    nets_df = pd.DataFrame(nets)
    res["corr_pnl"] = nets_df.corr().round(3).to_dict()
    res["corr_pos"] = pd.DataFrame(poss).corr().round(3).to_dict()
    res["corr_stack_pnl"] = nets_df.corrwith(stack.net).round(3).to_dict()
    os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
    stem = os.path.join(ROOT, "runs", a.split)
    with open(stem + ".json", "w") as fh:
        json.dump(res, fh, indent=1, default=str)
    daily = stack.copy()
    for c in sig.columns:
        daily[f"sig_{c}"] = sig[c].reindex(df.index).shift(1).loc[start:end]   # component signals held over day d
    daily.to_csv(stem + "_daily.csv")
    best = max(singles, key=lambda k: singles[k]["sharpe"])
    print(f"split={a.split} window={start}..{end} n={res['stack']['n_days']} causal_checks={checks}")
    for k, v in [("STACK", res["stack"])] + list(singles.items()) + [("buy_hold", res["buy_hold"])]:
        print(f"  {k:12s} SR {v['sharpe']:+.3f} ci{v['sharpe_ci95']} ret {v['ann_ret']:+.3f} vol {v['ann_vol']:.3f} "
              f"mdd {v['max_dd']:+.3f} turn {v['turnover_ann']:.1f} gross {v['avg_gross']:.2f}")
    print("  pnl corr:\n" + nets_df.corr().round(2).to_string())
    print(f"best_single: {best} {singles[best]['sharpe']:.4f}")
    print(f"{a.split}_sharpe: {res['stack']['sharpe']:.4f}")


if __name__ == "__main__":
    main()
