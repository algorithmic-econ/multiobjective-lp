# native-03: STRONG_EJR_PLUS_NATIVE + STRONG_EJR_PLUS_STRICT_NATIVE

> **FIRST ACTION when implementing:** call AskUserQuestion with every item
> under "Unresolved questions". No code before answers. Record them in
> "Decisions (session)".
> Index: `plans/native-metrics-index.md` (decisions N1–N6, shared recipe,
> shared verification). Prerequisite: native-02 merged. Branch
> `feat/native-strong-ejr-plus` off `feat/pabulib-metrics-base`; PR → base.

## Python oracle
`metrics.py::_strong_ejr_plus_violated` / `_strong_ejr_plus_failures`;
2 Metrics → keys `strong_ejr_plus` (up_to_one) / `strong_ejr_plus_strict`.
Per unselected candidate c: extended = selected ∪ {c}; voters pay for x ∈
extended ∝ utility at price `min(cost_x / sat_x, cost_c / sat_c)` (sat ≤ 0
→ c's price); voters paying > B / Σw drop out (all at once, then
reprice); some approvers left + nobody drops → violated. c's own share in
pay only if up_to_one. u == 0 terms skipped. Python 16–27 s (waw 2023
citywide), 113–155 s (krakow 2024 citywide) per metric.

## Design
### C++ (`bindings/src/metrics/strong_ejr_plus.cpp`, `metrics.hpp`)
- `size_t strong_ejr_plus(const SolvedInstance&, bool up_to_one)`.
- Checks, python order: selected (ALL ids incl. objective-only) w/o cost
  → "Selected variable {name} has no PB cost", first name-sorted;
  unselected problem candidates w/o cost → "Variable {name} has no PB
  cost" (unreachable, defensive); budget missing → `budget_error`.
  threshold = budget / total_weight; cost 0 / budget 0 ok.
- Shared helper (reused by 04, `metrics.hpp` or `utility_terms.hpp`):
  per voter filtered `(candidate, u)` terms over extended KEEPING
  objective order — c's term at its own position, not appended — plus
  filter predicate (`u != 0` here, `u > 0` in 04). Precompute
  selected-only filtered terms once; per c splice c's term (if voter has
  it) at its original index → pay sums bit-identical.
- Per candidate (id order, unselected, id < `num_problem_candidates`):
  sat accumulated in voter order (`+= w·u`); loop while active and
  sat_c > 0: candidate_price; per-x price; to_remove = ascending voter
  idx w/ pay > threshold (pay = Σ over voter's terms in order, skipping c
  unless up_to_one); empty → violated; else remove, `sat[x] -= w·u` in
  ascending order.
- Prices per x: dense `std::vector<double>` over candidate ids.
- Binding `strong_ejr_plus(instance, up_to_one=True) -> int`.

### Python
- `Metric.STRONG_EJR_PLUS_NATIVE`, `STRONG_EJR_PLUS_STRICT_NATIVE`;
  2 strategies; registries; `EJR_FAMILY`; README rows; experiments 2
  `AnalyzerResult` fields.

## Tests
- Move `_strong_ejr_problem` (+ `_party_list_problem` for 04) from
  `test_metrics.py` to `tests/fixtures/problem_factories.py` (shared).
- `EXPECTED_STRONG_EJR_PLUS` / `_STRICT` all handcrafted (python
  `test_strong_ejr_plus` values; missing factories by hand).
- Mirrors: removal cascade, zero utility no div-by-0, objective-only
  selected raises (msg parity), zero cost, zero budget, `__dummy`
  skipped, weighted == expanded (dropped together).
- Random parity: check both metrics non-degenerate on seeds.

## Verification
- Shared verification. Mutation: `>` → `>=` threshold, or include c's
  share in strict → red.
- Real data scratch: independent-waw-krk rows py == native (both
  metrics), timings vs python.
- Sample: add both natives; refs = python recomputed under bindings
  ≥0.0.27 (cleanup-05 refs 2/0/0/0, 273/277/263/10 are pre-min-ρ →
  stale); python run once (~2 min/problem/metric) for refs. Update config
  comment (python STRONG still left out).

## Unresolved questions
1. Python STRONG_EJR_PLUS(_STRICT) stay out of sample config (only
   natives in)? Default yes.

## Decisions (session, 2026-12-15)
- Q1: yes — only natives in sample config; python STRONG stays out.
- Q2 (new): `make_objective_only_variable_problem` → python raises
  `ValueError("Selected variable p3 has no PB cost")` → generic handcrafted
  parity error-aware: python ValueError → native must raise ValueError w/
  same message (`Raises` sentinel in `_unguarded`, EXPECTED dicts).
- Empty objectives: python `ZeroDivisionError` (B / 0), native
  `ValueError` (accepted type divergence, as exclusion_ratio).
- Impl: check order = budget (python `_pb_costs` validates PB first) →
  selected w/o cost → unselected w/o cost → no objectives (Design above
  listed budget last: wrong).
- Impl: python `sum()` of floats is Neumaier compensated (≥ 3.12) →
  `pay` via `PythonSum` (`metrics.hpp`); found by splice test (naive
  0.1+0.2+0.3 > 0.6 → native 0, python 1).
- Helper `filtered_terms(instance, positive_only)` in `metrics.hpp`
  (defs `strong_ejr_plus.cpp`): selected terms per voter (w/ pos) +
  unselected-candidate terms per candidate; c spliced at its pos.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/native-strong-ejr-plus`; ask unresolved.
2. C++ helper (filtered terms) + core + CMake + binder + `.pyi` + README.
3. Bump bindings, analyzers pin, relock ×3, rebuild.
4. analyzers + experiments wiring (2 Metrics).
5. Move test helpers to fixtures; tests; mutation check.
6. Real data scratch parity + timings.
7. Python refs on sample (scratch), sample config + count test + README; smoke; refs in index.
8. Shared verification.
9. leftovers entry, index notes (helper API for 04) + tick, archive plan.
10. Commit, push, PR → base; stop, wait for review.
