# native-02: EJR_PLUS_DEGREE_NATIVE

> **FIRST ACTION when implementing:** call AskUserQuestion with every item
> under "Unresolved questions". No code before answers. Record them in
> "Decisions (session)".
> Index: `plans/native-metrics-index.md` (decisions N1–N6, shared recipe,
> shared verification). Prerequisite: native-01 merged (bindings version,
> `is_selected`). Branch `feat/native-ejr-plus-degree` off
> `feat/pabulib-metrics-base`; PR → base.

## Python oracle
`metrics.py::ejr_plus_degree` → `{"ejr_plus_degree": float | None}`:
min over unselected `variables()` candidates c and EVERY prefix of c's
approvers (voters sorted by sat asc, stable; k = Σ w) of
`(sat + cost_c) / ((k / n) * B)`. None = no unselected approved
candidate. Python ~7–14 s per citywide problem.

## Design
### C++ (`bindings/src/metrics/ejr_plus_degree.cpp`)
- `std::optional<double> ejr_plus_degree(const SolvedInstance&)`.
- Checks, python order: budget missing → `budget_error`; budget `== 0` →
  "PB constraint has budget 0"; unselected problem candidates (id <
  `num_problem_candidates`, `!is_selected`) w/o cost → "Variable {name}
  has no PB cost", first in name-sorted order (unreachable, defensive).
- Voters stable-sorted by `voter_value` (as `ejr_plus`); per candidate in
  id order, approvers asc: `coalition += w`; `degree = (sat + cost) /
  ((coalition / total_weight) * budget)` — exact python expression
  order; keep min (`<`, first wins). No break (all prefixes).
- Binding returns `float | None` (`std::optional` → pybind11 `None`),
  `.pyi` `-> float | None`.

### Python
- `Metric.EJR_PLUS_DEGREE_NATIVE`; `ejr_plus_degree_native` →
  `{"ejr_plus_degree": ...}`; registries; `EJR_FAMILY`; README row;
  experiments `AnalyzerResult` field. Inner None fine downstream
  (metric-09 note).

## Tests
- `EXPECTED_EJR_PLUS_DEGREE` all handcrafted (values from python
  `test_ejr_plus_degree`; weighted ×3 by hand). Floats exact `==`.
- None: no unselected / no approved unselected candidate.
- min over all prefixes (python `test_ejr_plus_degree_min_over_all_prefixes`
  mirror); zero cost; budget 0 msg parity; `__dummy` skipped; weight in
  coalition (`test_weight_counts_in_ejr_degree_coalition` mirror);
  weighted == expanded.
- Random parity: confirm `None` and float seeds both occur.

## Verification
- Shared verification. Mutation: `total_weight` → `voters.size()`
  (weighted cases red) or break after first prefix → red.
- Real data scratch: py == native exact, timings.
- Sample: add native; ref = 0.453472 / 1.73699 / 3.79334 / 2.92932 (table
  rounding; `leftovers.md` From cleanup-07).

## Unresolved questions
None expected (confirm at start).

## Decisions (session, 2026-12-15)
- D1 layout: `checked_budget` + sorted approvers build → shared internal
  helpers in `metrics.hpp` (reused by 03/04); own `ejr_plus_degree.cpp`.
- D2 pre-existing native divergences (varValue None → snapshot error;
  invalid weight raised at snapshot build): keep, no change, no note.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/native-ejr-plus-degree`; confirm no questions.
2. C++ core + CMake + binder + `.pyi` + README.
3. Bump bindings, analyzers pin, relock ×3, rebuild.
4. analyzers + experiments wiring.
5. Tests; mutation check.
6. Real data scratch parity + timings.
7. Sample config + count test + README; smoke; ref in index.
8. Shared verification.
9. leftovers entry, index notes + tick, archive plan.
10. Commit, push, PR → base; stop, wait for review.
