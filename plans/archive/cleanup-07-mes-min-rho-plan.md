# cleanup-07: MES selection rule → min ρ (literature)

> Index: `plans/cleanup-index.md`. Prerequisites: cleanup-01 (#98) and
> cleanup-08 merged (same files). Branch `fix/mes-min-rho` off
> `feat/pabulib-metrics-base`. Investigation evidence:
> `plans/archive/cleanup-06-mes-utils-semantics-plan.md` (Results).

## Decisions (user, binding)
- Switch ALL MES users to min ρ (sat = objective coef), no legacy
  option: native `equal_shares_utils` (MES_UTILS, MES_ADD1,
  MES_CONSTRAINT) + python MES_EXPONENTIAL.
- Sample smoke frozen refs change → update them (justify in leftovers).
- MES_CONSTRAINT impact measured inside this plan (step 2) and reported
  before finishing.
- Also fix MES_EXPONENTIAL early-break pruning (cleanup-08 finding): cached
  score assumed upper bound, false after budget top-up between rounds →
  candidates skipped (80/3000 seeded). Invalidate/recompute cache on
  top-up; regression test (fails pre-fix). Scratch evidence:
  `/private/tmp/claude-501/s/084302970763/scratchpad/cleanup-08/`.

## Design
- `bindings/src/mes_utils.cpp`: candidate score = 1/ρ (or select min ρ
  directly), `remaining` init = TU/cost (upper bound of 1/ρ), payment =
  ρ·u; rename `eff_vote_count` → `inv_rho`/similar; tie rule unchanged
  (cost → utility → name, cleanup-01). Doc comment w/ Utility → sat
  table (cleanup-06 Q2).
- `mes_exponential.py`: same switch.
- bindings bump (next after 01's 0.0.26), relock solvers + analyzers +
  experiments.
- solvers README: MES section states rule + Utility → sat table.

## Tests
- seeded parity vs pabutools `method_of_equal_shares`
  (`Additive_Cardinal_Sat`, sat = u) — pabutools available? (solvers
  venv lacks it → exact-rational python port in tests, cross-checked
  once vs pabutools in scratch; or add pabutools as solvers dev dep:
  decide, prefer port).
- new-rule COST on approval data == pabutools `Cost_Sat`.
- weighted == expanded (existing property tests still green).
- cleanup-01 repro/tie tests: re-derive expected values under min ρ.

## Verification
- shared block. e2e golden: cleanup-06 found no MES set change (rank
  swap only) — confirm; regen only if needed w/ justification.
- sample smoke: new refs expected (cleanup-06): APPROVAL
  0.0046/228198/101, COST 0.0033/1.34468e11/0, COST_ORDINAL
  0.0032/2.79233e11/0, bronowice 0.0666/4.35159e9/0 → update
  `cleanup-index.md` shared block + leftovers.
- MES_CONSTRAINT impact run (selections, iterations, runtime) on
  krakow/warszawa dedup inputs (cleanup-00/06 scratch instances) → in
  PR body + leftovers.
- stored `independent-waw-krk*` MES results become stale → leftovers
  note (no rerun, C12).

## Unresolved questions
None (report surprises).

## Steps
1. `git fetch origin && git checkout -b fix/mes-min-rho origin/feat/pabulib-metrics-base` (after 01 + 08 merged)
2. MES_CONSTRAINT before/after impact run (scratch) → note.
3. Tests (red).
4. C++ + python switch; bump + relock.
5. Shared verification; update frozen refs.
6. leftovers: `### From cleanup-06` (findings summary) + `### From cleanup-07`; tick index rows 06 (if not yet) + 07; archive plan.
7. Commit, PR → base; stop, wait for review.

## Results
- Commits: C++ min ρ + tests (exact-rational port `solvers/tests/mes_reference.py`), MES-Exp min ρ + pruning reset + README, bindings 0.0.27 + relock (lock diffs: muoblpbindings version only), docs.
- Red on 0.0.26: 150 new/updated tests; MES-Exp w/o reset: 2 handcrafted + 7/100 seeded. Green after.
- Golden unchanged; sample refs == cleanup-06 prediction; MES_CONSTRAINT impact + details in `leftovers.md` "From cleanup-07".
