from collections.abc import Callable

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import LpStatusOptimal

from muoblpsolvers import MethodOfEqualSharesAdd1Solver
from muoblpsolvers.types import Utility

from .mes_reference import mes_add1_min_rho
from .test_mes_utility import spec_from_problem
from .test_mes_weights import build, random_spec, solve


@pytest.mark.parametrize(
    "utility_type, expected",
    [
        ("APPROVAL", ["_A", "_D", "_E", "_F"]),
        ("COST", ["_A", "_D", "_E", "_F"]),
    ],
)
def test_add1_mes_solver(
    basic_pb_factory: Callable[[Utility], MultiObjectiveLpProblem],
    utility_type: Utility,
    expected: list[str],
):
    # when
    solver = MethodOfEqualSharesAdd1Solver()
    problem = basic_pb_factory(utility_type)
    reference = sorted(mes_add1_min_rho(spec_from_problem(problem)))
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


@pytest.mark.parametrize("seed", range(40))
def test_matches_exact_min_rho_add1(seed):
    """Small costs (few add1 steps of W for the exact reference), large
    random utilities (tie-free)."""
    ballots, costs, _ = random_spec(seed)
    costs = {c: x // 5000 + 1 for c, x in costs.items()}
    spec = (ballots, costs, sum(costs.values()) // 2 + 1)
    assert solve(MethodOfEqualSharesAdd1Solver, build(spec, False)) == sorted(
        mes_add1_min_rho(spec)
    )
