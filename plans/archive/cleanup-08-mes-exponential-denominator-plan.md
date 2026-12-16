# cleanup-08: MES_EXPONENTIAL denominator fix

> Index: `plans/cleanup-index.md`. Branch `fix/mes-exponential-denominator`
> off `feat/pabulib-metrics-base`. Python only (solvers). Small PR.
> Must merge before cleanup-07 (07 touches the same function).

## Context (cleanup-06 finding)
`solvers/src/muoblpsolvers/mes/mes_exponential.py:~107`
`denominator = remaining[candidate]  # total utility of c` — after a
candidate's first evaluation `remaining[c]` holds its previous effective
vote count, not Σw·u → ρ wrong whenever a supporter is budget-capped.
C++ `mes_utils.cpp` fixed the same bug long ago (muoblpbindings
`e3ff7f6`: denominator = `total_utility`). Selection rule (max cost/ρ)
NOT changed here (that is cleanup-07).

## Decisions (user, binding)
- Separate small PR, independent of the rule switch.

## Design
- `denominator = total_utility[candidate]` (weighted Σw·u, same as the
  structure the C++ uses; check name in this file).
- Drop/adjust misleading comment. Keep everything else.

## Tests (`solvers/tests/test_mes_exponential.py`)
- regression instance where a supporter is capped in a later round and
  the old denominator changes the pick (find via small seeded search;
  must fail pre-fix).
- parity vs native MES_UTILS core on instances where MES-Exp does a
  single budget pass (if feasible — the C++ already has the fix), else
  vs an exact hand computation.

## Verification
- shared block (`cleanup-index.md`). e2e golden: does golden include
  MES_EXPONENTIAL? if rows change → regen w/ justification commit (user
  OK'd golden alignment for MES fixes); sample smoke unaffected
  (MES_ADD1 only).
- measure impact on waw-krk MES_EXPONENTIAL if stored results exist
  (report only).

## Unresolved questions
None.

## Steps
1. `git fetch origin && git checkout -b fix/mes-exponential-denominator origin/feat/pabulib-metrics-base`
2. Regression test (red).
3. Fix; tests green.
4. Shared verification (+ golden check).
5. leftovers entry `### From cleanup-08`, tick index, archive plan.
6. Commit, PR → base; stop, wait for review.
