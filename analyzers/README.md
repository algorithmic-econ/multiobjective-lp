# Analyzers
Metrics for analysing solved multi objective linear programs
(`muoblp.MultiObjectiveLpProblem` with variable values set, e.g. by a solver
from `muoblpsolvers`).

---

## Installation
```shell
pip install muoblpanalyzers            # python metrics
pip install "muoblpanalyzers[native]"  # + C++ native metrics (muoblpbindings)
```

## Usage
```python
from muoblpanalyzers import Metric, get_metrics, ejr_plus

problem.solve(solver)  # any solved MultiObjectiveLpProblem

get_metrics([Metric.EXCLUSION_RATIO, Metric.EJR_PLUS_NATIVE], problem)
# {"EXCLUSION_RATIO": {"exclusion_ratio": 0.25}, "EJR_PLUS_NATIVE": {"ejr_plus": 0}}

ejr_plus(problem)  # single metric -> {"ejr_plus": 0}
```

## Metrics
`Metric` values are stable keys (used in persisted results), never renamed.
Metrics from `AVG_SATISFACTION` on are ported from the pabulib analyzer
(`stats.py`), extended to weighted voters.

| `Metric` | Function | Result | Notes |
|---|---|---|---|
| `EXCLUSION_RATIO` | `exclusion_ratio` | `{"exclusion_ratio": float}` | weighted share of objectives (voters) with value 0 |
| `SUM_OBJECTIVES` | `sum_objectives` | `{"sum": float}` | weighted sum of objective values |
| `EJR_PLUS` | `ejr_plus` | `{"ejr_plus": int}` | unelected projects violating EJR+ (up to one), weighted voters |
| `CONSTRAINTS` | `invalid_constraints` | `{"pb_constraint": bool, "invalid_count": int}` | needs PB constraint |
| `INSTANCE_SIZE` | `instance_size` | `{"size": int}` | number of variables |
| `TOTAL_COST` | `total_cost` | `{"total_cost": float}` | needs PB constraint |
| `AVG_SATISFACTION` | `avg_satisfaction` | `{"avg_satisfaction": float}` | weighted sum of objective values / n (n = Σ voter weights) |
| `AVG_SCORE_SATISFACTION` | `avg_score_satisfaction` | `{"avg_score_satisfaction": float}` | Σ over selected p of (weighted score of p / cost_p) / n; PB cost 0 raises |
| `AVG_CUMULATIVE_SATISFACTION` | `avg_cumulative_satisfaction` | `{"avg_cumulative_satisfaction": float}` | weighted mean of per-voter share Σ coef·x / Σ coef (voter with Σ coef 0 → 0) |
| `AVG_CUMULATIVE_SCORE_SATISFACTION` | `avg_cumulative_score_satisfaction` | `{"avg_cumulative_score_satisfaction": float}` | as above, coefs divided by PB cost; PB cost 0 raises |
| `AVG_COST` | `avg_cost` | `{"avg_cost": float}` | mean PB cost of selected projects (none selected → 0) |
| `BUDGET_EXHAUSTION` | `budget_exhaustion` | `{"budget_exhaustion": float}` | selected PB cost / budget; budget 0 raises |
| `EJR_PLUS_STRICT` | `ejr_plus_strict` | `{"ejr_plus_strict": int}` | as `EJR_PLUS`, strict (no "up to one") |
| `EJR_PLUS_UP_TO_BEST` | `ejr_plus_up_to_best` | `{"ejr_plus_up_to_best": int}` | strict EJR+, voter satisfaction + best unselected coef |
| `EJR_PLUS_DEGREE` | `ejr_plus_degree` | `{"ejr_plus_degree": float \| None}` | min (sat + cost_p) / (k/n · B) over unselected p and approver prefixes; ≥ 1 ⇒ EJR+ up to one; `None` if no unselected approved project |
| `POWER_INEQUALITY` | `power_inequality` | `{"power_inequality": float}` | weighted squared deviation of voter power (Σ cost_p / approvers_p over selected approved p) from its mean |
| `STRONG_EJR_PLUS` | `strong_ejr_plus` | `{"strong_ejr_plus": int}` | pabulib strong EJR+ (up to one) failures; slow on big instances → prefer native |
| `STRONG_EJR_PLUS_STRICT` | `strong_ejr_plus_strict` | `{"strong_ejr_plus_strict": int}` | strict variant |
| `COMPARATIVE_EJR_PLUS` | `comparative_ejr_plus` | `{"comparative_ejr_plus": int, "comparative_ejr_plus_ts_below_share": int}` | pabulib comparative EJR+ (timestamp-based); very slow on citywide instances (hours) → prefer native |
| `EXCLUSION_RATIO_NATIVE` | native | same as `EXCLUSION_RATIO` | needs `[native]` |
| `EJR_PLUS_NATIVE` | native | same as `EJR_PLUS` | needs `[native]` |
| `EJR_PLUS_STRICT_NATIVE` | native | same as `EJR_PLUS_STRICT` | needs `[native]` |
| `EJR_PLUS_UP_TO_BEST_NATIVE` | native | same as `EJR_PLUS_UP_TO_BEST` | needs `[native]` |
| `EJR_PLUS_DEGREE_NATIVE` | native | same as `EJR_PLUS_DEGREE` | needs `[native]` |
| `STRONG_EJR_PLUS_NATIVE` | native | same as `STRONG_EJR_PLUS` | needs `[native]` |
| `STRONG_EJR_PLUS_STRICT_NATIVE` | native | same as `STRONG_EJR_PLUS_STRICT` | needs `[native]` |
| `COMPARATIVE_EJR_PLUS_NATIVE` | native | same as `COMPARATIVE_EJR_PLUS` | needs `[native]` |

