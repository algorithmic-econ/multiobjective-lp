# Pabulib metrics port — index

Port of `pabulib-analyzer2/stats.py` metrics into `muoblpanalyzers`.
Base branch `feat/pabulib-metrics-base`; one session/PR per plan. Each plan
starts by asking its unresolved questions. Native C++ twins = follow-up
plans after python versions merge. Done plans → `plans/archive/`.

## Resolved: MES on deduplicated data (was invalid)
Native MES (MES_UTILS, MES_ADD1, MES_CONSTRAINTS) ignored
`objectives_weights` before bindings 0.0.22; dedup MES results produced
earlier (e.g. old `independent-waw-krk-dedup`) are invalid — rerun them.
Fixed by [fix-mes-weights-plan.md](archive/fix-mes-weights-plan.md):
waw-krk dedup rerun → 0/54 MES_ADD1 differ vs non-dedup (was 50/54), EJR+
violations 0. Exact ties may still differ (unordered_map tie-break).

Not planned: `dominance_margin` (compares 2 outcomes), `jr_violations`
(never implemented in pabulib), greedy-relative normalisation (already
`AggregatorConfig.normalize_baseline`).

| NN | Metric | Plan | Depends on | Done |
|---|---|---|---|---|
| 00 | Honor objective weights in existing metrics (prelim) | [metric-00-objective-weights-plan.md](archive/metric-00-objective-weights-plan.md) | — | [x] |
| 01 | AVG_SATISFACTION | [metric-01-avg-satisfaction-plan.md](archive/metric-01-avg-satisfaction-plan.md) | 00 | [x] |
| 02 | AVG_SCORE_SATISFACTION | [metric-02-avg-score-satisfaction-plan.md](archive/metric-02-avg-score-satisfaction-plan.md) | 00 | [x] |
| 03 | AVG_CUMULATIVE_SATISFACTION | [metric-03-avg-cumulative-satisfaction-plan.md](archive/metric-03-avg-cumulative-satisfaction-plan.md) | 00 | [x] |
| 04 | AVG_CUMULATIVE_SCORE_SATISFACTION | [metric-04-avg-cumulative-score-satisfaction-plan.md](archive/metric-04-avg-cumulative-score-satisfaction-plan.md) | 00 | [x] |
| 05 | AVG_COST | [metric-05-avg-cost-plan.md](archive/metric-05-avg-cost-plan.md) | 00 | [x] |
| 06 | BUDGET_EXHAUSTION | [metric-06-budget-exhaustion-plan.md](archive/metric-06-budget-exhaustion-plan.md) | 00 | [x] |
| 07 | EJR+ strict (up_to_one=False) | [metric-07-ejr-plus-strict-plan.md](archive/metric-07-ejr-plus-strict-plan.md) | 00 | [x] |
| 08 | EJR+ up to best | [metric-08-ejr-plus-up-to-best-plan.md](archive/metric-08-ejr-plus-up-to-best-plan.md) | 00, 07 | [x] |
| 09 | EJR_PLUS_DEGREE | [metric-09-ejr-plus-degree-plan.md](archive/metric-09-ejr-plus-degree-plan.md) | 00 | [x] |
| 10 | POWER_INEQUALITY | [metric-10-power-inequality-plan.md](archive/metric-10-power-inequality-plan.md) | 00 | [x] |
| 11 | STRONG_EJR_PLUS (+ _STRICT) | [metric-11-strong-ejr-plus-plan.md](archive/metric-11-strong-ejr-plus-plan.md) | 00 | [x] |
| 12 | COMPARATIVE_EJR_PLUS | [metric-12-comparative-ejr-plus-plan.md](archive/metric-12-comparative-ejr-plus-plan.md) | 00 | [x] |

## Notes for future sessions (from done plans)
- 00: helpers in `metrics.py`: `_weight(problem, objective)` (float,
  `objectives_weights.get(name, 1)`, unnamed → 1, non-finite/≤0 →
  `ValueError`), `_voter_count(problem)` (Σ w, objectives order). Use them
  for every voter-count / per-voter sum; n = `_voter_count`, never
  `len(objectives)`.
- 00: weights are floats (model `dict[str, float]`), fractional ok; LP
  reader yields floats (`3.0`). Don't require ints.
- 00: weighted coalition pattern (EJR-like): sort by satisfaction, `k += w`
  per approver, check threshold once per voter == w expanded voters.
- 00: weighted-case test fixtures exist: `make_weighted_problem` (w 3/1) ≡
  `make_weighted_problem_expanded` (duplicated voters);
  `make_weighted_objectives_problem` (fractional 3/2.5/0.5). Both in
  `HANDCRAFTED_FACTORIES` → add to every `EXPECTED_*` dict.
- 00: `make_random_problem` voters named `v{i}` w/ float weights
  (0.5..3) → native parity covers weights automatically.
- 00: native: `SolvedInstance::Voter.weight`, `total_weight` (also py ro
  prop). Sum weights in voter order → bit-identical w/ python.
- any C++ change ⇒ bump `bindings/pyproject.toml` version, bump analyzers
  `native` extra pin, relock solvers + analyzers + experiments
  (`poetry lock`), `poetry install --all-extras` in analyzers to rebuild.
