"""Cross-asset run of the FROZEN stack (no tuning). Reuses eval.py and report.py functions unchanged;
only eval's module-level DATA/LOCK paths are pointed at data/xasset/<SYM>/ and runs/xasset/<SYM>/.

    python xasset.py ETHUSDT val                 -> scores validation, picks comparators (BTC rule),
                                                    writes prereg_xasset.json stage2[SYM]  (commit before hold-out)
    python xasset.py ETHUSDT holdout --final     -> hold-out once (lock file), bootstrap vs the pre-registered comparators
"""
import hashlib, json, math, os, random, subprocess, sys, datetime as dt
from statistics import NormalDist
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import eval as E
import report as R
import strategy as S

SYM, SPLIT = sys.argv[1], sys.argv[2]
PRE = os.path.join(ROOT, "prereg_xasset.json")
pre = json.load(open(PRE))

# ---- frozen-ness guards ----
assert hashlib.sha256(open(os.path.join(ROOT, "eval.py"), "rb").read()).hexdigest() == pre["frozen"]["eval_py_sha256"], "eval.py changed"
cfg_now = {k: v for k, v in S.CFG.items()}
assert cfg_now == pre["frozen"]["cfg"], f"strategy CFG differs from frozen config: {cfg_now}"
dif = subprocess.run(["git", "diff", "--stat", pre["frozen"]["strategy_py_commit"], "--", "strategy.py", "eval.py", "report.py"],
                     cwd=ROOT, capture_output=True, text=True).stdout.strip()
assert dif == "", f"frozen files differ from {pre['frozen']['strategy_py_commit']}: {dif}"

E.DATA = os.path.join(ROOT, "data", "xasset", SYM)
OUT = os.path.join(ROOT, "runs", "xasset", SYM)
os.makedirs(OUT, exist_ok=True)
E.LOCK = os.path.join(OUT, "holdout.lock")
N01 = NormalDist()


def psr0(st):
    s, T, sk, ku = st["sr_daily"], st["n_days"], st["skew"], st["kurt"]
    return round(N01.cdf(s * math.sqrt(T - 1) / math.sqrt(1 - sk * s + (ku - 1) / 4 * s ** 2)), 4)


def conc(net):
    top = net.sort_values(ascending=False)
    ex = net.drop(top.head(5).index)
    tot = net.sum()
    return dict(total_net=round(float(tot), 4), top5_share=round(float(top.head(5).sum() / tot), 3) if tot else None,
                top10_share=round(float(top.head(10).sum() / tot), 3) if tot else None,
                sharpe_ex_top5=round(float(ex.mean() / ex.std() * math.sqrt(365)), 3),
                top5_days=[(i, round(float(v) * 1e4, 1)) for i, v in top.head(5).items()])


def score(start, end):
    df = E.load().loc[:end]
    rng = random.Random(12345)
    pos, models, checks = E.walk_forward(S, df, start, end, rng)
    stack = E.pnl(pos, df, start, end)
    res = {"symbol": SYM, "window": [start, end], "causal_checks": checks, "models": models,
           "stack": E.stats(stack.net, stack.pos_held)}
    res["stack"]["psr_vs_0"] = psr0(res["stack"])
    sig = E.single_signals(S, df, rng, stack.index[:-1])
    res["raw"], res["overlay"], nets_raw, nets_ov = {}, {}, {}, {}
    for c in sig.columns:                                    # raw: all four incl. MR control
        t = E.pnl(sig[c], df, start, end)
        res["raw"][c] = E.stats(t.net, t.pos_held)
        nets_raw[c] = t.net
    for c in S.CFG["stack"]:                                 # overlay: same 20%/60d vol target, single component
        t, res["overlay"][c] = R.run(start, end, [c])
        nets_ov[c] = t.net
    bh = E.pnl(pd.Series(1.0, index=df.index), df, start, end)
    res["buy_hold"] = E.stats(bh.net, bh.pos_held)
    res["buy_hold"]["price_first_last"] = [float(df.perp_close.loc[start:end].iloc[0]), float(df.perp_close.loc[start:end].iloc[-1])]
    res["corr_raw_pnl"] = pd.DataFrame(nets_raw).corr().round(3).to_dict()
    res["concentration"] = conc(stack.net)
    res["cost_funding_gross"] = dict(cost=round(float(stack.trade_cost.sum()), 4), funding=round(float(stack.funding_pnl.sum()), 4),
                                     gross=round(float(stack.gross.sum()), 4))
    res["sharpe_by_year"] = stack.net.groupby(stack.index.str[:4]).agg(lambda x: x.mean() / x.std() * 365 ** 0.5).round(3).to_dict()
    daily = stack.copy()
    for c in sig.columns:
        daily[f"sig_{c}"] = sig[c].reindex(df.index).shift(1).loc[start:end]
    daily.to_csv(os.path.join(OUT, f"{SPLIT}_daily.csv"))
    return res, stack, nets_raw, nets_ov


