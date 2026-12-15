# Forecast backtest

**Fictional backtest** · Each forecast uses only the daily credits available at that replay date.

Cycle 2025-04-01 through 2025-04-30 · 30 completed daily totals
Actual cycle-end credits: 11,120.00 of 12,000.00 · Actual overage: $0.00
Actual first day above allowance: None

23 replay origins · 23 eligible for warning scoring · first forecast after 7 completed days

| Pace method | Mean absolute error (credits) | Overage warnings | False warnings | Missed overage origins | First warning |
| --- | ---: | ---: | ---: | ---: | --- |
| Cycle to date | 738.41 | 1/23 | 1 | 0 | 2025-04-16 |
| Lower recent pace (P25 of 7 days) | 1,002.39 | 4/23 | 4 | 0 | 2025-04-14 |
| Typical recent pace (mean of 7 days) | 1,080.68 | 8/23 | 8 | 0 | 2025-04-13 |
| Higher recent pace (P75 of 7 days) | 1,471.74 | 10/23 | 10 | 0 | 2025-04-11 |

Mean absolute error uses every replay. Warning metrics use only replays where completed usage was still at or below the allowance. A replay on the actual crossing day remains eligible because that day's usage is still unknown.

A false warning is an eligible replay that projected an overage when the cycle ended within the allowance. A missed overage origin is an eligible replay that did not warn when the cycle ended above the allowance.

Replays from one cycle are related observations, not independent evidence of forecast accuracy. This fictional example demonstrates the method; evaluate multiple completed cycles before drawing conclusions about a real workspace.
