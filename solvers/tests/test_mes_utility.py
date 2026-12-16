from collections.abc import Callable

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import LpStatusOptimal

from muoblpsolvers import (
    MethodOfEqualSharesAdd1Solver,
    MethodOfEqualSharesUtilitySolver,
)
from muoblpsolvers.election_solver import validate_election_program
from muoblpsolvers.mes.common import binding_utilities, prepare_mes_parameters
from muoblpsolvers.types import Utility
from muoblpsolvers.utils import bindings_available

from .mes_reference import mes_min_rho
from .test_mes_weights import Spec, build, random_spec, solve, twin_spec


def spec_from_problem(problem: MultiObjectiveLpProblem) -> Spec:
    pb = validate_election_program(problem, allow_lower_bound=True)
    _, costs, voters, approvals, _, budget = prepare_mes_parameters(
        problem, pb, msg=False
    )
    ballots: dict[str, tuple[float, dict[str, int]]] = {
        v: (w, {}) for v, w in voters.items()
    }
    for candidate, supporters in approvals.items():
        for voter, utility in supporters:
            ballots[voter][1][candidate] = int(utility)
    return ballots, {c: int(x) for c, x in costs.items()}, int(budget)


@pytest.mark.parametrize(
    "utility_type, expected",
    [
        ("APPROVAL", ["_A", "_E", "_F"]),
        ("COST", ["_A", "_D", "_E"]),
    ],
)
def test_mes_utility_solver(
    basic_pb_factory: Callable[[Utility], MultiObjectiveLpProblem],
    utility_type: Utility,
    expected: list[str],
):
    # when
    solver = MethodOfEqualSharesUtilitySolver()
    problem = basic_pb_factory(utility_type)
    reference = sorted(mes_min_rho(spec_from_problem(problem)))
    problem.solve(solver)

    # then
    assert problem.status == LpStatusOptimal
    selected = [
        project.name
        for project in [
            var for var in problem.variables() if var.value() == 1.0
        ]
    ]

    assert selected == expected
    assert reference == expected


# min ρ, not max total utility (rule before bindings 0.0.27: max cost/ρ, i.e.
# satisfaction u·cost). Budget 5 each. A: ρ 1 (cost 1, u 1); B: ρ 5 (cost 10,
# u 1+1). A first, then B needs 10 > 4 + 5 -> {A}. Old rule took B (cost/ρ
# 2 > 1), then A unaffordable.
MIN_RHO: Spec = (
    {"v0": (1, {"A": 1, "B": 1}), "v1": (1, {"B": 1})},
    {"A": 1, "B": 10},
    10,
)


@pytest.mark.parametrize(
    "solver_cls",
    [MethodOfEqualSharesUtilitySolver, MethodOfEqualSharesAdd1Solver],
)
def test_selects_min_rho(solver_cls):
    assert mes_min_rho(MIN_RHO) == ["A"]
    assert solve(solver_cls, build(MIN_RHO, expand=False)) == ["A"]


def native_order(spec: Spec) -> list[str]:
    if not bindings_available():
        pytest.skip("muoblpbindings not installed")
    from muoblpbindings import equal_shares_utils

    problem = build(spec, expand=False)
    pb = validate_election_program(problem, allow_lower_bound=False)
    projects, costs, voters, approvals, totals, budget = (
        prepare_mes_parameters(problem, pb, msg=False)
    )
    return equal_shares_utils(
        voters,
        projects,
        costs,
        *binding_utilities(approvals, totals),
        budget,
    )


@pytest.mark.parametrize("seed", range(100))
def test_matches_exact_min_rho(seed):
    """Tie-free random (large values): native order == exact rationals."""
    spec = random_spec(seed)
    assert native_order(spec) == mes_min_rho(spec)


@pytest.mark.parametrize("seed", range(100))
def test_matches_exact_min_rho_exact_ties(seed):
    """Exact twins -> exact ρ ties, broken cost -> utility -> name."""
    spec = twin_spec(seed)
    assert native_order(spec) == mes_min_rho(spec)


# cleanup-00 repro: `remaining` (previous eff vote count) was stored as long
# long, the truncated bound broke the scan before a better candidate (0.0.25
# {a, b}). Since 0.0.27 the cache holds ρ (lower bound): truncation could
# only lower it, so this instance now just pins the min-ρ result. Budget 7
# each: b ρ 0.5 first (v1 pays 2); a ρ 4 (v1 capped at 5, v0 pays 4) beats
# c ρ 5; c then unaffordable (3 + 0 < 12).
TRUNCATION: Spec = (
    {"v0": (1, {"c": 3, "a": 1}), "v1": (1, {"c": 1, "a": 2, "b": 4})},
    {"a": 9, "b": 2, "c": 12},
    14,
)


@pytest.mark.parametrize(
    "solver_cls",
    [MethodOfEqualSharesUtilitySolver, MethodOfEqualSharesAdd1Solver],
)
def test_previous_rho_not_truncated(solver_cls):
    assert mes_min_rho(TRUNCATION) == ["b", "a"]
    assert solve(solver_cls, build(TRUNCATION, expand=False)) == ["a", "b"]


TWIN_NAMES = ["kiwi", "fig", "plum", "date", "apple", "lime", "pear", "yuzu"]


@pytest.mark.parametrize(
    "solver_cls",
    [MethodOfEqualSharesUtilitySolver, MethodOfEqualSharesAdd1Solver],
)
def test_exact_twins_smallest_name_wins(solver_cls):
    """Identical cost + per-voter utilities -> exact ρ tie (5); budget
    affords one twin only -> lexicographically smallest name."""
    spec: Spec = (
        {f"v{i}": (1, {name: 2 for name in TWIN_NAMES}) for i in range(3)},
        {name: 30 for name in TWIN_NAMES},
        30,
    )
    assert solve(solver_cls, build(spec, expand=False)) == ["apple"]


def test_tie_prefers_cheaper_before_name():
    """Equal ρ (1, nobody capped): cheaper wins even with larger name (cost
    -> utility -> name); a then unaffordable (4 < 6)."""
    spec: Spec = ({"v": (1, {"a": 6, "z": 3})}, {"a": 6, "z": 3}, 7)
    selected = solve(
        MethodOfEqualSharesUtilitySolver, build(spec, expand=False)
    )
    assert mes_min_rho(spec) == ["z"]
    assert selected == ["z"]
