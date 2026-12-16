"""Native FeasibilityOracle == python FeasibilityChecker (same yes/no)."""

import os
import random

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import LpAffineExpression, LpVariable, PulpSolverError, lpSum

from muoblpsolvers import PhragmenNativeSolver
from muoblpsolvers.election_solver import FeasibilityChecker
from muoblpsolvers.native_feasibility import (
    feasibility_kwargs,
    flatten_constraints,
    resolve_gurobi_library,
)
from muoblpsolvers.utils import bindings_available

pytestmark = pytest.mark.skipif(
    not bindings_available(), reason="needs muoblpbindings"
)

GE_ROW = [(-1, -10.0, [("a", 6.0), ("b", 5.0)]), (1, -5.0, [("b", 5.0)])]


def random_lb_problem(
    seed: int, kind: str = "COST"
) -> MultiObjectiveLpProblem:
    """Random PB with lower bounds: PB budget, district caps (partition),
    overlapping category GE / LE rows, GE count, optional EQ ban, optional
    zero-vote (non-profile) candidates; int or float costs."""
    rng = random.Random(seed)
    m = rng.randint(3, 10)
    candidates = [f"p{j}" for j in range(m)]
    floats = rng.random() < 0.3
    costs = {
        c: rng.uniform(1, 400) if floats else rng.randint(1, 400)
        for c in candidates
    }
    variables = {c: LpVariable(c, cat="Binary") for c in candidates}
    voted = candidates if rng.random() < 0.6 else candidates[:-1]
    objectives, weights = [], {}
    for i in range(rng.randint(2, 12)):
        approved = rng.sample(voted, rng.randint(1, len(voted)))
        utilities = {c: (costs[c] if kind == "COST" else 1) for c in approved}
        objectives.append(
            LpAffineExpression(
                {variables[c]: u for c, u in utilities.items()}, name=f"v{i}"
            )
        )
        weights[f"v{i}"] = rng.choice([1, 2, 0.5])
    problem = MultiObjectiveLpProblem(
        "random_lb", objectives=objectives, objectives_weights=weights
    )
    # planted feasible set: every bound leaves it feasible (else most
    # instances are globally infeasible -> empty ranks)
    planted = set(rng.sample(candidates, rng.randint(1, m - 1)))

    def cost(group, only_planted=False):
        return sum(costs[c] for c in group if not only_planted or c in planted)

    def upper(group):  # planted cost + some slack
        inside = cost(group, only_planted=True)
        return inside + rng.uniform(0.01, 0.6) * (cost(group) - inside)

    problem += (
        lpSum(costs[c] * variables[c] for c in candidates)
        <= upper(candidates),
        "pb",
    )
    # districts: partition, LE cap per district
    shuffled = rng.sample(candidates, m)
    cut = rng.randint(1, m - 1)
    for d, district in enumerate((shuffled[:cut], shuffled[cut:])):
        problem += (
            lpSum(costs[c] * variables[c] for c in district)
            <= upper(district),
            f"district_{d}",
        )
    # overlapping categories: cost lower bounds (some upper bounds)
    for k in range(rng.randint(1, 3)):
        # strict subset: an LE row over all candidates = 2nd PB constraint
        category = rng.sample(candidates, rng.randint(1, m - 1))
        if k == 0 or rng.random() < 0.75:  # >= 1 GE row
            lower = rng.uniform(0.3, 0.999) * cost(category, only_planted=True)
            problem += (
                lpSum(costs[c] * variables[c] for c in category) >= lower,
                f"cat_lb_{k}",
            )
        else:
            problem += (
                lpSum(costs[c] * variables[c] for c in category)
                <= upper(category),
                f"cat_ub_{k}",
            )
    if rng.random() < 0.5:
        problem += (
            lpSum(variables.values()) >= rng.randint(1, len(planted)),
            "min_count",
        )
    if rng.random() < 0.3 and len(planted) < m:
        banned = rng.choice(sorted(set(candidates) - planted))
        problem += (variables[banned] == 0, "banned")
    return problem


