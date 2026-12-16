# cleanup-02: analyzers input guards + leftovers docs

> Index: `plans/cleanup-index.md`. Branch `feat/analyzers-input-guards`
> off `feat/pabulib-metrics-base`. Python only (analyzers + docs).

## Decisions (user, binding)
- B9: varValue None → one upfront guard in `get_metrics`, same message
  as native (`bindings/src/metrics/solved_instance.cpp:21`:
  `Variable {name} has no value (varValue is None)`).
- B6: negative objective coef → `ValueError`, **every metric**, one
  upfront check in `get_metrics`.
- B5: cost utility + EJR-family → `RuntimeWarning`, as early as
  possible: top of `get_metrics`, before any metric, short-circuit on
  first cost-based objective (any, not all).
- Order in `get_metrics`: B9 → B6 → B5 → build native handle → compute.
- Direct metric fn calls stay unguarded (documented).

## Decisions (session, 2026-12-14; supersede Design below where they differ)
- Plan's "no neg coefs in fixtures" wrong: `make_float_constant_problem`
  has them → keep fixture; handcrafted parity / absolute-value tests call
  python strategy vs native strategy on `build_solved_instance` directly
  (unguarded); test `get_metrics` rejects it.
- Cost rule covers ALL cost-scaled utilities (COST, COST_ORDINAL,
  COST_CUMULATIVE): objective cost-scaled iff ≥1 nonzero coef and every
  nonzero coef = k · PB cost, k int ≥ 1 (isclose rel 1e-9); var w/o
  positive PB cost → no. Any objective → warn. Validated on real data:
  100% / 0%. Theoretical false positive (cost-1 projects) documented.
- Warning: fixed text (no objective name), `RuntimeWarning`,
  `stacklevel=3` (caller of `get_metrics`).
- Negative objective constants: ignored, documented in README.
- `_require_values`: skip `__dummy`, include objective-only vars, native
  traversal order. PB missing → catch `PulpSolverError` only. Unnamed
  objective → `Objective #0 (unnamed)`. Reword stale comment in
  `test_variable_without_value_is_rejected`.
- `EJR_PLUS_STRICT_NATIVE` (cleanup-03, #95, merged first): added to
  `EJR_FAMILY` on rebase; its handcrafted strict test via `_unguarded`.

## Design (`analyzers/src/muoblpanalyzers/metrics.py`)
- `_require_values(problem)`: sorted `problem.variables()`, first
  `varValue is None` → `ValueError`.
- `_require_nonnegative_utilities(problem)`: objectives in order, sorted
  vars, first coef < 0 → `ValueError("Objective {obj.name} has negative
  coefficient for {var}")` (unnamed obj → index).
- `_warn_if_cost_utility(problem, metrics)`: only if metrics ∩
  `EJR_FAMILY` (EJR_PLUS, EJR_PLUS_NATIVE, EJR_PLUS_STRICT,
  EJR_PLUS_UP_TO_BEST, EJR_PLUS_DEGREE, STRONG_EJR_PLUS,
  STRONG_EJR_PLUS_STRICT, COMPARATIVE_EJR_PLUS; + STRICT_NATIVE when
  cleanup-03 lands); cost-based objective = nonempty and every nonzero
  coef == `_pb_costs` coef → one `warnings.warn(..., RuntimeWarning)`
  naming the objective + "EJR-family assumes approval-like utilities".
  PB missing → skip warning (metrics raise their own errors).
- remove 2× `# TODO: Check if utility was COST based`.
- B7: comment at `ejr_plus_up_to_best` "objective-only vars in max util:
  user-confirmed".

## Docs
- `analyzers/README.md` "Input requirements": solved problem, nonneg
  coefs, EJR-family + cost utilities warning, guards only via
  `get_metrics`.
- `plans/leftovers.md`: add `### From metric-12` (from index note 12),
  `### Flagged for later` (D14 wheels.yml HiGHS untested — user tags
  first; D18 Gurobi 10010 untested, no per-MIP time limit), A3 note
  "kept documented by design (user)".

## Tests (`analyzers/tests/test_metrics.py`, native path in `test_native_metrics.py`)
- None var: python metric + native metric via `get_metrics` → same
  `ValueError` msg.
- neg coef: raises for a non-EJR metric (e.g. SUM_OBJECTIVES) and a
  native metric; zero coef ok.
- cost utility + EJR_PLUS → exactly 1 warning (`pytest.warns`);
  approval problem → none; cost utility + only AVG_COST → none.
- existing fixtures/goldens unaffected (no neg coefs, all solved).

## Verification
- shared block (`cleanup-index.md`). e2e golden unchanged; sample smoke
  optional (COST rows will now warn when EJR_PLUS requested — expected).

## Unresolved questions
None.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/analyzers-input-guards`
2. Tests (red).
3. Helpers + `get_metrics` wiring; drop TODOs; B7 comment.
4. README + leftovers docs (D17, D14, D18, A3).
5. Shared verification.
6. leftovers entry, tick index, archive plan.
7. Commit, PR → base; stop, wait for review.
