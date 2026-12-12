# program.md — signal-stack autoresearch

The human-written spec the loop follows (after karpathy/autoresearch: the human writes the
program in markdown, the agent edits one code file, one fixed metric scores every attempt,
only improvements are kept).

## Question

Does a stack of roughly uncorrelated BTC signals beat its best single component,
walk-forward and out of sample, net of costs?

## Files

| file | who edits | role |
|---|---|---|
| `program.md` | human | this spec |
| `eval.py` | **nobody** (frozen at the baseline commit) | data assembly, walk-forward, metric |
| `strategy.py` | the loop | signals, combiner (`fit`), stack positions |
| `fetch_data.py` | setup only | pulls public Binance data into `data/` |
| `iterate.py` | setup only | runs one iteration: eval, log, commit, keep or revert |
| `results.tsv` | `iterate.py` | one row per iteration, kept or not |

## Data (public, no keys)

Binance BTCUSDT spot daily klines (2017-08-17 on, signals and warm-up), USDT-M perp daily
klines (2019-09-08 on, P&L) and perp funding prints (2019-09-10 on, 8-hourly). Cached in
`data/`. Last complete bar 2026-12-11 UTC.

## Metric (frozen, in eval.py)

- Trade the perp at the daily close (00:00 UTC), position in [-1, +1] x notional.
- Net daily P&L = position x perp return − position x funding − 5 bp x |change in position|.
- Walk-forward: refit every 91 days on an expanding window (all data to the refit date).
- **Validation Sharpe** = annualised (sqrt 365) Sharpe of net daily P&L over P&L days
  2022-01-01 .. 2025-12-11 (1,441 days). This is the only number the loop optimises.
- **Hold-out** = 2025-12-12 .. 2026-12-11 (last 12 months, 365 days). Run exactly once, after
  the loop stops, with `eval.py --split holdout --final` (writes `holdout.lock`, refuses a rerun).
- Also reported each run: max drawdown, turnover, Sharpe 95% CI (Lo/Mertens), single-signal
  stats, buy-and-hold, P&L correlation matrix of the components.

## Candidate components

trend (time-series momentum / MA), carry (funding level), calendar/forced-flow (turn of month,
weekend, expiry), and short-term mean reversion as a control. The stack may drop components.

## Loop rules

1. Baseline first: run `strategy.py` as written, log as iteration 0.
2. Each iteration makes **one** change to `strategy.py` (one parameter, one combiner, one
   signal definition, one component in or out), then `python iterate.py "<description>"`.
3. `iterate.py` runs the validation eval, commits with the score in the message, and if the
   score is not strictly better than the best kept score it reverts that commit (`git revert`).
4. Never edit `eval.py`, never read or compute anything on the hold-out window during the loop,
   never change the data. `iterate.py` checks `eval.py`'s hash before each run.
5. Stop at 25 iterations after the baseline or 2 hours wall clock, whichever comes first.
6. Then: one hold-out run of the final kept config; report stack vs the best single component
   (best = highest validation Sharpe among the final config's components, chosen before the
   hold-out is seen) and buy-and-hold.

## Overfitting guard

- Every configuration tried is logged; the count goes in the report.
- Deflated Sharpe (Bailey & López de Prado 2014) on the final validation Sharpe, with
  N = configurations tried and the variance of their Sharpes.
- The hold-out is the real test; validation numbers after 25 greedy tries are optimistic by
  construction.

## eval.py hash

Recorded by `iterate.py` at the baseline in `results.tsv` header comment; any change aborts.
