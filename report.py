"""Post-loop analysis (not part of the loop; reads eval.py functions, never edits them).

    python report.py prereg    -> before the hold-out: overlay-singles on validation, deflated Sharpe,
                                  picks the comparators and writes prereg.json (commit it before the hold-out)
    python report.py holdout   -> after `eval.py --split holdout --final`: overlay-singles on the hold-out,
                                  block-bootstrap of Sharpe differences, writes runs/report.json

Comparators (fixed in prereg.json before the hold-out is run):
  best raw single     = component of the final stack with the highest validation Sharpe as a raw rule
  best overlay single = same, but with the stack's own vol-target overlay applied (apples to apples)
"""
import json, math, os, random, sys
from statistics import NormalDist
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import eval as E          # frozen evaluator: load, walk_forward, pnl, stats
import strategy as S

N01 = NormalDist()


def run(start, end, stack=None):
    df = E.load().loc[:end]
    saved = list(S.CFG["stack"])
    if stack is not None:
        S.CFG["stack"] = stack
    try:
        pos, _, _ = E.walk_forward(S, df, start, end, random.Random(12345))
    finally:
        S.CFG["stack"] = saved
    t = E.pnl(pos, df, start, end)
    return t, E.stats(t.net, t.pos_held)


def raw_single(name, start, end):
    df = E.load().loc[:end]
    sig = S.signals(df)[name]
    t = E.pnl(sig, df, start, end)
    return t, E.stats(t.net, t.pos_held)


def sr(x):
    return x.mean() / x.std(ddof=1) * math.sqrt(365)


def stationary_bootstrap_diff(a, b, n=5000, mean_block=10, seed=7):
    """Politis-Romano stationary bootstrap of SR(a) - SR(b), resampling days jointly."""
    a, b = np.asarray(a), np.asarray(b)
    T = len(a)
    rng = np.random.default_rng(seed)
    p = 1 / mean_block
    out = np.empty(n)
    for k in range(n):
        flags = rng.random(T) < p
        flags[0] = True
        starts = np.flatnonzero(flags)
        bid = np.cumsum(flags) - 1
        offset = np.arange(T) - starts[bid]
        idx = (rng.integers(T, size=len(starts))[bid] + offset) % T
        x, y = a[idx], b[idx]
        out[k] = x.mean() / x.std(ddof=1) * math.sqrt(365) - y.mean() / y.std(ddof=1) * math.sqrt(365)
    return dict(diff=round(sr(pd.Series(a)) - sr(pd.Series(b)), 3),
                ci95=[round(float(np.quantile(out, 0.025)), 3), round(float(np.quantile(out, 0.975)), 3)],
                p_le_0=round(float((out <= 0).mean()), 4), reps=n, mean_block=mean_block)


def deflated_sharpe(sr_ann, trial_srs_ann, T, skew, kurt):
    """Bailey & Lopez de Prado (2014). kurt is non-excess. Works in daily Sharpe units."""
    n = len(trial_srs_ann)
    v = np.var(trial_srs_ann, ddof=1) / 365
    g = 0.5772156649
    sr0 = math.sqrt(v) * ((1 - g) * N01.inv_cdf(1 - 1 / n) + g * N01.inv_cdf(1 - 1 / (n * math.e)))
    s = sr_ann / math.sqrt(365)
    z = (s - sr0) * math.sqrt(T - 1) / math.sqrt(1 - skew * s + (kurt - 1) / 4 * s ** 2)
    psr0 = (s - 0) * math.sqrt(T - 1) / math.sqrt(1 - skew * s + (kurt - 1) / 4 * s ** 2)
    return dict(n_trials=n, var_trial_sr_ann=round(float(np.var(trial_srs_ann, ddof=1)), 4),
                sr0_ann=round(sr0 * math.sqrt(365), 3), dsr=round(N01.cdf(z), 4), psr_vs_0=round(N01.cdf(psr0), 4))


def trials():
    rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(ROOT, "results.tsv")) if not l.startswith("#")]
    hdr, rows = rows[0], rows[1:]
    return [float(dict(zip(hdr, r))["val_sharpe"]) for r in rows if dict(zip(hdr, r))["status"] != "crash"]


def prereg():
    s, e = E.VAL_START, E.VAL_END
    t_stack, st = run(s, e)
    out = {"val": {"stack": st, "raw": {}, "overlay": {}}}
    nets = {}
    for c in S.CFG["stack"]:
        _, out["val"]["raw"][c] = raw_single(c, s, e)
        t, out["val"]["overlay"][c] = run(s, e, [c])
        nets[c] = t.net
    raw_best = max(out["val"]["raw"], key=lambda k: out["val"]["raw"][k]["sharpe"])
    ov_best = max(out["val"]["overlay"], key=lambda k: out["val"]["overlay"][k]["sharpe"])
    out["best_raw_single"], out["best_overlay_single"] = raw_best, ov_best
    tr = trials()
    out["deflated_sharpe_val"] = deflated_sharpe(st["sharpe"], tr, st["n_days"], st["skew"], st["kurt"])
    traw, _ = raw_single(raw_best, s, e)
    out["val_boot_vs_raw"] = stationary_bootstrap_diff(t_stack.net, traw.net)
    out["val_boot_vs_overlay"] = stationary_bootstrap_diff(t_stack.net, nets[ov_best])
    out["final_cfg"] = S.CFG
    json.dump(out, open(os.path.join(ROOT, "prereg.json"), "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in out.items() if k != "val"}, indent=1, default=str))
    for k in ["raw", "overlay"]:
        for c, v in out["val"][k].items():
            print(f"val {k:8s} {c:9s} SR {v['sharpe']:+.3f} mdd {v['max_dd']:+.3f} turn {v['turnover_ann']}")


def holdout():
    pre = json.load(open(os.path.join(ROOT, "prereg.json")))
    if not os.path.exists(E.LOCK):
        sys.exit("run eval.py --split holdout --final first")
    s, e = E.HO_START, E.HO_END
    t_stack, st = run(s, e)
    out = {"holdout": {"stack": st, "raw": {}, "overlay": {}}}
    nets_raw, nets_ov = {}, {}
    for c in S.CFG["stack"]:
        t, out["holdout"]["raw"][c] = raw_single(c, s, e)
        nets_raw[c] = t.net
        t, out["holdout"]["overlay"][c] = run(s, e, [c])
        nets_ov[c] = t.net
    out["boot_vs_best_raw"] = stationary_bootstrap_diff(t_stack.net, nets_raw[pre["best_raw_single"]])
    out["boot_vs_best_overlay"] = stationary_bootstrap_diff(t_stack.net, nets_ov[pre["best_overlay_single"]])
    out["corr_raw_pnl"] = pd.DataFrame(nets_raw).corr().round(3).to_dict()
    json.dump(out, open(os.path.join(ROOT, "runs", "report.json"), "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in out.items() if k != "holdout"}, indent=1, default=str))
    print("stack", st)
    for k in ["raw", "overlay"]:
        for c, v in out["holdout"][k].items():
            print(f"holdout {k:8s} {c:9s} SR {v['sharpe']:+.3f} ci{v['sharpe_ci95']} mdd {v['max_dd']:+.3f} turn {v['turnover_ann']}")


if __name__ == "__main__":
    {"prereg": prereg, "holdout": holdout}[sys.argv[1]]()
