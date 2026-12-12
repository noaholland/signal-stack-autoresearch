"""Forward paper-tracking of the FROZEN signal stack (iteration 21, strategy.CFG) on BTC, ETH and SOL.

Each run:
  1. fetches Binance spot + USDT-M perp daily klines and perp funding for each symbol (same public
     endpoints and filters as fetch_data.py / fetch_xasset.py; only bars with close_time < now),
  2. folds funding prints into 8h slots (normalise_funding.py rule; a no-op for 8h prints),
  3. builds the frame with eval.load() unchanged (only its DATA path and hold-out cut are pointed elsewhere),
  4. computes stack positions with strategy.fit/positions and P&L with eval.pnl():
         net_d = p_{d-1} * ret_d - p_{d-1} * fund_d - 5bp * |p_{d-1} - p_{d-2}|
  5. appends one row per asset for every completed P&L day >= 2026-12-12 not yet in track.csv,
     and regenerates README.md + equity.png. No new completed day -> nothing is written.

The first run (no track.csv yet) also recomputes 2026-12-11, the last hold-out day, through the
hold-out code path (eval.walk_forward on the committed data) and through this file's logic on freshly
fetched data, and fails unless they agree to < 1e-9.

Usage:  python paper/track.py            (prints "NEW <date> BTC <x>bp ETH <y>bp SOL <z>bp" or "NO NEW DAY")
        python paper/track.py --crosscheck   (force the 2026-12-11 cross-check, writes nothing else)
Needs pandas, numpy and matplotlib. Fetched files are cached in ~/.cache/signal-stack-paper/ (not committed).
"""
import hashlib, json, math, os, random, subprocess, sys, time, datetime as dt
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import eval as E          # frozen; never edited, only read
import strategy as S

SYMS = {"BTCUSDT": "BTC", "ETHUSDT": "ETH", "SOLUSDT": "SOL"}
LIVE_START = "2026-12-12"
XCHECK_DAY = E.HO_END                       # 2026-12-11, last hold-out P&L day
TRACK = os.path.join(HERE, "track.csv")
XCHECK = os.path.join(HERE, f"crosscheck_{XCHECK_DAY}.txt")
CACHE = os.path.expanduser("~/.cache/signal-stack-paper")
COLS = ["date", "asset", "position", "ret", "funding", "cost", "net_bp", "cumulative"]
DAY = 86_400_000


# ---------- frozen-ness guards ----------
def guards():
    sha = hashlib.sha256(open(os.path.join(ROOT, "eval.py"), "rb").read()).hexdigest()
    want = open(os.path.join(ROOT, "eval.sha256")).read().split()[0]
    assert sha == want, f"eval.py changed: {sha} != {want}"
    frozen = json.load(open(os.path.join(ROOT, "prereg_xasset.json")))["frozen"]["cfg"]
    assert dict(S.CFG) == frozen, f"strategy.CFG differs from the frozen iteration-21 config: {S.CFG}"


# ---------- data (same endpoints / filters as fetch_data.py) ----------
def get(url):
    out = ""
    for attempt in range(4):
        out = subprocess.run(["curl", "-s", "--max-time", "30", url], capture_output=True, text=True).stdout
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"bad body from {url}: {out[:200]}")


def klines(sym, base, limit, start_ms):
    rows, start = [], start_ms
    while True:
        page = get(f"{base}?symbol={sym}&interval=1d&startTime={start}&limit={limit}")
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


