# How long until the next decision?

Measure the UI on macOS or Linux using the [test dependencies](../CONTRIBUTING.md#reproduce-the-release-checks). Run from a checkout. The fixture generator, Python server, browser and database run locally in isolation.

```sh
NODE_PATH="$PWD/node_modules" python3 scripts/plan-browser.py > timings.json
```

For the comparison, run that same script by absolute path from a separate checkout of `834d241`. Use `--smoke` for just the first case. Both releases have portfolio controls. Neither needs the legacy flag.

## Repeated browser run

Milliseconds from the same local machine in baseline then candidate order. One cold load and the median of five warm operations per case. The larger case has 100 contract-priced records, 781,011 grouped search states and 25,000 total records. The zero-priced case contains spend but has no supported contracts.

| Rows / priced | Build | Cold | Warm | Filter | Edit target | Preview |
|---|---|---:|---:|---:|---:|---:|
| 1,000 / 25 | 834d241 | 284 | 94 | 31 | 77 | 99 |
| 1,000 / 25 | c14859d | 267 | 93 | 31 | 76 | 99 |
| 25,000 / 100 | 834d241 | 2,718 | 894 | 31 | 758 | 782 |
| 25,000 / 100 | c14859d | 2,853 | 911 | 31 | 807 | 816 |
| 25,000 / 0 | 834d241 | 2,099 | 225 | 44 | — | — |
| 25,000 / 0 | c14859d | 1,933 | 210 | 33 | — | — |

**Large priced books remain slow.** The candidate took 49 ms more to edit and 34 ms more to preview in the repeat. The first pair had wider differences, with a 539 → 759 ms warm render, 461 → 641 ms edit and 466 → 664 ms preview. The new exact comparison adds work. Host contention also varied between runs. These samples cannot isolate the cost of that change or predict enterprise latency.

Timing starts before navigation or a control event, waits for usable content or the completed state, then waits two animation frames. Results include browser automation and scheduling. The harness records response sizes, request counts, server time, solver time and serialization. Large first reads can reuse compressed actor-free data for the same validated source. Filters operate locally. Each approval still validates the source and plan on the server.

A sensible performance target for future work is to reduce repeat search work without accepting stale terms, policy state or changed prices. Compare cold and warm results separately. The [service benchmark](../scripts/benchmark.py) excludes the browser and measures a different operation.
