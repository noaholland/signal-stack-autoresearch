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

## Independent check: ETH/SOL
*Card t_12355b0f, 2026-12-12. The frozen iteration-21 config was applied to ETHUSDT and SOLUSDT with no tuning. Each asset got one validation run (used only to pick comparators) and one hold-out run. Nothing was traded.*

**ETH check: stack SR 2.00 vs best single 1.14 (raw trend) / 1.55 (trend + overlay) on the hold-out. Directionally consistent, not significant (p 0.28). SOL: does not replicate.**

### Question
Does the BTC-tuned stack (trend 42d + funding z-score 60d/3d + weekend, equal weight, 20% vol target over a 60-day window) still beat its best single part on assets it was never tuned on?

### Answer
| | ETH val (1,441 d) | ETH hold-out (365 d) | SOL val (1,441 d) | SOL hold-out (365 d) |
|---|---|---|---|---|
| **Stack** | **0.87** [−0.12, 1.86], MDD −10.5%, turn 18×/yr | **2.00** [0.26, 3.75], MDD −5.5%, turn 23×/yr | **0.17** [−0.81, 1.16], MDD −10.1% | **−0.58** [−2.56, 1.40], MDD −12.3% |
| Trend raw | 0.49, MDD −82% | 1.14 [−0.79, 3.07], MDD −43% | 0.10, MDD −95% | 0.04, MDD −57% |
| Trend + overlay | 0.67, MDD −34% | 1.55 [−0.29, 3.39], MDD −12% | 0.10, MDD −40% | 0.23, MDD −22% |
| Carry raw / + overlay | 0.23 / 0.13 | 1.14 / 1.27 | −0.30 / −0.48 | −0.76 / −0.96 |
| Calendar raw / + overlay | 0.10 / 0.28 | −0.56 / −0.53 | 0.61 / **0.81** | −0.59 / −0.53 |
| MR 1d (control) | 0.12 | −1.01 | −0.26 | −1.44 |
| Buy and hold perp | 0.21, MDD −74% | −1.04, MDD −61% | 0.51, MDD −93% | −1.04, MDD −61% |
| Comparators (picked on own validation, committed before the hold-out) | trend / trend | | calendar / calendar | |

Brackets are 95% CIs (Lo/Mertens), as in the BTC section. The BTC hold-out row for reference: stack 2.17, trend raw 1.56, trend + overlay 1.88.

**Stack minus pre-registered comparator** (stationary block bootstrap, mean block 10 d, 5,000 reps, seed 7, days resampled jointly; same function as BTC):
- ETH validation: vs raw trend +0.37 [−0.31, 1.05], p(≤0) = 0.14. Vs overlay trend +0.19 [−0.45, 0.84], p = 0.27.
- **ETH hold-out: vs raw trend +0.86 [−0.89, 2.40], p = 0.17. Vs overlay trend +0.45 [−1.15, 1.86], p = 0.28 → DIRECTIONALLY CONSISTENT** (pre-registered rule: diff > 0 with p > 0.10).
- SOL validation: vs raw calendar −0.43, p = 0.80. Vs overlay calendar −0.63, p = 0.91.
- **SOL hold-out: vs raw calendar +0.01 [−2.36, 2.26], p = 0.52. Vs overlay calendar −0.05 [−2.52, 2.22], p = 0.54 → DOES NOT REPLICATE.** Against BTC's comparator (trend + overlay, 0.23) the stack also loses, by 0.81.

**Raw component P&L correlations:**

| | trend–carry | trend–calendar | carry–calendar | trend–MR |
|---|---|---|---|---|
| BTC val / hold-out | −0.30 / −0.35 | −0.10 / −0.26 | +0.11 / +0.12 | −0.16 / −0.55 |
| ETH val / hold-out | −0.33 / −0.34 | −0.17 / −0.26 | +0.12 / +0.13 | −0.20 / −0.44 |
| SOL val / hold-out | −0.49 / −0.47 | −0.05 / −0.25 | −0.01 / +0.20 | −0.21 / −0.37 |

The negative trend–carry correlation holds on all three assets in both windows. That was the secondary pre-registered test, and it passes.

### How computed
- **Code:** `xasset.py` imports `eval.py` (sha 57e69771, checked at run time) and `report.py` unchanged. It points only `eval.DATA` and `eval.LOCK` at `data/xasset/<SYM>/` and `runs/xasset/<SYM>/`. It asserts that `strategy.CFG` equals the frozen config and that `git diff 747becd -- strategy.py eval.py report.py` is empty.
- **P&L:** the same per-unit-notional formula as BTC: net = pos × perp return − pos × funding − 5 bp × |Δpos|.
- **Causality:** 32 checks in validation and 21 in the hold-out, per asset. All passed.
- **Commit order:**
  - `272097a`: protocol, comparator rule and verdict rule, committed before any ETH/SOL data was fetched.
  - `d0e3aa4`: data, audit, and the SOL funding fix, committed before any scoring.
  - `fb97b87`: comparators picked on each asset's own validation, committed before the hold-out.
  - Each asset's hold-out then ran once. `holdout.lock` for both reads commit fb97b87.

