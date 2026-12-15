# native-01: EJR_PLUS_UP_TO_BEST_NATIVE

> **FIRST ACTION when implementing:** call AskUserQuestion with every item
> under "Unresolved questions". No code before answers. Record them in
> "Decisions (session)".
> Index: `plans/native-metrics-index.md` (decisions N1–N6, shared recipe,
> shared verification). Branch `feat/native-ejr-plus-up-to-best` off
> `feat/pabulib-metrics-base`; PR → base.

## Python oracle
`analyzers/src/muoblpanalyzers/metrics.py::ejr_plus_up_to_best`:
sat_v = `obj.value()` + `max([0.0, *coefs of vars not in _selected])`
(unselected objective-only vars count in the max, B7), then
`_ejr_plus_failures(up_to_one=False, satisfaction=sat)`. Key
`ejr_plus_up_to_best`. Python ~7–14 s per citywide problem.

## Design
### C++ (`bindings/src/metrics/ejr_plus.cpp`, `metrics.hpp`)
- `metrics.hpp`: `inline bool is_selected(const SolvedInstance&,
  CandidateId)` (`candidate_values[id] == 1`, = python `_selected`);
  reused by 02–04.
- Extract current `ejr_plus` body into internal
  `ejr_plus_failures(instance, const std::vector<double>& satisfaction,
  bool up_to_one)`; `ejr_plus` = it w/ `voter_value` sats (behaviour
  unchanged; existing tests guard).
- `size_t ejr_plus_up_to_best(const SolvedInstance&)`: per voter `best =
  0.0`; over terms (all ids, incl. objective-only) w/ `!is_selected` →
  `best = max(best, coef)`; sat = `voter_value(...) + best` (single add →
  bit-identical); `ejr_plus_failures(sat, up_to_one=false)`.
- Budget check first (same `budget_error`) — python `_budget` runs before
  satisfaction use; costs not needed (strict).
- Binding `metrics.ejr_plus_up_to_best(instance) -> int`, GIL released;
  `.pyi` docstring.

### Python
- `Metric.EJR_PLUS_UP_TO_BEST_NATIVE`; `ejr_plus_up_to_best_native(instance)`
  → `{"ejr_plus_up_to_best": ...}`; registries; `EJR_FAMILY`; README row;
  experiments `AnalyzerResult` field.

## Tests (`analyzers/tests/test_native_metrics.py`)
- `EXPECTED_EJR_PLUS_UP_TO_BEST` for all `HANDCRAFTED_FACTORIES` (values
  from python `test_ejr_plus_up_to_best` + missing factories by hand:
  weighted ×3, float_constant).
- `max_not_sum`, objective-only var counts in max, all selected → 0,
  `__dummy` skipped: native mirrors of python tests (`test_metrics.py`
  `test_ejr_plus_up_to_best_*`).
- No PB constraint / too many PB → `ValueError(budget_error)`.
- weighted == expanded (`make_weighted_problem` vs `_expanded`).
- Random / roundtrip / handle parity auto; non-degenerate check.

## Verification
- Shared verification (index). Mutation: `max` → `+=` (sum) or drop
  `!is_selected` → red.
- Real data scratch: independent-waw-krk rows py == native, timings.
- Sample: add `EJR_PLUS_UP_TO_BEST_NATIVE`; ref = 376 / 0 / 0 / 0
  (python, `leftovers.md` From cleanup-07).

## Unresolved questions
1. Separate binding fn `ejr_plus_up_to_best(instance)` (default) vs flag
   `ejr_plus(instance, up_to_one, up_to_best)`?

## Decisions (session, 2026-12-15)
1. Separate fn `metrics.ejr_plus_up_to_best(instance) -> int`; `ejr_plus`
   signature untouched.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/native-ejr-plus-up-to-best`; ask unresolved.
2. C++: `is_selected`, `ejr_plus_failures` extraction, `ejr_plus_up_to_best`, binder, `.pyi`, README.
3. Bump bindings version, analyzers `[native]` pin, relock solvers + analyzers + experiments, `poetry install --all-extras`.
4. analyzers Metric + strategy + registries + `EJR_FAMILY` + README; experiments `AnalyzerResult`.
5. Tests (EXPECTED, edge cases, errors); mutation check.
6. Real data scratch parity + timings.
7. Sample config + count test + README; sample smoke; record ref in index.
8. Shared verification.
9. leftovers entry, index notes + tick, archive plan.
10. Commit, push, PR → base; stop, wait for review.
