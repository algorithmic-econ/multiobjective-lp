# metric-07: EJR+ strict (up_to_one=False)

> **FIRST ACTION when implementing:** call AskUserQuestion with every item
> under "Unresolved questions". Do not write code until answered. Record
> answers in a "Decisions (session)" section of this file.
> Prerequisite: `metric-00-objective-weights` merged into base.

Source: `pabulib-analyzer2/stats.py` (precursor project, sibling dir of
`multiobjective-lp`). Target: `analyzers/src/muoblpanalyzers/metrics.py`.
Index: `plans/metrics-index.md`.

## Decisions (user-confirmed, all metric plans)
- Branching: base `feat/pabulib-metrics-base` (exists; NOT the old
  `feat/roadmap-base-branch`); this plan's branch `feat/metric-ejr-plus-strict` off
  base; PR → base. Never main.
- n = len(objectives) semantics kept (after metric-00: Σ weights, = len when
  unweighted); NOT pabulib's "voters w/ ≥1 positive util".
- Var w/o PB cost (objective-only var) in a cost-based metric → raise
  `ValueError` naming the var.
- Objective weights honored (helpers from metric-00).
- Python only. Native C++ twin = separate follow-up plan, only after the
  python metric is merged.

## Decisions (session, 2026-12-09)
- Own `Metric.EJR_PLUS_STRICT` (inner key `ejr_plus_strict`); `EJR_PLUS`
  output unchanged.
- Cost fix (`_pb_costs`): goldens unchanged (verified: e2e pass; real LPs
  use `int(project.cost)` in every constraint). Diff would → stop & ask.
- Native has same last-wins cost bug (`solved_instance.cpp`
  `candidate_costs[id]` over all constraints) → native follow-up.
  Regression test python-only, not in `HANDCRAFTED_FACTORIES`.
- `ejr_plus_strict` not exported in `__init__.py` (like 01-06).

## Model mapping (verified: `pabulib-analyzer2/utils.py:get_election`)
- pabulib `e.profile[p][v]` = Cost_Sat utility = objective coef `voter[p]`
- voter = objective; weight w_v = `objectives_weights.get(voter.name, 1)`
- selected = var w/ `value() == 1`
- cost = PB constraint coef; budget B = `abs(pb.constant)`
  (`validate_pb_constraint` from `muoblpsolvers.election_solver`)
- pabulib multi-district list → one LP; B = PB rhs (= Σ district budgets)

## Shared helpers (metrics.py; metric-00 adds weight helpers, first metric session adds rest — reuse if present)
- `_weight(problem, voter) -> float`, `_voter_count(problem) -> float` (00)
- `_pb_costs(problem) -> dict[str, float]` via `validate_pb_constraint`
- `_budget(problem) -> float`
- `_selected(problem) -> set[str]`: value()==1 over `problem.variables()`
  AND objective vars (objective-only vars missing from `variables()`, see
  fixture `make_objective_only_variable_problem`)

## Conventions
- new `Metric` enum value in `metric.py` (value = on-disk key, never rename)
- fn `(problem) -> dict`, snake_case inner key; register `PYTHON_STRATEGIES`
- tests in `analyzers/tests/test_metrics.py`, hand-computed on
  `tests/fixtures/problem_factories.py` (arithmetic in comments, like
  existing tests); 1 weighted case per metric (w=2 voter == two identical
  w=1 voters)
- ruff line-length 79; pyright clean; do NOT copy pabulib bugs (listed)

## Verification
- `cd analyzers && poetry run pytest && poetry run ruff check . && poetry run ruff format --check . && poetry run pyright`
- `cd experiments && poetry run pytest && poetry run pytest -m e2e`
  (consumes `Metric`); no golden regen unless decided
- optional: scratchpad script cross-checking pabulib fn vs new metric on 1
  small `.pb` (pabulib needs `pabutools`)

## Context
pabulib `ejr_plus_violations(up_to_one=False)` (stats.py:91), analyzer key
`ejr_plus_violations`. muoblp `ejr_plus` hardcodes `up_to_one = True`.

## Spec
- refactor `ejr_plus` → `_ejr_plus_failures(problem, up_to_one,
  satisfaction=None) -> list[str]`; `EJR_PLUS` output unchanged
  (`satisfaction` override reused by metric-08)
- new strict variant (`up_to_one=False`)

## Pabulib bugs (do not copy)
- muoblp bug (fix here): `ejr_plus` builds `costs` from ALL constraints,
  last wins (metrics.py:84) → use `_pb_costs`
- muoblp: skip `__dummy` var in project loop

## Tests
- tiny: p2 unsel, v2 sat 100 ≥ ½·250 = 125? no → 1 (up_to_one: 0)
- ejr_violation: v3 0 ≥ ¼·250 = 62.5? no → 1
- cost-bug regression on `make_multi_constraint_problem`

## Unresolved questions
- Own `EJR_PLUS_STRICT` Metric vs 2nd key in `EJR_PLUS` (changes on-disk
  output)?
- Cost fix may change `EJR_PLUS` values on multi-constraint problems →
  golden regen ok?
- Native `ejr_plus.cpp` cost lookup — check for same bug; fix now or in
  native follow-up?

## Steps
1. AskUserQuestion (unresolved questions); record decisions
2. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b feat/metric-ejr-plus-strict`
3. Add missing shared helpers
4. Enum value + fn + `PYTHON_STRATEGIES` entry
5. Tests (fixture cases below + weighted case + edge cases)
6. Verification block; update `plans/metrics-index.md` status
7. Commit, PR → `feat/pabulib-metrics-base`; stop, wait for review