Voter weight = `problem.objectives_weights[objective.name]` (multiplicity
of deduplicated identical voters; unnamed / absent → 1; float ok,
non-finite or ≤ 0 raises `ValueError`). A weight-w voter counts as w
identical voters.

PB constraint = single `<=` constraint covering all candidates
(`muoblpsolvers.election_solver.validate_pb_constraint`); missing or ambiguous
raises.

## Input requirements
Checked by `get_metrics` before any metric (and before the native handle
is built), in this order:
1. Solved problem: every variable (incl. objective-only ones; pulp's
   `__dummy` skipped) has a value, else `ValueError("Variable {name} has no
   value (varValue is None)")` (same message as the native handle).
2. Non-negative utilities: every objective coefficient ≥ 0, else
   `ValueError("Objective {name} has negative coefficient for {var}")`
   (unnamed objective → `#{index} (unnamed)`). Objective constants are not
   checked.
3. EJR-family metrics (`EJR_FAMILY` in `metrics.py`: `EJR_PLUS*`,
   `STRONG_EJR_PLUS*`, `COMPARATIVE_EJR_PLUS`) assume approval-like
   utilities. If any objective is cost-scaled (≥ 1 nonzero coef, every
   nonzero coef = k · PB cost, integer k ≥ 1: COST, COST_ORDINAL,
   COST_CUMULATIVE utilities) one `RuntimeWarning` is emitted per call.
   Skipped without a unique PB constraint. Can also fire for other
   utilities when every coef happens to be a multiple of the cost (e.g. a
   voter approving only cost-1 projects).

Direct metric function calls (`ejr_plus(problem)`, ...) are unguarded.

## Native metrics
C++ implementations from `muoblpbindings.metrics`, each a twin of a python
metric (`PYTHON_COUNTERPART`) with identical results (parity-tested, exact).
* Imports are lazy: python metrics work without bindings; a native metric
  without bindings raises `ImportError` (no silent python fallback).
* `get_metrics` builds one `SolvedInstance` handle per problem, shared by all
  requested native metrics; a snapshot of variable values at build time.

## Adding a metric
* Python: function `(MultiObjectiveLpProblem) -> dict` in `metrics.py`,
  `Metric` member in `metric.py`, entry in `PYTHON_STRATEGIES`.
* Native: follow "Adding new metric" in the
  [bindings README](../bindings/README.md), then register strategy in
  `NATIVE_STRATEGIES` and its python oracle in `PYTHON_COUNTERPART`
  (`native_metrics.py`). Parity tests pick it up from `PYTHON_COUNTERPART`.
* `experiments` consumers: add matching `AnalyzerResult` field
  (`experiments/src/helpers/analyzers/model.py`).

## Development
```shell
$ poetry install --all-extras
$ poetry run pytest
$ poetry run pyright
```
C++ edits need a reinstall of the bindings into this venv:
`poetry run pip install --force-reinstall --no-deps ../bindings`.