def pb_candidates(lp: MultiObjectiveLpProblem) -> list[str]:
    return [v.name for v in lp.variables() if v.name != "__dummy"]


def oracle(lp: MultiObjectiveLpProblem, **kwargs):
    from muoblpbindings import FeasibilityOracle

    return FeasibilityOracle(
        flatten_constraints(lp), pb_candidates(lp), **kwargs
    )


def python_sequence(lp: MultiObjectiveLpProblem, seed: int):
    """Random check/select sequence: [(candidate, feasible, selected)]."""
    rng = random.Random(seed)
    checker = FeasibilityChecker(lp)
    variables = lp.variablesDict()
    for var in lp.variables():
        var.setInitialValue(0)
    steps = []
    for name in rng.sample(pb_candidates(lp), len(pb_candidates(lp))):
        variables[name].setInitialValue(1)
        feasible = checker.check()
        select = feasible and rng.random() < 0.6
        if not select:
            variables[name].setInitialValue(0)
        steps.append((name, feasible, select))
    return steps


def native_sequence(lp: MultiObjectiveLpProblem, steps, **kwargs):
    native = oracle(lp, **kwargs)
    result = []
    for name, _, select in steps:
        result.append(native.check(name))
        if select:
            native.select(name)
    return result, native


def gurobi_library() -> str:
    try:
        return resolve_gurobi_library(os.environ.get("MUOBLP_GUROBI_LIBRARY"))
    except PulpSolverError as error:
        pytest.skip(f"Gurobi library not found: {error}")


def usable_gurobi_library() -> str:
    """Library + license that run C API solves (pip license does not)."""
    library = gurobi_library()
    from muoblpbindings import FeasibilityOracle

    try:
        FeasibilityOracle(
            GE_ROW, ["a", "b"], backend="gurobi", gurobi_library=library
        )
    except RuntimeError as error:
        pytest.skip(f"Gurobi unusable: {error}")
    return library


BACKENDS = ["highs", pytest.param("gurobi", marks=pytest.mark.gurobi)]


def backend_kwargs(backend: str) -> dict:
    if backend == "gurobi":
        return {"backend": "gurobi", "gurobi_library": usable_gurobi_library()}
    return {"backend": backend}


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("seed", range(60))
def test_oracle_equals_python_checker(seed, backend):
    kwargs = backend_kwargs(backend)
    lp = random_lb_problem(seed)
    steps = python_sequence(lp, seed)
    expected = [feasible for _, feasible, _ in steps]

    for shortcuts in (True, False):
        result, native = native_sequence(
            lp, steps, shortcuts=shortcuts, **kwargs
        )
        assert native.has_lower_bound
        assert native.mismatches == 0
        assert result == expected, f"shortcuts={shortcuts}"


@pytest.mark.parametrize("seed", range(200))
def test_shortcuts_identical(seed):
    """Shortcut layer (prefilter / witness pool / repair) never changes the
    answer; checked on more seeds than the CBC-bound parity test."""
    lp = random_lb_problem(seed, kind="APPR")
    rng = random.Random(seed)
    names = pb_candidates(lp)
    with_shortcuts, without = oracle(lp), oracle(lp, shortcuts=False)
    for name in rng.sample(names, len(names)):
        feasible = with_shortcuts.check(name)
        assert without.check(name) == feasible
        if feasible and rng.random() < 0.6:
            with_shortcuts.select(name)
            without.select(name)
    assert with_shortcuts.backend_solves <= without.backend_solves


def test_lb_fixture_equals_python_checker(pb_with_lb_factory):
    lp = pb_with_lb_factory("APPROVAL")
    steps = python_sequence(lp, seed=0)
    result, native = native_sequence(lp, steps)
    assert result == [feasible for _, feasible, _ in steps]


