# Native metric twins — index

C++ twins (`bindings/src/metrics/`) of heavy python metrics from
`metrics-index.md`. Pattern: `archive/native-metrics-plan.md` +
`archive/cleanup-03-ejr-plus-strict-native-plan.md`. Base branch
`feat/pabulib-metrics-base`; one session/PR per plan, PR → base (never
main). Each plan starts by asking its unresolved questions
(AskUserQuestion; record answers as "Decisions (session)" in the plan).
Done plans → `plans/archive/`. Release/tag out of scope (D13 in
`cleanup-index.md`).

## Decisions (user, binding, 2026-12-15)
| ID | Item | Decision |
|---|---|---|
| N1 | scope | heavy metrics only (python per citywide problem: COMPARATIVE ~1–8 h, STRONG ~2 min each, UP_TO_BEST / DEGREE 7–14 s) |
| N2 | parity | exact `==` (bit-identical): C++ mirrors python float op order |
| N3 | speed | single-thread verbatim port, GIL released; threads = later plan if needed |
| N4 | sample | each plan adds its native(s) to `sample-analysis-config.jsonc` + frozen refs (04: conditional, see plan) |
| N5 | naming | own `<X>_NATIVE` Metric, same inner result keys as python; python stays oracle |
| N6 | order | serial, simple → complex: 01 → 02 → 03 → 04 |

Not planned: native AVG_SATISFACTION, AVG_SCORE_SATISFACTION,
AVG_CUMULATIVE(_SCORE)_SATISFACTION, AVG_COST, BUDGET_EXHAUSTION,
POWER_INEQUALITY (≤0.4 s python); threading.

## Plans
| NN | Native metric(s) | Plan | Branch | Depends on | Done |
|---|---|---|---|---|---|
| 01 | EJR_PLUS_UP_TO_BEST_NATIVE | [native-01-ejr-plus-up-to-best-plan.md](archive/native-01-ejr-plus-up-to-best-plan.md) | `feat/native-ejr-plus-up-to-best` | — | [x] |
| 02 | EJR_PLUS_DEGREE_NATIVE | [native-02-ejr-plus-degree-plan.md](archive/native-02-ejr-plus-degree-plan.md) | `feat/native-ejr-plus-degree` | 01 merged | [x] |
| 03 | STRONG_EJR_PLUS_NATIVE + STRONG_EJR_PLUS_STRICT_NATIVE | [native-03-strong-ejr-plus-plan.md](archive/native-03-strong-ejr-plus-plan.md) | `feat/native-strong-ejr-plus` | 02 merged | [x] |
| 04 | COMPARATIVE_EJR_PLUS_NATIVE | [native-04-comparative-ejr-plus-plan.md](archive/native-04-comparative-ejr-plus-plan.md) | `feat/native-comparative-ejr-plus` | 03 merged (reuses its helpers) | [x] |

All 4 done (bindings 0.0.28 → 0.0.31): every heavy EJR-family python metric
has a bit-exact native twin. Open: threads / faster timestamp rounds if
waw-size citywide COMPARATIVE (3–6 min native) becomes a bottleneck.

Serial: every PR bumps bindings → parallel PRs clash on version + locks.
Version = next free at impl time (expected 0.0.28 → 0.0.31).

## Shared recipe (every plan)
- Comments: no restating ones (e.g. `# native (C++ bindings) twin of X`
  on enum members, `# same key as python X`); only non-obvious why
  (parity quirks, hand-computed expected values).
- C++: pybind-free core `bindings/src/metrics/<x>.cpp`, decl + doc in
  `metrics.hpp`, file in `CMakeLists.txt` `metrics` lib; binder lambda w/
  `py::gil_scoped_release` (`binder.cpp`, metrics submodule);
  `src/muoblpbindings/metrics.pyi` stub + docstring; bindings README
  exposed metrics.
- Errors = `std::invalid_argument` (→ `ValueError`), python message text
  and check order mirrored. Missing/ambiguous PB → `budget_error`
  (python raises `PulpSolverError`; accepted divergence, as
  `test_ejr_plus_without_pb_constraint`).
- Selection = `candidate_values[id] == 1` over ALL ids (incl.
  objective-only, = python `_selected`); checked candidates = ids <
  `num_problem_candidates` (= `variables()` w/o `__dummy`), unselected.
- Bump `bindings/pyproject.toml`; analyzers `[native]` pin
  `muoblpbindings>=<new>`; `poetry lock` in solvers + analyzers +
  experiments (diff = bindings version only); `poetry install
  --all-extras` in analyzers (rebuild).
- analyzers: `Metric.<X>_NATIVE` (`metric.py`), fn in `native_metrics.py`
  + `NATIVE_STRATEGIES` + `PYTHON_COUNTERPART`; `EJR_FAMILY` +
  `test_ejr_family_members`; README metric table row.
- experiments: `AnalyzerResult.<X>_NATIVE` field (`model.py`, test
  enforces); `analysis_table.py` generic branch (no label); aggregator
  auto-excludes `_NATIVE`; e2e native parity auto via
  `PYTHON_COUNTERPART`.