- toolchain: Apple clang ≥16 (`std::format`); python 3.13/3.14 (= CI
  matrix). 3.15 fails: pinned `pydantic_core` has no cp315 wheel.
- 01: every new `Metric` needs matching `AnalyzerResult` field in
  `experiments/src/helpers/analyzers/model.py` (test enforces). Cost helpers
  (`_pb_costs`/`_budget`/`_selected`) still NOT added → first cost metric.
- experiments venv has no ruff: run `poetry run ruff check ../experiments`
  from `analyzers/`.
- 02: cost helpers added: `_pb_costs(problem)` (name → PB coef),
  `_selected(problem)` (names, incl. objective-only vars). Selected var w/o
  PB cost or cost 0 → `ValueError` naming var. `_budget` still NOT added.
- 03: per-voter share = Σcoef·x / Σcoef (`obj.items()`/`obj.values()`,
  constant ignored); Σcoef 0 → 0, weight kept in n. Reuse for 04.
- 04: metric needing cost of UNselected vars too → validate every
  objective var (sorted names) before computing, not only `_selected`;
  msg `Variable {name} has no PB cost` / `has PB cost 0`. `EXPECTED_*`
  dicts are in `test_native_metrics.py` (native only) → python-only
  metrics don't touch them.
- 05: cost-0 rule is per-metric: only divide-by-cost metrics (02, 04)
  reject cost 0; `avg_cost` accepts it. Missing PB cost → `ValueError`
  always. Python metrics' weighted cases go in `test_weighted_metrics` /
  `test_fractional_weights`; weight-free metrics also go in
  `test_invalid_weight_rejected`'s "unaffected" block.
- 06: `_budget(problem)` added (= `abs(PB constant)`, no 0-check; caller
  decides — budget_exhaustion raises on 0). Reuse in EJR+ variants.
- 07: `_ejr_plus_failures(problem, up_to_one, satisfaction=None) ->
  list[str]` (satisfaction aligned w/ `problem.objectives`; 08 passes
  sat + max unselected util). Costs only via `_pb_costs` (only when
  up_to_one); `__dummy` skipped; objective-only vars ignored (= native).
  NATIVE `ejr_plus` last-wins cost bug FIXED in bindings 0.0.25
  (fix/native-ejr-plus-cost): costs from PB constraint only (= python);
  `make_non_pb_coef_problem` now in `HANDCRAFTED_FACTORIES` (parity).
- 08: `ejr_plus_up_to_best` = `_ejr_plus_failures(up_to_one=False,
  satisfaction=value + max unsel coef)`; max includes unselected
  objective-only vars (not checked as projects), floored at 0. Cross-check
  pattern (no pabutools needed): extract pabulib fn via `ast` from
  stats.py, feed `SimpleNamespace(profile, budget)` + hashable project
  mocks built from `make_random_problem` (weights cleared, skip voters w/
  0 approvals = pabulib n).
- 09: `ejr_plus_degree` → float | None (None = no unselected var w/ ≥1
  approver; user). Own loop (not `_ejr_plus_failures`: min over ALL
  prefixes, no break). "Missing PB cost" for a `variables()` var is
  unreachable (`validate_pb_constraint` requires PB over all of them) →
  guard tested via monkeypatched `_pb_costs`. Inner `None` OK downstream:
  `exclude_none` dump keeps inner None (JSON null), analysis_table → nan,
  aggregator skips None.
- 10: `power_inequality` power term = approval (cost_p / A_p, A_p = Σ w
  of objectives containing p; user), NOT pabulib u·cost. m 0 → 0.0.
  Approver = key presence (`var in obj`, as EJR+). Selected var w/o
  approver ignored. Cross-check vs pabulib w/ util-1 mocks (68 seeds ok).
- 11: 2 Metrics `STRONG_EJR_PLUS` (up_to_one, c's share in pay; user:
  verbatim, not inverted) + `STRONG_EJR_PLUS_STRICT`.
  `_strong_ejr_plus_failures(problem, up_to_one)`; prices per round precomputed (== pabulib
  per-term min). Weights: sat_map Σ w·u, thr B/Σw. u == 0 terms skipped,
  price inf→c's (pabulib ZeroDivisionError). Cross-check vs pabulib (ast,
  300 seeds × 2) 0 mismatch. waw 2023 citywide ~16–27 s/metric (py).
  metric-12's `strong_ejr_failures_up_to_one` key overlaps by name only
  (ts < B/n, different def) → decide there.
- 12: 1 Metric, keys `comparative_ejr_plus` +
  `comparative_ejr_plus_ts_below_share` (= pabulib
  `strong_ejr_failures_up_to_one`, renamed). `_ejr_timestamp` = pabulib
  batch rounds, pure python (user; numpy rejected), only voters w/ changed
  price repriced. Lazy heap bloated (10^8 stale entries) → removed.
  pabulib party-list expected 0/81/52 wrong → 0/93 + [4,2,4]=56.
  Cross-check vs pabulib 500 seeds 0 mismatch. waw 2023 citywide: 46–91
  s per big project, est. ~1 h total → native twin worthwhile.