@pytest.mark.parametrize("seed", range(30))
def test_no_lower_bound_equals_valid(seed):
    """No GE row: oracle == lp.valid() of selected + candidate, no MIP."""
    lp = random_lb_problem(seed)
    for name in [n for n, c in lp.constraints.items() if c.sense == 1]:
        del lp.constraints[name]
    rng = random.Random(seed)
    variables = lp.variablesDict()
    for var in lp.variables():
        var.setInitialValue(0)
    native = oracle(lp)
    assert not native.has_lower_bound
    for name in rng.sample(pb_candidates(lp), len(pb_candidates(lp))):
        variables[name].setInitialValue(1)
        valid = lp.valid()
        assert native.check(name) == valid
        if valid and rng.random() < 0.6:
            native.select(name)
        else:
            variables[name].setInitialValue(0)
    assert native.backend_solves == 0


def test_non_profile_candidate_completes_lower_bound():
    """GE satisfiable only by a never-selectable column (zero-vote
    candidate): feasible, like python's completion over all variables."""
    from muoblpbindings import FeasibilityOracle

    rows = [(-1, -10.0, [("a", 5.0), ("z", 5.0)]), (1, -1.0, [("z", 1.0)])]
    native = FeasibilityOracle(rows, ["a"], shortcuts=False)
    assert native.check("a")


def test_forced_mismatch_resolves_with_warning_count():
    from muoblpbindings import FeasibilityOracle

    native = FeasibilityOracle(
        GE_ROW, ["a", "b"], shortcuts=False, _force_mismatch=1
    )
    assert native.check("b")
    assert native.mismatches == 1
    assert native.backend_solves == 2


def test_forced_double_mismatch_raises():
    from muoblpbindings import FeasibilityOracle

    native = FeasibilityOracle(
        GE_ROW, ["a", "b"], shortcuts=False, _force_mismatch=2
    )
    with pytest.raises(RuntimeError, match="exact check"):
        native.check("b")


def test_unknown_backend_raises():
    from muoblpbindings import FeasibilityOracle

    with pytest.raises(ValueError, match="feasibility_backend"):
        FeasibilityOracle(GE_ROW, ["a", "b"], backend="cbc")
    with pytest.raises(PulpSolverError, match="feasibility_backend"):
        feasibility_kwargs("cbc")


def test_gurobi_bad_library_raises():
    from muoblpbindings import FeasibilityOracle

    with pytest.raises(RuntimeError, match="feasibility_backend='highs'"):
        FeasibilityOracle(
            GE_ROW, ["a", "b"], backend="gurobi", gurobi_library="/nope.so"
        )
    with pytest.raises(PulpSolverError, match="does not exist"):
        resolve_gurobi_library("/nope.so")


def test_gurobi_not_loaded_without_lower_bound():
    """No GE row: Gurobi never needed, bad library not touched."""
    from muoblpbindings import FeasibilityOracle

    native = FeasibilityOracle(
        GE_ROW[:1], ["a", "b"], backend="gurobi", gurobi_library="/nope.so"
    )
    assert native.check("a")


@pytest.mark.gurobi
def test_gurobi_unusable_raises_before_solving(pb_with_lb_factory):
    """Library found but license rejected (e.g. pip license via C API):
    PhragmenNative raises PulpSolverError naming the option to change."""
    library = gurobi_library()
    from muoblpbindings import FeasibilityOracle

    try:
        FeasibilityOracle(
            GE_ROW, ["a", "b"], backend="gurobi", gurobi_library=library
        )
        pytest.skip("Gurobi license usable from C API")
    except RuntimeError:
        pass
    solver = PhragmenNativeSolver(
        msg=False, feasibility_backend="gurobi", gurobi_library=library
    )
    with pytest.raises(PulpSolverError, match="feasibility_backend='highs'"):
        pb_with_lb_factory("APPROVAL").solve(solver)