- Tests (`analyzers/tests/test_native_metrics.py`): `EXPECTED_<X>` for
  every `HANDCRAFTED_FACTORIES` entry (`_unguarded`); random (200 seeds),
  LP roundtrip, handle reuse/snapshot parity auto; non-degenerate check on
  random seeds (≥1 nonzero, ≥3 distinct values); error-parity tests.
- Mutation check: break one C++ comparison → unit + e2e parity red;
  revert, rebuild, green.
- Real data (scratch, not committed): independent-waw-krk LPs, python ==
  native per row + timings → leftovers.
- Sample: native(s) in `experiments/sample-experiment/sample-analysis-config.jsonc`,
  `test_models.py` metric count, sample README metric list; frozen ref
  (= python value) → "Native sample refs" below.

## Shared verification (every PR)
- each touched project: `poetry run pytest && poetry run pyright && poetry run ruff check . && poetry run ruff format --check .`
  (experiments has no ruff → `cd analyzers && poetry run ruff check ../experiments`)
- `cd experiments && poetry run pytest -m e2e`: golden unchanged, native
  parity green.
- sample smoke (`cd experiments/sample-experiment && rm -rf results/* &&
  poetry run ./run.sh && poetry run ./analyze.sh`): frozen refs EXACT
  (`cleanup-index.md` shared block + `leftovers.md` "From cleanup-07") +
  native refs below.
- per plan: `leftovers.md` entry `### From native-NN (<branch>, <date>)`,
  tick table above, move plan to `archive/`.

## Native sample refs
Order krakow APPROVAL / COST / COST_ORDINAL / bronowice COST_ORDINAL.
- EJR_PLUS_UP_TO_BEST_NATIVE 376 / 0 / 0 / 0 (01, == python)
- EJR_PLUS_DEGREE_NATIVE 0.453472 / 1.73699 / 3.79334 / 2.92932 (02, == python exact)
- STRONG_EJR_PLUS_NATIVE 0 / 0 / 0 / 0; STRONG_EJR_PLUS_STRICT_NATIVE 260 / 266 / 260 / 10 (03, == python)
- COMPARATIVE_EJR_PLUS_NATIVE (failures/below) 189/0 / 5198/0 / 4575/0 / 0/0 (04; python only bronowice, ==)

## Notes for future sessions
- 01: `is_selected` in `metrics.hpp`; `ejr_plus_failures(instance, budget,
  sat, up_to_one)` internal (anon ns) in `ejr_plus.cpp` → 02/03 either
  live in `ejr_plus.cpp` or expose it in `metrics.hpp`. New binding fn
  must also be re-exported in `bindings/src/muoblpbindings/metrics.py`.
  C++ edit w/o version bump → `poetry run pip install --force-reinstall
  --no-deps ../bindings` (analyzers, experiments). Selection-sensitive
  bugs: `make_random_sparse_problem` parity (auto for every native) +
  targeted unit tests; e2e mini fixture too small to catch them.
- 02: shared helpers in `metrics.hpp` (defs in `ejr_plus.cpp`):
  `checked_budget`, `voter_values`, `Approver`, `sorted_approvers(instance,
  sat)` (per problem candidate, sat asc, stable) → reuse in 03/04.
  `std::optional<double>` → `float | None` via `pybind11/stl.h` (already
  in binder). Non-dyadic expected floats: write as python-op-order
  expressions. e2e fixture has no weighted voters (weight mutations only
  unit-red).
- 03: python >= 3.12 `sum()` of floats = Neumaier compensated, NOT
  left-to-right → mirror every python `sum(floats)` w/ `PythonSum`
  (`metrics.hpp`); `+=` loops stay naive (04 `pay` = `sum` → PythonSum).
  `filtered_terms(instance, positive_only)` (`metrics.hpp`, defs
  `strong_ejr_plus.cpp`): `selected[v]` (selected ids incl. objective-only,
  objective order, `pos`) + `unselected[c]` (problem cands, voters asc);
  splice c's term at `pos` for W ∪ {c} item order. 04: `positive_only=true`
  (`u > 0`), voters w/o items dropped. Handcrafted parity is error-aware
  (`Raises(msg)` sentinel in `_unguarded`). e2e all-zero guard exempts
  `STRONG_EJR_PLUS` (0 on mini fixture). Latent: `total_weight` naive sum
  vs python `sum()` → diverges for non-dyadic float weights (0.1/0.2/0.3:
  0.6000000000000001 vs 0.6); real weights are ints → not fixed (leftovers).
- 04: `ComparativeEjrPlus` + `TimestampSolver` (anon ns,
  `comparative_ejr_plus.cpp`); `throw_first_missing` in `metrics.hpp`.
  Float-order mutants (drop round, max tie) survive count-level tests
  unless a ulp ts flip hits a tie → random search vs python mutants to
  find killing instances (scratch `mutants.py` pattern).
