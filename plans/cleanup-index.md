# Post-metrics cleanup — index

Known bugs / gaps left after metrics port (`metrics-index.md`, all 12
merged into `feat/pabulib-metrics-base`). Triaged w/ user 2026-12-14.
One session + small PR per plan, branch off base, PR → base (never
main). Native twins + releases out of scope. Done plans →
`plans/archive/`.

## Decisions (user, binding)
| ID | Item | Decision | Plan |
|---|---|---|---|
| A1 | MES_UTILS `remaining` truncation (`mes_utils.cpp:14` local `Utility = long long`) | fix, impact study first | 00, 01 |
| A2 | MES_UTILS `break_ties` `choices[0]` (unordered_map order) | fix, lexicographically smallest name; golden regen ok | 00, 01 |
| A3 | GE-blind solvers ignore non-PB `<=` caps | keep documented (future non-PB solvers ok) | — |
| A4 | single-district all-projects UPPER → "too many PB constraint" | clear `ValueError` at generation | 04 |
| B5 | EJR-family on cost utilities (`TODO: Check if utility was COST based`) | warning as early as possible + doc | 02 |
| B6 | negative objective coefs | raise, every metric + doc | 02 |
| B7 | metric-08 objective-only vars in max util | confirmed, no change | — |
| B8 | `EJR_PLUS_STRICT_NATIVE` not registered | add | 03 |
| B9 | varValue None: py silently wrong, native raises | one upfront guard, native msg | 02 |
| C10 | aggregator knows 4 metrics only | add mapping | 05 |
| C11 | new metrics not in sample smoke | add | 05 |
| C12 | stale old waw-krk MES/PHRAGMEN rows, no new metrics | ignore | — |
| D13 | bindings 0.0.21–0.0.25 / solvers / analyzers unreleased | release after base→main | — |
| D14 | `wheels.yml` never run w/ HiGHS FetchContent | flagged later (user tags first) | — |
| D15 | GH issues still open | ignore | — |
| D16 | old bindings repo archive | ignore | — |
| D17 | no metric-12 entry in `leftovers.md` | add | 02 |
| D18 | Gurobi 10010 untested; no per-MIP time limit | flagged later | — |
| E1 | native MES_UTILS ranks by cost/ρ ≡ pabutools sat = u·cost (cleanup-00) | investigate (user) | 06 |
| E2 | MES tie rule cost→utility→name vs pabutools name-only | keep cost→utility→name (user) | 01 |
| E3 | cleanup-06: switch all MES to min ρ, no legacy option; update sample refs; MES_CONSTRAINT impact measured in 07 | user | 07 |
| E4 | MES_EXPONENTIAL denominator = `remaining[c]` bug | separate small PR | 08 |
| E5 | MES_EXPONENTIAL early-break pruning invalid after budget top-up (cleanup-08) | fold into 07 | 07 |

## Plans
| NN | Unit | Plan | Branch | Depends on | Done |
|---|---|---|---|---|---|
| 00 | MES_UTILS impact study (report, no PR) | [cleanup-00-mes-utils-impact-plan.md](archive/cleanup-00-mes-utils-impact-plan.md) | — (scratch) | — | [x] |
| 01 | MES_UTILS fix (bindings) | [cleanup-01-mes-utils-fix-plan.md](archive/cleanup-01-mes-utils-fix-plan.md) | `fix/mes-utils` | 00 + user go | [x] |
| 02 | analyzers input guards + leftovers docs | [cleanup-02-analyzers-input-guards-plan.md](archive/cleanup-02-analyzers-input-guards-plan.md) | `feat/analyzers-input-guards` | — | [x] |
| 03 | `EJR_PLUS_STRICT_NATIVE` | [cleanup-03-ejr-plus-strict-native-plan.md](archive/cleanup-03-ejr-plus-strict-native-plan.md) | `feat/ejr-plus-strict-native` | — | [x] |
| 04 | single-district all-projects UPPER error | [cleanup-04-single-district-upper-plan.md](archive/cleanup-04-single-district-upper-plan.md) | `fix/single-district-upper` | — | [x] |
| 05 | aggregator mapping + sample smoke | [cleanup-05-aggregator-new-metrics-plan.md](archive/cleanup-05-aggregator-new-metrics-plan.md) | `feat/aggregator-new-metrics` | 03 (02 preferred) | [x] |
| 06 | MES_UTILS satisfaction semantics (investigation, report) | [cleanup-06-mes-utils-semantics-plan.md](archive/cleanup-06-mes-utils-semantics-plan.md) | — (scratch) | 00 | [x] |
| 08 | MES_EXPONENTIAL denominator fix | [cleanup-08-mes-exponential-denominator-plan.md](archive/cleanup-08-mes-exponential-denominator-plan.md) | `fix/mes-exponential-denominator` | — | [x] |
| 07 | MES rule → min ρ, all MES users (bindings) | [cleanup-07-mes-min-rho-plan.md](archive/cleanup-07-mes-min-rho-plan.md) | `fix/mes-min-rho` | 01, 08 merged | [x] |

