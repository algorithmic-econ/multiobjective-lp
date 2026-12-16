# muoblpbindings

Performance-critical MOLP solver algorithms implemented in C++20, exposed to
Python via pybind11. Built with scikit-build-core + CMake. 4th subproject of the
multiobjective-lp monorepo; consumed by `solvers` as a path dependency, and
by `experiments` for native analysis metrics.

## Build requirements
- C++20 toolchain (gcc/clang/MSVC).
- Python `>=3.13` (CI: 3.13, 3.14; wheels: cp313, cp314).
- CMake + Ninja: auto-provisioned by scikit-build-core during `pip`/`poetry`
  install (build isolation) — no manual install needed.
- pybind11 `>=3`, scikit-build-core `>=0.12` (build-system deps, auto-fetched).

Build happens transparently on `poetry install` in `solvers`/`experiments`
(path dep). No auto-rebuild on C++ edits: `poetry install` reinstalls only
on a version change → without a bump use `poetry run pip install
--force-reinstall --no-deps ../bindings` in each consuming project.
Persistent build dir `bindings/build/{wheel_tag}` (gitignored) → incremental
rebuilds (local: clean ~40 s, incremental ~15 s).

### HiGHS (GE feasibility MIP)
`find_package(highs CONFIG)` (system / brew / conda) first, else CMake
`FetchContent` of the pinned v1.16.0 release tarball (SHA256-checked), built
static into the module. Fresh build needs network; sdist is not
offline-installable. Only the `python` install component lands in the wheel.

### macOS broken-CommandLineTools workaround
If bare `clang++` can't find `c++/v1` headers (broken CommandLineTools install):
```sh
export SDKROOT=$(xcrun --show-sdk-path)
export CXXFLAGS="-cxx-isystem $SDKROOT/usr/include/c++/v1"
```
Proper fix: reinstall CLT (`xcode-select --install`).

## Core-model-shape contract
`common.cpp` reads the `muoblp` `LpProblem` (core) directly — bindings depend on
this shape implicitly (no compile-time link to core):
- `prob.objectives`: list; each element has `.name` and is iterable as a dict
  `{LpVariable: utility}`. `Utility` is `double` in `common.cpp` (int or float
  accepted); `equal_shares_*` take flattened `long long` utilities — pybind
  rejects float utilities there (weights may be float).
- `prob.objectives_weights`: `dict[name -> double]`.
- `prob.variables()`, `prob.constraints` (first constraint = budget; budget =
  `-constraint.constant`, per-var cost from constraint dict). Solvers require
  exactly 1 constraint.

`metrics` (`src/metrics/solved_instance.cpp`) reads less, differently:
- `var.varValue` for every variable (`prob.variables()` + objective-only
  variables); `None` → `ValueError`.
- `objective.constant` + objective dict items (pulp order preserved).
- `prob.constraints`: any number tolerated. PB constraint = the unique `<=`
  constraint over all `prob.variables()` (mirrors `validate_pb_constraint`);
  budget = its `abs(constant)`, per-var cost = its coef (other constraints
  ignored, as python `_pb_costs`); none/many → `ValueError` only from metrics that
  need it (`ejr_plus`, `ejr_plus_up_to_best`, `ejr_plus_degree`,
  `strong_ejr_plus`, `comparative_ejr_plus`).
- `prob.objectives_weights[objective.name]` = voter weight (multiplicity);
  unnamed objective / absent name → 1; non-finite or ≤ 0 → `ValueError`.
  Metrics count a weight-w voter as w identical voters.

## Exposed functions
- `equal_shares_utils(...)`, `equal_shares_add1(...)` — Method of Equal Shares.
  Args: `voters` (`dict[id, weight]`), `projects`, `cost`,
  `approvals_utilities` (`{candidate: [(voter, int utility)]}`),
  `total_utility` (`{candidate: Σ w·u}`, float), `total_budget`. Weight-w
  voter ≡ w identical voters: each copy budget `B / Σw`; Add1 steps the
  budget by `Σw`. All weights 1 → identical to unweighted MES. Exact ties
  broken by `unordered_map` order (may differ weighted vs expanded).
- `expanding_approvals(prob)`, `single_transferable_vote(prob)`,
  `solid_coalition_refinement(prob)`.
- `phragmen(voters, profile, costs, constraints, *, increasing_scalings,
  kappa, bos_version, eps, time_limit, feasibility_backend="highs",
  gurobi_library=None)` → `(rank, timed_out, feasibility_mismatches)` — 1:1
  port of solvers `phragmen_cardinal`, bit-exact parity (`-ffp-contract=off`).
  Ordered list args (`voters` `[(id, w)]`, `profile` `[(cand, [(voter, u)])]`,
  `constraints` `[(sense, constant, [(var, coef)])]`) fix tie/sum order. Float
  utilities OK. Feasibility via `FeasibilityOracle` (below); constraint
  variables outside `profile` = extra never-selected columns. Core
  `src/phragmen.cpp` pybind-free, runs with GIL released.
