# cleanup-05: aggregator mapping + new metrics in sample smoke

> Index: `plans/cleanup-index.md`. Prerequisite: cleanup-03 merged (02
> preferred). Branch `feat/aggregator-new-metrics` off
> `feat/pabulib-metrics-base`. Experiments only.

## Decisions (user, binding)
- C10: aggregator plots all metrics 01–12.
- C11: sample smoke (`sample-analysis-config.jsonc`) requests them.
- C12: old stale results not rerun.

## Decisions (session, 2026-12-14, after phase-1 investigation)
- S1: sample config drops COMPARATIVE_EJR_PLUS (~8 h per krakow citywide
  problem) and STRONG_EJR_PLUS(+_STRICT) (~2 min each per citywide) →
  unit tests only; measured values + timings recorded in leftovers. All
  other new python metrics added.
- S2: normalization only SUM_OBJECTIVES + TOTAL_COST (per-entry
  `normalize` flag, default False); counts/ratios stay raw.
- S3: sample config also requests EXCLUSION_RATIO_NATIVE, EJR_PLUS_NATIVE,
  EJR_PLUS_STRICT_NATIVE (not plotted).
- S4: `col_wrap=2`, `col_order` = list order, both modes.
- S5: averaging across utilities (hue = Solver only) left as is, noted in
  leftovers.
- Design accepted: `MetricSeries` NamedTuple list, label constants,
  normalize loop; tests: completeness vs `Metric`, val_key vs real
  `get_metrics` output, None skip, multi-key, counts stay raw; both README
  edits (metric list + JSON example).

## Design
- `experiments/src/aggregate_results.py:17` `METRIC_DISPLAY_MAP`: dict
  metric → (val_key, label) can't express multi-key metrics → list of
  `(metric, val_key, label)`; update loop `:75` and
  `SUM_OBJECTIVES_LABEL` / `TOTAL_COST_LABEL` lookups.
- Add: AVG_SATISFACTION, AVG_SCORE_SATISFACTION,
  AVG_CUMULATIVE_SATISFACTION, AVG_CUMULATIVE_SCORE_SATISFACTION,
  AVG_COST, BUDGET_EXHAUSTION, EJR_PLUS_STRICT, EJR_PLUS_UP_TO_BEST,
  EJR_PLUS_DEGREE (None skipped), POWER_INEQUALITY, STRONG_EJR_PLUS(+
  _STRICT), COMPARATIVE_EJR_PLUS (2 keys: `comparative_ejr_plus`,
  `comparative_ejr_plus_ts_below_share`). Native metrics not plotted
  (duplicates).
- `sample-experiment/sample-analysis-config.jsonc`: add the above;
  `test_models.py:200` count bump; sample README metric list.

## Tests (`experiments/tests/test_aggregator.py`)
- rows w/ new metrics aggregated (city + bucket mode).
- multi-key metric → 2 columns.
- `ejr_plus_degree` None → skipped, not 0.

## Verification
- shared block (`cleanup-index.md`); sample smoke: old refs EXACT, record
  new metric values as frozen refs + analyze runtime in leftovers.
- If STRONG / COMPARATIVE make analyze too slow on krakow 2024 citywide
  (>~5 min) → report, user decides (drop from sample config or keep).
- aggregator city + bucket PNG generated, visually checked.

## Unresolved questions
None.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/aggregator-new-metrics`
2. Tests (red).
3. Map refactor + entries.
4. Sample config + count + README.
5. Sample smoke, record refs/runtime; PNG check.
6. Shared verification.
7. leftovers entry, tick index, archive plan.
8. Commit, PR → base; stop, wait for review.