Suggested order: 00 (can run in background) → 02 → 03 → 04 → 05 → 01.

## Shared verification (every PR)
- each touched project: `poetry run pytest && poetry run pyright && poetry run ruff check . && poetry run ruff format --check .`
  (experiments has no ruff → `cd analyzers && poetry run ruff check ../experiments`)
- `cd experiments && poetry run pytest -m e2e`: golden unchanged (except 01:
  regen, MES_UTILS rows only)
- sample smoke (`cd experiments/sample-experiment && rm -rf results/* &&
  poetry run ./run.sh && poetry run ./analyze.sh`) frozen refs EXACT:
  APPROVAL 0.0046/228198/101; COST 0.0033/1.34468e11/0; COST_ORDINAL
  0.0032/2.79233e11/0; bronowice 0.0666/4.35159e9/0 (since 07, bindings
  0.0.27 min ρ; before: 0.0033/219239/167, 0.0035/1.34763e11/0,
  0.0032/2.79444e11/0)
- per plan: `leftovers.md` entry `### From cleanup-NN (<branch>, <date>)`,
  tick table above, move plan to `archive/`.

## Notes for future sessions
- 02: `get_metrics` guards (None value → neg coef → cost-scaled
  `RuntimeWarning` for `EJR_FAMILY`), direct fn calls unguarded. New
  EJR-like metric → add to `EJR_FAMILY` (metrics.py) +
  `test_ejr_family_members`. Handcrafted native parity tests bypass
  `get_metrics` (`_unguarded`; float_constant has neg coefs).
- 00: T/N fixes change nothing on golden / waw-krk (0/216); only exact-tie twins + tiny small-int instances. `equal_shares_utils` shared by MES_UTILS/ADD1/CONSTRAINT. Native == pabutools sat = u·cost (→ 06). Details: `leftovers.md` "From cleanup-00/01".
- 01: bindings 0.0.26 (not tagged); golden no regen; sample smoke EXACT (ADD1 APPROVAL rank 139/140 swap only).
- 07: bindings 0.0.27 (not tagged); all MES = min ρ (sat = coef), MES-Exp pruning reset on top-up; exact-rational reference `solvers/tests/mes_reference.py`; golden no regen; sample refs updated (shared block). Details: `leftovers.md` "From cleanup-07".

## Open after cleanup (2026-12-15)
All 00–08 merged (#95–#101), base `548ec10`.

Housekeeping (local):
1. [x] (2026-12-15) 8 sub-session worktrees under `.claude/worktrees/` (+ their poetry
   cache venvs, merged local branches) → `git worktree remove`, delete
   branches, drop venvs.
2. [x] (2026-12-15) `plans/native-ge-feasibility-plan.md` implemented
   (bindings 0.0.24) → archived `plans/archive/`.
3. "Notes for future sessions" above only has 00/01/02/07; 03–06, 08
   details in `leftovers.md` (optional).
4. Scratchpad (`/private/tmp/claude-501/s/084302970763/scratchpad/`) is
   ephemeral; results summarised in archived plans + leftovers, scripts
   not kept.

Next (user decisions):
- D13 release after base→main (versions bumped in chore/pre-release):
  tag on main merge commit bindings@0.0.31 (0.0.21–0.0.31 never tagged)
  → solvers@0.0.16 (bindings floor 0.0.31) → analyzers@0.0.2 (solvers
  floor 0.0.16) → optional core 1.0.6.
- D14 `wheels.yml` HiGHS: dry run via `workflow_dispatch` (chore/pre-release).
- Native twins: done (`native-metrics-index.md`).

Unowned findings:
- Stored `independent-waw-krk*` MES + PHRAGMEN results stale (pre MES
  fixes + min ρ); C12 = no rerun.
- MES_CONSTRAINT never reaches feasibility w/ district LBs (old + new
  rule; cost-scaling loop, cleanup-07).
- CONSTRAINTS `invalid_count` 1 on krakow citywide rows = A3 (MES_ADD1
  ignores per-district caps).
- D18: Gurobi size-limit (10010) path untested; native Phragmen no
  per-MIP time limit.
