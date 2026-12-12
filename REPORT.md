---
source: analyst
card: t_ae9fc34e
created: 2026-12-12
tags: [btc, signals, walk-forward, autoresearch, personal]
---
Signal stack: hold-out Sharpe 2.17 vs best single 1.56 (25 iterations)

The stack wins on point estimates in both windows. Against trend run with the same vol overlay the lead is only +0.29, and no gap passes a significance test (bootstrap p 0.21–0.35, deflated Sharpe 0.78). Read it as "consistent with diversification helping", not proof. Personal project. Nothing was traded.

## Question
Does a stack of uncorrelated BTC signals beat its best single part, walk-forward, out of sample, after 5 bp per side?

## Answer
| | Validation 2022-01-01..2025-12-11 (1,441 d) | Hold-out 2025-12-12..2026-12-11 (365 d, run once) |
|---|---|---|
| **Stack** (trend + carry + weekend, equal weight, 20% vol target) | **1.17** [0.21, 2.14], MDD −7.1%, turnover 26×/yr | **2.17** [0.39, 3.94], MDD −5.2%, turnover 30×/yr |
| Trend, raw 42d TSMOM ±1 (best single, picked on validation) | 0.60 [−0.38, 1.59], MDD −58% | 1.56 [−0.34, 3.47], MDD −26% |
| Trend + same vol overlay (fair comparator, picked on validation) | 0.80, MDD −28% | 1.88 [0.04, 3.72], MDD −12% |
| Carry, raw (funding z-score, contrarian) | 0.60, MDD −48% | 0.89, MDD −20% |
| Carry + overlay | 0.46 | 0.82 |
| Calendar, raw (long over Sat+Sun) | 0.03, MDD −31% | −0.44, MDD −23% |
| Calendar + overlay | 0.31 | −0.45 |
| Mean reversion, 1d (control, not in the stack) | −0.43, turnover 384×/yr | −0.78 |
| Buy and hold perp | 0.46, MDD −68% | −1.23, MDD −57% |

Brackets are 95% CIs (Lo/Mertens). Sharpe = mean/sd × √365 of net daily P&L. Turnover = sum of |Δposition| per year, in multiples of notional.

**Stack minus best single** (stationary block bootstrap, mean block 10 d, 5,000 reps, days resampled jointly):
- Validation vs raw trend: +0.57 [−0.09, 1.20], p(≤0) = 0.046. Vs overlay trend: +0.37 [−0.25, 0.97], p = 0.12.
- Hold-out vs raw trend: +0.61 [−0.88, 1.95], p = 0.21. Vs overlay trend: +0.29 [−1.12, 1.53], p = 0.35.

**Component P&L correlations (raw rules):**

| | trend–carry | trend–calendar | carry–calendar | trend–MR |
|---|---|---|---|---|
| Validation | −0.30 | −0.10 | +0.11 | −0.16 |
| Hold-out | −0.35 | −0.26 | +0.12 | −0.55 |

The diversification comes from trend–carry: when funding is stretched, the contrarian carry signal leans against the trend.

## How computed
- Repo `~/Projects/github/signal-stack-autoresearch/`, branch `autoresearch/dec12`, 43 commits, no remote.
- `eval.py` is frozen. It appears only in the baseline commit, and `iterate.py` checks its sha256 `57e69771…` before every run.
- **P&L per unit notional:** the position is set at the 00:00 UTC close and clipped to [−1, 1] in the perp. Each day:

  net = pos × perp return − pos × funding − 0.0005 × |Δpos|

  Funding for day d = prints at d 08:00, d 16:00 and d+1 00:00.
- **Walk-forward:** `fit()` is refitted every 91 days on an expanding window. In the validation run the strategy never sees a row after 2025-12-11.
- **Causality:** eval recomputes positions on data truncated at day d (32 checks in validation, 21 in hold-out) and asserts they equal the full-window values.
- **Loop:** each iteration was one change plus `iterate.py`. It ran the validation eval, committed with the score in the message, and `git revert`ed anything not strictly better. It stopped at the 25-iteration cap, after about 4 minutes of wall clock (each eval takes about 1.5 s).
- **Order of steps:** comparators were written to `prereg.json` and committed (commit 359ef26), then the hold-out ran once. `holdout.lock` blocks a second run.

**Iteration log** (`results.tsv`, validation stack Sharpe):

| # | change | val SR | kept |
|---|---|---|---|
| 0 | baseline: equal weight, TSMOM28 + funding sign + turn-of-month + MR1 | −0.05 | ✓ |
| 1 | in-sample Sharpe weights (gross) | −0.16 | |
| 2 | drop MR control | 0.24 | ✓ |
| 3 | Sharpe weights net of cost | 0.23 | |
| 4 | trend lookback 56 | 0.30 | ✓ |
| 5 | carry: funding z-score (180d) | 0.52 | ✓ |
| 6 | calendar: weekend, not turn-of-month | 0.66 | ✓ |
| 7 | inverse-vol weights | 0.49 | |
| 8 | continuous (tanh) trend | 0.59 | |
| 9 | vol target 30% | 0.87 | ✓ |
| 10 | trend lookback 90 | 0.69 | |
| 11 | funding smoothing 7→3 d | 0.98 | ✓ |
| 12 | funding smoothing 3→1 d | 0.88 | |
| 13 | add MR back | 0.17 | |
| 14 | drop calendar | 0.87 | |
| 15 | vol target 20% | 1.01 | ✓ |
| 16 | vol window 60 d | 1.06 | ✓ |
| 17 | Sharpe weights net (with overlay) | 0.72 | |
| 18 | MA 14/56 crossover trend | 0.46 | |
| 19 | carry z window 90 | 1.07 | ✓ |
| 20 | trend lookback 42 | 1.16 | ✓ |
| 21 | carry z window 60 | 1.17 | ✓ |
| 22 | vol window 90 | 1.17 | |
| 23 | turn-of-month again | 0.96 | |
| 24 | funding smoothing 5 d | 1.16 | |
| 25 | multi-horizon trend 21/42/84 | 1.08 | |