def funding(sym, start_ms):
    rows, start = [], start_ms
    while True:
        page = get(f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&startTime={start}&limit=1000")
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
    # normalise_funding.py: fold non-8h prints (SOL's 2h spells) into the 8h slot they settle in;
    # daily totals are unchanged and 8h prints map to themselves.
    df["slot"] = df.time.dt.ceil("8h")
    g = df.groupby("slot").agg(fundingRate=("fundingRate", "sum"), markPrice=("markPrice", "last")).reset_index()
    return g.rename(columns={"slot": "time"})[["time", "fundingRate", "markPrice"]]


def fetch(sym):
    d = os.path.join(CACHE, sym)
    os.makedirs(d, exist_ok=True)
    klines(sym, "https://api.binance.com/api/v3/klines", 1000, 1502928000000).to_csv(f"{d}/spot_1d.csv", index=False)
    klines(sym, "https://fapi.binance.com/fapi/v1/klines", 1500, 1567900800000).to_csv(f"{d}/perp_1d.csv", index=False)
    funding(sym, 1567900800000).to_csv(f"{d}/funding.csv", index=False)
    return d


def load(data_dir, end):
    """eval.load() unchanged; only the data path and the hold-out cut-off are pointed elsewhere."""
    old = E.DATA, E.HO_END
    E.DATA, E.HO_END = data_dir, end
    try:
        return E.load()
    finally:
        E.DATA, E.HO_END = old


# ---------- track logic ----------
def track_pnl(df, start, end):
    """Stack P&L for P&L days [start, end] using only rows of df (all <= last completed close)."""
    model = S.fit(df.copy())
    pos = S.positions(model, df.copy())
    return E.pnl(pos, df, start, end), pos, model


def holdout_path_net(sym, day):
    """Hold-out code path: committed data, eval.walk_forward over the hold-out window, eval.pnl."""
    data_dir = os.path.join(ROOT, "data") if sym == "BTCUSDT" else os.path.join(ROOT, "data", "xasset", sym)
    df = load(data_dir, E.HO_END)
    pos, _, _ = E.walk_forward(S, df, E.HO_START, E.HO_END, random.Random(12345))
    return float(E.pnl(pos, df, E.HO_START, E.HO_END).net.loc[day])


def crosscheck(frames):
    lines = [f"Cross-check of {XCHECK_DAY} (last hold-out day), run {dt.datetime.now(dt.UTC):%Y-%m-%dT%H:%M:%SZ}",
             "holdout = eval.walk_forward + eval.pnl on the committed data/ files (the hold-out code path)",
             "track   = paper/track.py logic on data freshly fetched from Binance", ""]
    worst = 0.0
    for sym, df in frames.items():
        a = holdout_path_net(sym, XCHECK_DAY)
        b = float(track_pnl(df.loc[:XCHECK_DAY], XCHECK_DAY, XCHECK_DAY)[0].net.loc[XCHECK_DAY])
        worst = max(worst, abs(a - b))
        lines.append(f"{SYMS[sym]}  holdout {a * 1e4:+.10f} bp   track {b * 1e4:+.10f} bp   |diff| {abs(a - b):.3e}")
    ok = worst < 1e-9
    lines += ["", f"max |diff| = {worst:.3e} (net, fraction of notional) -> {'PASS' if ok else 'FAIL'} (< 1e-9)"]
    txt = "\n".join(lines) + "\n"
    print(txt, end="")
    if not ok:
        raise SystemExit("cross-check FAILED")
    return txt


def sharpe(x):
    x = pd.Series(x, dtype=float)
    if len(x) < 2 or x.std(ddof=1) == 0:
        return float("nan")
    return float(x.mean() / x.std(ddof=1) * math.sqrt(E.ANN))


def write_outputs(track, today_pos, last_day):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 3), dpi=100)
    for a in SYMS.values():
        t = track[track.asset == a]
        x = [pd.Timestamp(LIVE_START) - pd.Timedelta(days=1)] + list(pd.to_datetime(t.date))
        ax.plot(x, [0.0] + list(t.cumulative), marker="o", ms=3, label=a)
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("cumulative net P&L (bp)")
    ax.set_title(f"Frozen stack, paper P&L since {LIVE_START}", fontsize=10)
    ax.legend(fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "equity.png"), metadata={"Software": None})
    plt.close(fig)

    rows = []
    for sym, a in SYMS.items():
        t = track[track.asset == a]
        sr = sharpe(t.net_bp / 1e4)
        rows.append(f"| {a} | {len(t)} | {t.net_bp.sum():+.1f} | "
                    f"{'n/a (needs 2 days)' if math.isnan(sr) else f'{sr:+.2f}'} | {today_pos[sym]:+.3f} |")
    nxt = (pd.Timestamp(last_day) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    md = f"""# Paper track: frozen signal stack, live since {LIVE_START}

The iteration-21 stack (`strategy.CFG`, trend + funding carry + weekend calendar, equal weight, 20% vol target)
run forward on Binance USDT-M perps with no changes after the hold-out. Nothing is traded: positions are
declared in this file before the day they apply to, and scored the next day.

Last completed day: **{last_day}** · days tracked: **{track.date.nunique()}**

| Asset | Days | Cumulative net (bp) | Live Sharpe (ann.) | Position held over {nxt} |
|---|---|---|---|---|
""" + "\n".join(rows) + f"""

![equity](equity.png)

P&L per unit notional, same formula as `eval.py`:
`net = pos × ret − pos × funding − 5 bp × |Δpos|`, where `pos` is set at the previous 00:00 UTC close.
`track.csv`: `ret`, `funding` and `cost` are fractions, `net_bp` and `cumulative` are basis points
(cumulative = running sum). Sharpe = mean / std × √365 of daily net, from {LIVE_START}.

Updated daily after the 00:00 UTC close by `paper/track.py`; a day already in `track.csv` is never rewritten.
Cross-check against the hold-out code path: [`crosscheck_{XCHECK_DAY}.txt`](crosscheck_{XCHECK_DAY}.txt).
"""
    open(os.path.join(HERE, "README.md"), "w").write(md)


def main():
    guards()
    track = pd.read_csv(TRACK, dtype={"date": str}) if os.path.exists(TRACK) else pd.DataFrame(columns=COLS)
    frames = {sym: load(fetch(sym), "2100-01-01") for sym in SYMS}

    if "--crosscheck" in sys.argv or not os.path.exists(XCHECK):
        txt = crosscheck(frames)
        if "--crosscheck" in sys.argv:
            return
        open(XCHECK, "w").write(txt)

    last_common = min(df.index[-1] for df in frames.values())   # last completed close on every asset
    done = set(track.date) if len(track) else set()
    new_days = [d for d in frames["BTCUSDT"].loc[LIVE_START:last_common].index if d not in done]
    if not new_days:
        print(f"NO NEW DAY (last completed {last_common}, last recorded {max(done) if done else 'none'})")
        return

    new_rows, today_pos = [], {}
    for sym, df in frames.items():
        df = df.loc[:last_common]
        p, pos, model = track_pnl(df, new_days[0], new_days[-1])   # raises on NaN funding/return (incomplete day)
        assert model["w"] == {n: 1 / 3 for n in S.CFG["stack"]}, model
        today_pos[sym] = float(pos.clip(-E.CLIP, E.CLIP).loc[last_common])
        cum = float(track[track.asset == SYMS[sym]].net_bp.sum()) if len(track) else 0.0
        for d in new_days:
            r = p.loc[d]
            cum += float(r.net) * 1e4
            new_rows.append({"date": d, "asset": SYMS[sym], "position": float(r.pos_held), "ret": float(r.ret),
                             "funding": float(r.fund), "cost": float(-r.trade_cost),
                             "net_bp": float(r.net) * 1e4, "cumulative": cum})
    new = pd.DataFrame(new_rows, columns=COLS)
    track = pd.concat([track, new], ignore_index=True) if len(track) else new
    track = track.sort_values(["date", "asset"], kind="stable").reset_index(drop=True)
    track.to_csv(TRACK, index=False, float_format="%.10g")
    write_outputs(track, today_pos, last_common)
    last = new[new.date == new_days[-1]].set_index("asset").net_bp
    print(f"NEW {new_days[-1]} " + " ".join(f"{a} {last[a]:+.1f}bp" for a in SYMS.values())
          + (f" ({len(new_days)} days)" if len(new_days) > 1 else ""))


if __name__ == "__main__":
    main()
