# Paper track: frozen signal stack, live since 2026-12-12

The iteration-21 stack (`strategy.CFG`, trend + funding carry + weekend calendar, equal weight, 20% vol target)
run forward on Binance USDT-M perps with no changes after the hold-out. Nothing is traded: positions are
declared in this file before the day they apply to, and scored the next day.

Last completed day: **2026-12-12** · days tracked: **1**

| Asset | Days | Cumulative net (bp) | Live Sharpe (ann.) | Position held over 2026-12-13 |
|---|---|---|---|---|
| BTC | 1 | +10.4 | n/a (needs 2 days) | +0.077 |
| ETH | 1 | +4.0 | n/a (needs 2 days) | +0.066 |
| SOL | 1 | +0.0 | n/a (needs 2 days) | -0.031 |

![equity](equity.png)

P&L per unit notional, same formula as `eval.py`:
`net = pos × ret − pos × funding − 5 bp × |Δpos|`, where `pos` is set at the previous 00:00 UTC close.
`track.csv`: `ret`, `funding` and `cost` are fractions, `net_bp` and `cumulative` are basis points
(cumulative = running sum). Sharpe = mean / std × √365 of daily net, from 2026-12-12.

Updated daily after the 00:00 UTC close by `paper/track.py`; a day already in `track.csv` is never rewritten.
Cross-check against the hold-out code path: [`crosscheck_2026-12-11.txt`](crosscheck_2026-12-11.txt).
