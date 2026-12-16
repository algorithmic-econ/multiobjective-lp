# Solvers
This package contains all solver implementations and required utility scripts.

---

## Installation
```shell
pip install muoblpsolvers
```
Or use any other package manager.

Alternatively you can install locally (see [Development](#development)).

### C++ python bindings
C++ bindings live in the monorepo subproject [`bindings/`](../bindings/README.md)
(`muoblpbindings`).

## Solvers
PuLP name / class module / experiments `solver_type` / bindings-backed / constructor options:

| PuLP name | Module | `solver_type` | Bindings | Options (defaults) |
|---|---|---|---|---|
| `Greedy` | `greedy_solver.py` | `GREEDY` | no | — |
| `Phragmen` | `phragmen.py` | `PHRAGMEN` | no | `increasing_scalings=False`, `kappa=1.0`, `bos_version=False`, `eps=1e-6` |
| `PhragmenNative` | `phragmen_native.py` | — | yes | same as `Phragmen` + `feasibility_backend="highs"`, `gurobi_library=None` |
| `SummedObjectives` | `summed_objectives_lp_solver.py` | `SUMMING` | no | `use_gurobi=False` |
| `MethodOfEqualSharesExponential` | `mes/mes_exponential.py` | `MES_EXPONENTIAL` | no | `budget_init` (required) |
| `MethodOfEqualSharesConstrains` | `mes/mes_constrains.py` | `MES_CONSTRAINT` | yes | `cost_modification_base=1.007`, `max_iterations=200` |
| `MethodOfEqualSharesAdd1` | `mes/mes_add1.py` | `MES_ADD1` | yes | — |
| `MethodOfEqualSharesUtility` | `mes/mes_utility.py` | `MES_UTILS` | yes | — |
| `SingleTransferableVote` | `single_transferable_vote.py` | `STV` | yes | — |
| `ExpandingApprovals` | `expanding_approvals.py` | `EXPANDING_APPROVALS` | yes | — |
| `SolidCoalitionRefinement` | `solid_coalition_refinement.py` | `SOLID_COALITION_REFINEMENT` | yes | — |

Modules are under `src/muoblpsolvers/`.

### Method of Equal Shares
All MES solvers share one rule: native `equal_shares_utils`
(`bindings/src/mes_utils.cpp`; MES-Utility, MES-Add1 and MES-Constrains call
it) and python MES-Exponential. Each round selects the affordable candidate
with minimal ρ, the price per unit of utility (supporters pay
`min(ρ·u, budget)`, payments sum to the cost), as in Peters, Pierczyński,
Skowron 2021 and pabutools `method_of_equal_shares` with
`Additive_Cardinal_Sat`: satisfaction = objective coefficient. Ties: cheaper
→ larger total utility → smallest name. A weight-w voter acts as w identical
voters. Satisfaction per experiments `Utility`:

| `Utility` | satisfaction (coefficient) | pabutools equivalent |
|---|---|---|
| `APPROVAL` | 1 | `Cardinality_Sat` |
| `COST` | cost | `Cost_Sat` |
| `ORDINAL` | `len(ballot) - rank` | — |
| `CUMULATIVE` | points | — |
| `COST_ORDINAL` | cost · (`len(ballot) - rank`) | — |
| `COST_CUMULATIVE` | cost · points | — |

Before bindings 0.0.27 the rule was max cost/ρ (satisfaction u·cost, e.g.
`APPROVAL` behaved as `Cost_Sat`).

## Solver contract
All solvers follow PuLP's `LpSolver` contract:
* **Constructor**: `Solver(msg=True, timeLimit=None, options=None, **solver_options)`;
  solver options are keyword arguments, stored in `optionsDict` and serialized
  by `toDict()`/`toJson()` (`None` kwargs are dropped by PuLP).
* **`available()`**: `True` for pure-python solvers; bindings-backed solvers
  return whether `muoblpbindings` imports (imports are lazy, so
  `import muoblpsolvers` works without bindings).
* **Status**: `actualSolve(lp)` sets `lp.status` and returns it.
* **`msg=False`**: no output during solve.
* **`timeLimit`**: Greedy, Phragmen, PhragmenNative, MES-Exponential and MES-Constrains
  (coarsely, per iteration) stop early with `LpStatusNotSolved`;
  SummedObjectives passes it to CBC/Gurobi; other bindings-backed solvers
  emit a warning and ignore it.
* **Validation**: all PB solvers (all except SummedObjectives) reject programs
  outside the binary PB shape — no objectives, non 0/1 variables, negative
  utilities or costs — with `PulpSolverError`.
* **Lower-bound (`>=`) constraints**: supported by Greedy, Phragmen,
  PhragmenNative, MES-Exponential and MES-Constrains; MES-Add1, MES-Utility,
  STV, ExpandingApprovals and SolidCoalitionRefinement reject them with
  `PulpSolverError` (they would ignore them and return a wrong answer).
* **PhragmenNative feasibility**: same answers as python `FeasibilityChecker`
  (CBC) but in C++ — exact shortcuts + completion MIP via
  `feasibility_backend`: `"highs"` (bundled, default) or `"gurobi"`
  (libgurobi from `gurobi_library`, else `$GUROBI_HOME/{lib,bin}`, else the
  `gurobipy` package; needs a full Gurobi license — the pip license is
  rejected from the C API). Unusable Gurobi → `PulpSolverError` before
  solving. Helpers in `native_feasibility.py` (reusable by future native
  solvers). Gurobi tests are local only (no license in CI): marker
  `gurobi`, deselected by default; run `poetry install --with gurobi &&
  poetry run pytest -m gurobi` (solves skip without a usable license;
  `MUOBLP_GUROBI_LIBRARY` overrides the library path).
* **PhragmenNative**: C++ port of Phragmen, identical selection and rank
  order (bit-exact parity, ties broken by profile order in both).
* **Known limitation**: those five also ignore upper-bound (`<=`) constraints
  other than the PB budget constraint (e.g. per-district caps).

## Example Solver
1. See example [SummedObjectivesLpSolver](src/muoblpsolvers/summed_objectives_lp_solver.py)
2. Solver has to be a class that extends `LpSolver`
3. Solver needs to override method `actualSolve` to accept an instance of `MultiObjectiveLpProblem`, set `lp.status` and return it

## PuLP registration
`import muoblpsolvers` registers all 11 solvers into PuLP's registry, so they
resolve through the standard PuLP API:
```python
import muoblpsolvers  # side effect: registers solvers
import pulp

solver = pulp.getSolver("Phragmen", kappa=2.0)  # any of the 11 names
"Phragmen" in pulp.listSolvers()                 # True
```
Registered names: `ExpandingApprovals`, `Greedy`, `MethodOfEqualSharesAdd1`,
`MethodOfEqualSharesConstrains`, `MethodOfEqualSharesExponential`,
`MethodOfEqualSharesUtility`, `Phragmen`, `PhragmenNative`,
`SingleTransferableVote`,
`SolidCoalitionRefinement`, `SummedObjectives`.

**Mechanism.** PuLP 3.3.2 drives `getSolver`/`listSolvers` off the module-level
list `pulp.apis._all_solvers` (`getSolver` builds `{cls.name: cls}` from it).
Registration appends our solver classes to that list in place. It runs
automatically on import via `register_solvers()` (also exported for explicit
use); the function is idempotent and only appends classes, so it never
instantiates a solver and stays bindings-free (C++ binding imports are lazy,
inside each solver's `actualSolve`).

## Development
`core` and `bindings` are path dependencies; `poetry install` compiles
bindings from `../bindings` (C++20 toolchain, see
[bindings README](../bindings/README.md)).
```shell
$ cd multiobjective-lp/solvers # package root
$ poetry install
$ poetry run pytest
$ poetry run pyright
$ poetry run ruff check .. && poetry run ruff format --diff ..  # CI ruff version
```
