from collections.abc import Callable

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import LpStatusOptimal

from muoblpsolvers import (
    MethodOfEqualSharesAdd1Solver,
    MethodOfEqualSharesUtilitySolver,
)
from muoblpsolvers.types import Utility

from .test_mes_weights import Spec, build, solve


@pytest.mark.parametrize(
    "utility_type, expected",
    [
        ("APPROVAL", ["_A", "_D", "_E"]),
        ("COST", ["_B", "_D", "_F"]),  # TODO: check results
        # TODO: Test other utility types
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


# cleanup-00 repro: `remaining` (previous eff vote count) was stored as
# long long. Round 1 picks b and stores c's eff 2.4 as 2; round 2 a reaches
# 2.25 and the truncated bound 2 < 2.25 broke the scan before c (eff 2.4).
TRUNCATION: Spec = (
    {"v0": (1, {"c": 3, "a": 1}), "v1": (1, {"c": 1, "a": 2, "b": 4})},
    {"a": 9, "b": 2, "c": 12},
    14,
)


@pytest.mark.parametrize(
    "solver_cls",
    [MethodOfEqualSharesUtilitySolver, MethodOfEqualSharesAdd1Solver],
)
def test_previous_eff_vote_count_not_truncated(solver_cls):
    assert solve(solver_cls, build(TRUNCATION, expand=False)) == ["b", "c"]


TWIN_NAMES = ["kiwi", "fig", "plum", "date", "apple", "lime", "pear", "yuzu"]


@pytest.mark.parametrize(
    "solver_cls",
    [MethodOfEqualSharesUtilitySolver, MethodOfEqualSharesAdd1Solver],
)
def test_exact_twins_smallest_name_wins(solver_cls):
    """Identical cost + per-voter utilities, integer eff -> exact tie;
    budget affords one twin only -> lexicographically smallest name."""
    spec: Spec = (
        {f"v{i}": (1, {name: 2 for name in TWIN_NAMES}) for i in range(3)},
        {name: 30 for name in TWIN_NAMES},
        30,
    )
    assert solve(solver_cls, build(spec, expand=False)) == ["apple"]


def test_tie_prefers_cheaper_before_name():
    """Equal eff (3 = total utility, nobody capped): cheaper wins even with
    larger name (cost -> utility -> name)."""
    spec: Spec = ({"v": (1, {"a": 3, "z": 3})}, {"a": 6, "z": 3}, 7)
    selected = solve(
        MethodOfEqualSharesUtilitySolver, build(spec, expand=False)
    )
    assert selected == ["z"]