### Hand check: ETH hold-out day 2026-06-06 (Saturday)
`handcheck_xasset.py` rebuilds the day from the raw CSVs with numpy, independently of eval's pandas loader. The date was pre-registered: the same day as the BTC check.

Position set at the Friday 2026-06-05 close:
- **Trend:** 1,583.40 vs 2,314.99 on the close 42 days earlier, so −1.
- **Carry:** funding 3-day mean 0.651 bp/day, 60-day mean 0.391, sd 1.521. z = +0.171, so carry = −0.169.
- **Calendar:** the next day is Saturday, so +1.
- **Raw position:** (−1 − 0.169 + 1)/3 = −0.0565.
- **Vol scale:** 60-day vol 52.9%, so 0.2/0.529 = 0.378.
- **Position:** −0.0565 × 0.378 = **−0.02135**.
- Previous position (Thursday close): (−1 − 0.743 + 0)/3 × 0.439 = −0.2550.

P&L for the day:
- Perp 1,582.35 → 1,568.60, return −0.869%.
- Gross: −0.02135 × −0.00869 = **+1.855 bp**.
- Funding prints −0.316, −0.346, −0.662 bp, sum −1.325 bp. Funding P&L = −(−0.02135) × (−1.325 bp) = **−0.028 bp**.
- Cost: 5 bp × |−0.02135 + 0.2550| = **−1.168 bp**.
- **Net +0.6586 bp of notional.** Code row in `runs/xasset/ETHUSDT/holdout_daily.csv`: +0.6586 bp, difference 6e-14 bp. Match.

Second day, the largest ETH hold-out day 2026-12-04: pos −0.2253 × return −12.39% = +279.24 bp, + funding 0.42 bp, − cost 0.03 bp = +279.63 bp. Matches the code to 3e-13 bp.

Identity check: ETH validation turnover 18.4×/yr × 5 bp = 0.92%/yr. The summed cost drag is −3.63% over 3.95 years = 0.92%/yr. Agrees.

### Assumptions
- **Data:** Binance public REST, pulled 2026-12-12 at about 20:25 UTC. Last complete bar 2026-12-11. ETH has 7,718 funding prints, all at 8 h spacing. Neither asset has zero-volume perp bars.
- **SOL funding:** Binance ran 2 h / 4 h funding from 2022-11-09 to 2022-11-18 (FTX). The frozen loader would make those days NaN and abort. `normalise_funding.py` sums the prints into the 00/08/16 UTC slots, so daily totals are unchanged (max diff 7e-18). This was decided after the data audit and before any scoring, and recorded in `prereg_xasset.json`. The SOL spot/perp close gap of 20% on 2022-11-09 (14.08 vs 11.70) is a real dislocation and was left as is.
- No deflated Sharpe on ETH/SOL: no configs were scored on them. PSR vs 0 is 0.96 for ETH validation and 0.99 for the ETH hold-out.

### Doesn't reconcile / caveats
- **ETH hold-out concentration:** the top 10 days are 114% of hold-out net P&L (top 5 are 74%). Excluding the top 5 days, the Sharpe is 0.71. The pattern is the BTC one.
- **Same regime as BTC:** ETH fell 53% (3,083 → 1,449) and SOL fell 57% (132 → 57) over the hold-out. ETH and BTC share 4 of their 5 biggest hold-out days (06-02, 08-19, 11-05, 12-04) and 3 of 5 in validation, so ETH is not an independent year. It is the same bear year seen through a correlated asset.
- **SOL:** the stack's validation Sharpe is 0.17, and 2024–25 are negative (−0.18, −0.15). Carry loses as a raw rule on SOL in both windows (−0.30, −0.76), even though its correlation with trend is the most negative of the three assets. The diversification is there; the carry return isn't.
- **SOL comparator:** the pre-registered comparator, calendar, was picked from a validation Sharpe of 0.61 / 0.81 and then lost on the hold-out (−0.59 / −0.53). That makes the SOL comparison weak in both directions.

### Verdict
- **ETH:** directionally consistent. The stack beat its best single part in both windows (+0.19 validation, +0.45 hold-out vs overlay trend), with far lower drawdown than trend, but no gap passes a test (p 0.27 / 0.28).
- **SOL:** does not replicate. The stack lost to buy-and-hold on validation and was negative on the hold-out.
- **What travels:** the trend–carry hedge (correlation −0.30 to −0.49 on every asset and window) and the vol overlay (it lifts trend in five of six asset-windows; SOL validation is flat, 0.10 → 0.10).
- **What doesn't:** a reliable carry edge, and the weekend leg.
- Out of three assets, one is consistent, one fails and one is the training asset. That is not evidence of a general edge.

### Next
- If this continues: a cross-sectional panel (top 10 perps, one shared config, pooled bootstrap), as the BTC section suggested. The question is whether carry earns anything outside BTC/ETH.
- Nothing was executed.

Files (repo): `prereg_xasset.json`, `fetch_xasset.py`, `audit_xasset.py`, `normalise_funding.py`, `xasset.py`, `handcheck_xasset.py`, `data/xasset/`, `runs/xasset/`.