## Hand check: hold-out day 2026-06-06 (Saturday)
Rebuilt from the raw CSVs with numpy in `handcheck.py`, independent of eval's loader and strategy's pandas code.

Position set at the Friday 2026-06-05 close:
- **Trend:** 61,056.47 vs 77,437.13 on the close 42 days earlier, so −1.
- **Carry:** funding 3-day mean 0.539 bp/day, 60-day mean 0.165, sd 1.392. z = +0.268, so carry = −tanh(0.268) = −0.262.
- **Calendar:** the next day is Saturday, so +1.
- **Raw position:** (−1 − 0.262 + 1)/3 = −0.0874.
- **Vol scale:** 60-day vol 38.96%, so 0.2/0.3896 = 0.513.
- **Position:** −0.0874 × 0.513 = **−0.04485**.
- Previous position (Thursday close): (−1 − 0.695 + 0)/3 × 0.534 = −0.3019.

P&L for the day:
- Perp 61,022.00 → 60,849.70, return −0.2824%.
- Gross: −0.04485 × −0.002824 = **+1.266 bp**.
- Funding prints +0.268, −0.051, −0.283 bp, sum −0.066 bp. Funding P&L = −(−0.04485) × (−0.0664 bp) = **−0.003 bp**.
- Cost: 5 bp × |−0.04485 + 0.3019| = 5 × 0.2571 = **−1.285 bp**.
- **Net −0.022 bp of notional.** Code row in `runs/holdout_daily.csv`: −0.0218 bp, difference 1e-13 bp. Match.
- Second day, the biggest hold-out day 2026-06-02: pos −0.3799 × return −6.53% = +248.07 bp, + funding 0.82 bp, − cost 0.01 bp = +248.88 bp. Matches the code to 8e-13 bp.
- Identity check: validation turnover 25.7×/yr × 5 bp = 1.28%/yr cost. The summed cost drag is −5.08% over 3.95 years = 1.29%/yr. Agrees.

## Overfitting guard
- 26 stack configurations were scored on validation, plus 17 distinct single-signal variants along the way (7 trend, 7 carry, 2 calendar, 1 MR).
- **Deflated Sharpe on validation:** N = 26, variance of trial Sharpes 0.157. Expected max Sharpe under the null is 0.80, so DSR = 0.78, below the 0.95 bar. The probabilistic Sharpe vs 0 is 0.99, before deflation.
- The single signals' parameters were tuned by the same loop, so they carry the same optimism. The comparison is like-for-like in that respect.

## Assumptions
- **Data:** Binance public BTCUSDT data, pulled 2026-12-12 at about 20:00 UTC. Last complete bar 2026-12-11. Funding has 7,952 prints, all at 8 h spacing, and no zero-volume perp bars.
- **Inputs:** signals use spot closes, P&L uses perp closes plus funding. Costs are 5 bp per side, with no slippage or market impact.
- **Exposure:** gross is capped at 1×. The stack averages only 0.13–0.17× gross because the components offset and the vol scale is about 0.5. Sharpe doesn't depend on scale, but returns and drawdowns are at that low exposure.
- Annual return in the tables is arithmetic (mean × 365). Drawdown is on compounded equity.

## Doesn't reconcile / caveats
- **The vol overlay:** about half of the stack's hold-out edge over raw trend is the overlay. Raw trend 1.56 → trend with overlay 1.88 → stack 2.17. The fair gap is +0.29.
- **Concentration:** the top 10 hold-out days are 100% of hold-out net P&L (top 5 are 63%). Excluding the top 5 days, the Sharpe is 1.01.
- **One regime:** the hold-out is one year in which BTC fell 49% (92,478 → 46,941). That suits short trend. Validation by year: 2022 0.12, 2023 2.82, 2024 0.77, 2025 0.91.
- **Calendar:** it lost on the hold-out (−0.44). Its validation case rests on one iteration (#6) and on the drop test (#14, −0.10). Its place in the stack is not robust.
- **Combiners:** every in-sample-weighted combiner (Sharpe, inverse-vol) lost to equal weight. The refits added nothing.

## Verdict
- **Directionally yes:** the stack beat its best single part in both windows, with lower drawdown.
- **Not proven:**
  - against the fair comparator the gap is +0.29 with p = 0.35;
  - the validation result doesn't survive deflation for 26 tries;
  - the hold-out is one bear year carried by about 10 days.
- **What is real:** a stable negative trend–carry correlation (−0.30 / −0.35) and the benefit of vol scaling.

## Limits
- Daily bars, one asset, one venue.
- Only about 5 years of walk-forward history, with 4 years of validation.
- Greedy one-change search, so earlier choices were never revisited.
- The weekend signal makes its weekly round trip at the 00:00 close, and its fills there are optimistic.
- Funding is Binance only.

## Next
- Keep the trend + carry pair. Treat calendar as unproven.
- If this is worth more time, the better test is a longer and wider sample: a cross-section of the top 10 perps, which multiplies the independent observations. Another 25 tweaks on BTC alone won't settle it.
- Nothing was executed.

Files:
- `program.md`, `eval.py` (frozen), `strategy.py`, `iterate.py`, `report.py`, `handcheck.py`, `diagnostics.py`
- `results.tsv`, `prereg.json`, `runs/`