def show(res):
    print(f"{SYM} {SPLIT} {res['window']} n={res['stack']['n_days']} causal_checks={res['causal_checks']}")
    rows = [("STACK", res["stack"])] + [(f"raw {k}", v) for k, v in res["raw"].items()] + \
           [(f"ovl {k}", v) for k, v in res["overlay"].items()] + [("buy_hold", res["buy_hold"])]
    for k, v in rows:
        print(f"  {k:14s} SR {v['sharpe']:+.3f} ci{v['sharpe_ci95']} ret {v['ann_ret']:+.3f} vol {v['ann_vol']:.3f} "
              f"mdd {v['max_dd']:+.3f} turn {v['turnover_ann']:.1f} gross {v['avg_gross']:.2f}")


if SPLIT == "val":
    s, e = E.VAL_START, E.VAL_END
    res, stack, nets_raw, nets_ov = score(s, e)
    stk = pre["frozen"]["cfg"]["stack"]
    best_raw = max(stk, key=lambda k: res["raw"][k]["sharpe"])
    best_ov = max(stk, key=lambda k: res["overlay"][k]["sharpe"])
    res["best_raw_single"], res["best_overlay_single"] = best_raw, best_ov
    res["boot_vs_best_raw"] = R.stationary_bootstrap_diff(stack.net, nets_raw[best_raw])
    res["boot_vs_best_overlay"] = R.stationary_bootstrap_diff(stack.net, nets_ov[best_ov])
    json.dump(res, open(os.path.join(OUT, "val.json"), "w"), indent=1, default=str)
    show(res)
    print(json.dumps({k: res[k] for k in ["best_raw_single", "best_overlay_single", "boot_vs_best_raw", "boot_vs_best_overlay",
                                          "corr_raw_pnl", "concentration", "sharpe_by_year", "cost_funding_gross"]}, indent=1, default=str))
    pre.setdefault("stage2", {})[SYM] = {
        "written": dt.datetime.utcnow().isoformat() + "Z", "best_raw_single": best_raw, "best_overlay_single": best_ov,
        "val_sharpe": {"stack": res["stack"]["sharpe"], "raw": {k: res["raw"][k]["sharpe"] for k in stk},
                       "overlay": {k: res["overlay"][k]["sharpe"] for k in stk}}}
    json.dump(pre, open(PRE, "w"), indent=1)
    print("comparators written to prereg_xasset.json stage2 -> commit before hold-out")

elif SPLIT == "holdout":
    if "--final" not in sys.argv:
        sys.exit("hold-out needs --final")
    if os.path.exists(E.LOCK):
        sys.exit(f"hold-out already used: {open(E.LOCK).read()}")
    st2 = pre.get("stage2", {}).get(SYM)
    if not st2:
        sys.exit("no pre-registered comparators for this symbol")
    tracked = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "prereg_xasset.json"], cwd=ROOT).returncode
    if tracked != 0:
        sys.exit("prereg_xasset.json has uncommitted changes: commit the comparators first")
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    open(E.LOCK, "w").write(f"{dt.datetime.utcnow().isoformat()}Z commit {head}\n")
    s, e = E.HO_START, E.HO_END
    res, stack, nets_raw, nets_ov = score(s, e)
    res["prereg"] = st2
    res["boot_vs_best_raw"] = R.stationary_bootstrap_diff(stack.net, nets_raw[st2["best_raw_single"]])
    res["boot_vs_best_overlay"] = R.stationary_bootstrap_diff(stack.net, nets_ov[st2["best_overlay_single"]])
    b = res["boot_vs_best_overlay"]
    res["verdict"] = ("REPLICATES" if b["diff"] > 0 and b["p_le_0"] <= 0.10 else
                      "DIRECTIONALLY CONSISTENT" if b["diff"] > 0 else "DOES NOT REPLICATE")
    json.dump(res, open(os.path.join(OUT, "holdout.json"), "w"), indent=1, default=str)
    show(res)
    print(json.dumps({k: res[k] for k in ["prereg", "boot_vs_best_raw", "boot_vs_best_overlay", "verdict",
                                          "corr_raw_pnl", "concentration", "cost_funding_gross"]}, indent=1, default=str))
