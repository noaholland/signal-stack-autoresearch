# Paper track: frozen signal stack, live since 2026-12-12

The iteration-21 stack (`strategy.CFG`, trend + funding carry + weekend calendar, equal weight, 20% vol target)
run forward on Binance USDT-M perps with no changes after the hold-out. Nothing is traded: positions are
declared in this file before the day they apply to, and scored the next day.

Last completed day: **2026-12-27** · days tracked: **16**

| Asset | Days | Cumulative net (bp) | Live Sharpe (ann.) | Position held over 2026-12-28 |
|---|---|---|---|---|
| BTC | 16 | -99.9 | -4.97 | -0.100 |
| ETH | 16 | -138.2 | -4.65 | -0.106 |
| SOL | 16 | -74.1 | -3.32 | -0.116 |

![equity](equity.png)

P&L per unit notional, same formula as `eval.py`:
`net = pos × ret − pos × funding − 5 bp × |Δpos|`, where `pos` is set at the previous 00:00 UTC close.
`track.csv`: `ret`, `funding` and `cost` are fractions, `net_bp` and `cumulative` are basis points
(cumulative = running sum). Sharpe = mean / std × √365 of daily net, from 2026-12-12.

Updated daily after the 00:00 UTC close by `paper/track.py`; a day already in `track.csv` is never rewritten.
Cross-check against the hold-out code path: [`crosscheck_2026-12-11.txt`](crosscheck_2026-12-11.txt).
