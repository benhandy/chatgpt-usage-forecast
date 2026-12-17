# Additional protection changed who would get a warning

The challenger passed all ten gates in the [preregistered comparison](risk.md). It reduced excess in each of 20 paired fictional years, but generated **187 more false early warnings**. Keep it experimental. The incumbent remains the default.

| Fresh synthetic comparison | Incumbent | Challenger |
|---|---:|---:|
| Company-months | 1,440 | 1,440 |
| All-in cost | $12,959,932.54 | $12,312,262.67 |
| Exposure over monthly budgets | $1,051,312.74 | $856,132.95 |
| P95 monthly excess | $5,403.45 | $4,682.80 |
| Worst monthly excess | $18,936.24 | $18,936.24 |
| Excess on the same 850 incumbent projected fits | $349,809.75 | $159,250.19 |
| Misses on those same months | 297 | 136 |
| Misses on each policy's own projected fits | 297 / 850 | 138 / 1,043 |
| Excess on those own fits | $349,809.75 | $161,339.31 |
| Requests | 968 | 1,158 |
| Fees | $114,320 | $156,480 |
| False early warnings | 146 | 333 |
| Missing entire decision window | 23 | 23 |
| More expensive than holding in isolated comparisons | 13 | 9 |
| Quality pause days | 146 | 209 |
| Outcomes, preserved by assumption | 77,439,585 | 77,439,585 |

The fixed cohort is the fairest check on claims of fewer missed budgets. Every strategy is evaluated on the same 850 months, including those where it never requested a change. Both policies preserve service by construction. The simulation cannot establish customer savings or quantify the human cost of acting on more alerts.

## Inspect the exceptions

- **The biggest relative loss.** Run `python3 risk_study.py --case 814520 1 3`. In March at Fieldwork the challenger chose duplicate removal on day 7. The incumbent switched models on day 8. The challenger cost $7,113.32 against $3,369.88, or $3,743.44 more. A single monthly intervention can consume the whole opportunity to adjust.
- **The largest monthly advantage.** Run `python3 risk_study.py --case 814512 2 10`. At Orchard both requested on October 7. Switching models cost $29,339.82 against $34,287.58 for duplicate removal.
- **A previous study where even the cheapest tested action failed.** Run `python3 risk_study.py --case 73102 1 9`. The incumbent projected $3,803.78 against $4,100 and closed at $12,019.70. This example came from the earlier diagnostic. It is excluded from fresh results.

Rebuild with `python3 risk_study.py --verify`. The [compact results](../risk/summary.json) cover all six strategies, company splits, paired differences and guardrails. The original 973 requests, 847 projected fits, 279 misses and $329,410.49 excess replicated before this run. Comparisons with those older outcomes are descriptive only.
