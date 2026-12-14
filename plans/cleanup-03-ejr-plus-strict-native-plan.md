# cleanup-03: EJR_PLUS_STRICT_NATIVE

> Index: `plans/cleanup-index.md`. Branch `feat/ejr-plus-strict-native`
> off `feat/pabulib-metrics-base`. No C++ change (binding already
> supports `up_to_one=False`, bindings ≥0.0.25).

## Decisions (user, binding)
- Register native twin of `EJR_PLUS_STRICT`.

## Design
- `analyzers/src/muoblpanalyzers` `Metric.EJR_PLUS_STRICT_NATIVE`.
- `native_metrics.py`: `ejr_plus_strict_native(instance)` →
  `{"ejr_plus_strict": ...}` (same key as python), `NATIVE_STRATEGIES`
  + `PYTHON_COUNTERPART[EJR_PLUS_STRICT_NATIVE] = EJR_PLUS_STRICT`.
- `experiments/src/helpers/analyzers/model.py`: `AnalyzerResult`
  field (test enforces).
- if cleanup-02 merged: add to `EJR_FAMILY`.

## Tests
- `analyzers/tests/test_native_metrics.py`: `EXPECTED_*` dict for
  handcrafted factories (incl. weighted, `make_non_pb_coef_problem` →
  strict 1), random parity + LP roundtrip pick it up via
  `PYTHON_COUNTERPART`.
- experiments e2e native parity (`test_e2e_native_parity.py`) covers it
  automatically — confirm row present.

## Verification
- shared block (`cleanup-index.md`); e2e golden unchanged.
- optional: real data scratch config (independent-waw-krk) py == native.

## Unresolved questions
None.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/ejr-plus-strict-native`
2. Metric + strategy + counterpart + AnalyzerResult field.
3. EXPECTED dicts; run parity tests.
4. Shared verification.
5. leftovers entry, tick index, archive plan.
6. Commit, PR → base; stop, wait for review.
