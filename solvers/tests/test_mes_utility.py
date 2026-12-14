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
