# Budget risk study · preregistration v1

**Question.** Can additional downside protection lower actual exposure, including on company-months that the original planner thought would fit? A projected fit is a request whose central estimate including setup is at or below that month's budget. All money in the files is USD cents. These are synthetic scenarios, without claims of calibrated probability or customer effectiveness.

## Before opening the fresh cohort

1. Reconstruct the original study at seeds 73101–73120 through the frozen [Stress lab](stress.md). Require exactly 973 requests, 847 projected fits, 279 subsequent misses and $329,410.49 in excess on those fits. Stop on mismatch. This is a replication check only.
2. Use all twenty consecutive new annual seeds **814501–814520 inclusive**, six companies and all 12 months. Development uses the original development seeds. Exclude warm-up days, manual cases, blind draws and old study seeds from fresh performance. There is no outcome-based sampling and no training. Keep the incumbent default. Do not revise these rules after opening this cohort.
3. Precommit the decisions, scoring code and this protocol together. The generated protocol fingerprints the old study and new policy, paths and scoring modules. Run one fresh study with `python3 risk_study.py`. This writes deterministic protocol.json, rows.json and summary.json to private/risk. Compare with the published summary and complete row digest using `python3 risk_study.py --verify`. Reproduce any month with `python3 risk_study.py --case 73102 1 9` using either study's seed, company index 0–5 and month 1–12.

## Decisions frozen before evaluation

Each policy observes completed days starting at day seven. An incomplete book triggers abstention. Request the first chosen intervention once, carry each policy's own balances and let the existing settlement evaluator price realized exogenous traffic and execution. Shared external demand, service preservation by construction and the original admission, tariff, activation and quality rules remain unchanged. No later revisions or unannounced shocks enter the snapshot.

Policies include no action, the original 105% threshold, incumbent and confirmation policies, a fixed 5% budget buffer with incumbent ranking, and the challenger. The challenger considers only hold and eligible actions with strictly positive central net benefit. It minimizes the worst positive monthly budget excess across these deterministic scenarios, then uses the incumbent tie breakers on central estimates.

| Scenario | Change only to the remaining days |
|---|---|
| Central | Original seven-day pace and announced tariff |
| Demand | 110% of expected demand, retaining capacity limits |
| Price | 115% of expected tariff-unit multiplier |
| Adoption | 75% of planned rollout |
| Delay | One extra day before activation, no fee if expired |
| Retries | Twice the expected necessary retries, always protected |
| Quality pause | Suppress switching for the first quarter of active days rounded up, retaining any duplicate removal and setup |
| Late rollout | Combine adoption and delay assumptions |

A robust choice fits every tested scenario. Fragile means some central estimate fits but no robust choice does. Infeasible means no central fit. Unsupported means required evidence is missing. Headroom uses the selected challenger's central price. Minimum residual is the lowest worst-case monthly excess, not a guaranteed loss. The driver is the first scenario reaching that maximum. Diagnostic comparisons are hypothetical at the given cutoff. A policy's requested action can differ from the challenger shown for that date.

## Endpoints and guardrails

Co-primary endpoints are lower summed monthly excess over **all** months and lower excess on the **same months** where the incumbent requested a projected fit. That cohort includes each comparator's own realized costs even if it held or abstained. Report conditional fit counts, miss counts and summed miss severity separately for each policy. Derive frequency by dividing misses by fits and conditional dollars per fit by dividing miss exposure by fits. Zero denominators are unavailable.

Pass only if both primary endpoints strictly improve versus the incumbent. Also require no worse nearest-rank P95 monthly exposure, no greater excess per projected fit, at least 90% of the incumbent's number of fits, no additional uncovered months or harmful decisions, no increase in total cost including fees, no lost outcomes and a routed quality floor of at least 95%. The challenger stays experimental even on a pass. Paired annual deltas are challenger minus incumbent. They describe dispersion across simulated years, without confidence claims.

- Report all-in cost, fees, exposure, maximum monthly exposure, aggregate benefit against the no-action path, outcome count, routing pause days and lowest realized quality on routed days. Cost per success equals total cost divided by outcomes. A month is uncovered if there is no eligible origin. Abstentions count missing origins visited before a decision. A request counts even if execution expires.
- An early warning here is a policy request before crossing on the no-action path with the same opening balance. False warnings are those requests followed by an unaltered close within budget. Holds issue no warning. This is a policy diagnostic, distinct from Stress lab's forecast-only scores.
- Harm, regret and three-day delay compare a single decision at its actual request date or the first eligible origin for a hold. Compare actions using the same starting balance, then take no further action through settlement, including the rest of the quarter for pooled contracts. Harm counts cases worse than holding. Regret uses the cheapest eligible same-date action. Delay cost is delayed minus immediate all-in cost. Report mean regret and mean delay cost over covered cases including holds. Do not add overlapping forks into annual results.
- Later surprises, constant service preservation, a finite action menu and changing prior balances limit interpretation. Report adverse findings even if the challenger loses. A different policy requires new registration and fresh seeds.
