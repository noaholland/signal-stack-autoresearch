# Paper track: frozen signal stack, live since 2026-12-12

The iteration-21 stack (`strategy.CFG`, trend + funding carry + weekend calendar, equal weight, 20% vol target)
run forward on Binance USDT-M perps with no changes after the hold-out. Nothing is traded: positions are
declared in this file before the day they apply to, and scored the next day.

Last completed day: **2026-12-22** · days tracked: **11**

| Asset | Days | Cumulative net (bp) | Live Sharpe (ann.) | Position held over 2026-12-23 |
|---|---|---|---|---|
| BTC | 11 | -41.6 | -3.33 | -0.077 |
| ETH | 11 | -104.6 | -4.37 | -0.138 |
| SOL | 11 | -67.5 | -4.22 | -0.135 |

![equity](equity.png)

P&L per unit notional, same formula as `eval.py`:
`net = pos × ret − pos × funding − 5 bp × |Δpos|`, where `pos` is set at the previous 00:00 UTC close.
`track.csv`: `ret`, `funding` and `cost` are fractions, `net_bp` and `cumulative` are basis points
(cumulative = running sum). Sharpe = mean / std × √365 of daily net, from 2026-12-12.

Updated daily after the 00:00 UTC close by `paper/track.py`; a day already in `track.csv` is never rewritten.
Cross-check against the hold-out code path: [`crosscheck_2026-12-11.txt`](crosscheck_2026-12-11.txt).
