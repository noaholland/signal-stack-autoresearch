"""Concentration and regime notes on the hold-out stack P&L (reads runs/*_daily.csv)."""
import pandas as pd

for split in ["val", "holdout"]:
    d = pd.read_csv(f"runs/{split}_daily.csv", index_col=0)
    n = d.net
    top = n.sort_values(ascending=False)
    print(f"{split}: days {len(n)}, total net {n.sum():+.4f}, top-5 days {top.head(5).sum():+.4f} "
          f"({top.head(5).sum()/n.sum():.0%} of total), top-10 {top.head(10).sum()/n.sum():.0%}")
    print("  top days:", [(i, round(v * 1e4, 1)) for i, v in top.head(5).items()])
    ex = n.drop(top.head(5).index)
    print(f"  Sharpe ex top-5 days {ex.mean()/ex.std()*365**0.5:+.3f}")
    print(f"  cost drag {d.trade_cost.sum():+.4f}, funding {d.funding_pnl.sum():+.4f}, gross {d.gross.sum():+.4f}")
    print(f"  avg |position| {d.pos_held.abs().mean():.3f}, share of days short {(d.pos_held<0).mean():.0%}, long {(d.pos_held>0).mean():.0%}")
    if split == "val":
        y = n.groupby(n.index.str[:4]).agg(lambda x: x.mean() / x.std() * 365 ** 0.5)
        print("  Sharpe by year:", y.round(2).to_dict())
