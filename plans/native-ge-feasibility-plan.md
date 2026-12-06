# Native GE (lower-bound) feasibility: HiGHS default, Gurobi opt-in

**Status: IMPLEMENTED (bindings 0.0.24), see `leftovers.md` native-ge-feasibility.**

## Context
- Native solvers (`PhragmenNative`; future native Greedy / MES-Exp) reject GE (D15). Python `FeasibilityChecker` (`solvers/src/muoblpsolvers/election_solver.py:66`) = completion MIP: selected → LB=1, rest free binary, all constraints, obj 0; feasible iff optimal. Via `PULP_CBC_CMD` = subprocess + temp file per check (17–29 ms).
- Native checker (`bindings/src/phragmen.cpp:133`) = `lp.valid()` only.
- Constraints: `Σ cost_j x_j {≤,≥} b`, coefs ≥ 0; districts partition, categories overlap → real MIP needed.
- Goal: exact GE support in C++, no GIL callback, no python during solve. HiGHS bundled (default), Gurobi via parameter.

## Investigation summary
- Bench (warszawa_2023 LB instance 138 vars / 3 GE; synth 1000 cands / 22 GE), per check: CBC subprocess 17–29 ms, HiGHS (presolve off) 1.8–3.5 ms, Gurobi 1 thread 0.08–0.4 ms. Exact shortcuts resolve 63–98% checks w/o solver. All backends identical answers on every check. Timed via `highspy`/`gurobipy` wrappers (solver-dominated, C++ ≈ same). Scripts not kept.
- Phragmen n≈1000 (~300k checks) est.: CBC ≈ 2.5 h, HiGHS ≈ 10–20 min, Gurobi ≈ 2 min, shortcuts+Gurobi ≲ 30 s.
- `gurobipy` wheel ships full `libgurobi<ver>.{so,dylib,dll}` + size-limited license (≤2000 vars/constrs) → lib dlopen-able, **but pip license rejected from C API** (`GRBstartenv` 10009 "PIP license can only be used from gurobipy interface") → Gurobi backend needs full license. `highspy` wheel = static, no headers/lib → HiGHS from source.
- Gurobi env start (pip license): 8.4 ms first, 0.3 ms median.
- Rejected: GIL callback, custom exact B&B (= own MIP solver), CBC lib in-process (build pain), CP-SAT (heavy), LP relaxation (inexact).

## Relation to PuLP
- PuLP = python modelling layer only. Solvers run as subprocess (`PULP_CBC_CMD`: writes MPS, runs bundled `cbc`, parses file) or in-process via vendor python API (`GUROBI` → gurobipy, `HiGHS` → highspy). Always python-driven → C++ cannot reuse it.
- Native: python flattens `lp.constraints` to tuples (as `phragmen_native.py` does) → C++ builds own model via HiGHS C++ / Gurobi C API.
- Python reference keeps PuLP + CBC (goldens). Parity python↔native = same exact yes/no from different MIP solvers; tolerance edge only.

## Decisions (user, binding)
1. Default backend `highs`; Gurobi opt-in via parameter (most users academic license). No `auto`.
2. Gurobi unusable (lib missing, license fail, size limit) → raise **before solving**: oracle ctor builds model + probe optimize (no LBs fixed); error `10010` (size limit) / license errors → python exception naming the option to change.
3. HiGHS via CMake `FetchContent` (URL tarball + SHA256, pinned v1.16.0), `find_package(highs CONFIG)` first (system/brew/conda) → fetch fallback. scikit-build-core persistent `build-dir` for incremental rebuilds. No checkout / worktree / CI checkout changes. Cost: network on fresh build, sdist not offline-installable.
4. Witness mismatch (solver feasible, rounded witness fails exact C++ check) → re-solve with tightest tolerances + warning; still mismatch → raise.
5. Gurobi env per solve call (create in oracle, free at end). Peak license use = Pool workers either way; per-process cache only holds idle tokens + thread-safety issues; start cost negligible (WLS ~1 s/instance acceptable).
6. Scope: wire `PhragmenNative` only; feasibility mechanism = reusable standalone lib + python helper for future native Greedy / MES-Exp.
7. No Gurobi in CI (no long-term license possible). Gurobi tests local only: marker `gurobi`, opt-in `pytest -m gurobi`; skip if lib not found / license unusable.

## Design
- `bindings/src/feasibility/` → static CMake target `feasibility` (no solver-specific code), linked into `methods`:
  - `oracle.{hpp,cpp}` — `FeasibilityOracle(constraints, m, BackendConfig)`: `check(candidate)`, `select(candidate)`. No GE → current `lp.valid()` logic (moved from `phragmen.cpp`, EQ strict, mirrors python). GE → shortcuts then backend.
  - Shortcuts (exact): LE prefilter (only if all LE coefs ≥ 0), witness pool (bitset subset test), greedy repair + exact verify.
  - `backend.hpp` — `struct CompletionBackend { virtual bool solve(lower_bounds, witness&) = 0; virtual void tighten() = 0; }`; model built once, per check only LBs change.
  - `highs_backend.cpp` — `Highs::passModel`, `changeColsBounds`, `run`; `presolve off`, `threads 1`, `output_flag false`.
  - `gurobi_backend.cpp` — dlopen/dlsym (`LoadLibrary` win); own minimal prototypes + constants (no `gurobi_c.h`); env `OutputFlag 0`, `Threads 1`, tight `FeasibilityTol`/`IntFeasTol`; per check `GRBsetdblattrarray(LB)` + `GRBoptimize`; probe optimize in ctor.
  - Both: round witness → exact recheck → mismatch handling (decision 4).
- Binder: `feasibility_backend: "highs" | "gurobi"`, `gurobi_library: str | None`.
- Python `solvers/src/muoblpsolvers/native_feasibility.py` (reusable): `flatten_constraints(lp)`, `resolve_gurobi_library(option)` = option → `GUROBI_HOME/lib` → `gurobipy` package `.libs`; none → raise.
- `PhragmenNativeSolver`: kwargs `feasibility_backend="highs"`, `gurobi_library=None`; `allow_lower_bound=True`; update `LOWER_BOUND_SOLVERS` + docstrings.
- GIL released whole solve (as now).

## Steps
1. CMake: `find_package(highs)` → `FetchContent` fallback (static, tests/examples off); scikit-build-core `build-dir`; build locally (needs `cmake` — not installed on laptop; `SDKROOT`/`CXXFLAGS` workaround), record build time + wheel size.
2. `feasibility` target + no-GE path moved from `phragmen.cpp`; existing tests green.
3. Shortcut layer + unit tests (shortcut on/off identical).
4. `highs_backend` + tests vs python `FeasibilityChecker` on `pb_with_lb_factory` + seeded random LB (overlapping cats).
5. `gurobi_backend` (dlopen, probe) + same tests (skip w/o lib); missing lib / bad path / size-limit (>2000 vars on pip license) raise tests.
6. Mismatch path: forced-mismatch unit test (re-solve + warning, raise on 2nd).
7. Binder + `native_feasibility.py` + `PhragmenNative` kwargs, allow GE.
8. Parity: `PhragmenNative` vs `PhragmenSolver` selections on LB instances, both backends.
9. Bump bindings 0.0.24; experiments config docs for new solver options; `leftovers.md` entry.
10. Bench warszawa LB: python vs native (highs, gurobi) time, identical selections.