- `FeasibilityOracle(constraints, candidates, *, backend="highs",
  gurobi_library=None, shortcuts=True)` — `check(c)` / `select(c)`, mirrors
  solvers `FeasibilityChecker`. No GE (sense 1) row → strict `lp.valid()` of
  selected + c. GE → exists 0/1 completion with selected + c = 1 (rows
  without variables dropped, as python). Exact shortcuts first (LE/EQ
  prefilter on nonneg rows, verified-witness pool incl. witness + c
  extension over c's rows, greedy repair + verify),
  then completion MIP: HiGHS (bundled; presolve off, 1 thread) or Gurobi
  (`libgurobi` dlopen'ed at runtime, no build dependency; env per oracle;
  library / license / size-limit errors raise in ctor, before any solve).
  MIP witness rounded + rechecked exactly (tol `1e-9·max(1,|rhs|)`); mismatch
  → re-solve with tightest tolerances (counted in `mismatches`), 2nd mismatch
  → `RuntimeError`. Reusable C++ target `feasibility`
  (`src/feasibility/`) for future native solvers. Note: the pip `gurobipy`
  license is rejected from the C API ("PIP license can only be used from
  gurobipy interface") — Gurobi backend needs a full (e.g. academic) license.
- `metrics.SolvedInstance(prob)` — opaque snapshot of solved problem;
  ro props `num_voters`, `num_candidates`, `total_weight`.
- `metrics.exclusion_ratio(instance)` — weighted fraction of voters with
  objective value exactly 0 (bit-identical to python `obj.value() == 0`).
- `metrics.ejr_plus(instance, up_to_one=True)` — number of unelected
  candidates violating EJR+ (up to one), voters weighted; parity with
  python `ejr_plus`.
- `metrics.ejr_plus_up_to_best(instance)` — strict EJR+ failures with
  sat_v + max unselected coef (objective-only vars in the max); parity
  with python `ejr_plus_up_to_best`.
- `metrics.ejr_plus_degree(instance)` — min over unselected candidates and
  every approver prefix of `(sat + cost) / ((k / n) * B)`, `None` if no
  unselected approved candidate; budget 0 → `ValueError`; parity with
  python `ejr_plus_degree`.
- `metrics.strong_ejr_plus(instance, up_to_one=True)` — pabulib strong EJR+
  failures (W ∪ {c}, voters pay ∝ utility at prices capped by c's, drop
  those paying > B / n, reprice); `up_to_one=False` leaves c's share out of
  the pay; selected var w/o PB cost or no objectives → `ValueError`; parity
  with python `strong_ejr_plus(_strict)`.
- `metrics.comparative_ejr_plus(instance)` — pabulib comparative EJR+ →
  `(failures, ts_below_share)`: EJR timestamps (W / W ∪ {c}, rounds drop
  voters paying ≥ ts), pairs (unselected c2, selected c1) with c2 fitting
  after dropping by descending ts and ts[c2] < ts[c1], plus unselected ts <
  B / n; selected var w/o PB cost or no objectives → `ValueError`; parity
  with python `comparative_ejr_plus`.

See `src/muoblpbindings/__init__.pyi` and `metrics.pyi` for signatures.

## Adding new algorithm
1. Assuming algorithm is named `x`
2. Create `x.cpp` and `x.hpp` files with implementation
3. Bind method in `binder.cpp`
4. Define import and method signature in `__init__.py` and `__init__.pyi`
5. Add and link x.cpp as library in `CMakeLists.txt`
6. Bump project version in `pyproject.toml`

## Adding new metric
1. Assuming metric is named `x`
2. Pure core fn `double metrics::x(const SolvedInstance&)` in
   `src/metrics/x.cpp`, declared in `src/metrics/metrics.hpp` (no pybind/Python
   API inside: runs with GIL released)
3. Need more data? Extend `SolvedInstance` + extraction in
   `src/metrics/solved_instance.cpp`
4. Bind in `binder.cpp` (`metrics_module.def`) with `py::gil_scoped_release`
5. Re-export in `src/muoblpbindings/metrics.py`, add stub in `metrics.pyi`
6. Add `x.cpp` to `metrics` library in `CMakeLists.txt`
7. Bump project version in `pyproject.toml`; relock `solvers` + `analyzers` +
   `experiments`
8. In `analyzers`: python oracle + parity pairing in
   `src/muoblpanalyzers/native_metrics.py` (see
   [analyzers README](../analyzers/README.md))

## Publishing
Independent semver from the rest of the monorepo. Tag `bindings@x.y.z`
(must match `pyproject.toml` version) triggers root
`.github/workflows/wheels.yml`: sdist + cibuildwheel (ubuntu/macos-15/windows,
cp313+cp314) → PyPI via OIDC. No rc/test.pypi route. `workflow_dispatch`
runs a build-only dry run (upload skipped). Every PR additionally builds a
linux wheel + import smoke test; solvers CI tests run against that artifact.
