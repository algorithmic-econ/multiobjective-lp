# native-04: COMPARATIVE_EJR_PLUS_NATIVE

> **FIRST ACTION when implementing:** call AskUserQuestion with every item
> under "Unresolved questions". No code before answers. Record them in
> "Decisions (session)".
> Index: `plans/native-metrics-index.md` (decisions N1–N6, shared recipe,
> shared verification). Prerequisite: native-03 merged (filtered-terms
> helper, fixtures). Branch `feat/native-comparative-ejr-plus` off
> `feat/pabulib-metrics-base`; PR → base.

## Python oracle
`metrics.py::_ejr_timestamp` + `comparative_ejr_plus`; keys
`comparative_ejr_plus`, `comparative_ejr_plus_ts_below_share`.
ts = pabulib batch rounds (drop voters paying ≥ ts; none → ts = max pay,
drop that voter) until c has no approver left. ts for every selected
(extended W) and unselected c (W ∪ {c}); count c1 per c2 by desc ts.
Python 46–91 s per big project on waw 2023 citywide; krakow citywide est.
~1–8 h per problem.

## Design
### C++ (`bindings/src/metrics/comparative_ejr_plus.cpp`)
- `struct ComparativeEjrPlus { size_t failures; size_t below_share; }`
  `comparative_ejr_plus(const SolvedInstance&)`; binding → tuple, python
  wrapper builds the 2-key dict.
- Checks = 03 order (selected w/o cost, unselected w/o cost, budget).
  share = budget / total_weight.
- `ejr_timestamp(...)` internal, reuses 03 filtered-terms helper w/ `u >
  0`; voters w/o items dropped, indices re-based in voter order (= python
  list comprehension).
- Exactness traps (mirror python):
  - `max(active, key=pays)` = first max in set iteration; `set(range(n))`
    of small ints iterates ascending (removals keep order) → native
    strict `>` ascending scan. Add python comment documenting invariant.
  - `out` in ascending idx → `sat[x] -= w·u` same order; `left[x] == 0` →
    sat exactly 0.0.
  - reprice only active approvers of x w/ changed price (`!=`); all
    changed → all active. Per-voter pay independent → order irrelevant.
  - `by_timestamp` sort (−ts, name): `std::string` byte compare == python
    code-point order (UTF-8); `selected_cost` sum + `total -=` in that
    order.
  - inf ts (no approver): `inf < inf` false; `ts < share`.
- Perf: dense vectors (sat, price, left per id; approvers lists); no heap
  (metric-12: lazy heap bloated).

### Python
- `Metric.COMPARATIVE_EJR_PLUS_NATIVE`; strategy; registries;
  `EJR_FAMILY`; README row; experiments `AnalyzerResult` field;
  aggregator auto-excludes.

## Tests
- `EXPECTED_COMPARATIVE_EJR_PLUS` (both keys) all handcrafted.
- Mirrors: party-list `[2,3,5]` 0/0, `[3,1,6]` 93/9, `[4,2,4]` 56
  (weighted + not; `[4,2,4]` below-share float tie → parity only), no
  selection, without approvers (inf), tie by name ×2, objective-only
  selected raises, weight is multiplicity (`test_comparative_ejr_plus_
  weight_is_multiplicity` mirror), weighted == expanded (exact twins →
  max-tie path).
- Random parity: both keys non-degenerate on seeds.

## Verification
- Shared verification. Mutation: ascending → descending max scan, or `>=`
  → `>` in drop rule → red (confirm tie test catches the first).
- Real data scratch: bronowice py == native; waw 2023 citywide native
  vs python on a few candidates (or full if feasible); krakow 2024
  citywide native timing.
- Sample: add native only if krakow citywide native ≤ ~2 min/problem
  (Q2); ref = native value (python oracle only bronowice 0 / 0).

## Unresolved questions
1. Expose debug binding `_ejr_timestamps(instance)` for per-ts parity
   tests (stronger than counts)? Default no, metric-level parity only.
2. Sample config only if krakow citywide native ≤ ~2 min/problem, else
   leave out + note? Default yes (conditional).
3. If native still too slow (>10 min/problem): stop + threads follow-up
   plan, or optimize in this PR? Default follow-up plan.

## Decisions (session, 2026-12-15)
- Q1 no debug `_ejr_timestamps` binding; metric-level parity only.
- Q2 sample config only if krakow citywide native ≤ ~2 min/problem, else
  leave out + note.
- Q3 native > 10 min/problem → stop, threads follow-up plan.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/native-comparative-ejr-plus`; ask unresolved.
2. C++ timestamp + metric + CMake + binder + `.pyi` + README; python invariant comment.
3. Bump bindings, analyzers pin, relock ×3, rebuild.
4. analyzers + experiments wiring.
5. Tests; mutation check.
6. Real data scratch parity + timings.
7. Sample config (conditional) + count test + README; smoke; ref in index.
8. Shared verification.
9. leftovers entry (perf numbers), index notes + tick, archive plan; index "done" summary.
10. Commit, push, PR → base; stop, wait for review.
