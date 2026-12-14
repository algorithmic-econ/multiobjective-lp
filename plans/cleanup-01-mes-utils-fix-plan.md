# cleanup-01: MES_UTILS fix (bindings)

> Index: `plans/cleanup-index.md`. Prerequisite: cleanup-00 report +
> user go. Branch `fix/mes-utils` off `feat/pabulib-metrics-base`.

## Decisions (user, binding)
- Fix truncation (T) and tie-break (N); golden regen ok.
- Tie-break: after cost + utility filters, lexicographically smallest
  candidate name.

## Design
- `bindings/src/mes_utils.cpp`: drop local `using Utility = long long`
  (or rename for remaining uses that truly are ints) → `remaining` is
  `unordered_map<CandidateId, double>`.
- `break_ties`: final `ranges::min(choices)`; remove commented-out
  throw block.
- Check `mes_add1.cpp:14` same alias: only touch if cleanup-00 showed
  same pattern (else note in leftovers).
- bump `bindings/pyproject.toml` 0.0.25 → 0.0.26; analyzers `native`
  pin unchanged; relock solvers + analyzers + experiments
  (`poetry lock`); `poetry install --all-extras` in analyzers.

## Tests (`solvers/tests/test_mes_utility.py` / `test_mes_weights.py`)
- truncation repro: minimal instance from cleanup-00 (fails pre-fix).
- weighted vs expanded identical incl. exact ties (fails pre-fix).
- tie-break unit: 2+ identical candidates → smallest name selected.

## Commits
1. `remaining` double
2. name tie-break
3. bindings bump + relock
4. golden regen (`UPDATE_GOLDEN=1 poetry run pytest -m e2e`), msg
   justifies; diff must touch MES_UTILS rows only (watch T19 int→float
   drift)

## Verification
- shared block (`cleanup-index.md`); sample smoke EXACT (MES_ADD1 only,
  unaffected).
- rerun cleanup-00 scratch runner with installed build == `T+N` row.

## Unresolved questions
None.

## Steps
1. `git checkout feat/pabulib-metrics-base && git pull && git checkout -b fix/mes-utils`
2. Tests first (red on 0.0.25).
3. Commit 1 + 2; rebuild; tests green.
4. Bump + relock (commit 3).
5. Golden regen (commit 4), inspect diff.
6. Shared verification + cleanup-00 rerun.
7. leftovers entry, tick index, archive plan.
8. Commit, PR → base; stop, wait for review.
