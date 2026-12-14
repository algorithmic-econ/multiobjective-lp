import random
from typing import Callable

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import LpAffineExpression, LpStatusOptimal, LpVariable, lpSum

from muoblpsolvers import MethodOfEqualSharesExponentialSolver
from muoblpsolvers.election_solver import validate_election_program
from muoblpsolvers.mes.common import (
    binding_utilities,
    prepare_mes_parameters,
)
from muoblpsolvers.mes.mes_exponential import equal_shares_exponential
from muoblpsolvers.utils import bindings_available


@pytest.mark.parametrize(
    "utility_type, expected",
    [
        ("APPROVAL", ["_A", "_C", "_D", "_F"]),
        ("COST", ["_A", "_B", "_D"]),
    ],
)
def test_mes_exponential_solver(
    basic_pb_factory: Callable[[str], MultiObjectiveLpProblem],
    utility_type: str,
    expected: list[str],
):
    solver = MethodOfEqualSharesExponentialSolver(msg=False, budget_init=1)
    problem = basic_pb_factory(utility_type)
    problem.solve(solver)

    assert problem.status == LpStatusOptimal
    selected = [var.name for var in problem.variables() if var.value() == 1.0]
    assert sorted(selected) == sorted(expected)


# voter -> (weight, {candidate: utility}), costs, budget
Spec = tuple[dict[str, tuple[float, dict[str, int]]], dict[str, int], int]


def build(spec: Spec) -> MultiObjectiveLpProblem:
    ballots, costs, budget = spec
    variables = {c: LpVariable(c, cat="Binary") for c in costs}
    for variable in variables.values():
        variable.setInitialValue(0)  # FeasibilityChecker: lp.valid()
    problem = MultiObjectiveLpProblem(
        "mes_exp",
        objectives=[
            LpAffineExpression(
                {variables[c]: u for c, u in utilities.items()}, name=voter
            )
            for voter, (_, utilities) in ballots.items()
        ],
        objectives_weights={v: w for v, (w, _) in ballots.items()},
    )
    problem += (
        lpSum(cost * variables[c] for c, cost in costs.items()) <= budget,
        "pb",
    )
    return problem


def run_exponential(
    problem: MultiObjectiveLpProblem, budget_init: float
) -> list[str]:
    """Ordered winners (solver only exposes the selected set)."""
    pb = validate_election_program(problem, allow_lower_bound=True)
    projects, costs, voters, approvals, totals, _ = prepare_mes_parameters(
        problem, pb, msg=False
    )
    return equal_shares_exponential(
        voters,
        projects,
        costs,
        approvals,
        totals,
        problem,
        budget_init,
        msg=False,
    )


# Round 2 (budgets 7): B (cost 12) first eval caps v2 -> eff 2.4, cached in
# `remaining`; A (eff 5) wins. B re-evaluated (its supporters' budgets
# untouched) must give eff 2.4 again. Old denominator = cached 2.4 instead of
# Σw·u = 6 -> after capping v2 it goes negative, eff -6.24 -> B never picked,
# C taken instead.
STALE_DENOMINATOR: Spec = (
    {
        "v0": (1, {"B": 1, "C": 2}),
        "v1": (1, {"A": 5}),
        "v2": (1, {"B": 5}),
    },
    {"A": 6, "B": 12, "C": 9},
    22,
)


def test_denominator_is_total_utility():
    assert run_exponential(build(STALE_DENOMINATOR), 1) == ["A", "B"]


def test_denominator_is_total_utility_solver():
    problem = build(STALE_DENOMINATOR)
    problem.solve(
        MethodOfEqualSharesExponentialSolver(msg=False, budget_init=1)
    )
    selected = [v.name for v in problem.variables() if v.value() == 1.0]
    assert sorted(selected) == ["A", "B"]


def random_spec(seed: int) -> Spec:
    """Tie-free (large random values); budget = 3·W·k → exact budgets."""
    rng = random.Random(seed)
    candidates = [f"p{j}" for j in range(rng.randint(2, 8))]
    ballots: dict[str, tuple[float, dict[str, int]]] = {}
    for i in range(rng.randint(2, 10)):
        approved = rng.sample(candidates, rng.randint(1, len(candidates)))
        ballots[f"v{i}"] = (
            rng.randint(1, 3),
            {c: rng.randint(1, 10**6) for c in approved},
        )
    costs = {c: rng.randint(10**3, 10**6) for c in candidates}
    weight = int(sum(w for w, _ in ballots.values()))
    k = sum(costs.values()) // (3 * weight) + 1
    return ballots, costs, 3 * weight * k


@pytest.mark.parametrize("seed", range(60))
def test_first_pass_matches_native_mes_utils(seed: int):
    """budget_init = B/(3W) → first pass per-voter budget B/W = native's;
    first pass == native MES_UTILS (fixed denominator), later passes only
    append."""
    if not bindings_available():
        pytest.skip("muoblpbindings not installed")
    from muoblpbindings import equal_shares_utils

    spec = random_spec(seed)
    problem = build(spec)
    pb = validate_election_program(problem, allow_lower_bound=False)
    projects, costs, voters, approvals, totals, budget = (
        prepare_mes_parameters(problem, pb, msg=False)
    )
    native = equal_shares_utils(
        voters,
        projects,
        costs,
        *binding_utilities(approvals, totals),
        budget,
    )
    weight = sum(voters.values())
    exponential = run_exponential(build(spec), budget / (3 * weight))
    assert native
    assert exponential[: len(native)] == native
