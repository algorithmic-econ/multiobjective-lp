# cleanup-06: MES_UTILS satisfaction semantics (investigation)

> Index: `plans/cleanup-index.md`. Investigation first (report only, no
> PR); fix = follow-up plan after user decision. Independent of
> cleanup-01 (same file `bindings/src/mes_utils.cpp`, so a fix PR goes
> after 01 merges).

## Context
cleanup-00 found: native `equal_shares_utils` picks max
`eff = cost / ρ` (payment = ρ·u, `mes_utils.cpp` ~`:118-121`). That
equals pabutools `method_of_equal_shares` w/ `Additive_Cardinal_Sat` on
**sat = u·cost**, not sat = u (exact-rational port, 3000/3000 random).
⇒ native COST utility behaves like sat = cost², APPROVAL like
pabutools `Cost_Sat`. pabutools with sat = u matches only 0/35 warszawa,
6–13/19 krakow. Used by MES_UTILS, MES_ADD1 (`mes_add1.cpp`) and
MES_CONSTRAINT (`mes_constrains.py`).
User: plan an investigation.

## Questions to answer
1. Origin: what reference was the C++ ported from (equalshares.net
   python/utilities code, pabutools, paper)? Does that reference use
   `cost/ρ` (eff vote count) or `ρ` for cardinal utilities? Cite
   code/paper.
2. Literature: MES with cardinal utilities (Peters, Pierczyński,
   Skowron 2021 "Proportional PB with additive utilities") selects min
   ρ (per-unit-of-utility price). Is max `cost/ρ` equivalent under some
   utility convention (e.g. utilities normalized per cost)? Which
   pabutools sat class matches each experiments `Utility`
   (APPROVAL, COST, ORDINAL, COST_ORDINAL, CUMULATIVE, COST_CUMULATIVE)?
3. Python counterparts: MES_EXPONENTIAL / MES_CONSTRAINT python code
   and any python MES — which rule do they use? Consistency across
   solvers.
4. Impact if switched to min ρ (sat = u): changed selections on golden,
   sample smoke, waw-krk (reuse cleanup-00 scratch
   `/private/tmp/claude-501/s/084302970763/scratchpad/cleanup-00/`
   instances + scripts), and on stored analyzer metrics
   (EJR+, exclusion ratio).
5. Is the current behaviour plausibly intended (e.g. COST utility meant
   to be cost-weighted twice, or approval meant as Cost_Sat as in
   equalshares.net default)? Evidence from git history / docs /
   meeting notes (`documentation/docs/meeting-notes.md`).

## Output (report to orchestrator → user)
- answers 1–5 with citations; impact table; recommendation: keep +
  document / switch rule (all MES users) / add option.
- if fix recommended: draft `cleanup-07` plan outline (scope, golden
  regen expected?, bindings bump).

## Unresolved questions
None upfront (decision after report).

## Steps
1. Read `mes_utils.cpp`, `mes_add1.cpp`, `solvers/src/muoblpsolvers/mes/*`, cleanup-00 scripts/results.
2. Trace origin (git log -S, comments, equalshares.net / pabutools source).
3. Literature + pabutools sat-class mapping per `Utility`.
4. Impact runs (scratch, repo untouched).
5. Report; stop.
