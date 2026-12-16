# cleanup-00: MES_UTILS impact study (report only)

> Index: `plans/cleanup-index.md`. No PR, no repo changes (scratchpad
> only, repo venvs untouched). Ends with report to user → user go/no-go
> for cleanup-01.

## Context
Native MES_UTILS (`bindings/src/mes_utils.cpp`) has 2 suspected bugs:
- **T (truncation)**: `:14` local `using Utility = long long` shadows
  `common.hpp` `double`; `remaining` (`:71`) stores `eff_vote_count`
  (`:132`) → truncated → sort (`:89`) and early `break` use wrong
  bound.
- **N (tie-break)**: `break_ties` `:47` returns `choices[0]` after
  cost/utility filters; order = `unordered_map` iteration → exact ties
  differ weighted vs expanded, platform-dependent.
User: verify impact of T before fixing; N fix approved (lexicographic).

## Variants
- `old` = current bindings 0.0.25
- `T` = `remaining` as double only
- `T+N` = T + final tie-break by smallest candidate name

## Method
1. Copy `bindings/` to scratchpad, patch, build 2 wheels (T, T+N)
   (`pip wheel`, build-dir in scratch); 3 scratch venvs (copy of
   solvers deps + each wheel).
2. Instances:
   - golden fixture (`experiments/tests/fixtures/golden`, MES_UTILS rows)
   - waw-krk inputs from `experiments/resources/independent-waw-krk.jsonc`
     (MES_UTILS only, all utilities in config, dedup + non-dedup)
   - seeded random (`make_random_problem`-like, 300 seeds) weighted vs
     expanded, incl. forced exact ties (equal cost + utility).
3. Per variant: selections, rank, runtime.
4. Reference: pabutools 1.2.2 `method_of_equal_shares` (cardinal
   utilities, experiments venv, `python -I`) on same instances → which
   variant matches (note pabutools tie-break rule).
5. Also count how often `remaining` truncation actually changes the
   visit order / early break (instrumented build, optional).

## Report (to user, in chat + leftovers draft)
Table: instance set × variant → #changed selections vs old, #match
pabutools, weighted≠expanded count, runtime delta. Golden rows that
will change. Recommendation.

## Results (2026-12-14)
0/216 waw-krk + golden selections change (old/T/N/T+N); T alone changes
nothing on random either, N changes exact-twin picks; repro + full
table in `leftovers.md` "From cleanup-00/01". Native == pabutools sat =
u·cost (→ cleanup-06). User: go for 01, tie rule kept.

## Unresolved questions
None (ask only if results are surprising, e.g. T changes many waw-krk
selections or T diverges from pabutools).

## Steps
1. Scratch copy + patch T, T+N; build wheels; 3 venvs.
2. Write scratch runner (old/T/T+N/pabutools) for golden + waw-krk.
3. Random weighted vs expanded + forced ties.
4. Collect table, runtime.
5. Report to user; stop, wait for go on cleanup-01.
6. Record results summary in `cleanup-index.md` notes.
