# signal-stack-autoresearch

Does a stack of uncorrelated crypto signals beat its best single signal out of sample, after costs?

An autoresearch loop (after [karpathy/autoresearch](https://github.com/karpathy/autoresearch)): the rules live in `program.md`, the scorer `eval.py` is frozen (sha256 checked before every run), and each iteration makes one change, scores it walk-forward, commits with the score in the message, and reverts anything that isn't strictly better. The last 12 months were locked away and run once at the end.

## Result

| Hold-out, 2025-12-12 to 2026-12-11 | Stack | Best single (trend + same vol target) | Gap, bootstrap p |
|---|---|---|---|
| BTC (tuned here) | 2.17 | 1.88 | +0.29, p 0.35 |
| ETH (frozen config, no tuning) | 2.00 | 1.55 | +0.45, p 0.28 |
| SOL (frozen config, no tuning) | -0.58 | -0.53 (calendar) | does not replicate |

Sharpe of net daily P&L, 5 bp per side, perp funding included.

**Verdict:** trend and funding carry are negatively correlated on all three coins in both windows (-0.33 to -0.49), and that diversification is real. The edge over the best single signal is not statistically significant, and it fails on SOL. Not a strategy to trade.

## Files

- `program.md`: the loop's rules. `eval.py`: frozen scorer. `strategy.py`: the thing the loop edits.
- `results.tsv`: every iteration and its score. `prereg.json`: comparators committed before the hold-out.
- `handcheck.py`: one day's P&L worked by hand and matched to the code.
- `REPORT.md`: full write-up with confidence intervals, correlations and the cross-asset check.

Data: Binance public klines and funding history. Nothing here was traded.
