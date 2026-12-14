# cleanup-04: all-projects UPPER constraint → clear error

> Index: `plans/cleanup-index.md`. Branch `fix/single-district-upper`
> off `feat/pabulib-metrics-base`. Experiments only.

## Context
Single-district instance (e.g. bronowice alone): baseline = only
`total_budget` (all projects ≤ B). A DISTRICT UPPER config for that
district (or a CATEGORY UPPER covering every project) adds a 2nd
all-projects `≤` row → every solver fails in `validate_pb_constraint`
with cryptic `Problem has too many PB constraint`. Multi-district case
already raises clear `ValueError` (T31 name collision,
`pabutools_to_molp.py:~71`).

## Decisions (user, binding)
- Raise clear `ValueError` at generation.

## Design (`experiments/src/helpers/transformers/pabutools_to_molp.py`)
- In the loop after `baseline_names` check: config constraint with
  sense LE whose variable set == all project variables →
  `ValueError("constraint '<name>' covers all projects, duplicating the
  budget constraint; drop it or lower the budget instead")`.
- GE (LOWER) all-projects rows unaffected (not PB candidates).

## Tests (`experiments/tests/test_pabutools_to_molp.py`)
- single-district DISTRICT UPPER → raises (msg names constraint).
- CATEGORY UPPER covering all projects → raises.
- single-district DISTRICT LOWER, partial CATEGORY UPPER → ok.
- existing multi-district collision test unchanged.

## Verification
- shared block (`cleanup-index.md`); e2e golden + sample smoke
  unaffected (no such configs).

## Unresolved questions
None.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b fix/single-district-upper`
2. Tests (red).
3. Check in `pabutools_to_multi_objective_lp`.
4. Shared verification.
5. leftovers entry (+ mark T31 note resolved), tick index, archive plan.
6. Commit, PR → base; stop, wait for review.
