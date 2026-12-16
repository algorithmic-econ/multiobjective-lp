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

## Results (2026-12-14, report-only session)
- Q1 origin: C++ = port of equalshares.net `equal_shares_fixed_budget`
  approval code (`ab5cf16`, mes.cpp); utilities generalization in
  muoblpbindings `0e5ebc1` kept `eff = cost/max_payment` (site calls the
  ordering "cost utilities", https://equalshares.net/implementation/computation/).
- Q2 literature (PPS 2021, arXiv 2008.13276; pabutools `mes_rule.py`
  `afford_factor < best_afford`): select min ρ. max cost/ρ on u ≡ min ρ
  on u·cost. Mapping now → pabutools: APPROVAL = Cost_Sat, COST = c²,
  ORDINAL = (len−idx)·c, CUMULATIVE = pts·c, COST_* = c²·…; under min ρ:
  APPROVAL = Cardinality_Sat, COST = Cost_Sat, others = coef.
- Q3 all MES users share the rule: native UTILS/ADD1/CONSTRAINT +
  python MES_EXPONENTIAL (own copy). Side bug: MES_EXPONENTIAL
  denominator = `remaining[c]` (→ cleanup-08). Rest of repo (Greedy,
  EJR+ analyzers, Phragmen) treats coef as satisfaction.
- Q4 impact (TN = cleanup-01 fixes vs TNR = + min ρ): golden no set
  change; sample MES_ADD1 APPROVAL 0.0033/219239/167 → 0.0046/228198/101,
  COST 0.0035/1.34763e11/0 → 0.0033/1.34468e11/0, COST_ORDINAL
  0.0032/2.79444e11/0 → 0.0032/2.79233e11/0, bronowice same. waw COST
  MES_ADD1 35/35 changed, 898→1208 selected, sum ratio 0.94; krk
  COST_ORDINAL 9/19. EJR+ (COST/COST_ORDINAL) 0 under both. TN APPROVAL
  ≡ TNR COST exactly. TNR == pabutools sat=u 108/108 waw-krk.
- Q5 not intended for cardinal case: meeting notes `:127-133` "utility
  = objective coefficient".
- Scratch: `/private/tmp/claude-501/s/084302970763/scratchpad/cleanup-06/`
  (`scripts/exact_rho.py`, `patch_rho.py`, `results/wawkrk_summary.txt`).

## Decisions (user, after report)
- Switch all MES users to min ρ, no option → cleanup-07.
- Update sample frozen refs (in 07).
- MES_EXPONENTIAL denominator → separate small PR cleanup-08 (before 07).
- MES_CONSTRAINT impact measured inside 07.
