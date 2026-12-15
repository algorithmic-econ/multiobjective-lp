import warnings
from collections.abc import Mapping, Sequence
from typing import cast

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import LpAffineExpression, LpVariable, PulpSolverError

from muoblpanalyzers import native_metrics
from muoblpanalyzers.metric import Metric
from muoblpanalyzers.metrics import (
    EJR_FAMILY,
    PYTHON_STRATEGIES,
    avg_cost,
    avg_cumulative_satisfaction,
    avg_cumulative_score_satisfaction,
    avg_satisfaction,
    avg_score_satisfaction,
    _ejr_timestamp,
    _pb_costs,
    _selected,
    _weight,
    budget_exhaustion,
    comparative_ejr_plus,
    ejr_plus,
    ejr_plus_degree,
    ejr_plus_strict,
    ejr_plus_up_to_best,
    exclusion_ratio,
    get_metric_strategy,
    get_metrics,
    instance_size,
    invalid_constraints,
    power_inequality,
    strong_ejr_plus,
    strong_ejr_plus_strict,
    sum_objectives,
    total_cost,
)

from .fixtures.problem_factories import (
    make_all_excluded_problem,
    make_ejr_violation_problem,
    make_float_constant_problem,
    make_multi_constraint_problem,
    make_non_pb_coef_problem,
    make_none_excluded_problem,
    make_objective_only_variable_problem,
    make_random_problem,
    make_tiny_problem,
    make_weighted_objectives_problem,
    make_weighted_problem,
    make_weighted_problem_expanded,
)


def test_total_cost():
    problem = make_tiny_problem()
    assert total_cost(problem) == {"total_cost": 100}


def test_sum_objectives():
    problem = make_tiny_problem()
    assert sum_objectives(problem) == {"sum": 200}


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # v1 100 + v2 100 (p1 sel) / 2
        (make_tiny_problem, 100),
        # v1 100 + v2 100 + v3 0 + v4 0 (p2 unsel) / 4
        (make_ejr_violation_problem, 50),
        # nothing selected
        (make_all_excluded_problem, 0),
        # p1 10 + p3 7 (objective-only, sel) / 4
        (make_objective_only_variable_problem, 4.25),
    ],
)
def test_avg_satisfaction(factory, expected):
    assert avg_satisfaction(factory()) == {"avg_satisfaction": expected}


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # p1 sel: (v1 100 + v2 100) / cost 100 = 2 -> 2 / 2
        (make_tiny_problem, 1.0),
        # p1 sel: (v1 100 + v2 100) / cost 100 = 2 -> 2 / 4
        (make_ejr_violation_problem, 0.5),
        # nothing selected
        (make_all_excluded_problem, 0),
    ],
)
def test_avg_score_satisfaction(factory, expected):
    assert avg_score_satisfaction(factory()) == {
        "avg_score_satisfaction": expected
    }


def test_avg_score_satisfaction_objective_only_selected_raises():
    # p3 selected, appears in objectives only -> no PB cost
    problem = make_objective_only_variable_problem()
    with pytest.raises(ValueError, match="p3 has no PB cost"):
        avg_score_satisfaction(problem)


def test_avg_score_satisfaction_zero_cost_selected_raises():
    # tiny w/ cost[p1] (selected) 100 -> 0
    problem = make_tiny_problem()
    pb = problem.constraints["pb_constraint"]
    p1 = next(var for var in pb if var.name == "p1")
    pb.expr[p1] = 0  # `0 * p1` would drop p1 from the constraint
    with pytest.raises(ValueError, match="p1 has PB cost 0"):
        avg_score_satisfaction(problem)


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # v1 100/100 + v2 100/300 (p1 sel, p2 unsel) / 2
        (make_tiny_problem, (1 + 1 / 3) / 2),
        # v1 10/10 + v2 20/50 + v3 30/60 (p1, p2 sel, p3 unsel) / 3
        (make_none_excluded_problem, (1 + 0.4 + 0.5) / 3),
        # nothing selected
        (make_all_excluded_problem, 0),
    ],
)
def test_avg_cumulative_satisfaction(factory, expected):
    assert avg_cumulative_satisfaction(factory()) == {
        "avg_cumulative_satisfaction": expected
    }


def test_avg_cumulative_satisfaction_empty_objective():
    # weighted: a (w 3) 100/100, b (w 1) 0/100; + empty e (w 2): sum of
    # coefs 0 -> contributes 0, weight kept in n: (3*1 + 0 + 0) / 6
    problem = make_weighted_problem()
    problem.objectives.append(LpAffineExpression(name="e"))
    problem.objectives_weights["e"] = 2
    assert avg_cumulative_satisfaction(problem) == {
        "avg_cumulative_satisfaction": 0.5
    }


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # cost p1 100, p2 200 (p1 sel): v1 (100/100) / (100/100) = 1;
        # v2 (100/100) / (100/100 + 200/200) = 0.5 -> (1 + 0.5) / 2
        (make_tiny_problem, 0.75),
        # v1, v2: p1 sel -> 1 each; v3, v4: p2 unsel -> 0 -> 2 / 4
        (make_ejr_violation_problem, 0.5),
        # nothing selected
        (make_all_excluded_problem, 0),
        # cost p1 10, p2 20, p3 30 (p1, p2 sel): v1 (10/10) / (10/10) = 1;
        # v2 (20/20) / (20/20 + 30/30) = 0.5; v3 (1 + 1) / (1 + 1 + 1)
        (make_none_excluded_problem, (1 + 0.5 + 2 / 3) / 3),
        # PB = total_budget, cost p1..p5 10..50 (p1, p3 sel): v1 1; v2 0;
        # v3 (5/30) / (5/30 + 5/40) = 4/7; v4 0;
        # v5 (1/10) / (1/10 + 2/50) = 5/7; v6 0 -> (1 + 4/7 + 5/7) / 6
        (make_multi_constraint_problem, (1 + 4 / 7 + 5 / 7) / 6),
    ],
)
def test_avg_cumulative_score_satisfaction(factory, expected):
    assert avg_cumulative_score_satisfaction(factory()) == {
        "avg_cumulative_score_satisfaction": pytest.approx(expected)
    }


def test_avg_cumulative_score_satisfaction_empty_objective():
    # weighted: a (w 3) 1, b (w 1) 0; + empty e (w 2): sum of scores 0 ->
    # contributes 0, weight kept in n: (3*1 + 0 + 0) / 6
    problem = make_weighted_problem()
    problem.objectives.append(LpAffineExpression(name="e"))
    problem.objectives_weights["e"] = 2
    assert avg_cumulative_score_satisfaction(problem) == {
        "avg_cumulative_score_satisfaction": 0.5
    }


def test_avg_cumulative_score_satisfaction_objective_only_raises():
    # p3 (sel), p4 (unsel) in objectives only -> no PB cost; p3 first
    problem = make_objective_only_variable_problem()
    with pytest.raises(ValueError, match="Variable p3 has no PB cost"):
        avg_cumulative_score_satisfaction(problem)
    # give p3 a cost -> unselected p4 (denominator) still raises
    pb = problem.constraints["pb_constraint"]
    p3 = next(
        var for obj in problem.objectives for var in obj if var.name == "p3"
    )
    pb.expr[p3] = 5
    with pytest.raises(ValueError, match="Variable p4 has no PB cost"):
        avg_cumulative_score_satisfaction(problem)


@pytest.mark.parametrize("name", ["p1", "p2"])  # p1 sel, p2 unsel
def test_avg_cumulative_score_satisfaction_zero_cost_raises(name):
    problem = make_tiny_problem()
    pb = problem.constraints["pb_constraint"]
    var = next(var for var in pb if var.name == name)
    pb.expr[var] = 0  # `0 * var` would drop var from the constraint
    with pytest.raises(ValueError, match=f"Variable {name} has PB cost 0"):
        avg_cumulative_score_satisfaction(problem)


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # p1 sel (100) / 1
        (make_tiny_problem, 100.0),
        # p1 sel (100), p2 unsel / 1
        (make_ejr_violation_problem, 100.0),
        # p1 10 + p2 20 (p3 unsel) / 2
        (make_none_excluded_problem, 15.0),
        # PB = total_budget: p1 10 + p3 30 / 2
        (make_multi_constraint_problem, 20.0),
    ],
)
def test_avg_cost(factory, expected):
    assert avg_cost(factory()) == {"avg_cost": expected}


def test_avg_cost_no_selection():
    # nothing selected -> 0.0 (pabulib), plain float
    result = avg_cost(make_all_excluded_problem())
    assert result == {"avg_cost": 0.0}
    assert type(result["avg_cost"]) is float


def test_avg_cost_objective_only_selected_raises():
    # p3 selected, appears in objectives only -> no PB cost
    problem = make_objective_only_variable_problem()
    with pytest.raises(ValueError, match="p3 has no PB cost"):
        avg_cost(problem)


def test_avg_cost_zero_cost_selected():
    # none_excluded w/ cost[p1] (selected) 10 -> 0: (0 + p2 20) / 2
    problem = make_none_excluded_problem()
    pb = problem.constraints["pb_constraint"]
    p1 = next(var for var in pb if var.name == "p1")
    pb.expr[p1] = 0  # `0 * p1` would drop p1 from the constraint
    assert avg_cost(problem) == {"avg_cost": 10.0}


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # p1 sel (100) / B 250
        (make_tiny_problem, 0.4),
        # p1 sel (100), p2 unsel / B 250
        (make_ejr_violation_problem, 0.4),
        # p1 10 + p2 20 (p3 unsel) / B 100
        (make_none_excluded_problem, 0.3),
        # PB = total_budget: p1 10 + p3 30 / B 100
        (make_multi_constraint_problem, 0.4),
    ],
)
def test_budget_exhaustion(factory, expected):
    assert budget_exhaustion(factory()) == {"budget_exhaustion": expected}


def test_budget_exhaustion_no_selection():
    # nothing selected -> 0 / 250, plain float
    result = budget_exhaustion(make_all_excluded_problem())
    assert result == {"budget_exhaustion": 0.0}
    assert type(result["budget_exhaustion"]) is float


def test_budget_exhaustion_objective_only_selected_raises():
    # p3 selected, appears in objectives only -> no PB cost
    problem = make_objective_only_variable_problem()
    with pytest.raises(ValueError, match="p3 has no PB cost"):
        budget_exhaustion(problem)


def test_budget_exhaustion_zero_budget_raises():
    problem = make_tiny_problem()
    problem.constraints["pb_constraint"].constant = 0
    with pytest.raises(ValueError, match="PB constraint has budget 0"):
        budget_exhaustion(problem)


def test_budget_exhaustion_zero_cost_selected():
    # none_excluded w/ cost[p1] (selected) 10 -> 0: (0 + p2 20) / 100
    problem = make_none_excluded_problem()
    pb = problem.constraints["pb_constraint"]
    p1 = next(var for var in pb if var.name == "p1")
    pb.expr[p1] = 0  # `0 * p1` would drop p1 from the constraint
    assert budget_exhaustion(problem) == {"budget_exhaustion": 0.2}


def test_exclusion_ratio_no_excluded_voters():
    # v1 = 100*1 = 100, v2 = 100*1 + 200*0 = 100 -> 0 of 2 objectives are 0.
    problem = make_tiny_problem()
    assert exclusion_ratio(problem) == {"exclusion_ratio": 0.0}


def test_exclusion_ratio_counts_zero_value_voters():
    # v1 = v2 = 100 (p1 selected); v3 = v4 = 10*0 = 0 (p2 unselected).
    # 2 of 4 objectives evaluate to 0 -> 0.5.
    problem = make_ejr_violation_problem()
    assert exclusion_ratio(problem) == {"exclusion_ratio": 0.5}


def test_instance_size():
    # Counts problem.variables(): p1 + p2. pulp's `__dummy` is injected by
    # fixObjective inside LpProblem.solve(), which this fixture never calls.
    problem = make_tiny_problem()
    assert instance_size(problem) == {"size": 2}


def test_invalid_constraints_all_satisfied():
    # 100*1 + 200*0 = 100 <= 250 -> PB constraint holds, nothing invalid.
    problem = make_tiny_problem()
    assert invalid_constraints(problem) == {
        "pb_constraint": True,
        "invalid_count": 0,
    }


def test_invalid_constraints_over_budget():
    # Select both: 100*1 + 200*1 = 300 > 250 -> the single (PB) constraint
    # is violated.
    problem = make_tiny_problem()
    variables = {variable.name: variable for variable in problem.variables()}
    variables["p2"].setInitialValue(1)

    assert invalid_constraints(problem) == {
        "pb_constraint": False,
        "invalid_count": 1,
    }


def test_ejr_plus_satisfied():
    # Only p2 is unselected. Its single supporter is v2 (satisfaction 100).
    # coalition_size 1, voter_count 2, budget 250, cost[p2] 200:
    #   100 >= (1/2)*250 - 200 = -75  -> satisfied, no failure recorded.
    problem = make_tiny_problem()
    assert ejr_plus(problem) == {"ejr_plus": 0}


def test_ejr_plus_violated():
    # Only p2 is unselected. Voters are walked in ascending satisfaction, so
    # the first supporter reached is v3 (satisfaction 0).
    # coalition_size 1, voter_count 4, budget 250, cost[p2] 10:
    #   0 >= (1/4)*250 - 10 = 52.5  -> FALSE, p2 recorded as a failure.
    problem = make_ejr_violation_problem()
    assert ejr_plus(problem) == {"ejr_plus": 1}


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # p2 unsel; v2 (sat 100) k=1, n 2: 100 >= 1/2*250 = 125? no
        (make_tiny_problem, 1),
        # p2 unsel; v3 (sat 0) k=1, n 4: 0 >= 1/4*250 = 62.5? no
        (make_ejr_violation_problem, 1),
        # p1: v1 (sat 0) k=1, n 3: 0 >= 1/3*250? no; p2: v2 (0) same -> 2
        (make_all_excluded_problem, 2),
        # p3 unsel (B 100), approvers v2 (sat 20), v3 (30), n 3:
        #   v2 k=1: 20 >= 1/3*100 = 33.3? no
        (make_none_excluded_problem, 1),
        # p2 unsel; v2 (sat 0) k=1, n 4: 0 >= 1/4*25? no. p4 (unsel,
        # objective-only) ignored -> 1
        (make_objective_only_variable_problem, 1),
        # B 100 (total_budget), n 6; unsel p2: v2 (0) k=1: 0 >= 100/6? no;
        # p4: v4 (0) no; p5: v6 (0) no -> 3
        (make_multi_constraint_problem, 3),
    ],
)
def test_ejr_plus_strict(factory, expected):
    assert ejr_plus_strict(factory()) == {"ejr_plus_strict": expected}


def test_ejr_plus_cost_from_pb_constraint_only():
    # non-PB constraint w/ another coef for p2 (added after PB):
    # cost must come from PB (200), not the last constraint (5)
    #   up_to_one: v2 100 >= 1/2*250 - 200 = -75 -> ok -> 0
    #   (last-wins bug: 100 >= 125 - 5 = 120 -> 1)
    #   strict: 100 >= 125 -> no -> 1 (cost-free)
    problem = make_non_pb_coef_problem()
    assert ejr_plus(problem) == {"ejr_plus": 0}
    assert ejr_plus_strict(problem) == {"ejr_plus_strict": 1}


def test_ejr_plus_skips_dummy():
    # pulp's fixObjective (inside solve) adds `__dummy` (value None, no PB
    # cost, no approvers) to variables(): skipped, no KeyError
    problem = make_tiny_problem()
    problem.fixObjective()
    assert "__dummy" in {v.name for v in problem.variables()}
    assert ejr_plus(problem) == {"ejr_plus": 0}
    assert ejr_plus_strict(problem) == {"ejr_plus_strict": 1}


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # sat = value + max unsel approved util. v1 100 + 0, v2 100 + 200
        # = 300; p2: v2 k=1, n 2: 300 >= 1/2*250 = 125 -> 0 (strict 1)
        (make_tiny_problem, 0),
        # v1, v2 100 + 0; v3, v4 0 + 10 = 10; p2: v3 k=1, n 4:
        #   10 >= 1/4*250 = 62.5? no -> 1
        (make_ejr_violation_problem, 1),
        # none sel; v1 0 + 100, v2 0 + max(100, 200) = 200, v3 0 + 200;
        # n 3, B 250: p1: v1 k=1 100 >= 83.3, v2 k=2 200 >= 166.7 ok;
        # p2: v2 k=1 ok, v3 k=2 200 >= 166.7 ok -> 0 (strict 2)
        (make_all_excluded_problem, 0),
        # B 100, n 3; v2 20 + 30 = 50, v3 30 + 30 = 60; p3: v2 k=1
        #   50 >= 33.3 ok; v3 k=2 60 >= 66.7? no -> 1
        (make_none_excluded_problem, 1),
        # B 25, n 4; v2 0 + 20; p2: v2 k=1 20 >= 6.25 ok -> 0. p4 (unsel,
        # objective-only) not checked (v4 0 + 9)
        (make_objective_only_variable_problem, 0),
        # B 100, n 6, k=1 threshold 100/6 = 16.7; sel p1, p3:
        #   v2 0 + 10, v3 5 + 5, v4 0 + 8, v5 1 + 2, v6 0 + 4
        #   p2: v2 10 no; p4: v4 8 no; p5: v5 3 no -> 3
        (make_multi_constraint_problem, 3),
        # = tiny (non-PB coef irrelevant, cost-free) -> 0
        (make_non_pb_coef_problem, 0),
    ],
)
def test_ejr_plus_up_to_best(factory, expected):
    assert ejr_plus_up_to_best(factory()) == {"ejr_plus_up_to_best": expected}


def test_ejr_plus_up_to_best_max_not_sum():
    # all_excluded w/ v2 = {p1: 100, p2: 100}: v1 0 + 100, v2 0 + 100
    # (max; sum would be 200), v3 0 + 200; n 3, B 250:
    #   p1: v1 k=1 100 >= 83.3 ok; v2 k=2 100 >= 166.7? no -> fail
    #   p2: v2 k=1 ok; v3 k=2 200 >= 166.7 ok -> 1 (sum: 0)
    problem = make_all_excluded_problem()
    p2 = next(v for v in problem.variables() if v.name == "p2")
    problem.objectives[1][p2] = 100
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 1}


def test_ejr_plus_up_to_best_objective_only_var_counts_in_max():
    # objective_only (B 25, n 4) w/ v2 = {p2: 1}: v2 0 + 1, p2: k=1
    #   1 >= 6.25? no -> 1; + unsel objective-only p4: 9 -> 9 >= 6.25 ok
    problem = make_objective_only_variable_problem()
    variables = {v.name: v for obj in problem.objectives for v in obj}
    v2 = problem.objectives[1]
    v2[variables["p2"]] = 1
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 1}
    v2[variables["p4"]] = 9
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 0}


def test_ejr_plus_up_to_best_all_selected():
    # tiny w/ p2 sel: no unselected project -> 0 (max util 0 for all)
    problem = make_tiny_problem()
    p2 = next(v for v in problem.variables() if v.name == "p2")
    p2.setInitialValue(1)
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 0}


def test_ejr_plus_up_to_best_skips_dummy():
    # `__dummy` (value None, in no objective): skipped -> tiny's 0
    problem = make_tiny_problem()
    problem.fixObjective()
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 0}


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # p2 unsel ($200), B 250, n 2; approver v2 (sat 100) k=1:
        #   (100 + 200) / (1/2*250) = 2.4
        (make_tiny_problem, 2.4),
        # p2 ($10), n 4, sorted v3, v4 (sat 0) before v1, v2:
        #   v3 k=1: 10 / 62.5 = 0.16; v4 k=2: 10 / 125 = 0.08
        (make_ejr_violation_problem, 0.08),
        # all sat 0, B 250, n 3, sorted v1, v2, v3:
        #   p1 ($100): v1 k=1: 100 / 83.3 = 1.2; v2 k=2: 100 / 166.7 = 0.6
        #   p2 ($200): v2 k=1: 2.4; v3 k=2: 1.2 -> 0.6
        (make_all_excluded_problem, 0.6),
        # p3 ($30), B 100, n 3, sats v1 10, v2 20, v3 30:
        #   v2 k=1: (20 + 30) / 33.3 = 1.5; v3 k=2: (30 + 30) / 66.7 = 0.9
        (make_none_excluded_problem, 0.9),
        # p2 ($20), B 25, n 4; v2 (sat 0) k=1: 20 / 6.25 = 3.2. p4
        # (unsel, objective-only, no PB cost) ignored
        (make_objective_only_variable_problem, 3.2),
        # B 100, n 6, sorted v2, v4, v6 (0), v5 (1), v3 (5), v1 (10):
        #   p2 ($20): v2 k=1: 20 / 16.7 = 1.2
        #   p4 ($40): v4 k=1: 40 / 16.7 = 2.4; v3 k=2: 45 / 33.3 = 1.35
        #   p5 ($50): v6 k=1: 3.0; v5 k=2: 51 / 33.3 = 1.53 -> 1.2
        (make_multi_constraint_problem, 1.2),
        # tiny, cost p2 from PB (200), not p2_cap (5 -> 105 / 125 = 0.84)
        (make_non_pb_coef_problem, 2.4),
        # all selected -> no unselected candidate
        (make_float_constant_problem, None),
    ],
)
def test_ejr_plus_degree(factory, expected):
    result = ejr_plus_degree(factory())
    if expected is None:
        assert result == {"ejr_plus_degree": None}
    else:
        assert result == {"ejr_plus_degree": pytest.approx(expected)}


def test_ejr_plus_degree_min_over_all_prefixes():
    # p1 sel ($100), p2 unsel ($50), B 200, n 2; v1 {p1, p2} sat 100,
    # v2 {p2} sat 0 -> sorted v2, v1
    #   p2: v2 k=1: (0 + 50) / (1/2*200) = 0.5; v1 k=2: 150 / 200 = 0.75
    #   -> 0.5 (non-final k)
    # + p3 unsel ($20) approved by v2: k=1: 20 / 100 = 0.2 -> later project
    p1, p2, p3 = (LpVariable(f"p{i}", cat="Binary") for i in (1, 2, 3))
    for var, value in ((p1, 1), (p2, 0), (p3, 0)):
        var.setInitialValue(value)
    v1 = LpAffineExpression({p1: 100, p2: 50})
    v2 = LpAffineExpression({p2: 50})
    problem = MultiObjectiveLpProblem(
        "prefix", objectives=[v1, v2], objectives_weights={}
    )
    problem += 100 * p1 + 50 * p2 <= 200, "pb_constraint"
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": 0.5}
    v2[p3] = 20
    problem.constraints["pb_constraint"].expr[p3] = 20
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": 0.2}


def test_ejr_plus_degree_no_unselected_candidate():
    problem = make_tiny_problem()
    next(v for v in problem.variables() if v.name == "p2").setInitialValue(1)
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": None}


def test_ejr_plus_degree_no_approved_unselected_candidate():
    # tiny w/o v2's approval of p2: p2 unsel but no approver
    problem = make_tiny_problem()
    v2 = problem.objectives[1]
    del v2[next(var for var in v2 if var.name == "p2")]
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": None}


def test_ejr_plus_degree_zero_budget_raises():
    problem = make_tiny_problem()
    problem.constraints["pb_constraint"].constant = 0
    with pytest.raises(ValueError, match="PB constraint has budget 0"):
        ejr_plus_degree(problem)


def test_ejr_plus_degree_missing_pb_cost_raises(monkeypatch):
    # unreachable via LP (validate_pb_constraint needs PB over all
    # variables()) -> guard tested w/ p2 dropped from costs
    problem = make_tiny_problem()
    monkeypatch.setattr(
        "muoblpanalyzers.metrics._pb_costs", lambda _: {"p1": 100.0}
    )
    with pytest.raises(ValueError, match="Variable p2 has no PB cost"):
        ejr_plus_degree(problem)


def test_ejr_plus_degree_zero_cost():
    # tiny w/ cost[p2] 0: (100 + 0) / 125 = 0.8
    problem = make_tiny_problem()
    pb = problem.constraints["pb_constraint"]
    pb.expr[next(var for var in pb if var.name == "p2")] = 0
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": 0.8}


def test_ejr_plus_degree_skips_dummy():
    # `__dummy` (value None, no PB cost) skipped -> tiny's 2.4
    problem = make_tiny_problem()
    problem.fixObjective()
    assert "__dummy" in {v.name for v in problem.variables()}
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": 2.4}


@pytest.mark.parametrize(
    ("factory", "expected"),
    [
        # p1 sel ($100), approvers v1, v2 -> 50, 50 -> m 50 -> 0
        (make_tiny_problem, 0.0),
        # p1 ($100) split v1, v2 -> 50, 50, 0, 0, m 25 -> (1+1+1+1)/4
        (make_ejr_violation_problem, 1.0),
        # nothing selected -> m 0 -> 0.0
        (make_all_excluded_problem, 0.0),
        # p1 ($10) v1, v3 -> 5 each; p2 ($20) v2, v3 -> 10 each:
        #   v1 5, v2 10, v3 15, m 10 -> (0.25 + 0 + 0.25) / 3
        (make_none_excluded_problem, 0.5 / 3),
        # costs from total_budget: p1 ($10) v1, v5 -> 5; p3 ($30) v3 -> 30;
        #   m 40/6 -> x/m 0.75, 0, 4.5, 0, 0.75, 0
        #   -> (0.0625 + 1 + 12.25 + 1 + 0.0625 + 1) / 6
        (make_multi_constraint_problem, 15.375 / 6),
        # tiny w/ p2_cap: p1 cost 100 (PB) -> 0
        (make_non_pb_coef_problem, 0.0),
        # all sel ($10 each), approver = key presence (neg coef too):
        #   p1 a, b, e -> 10/3; p2 a, e -> 5; p3 e -> 10
        #   a 25/3, b 10/3, c 0, d 0, e 55/3, m 6
        #   -> (49 + 64 + 324 + 324 + 1369) / 324 / 5
        (make_float_constant_problem, 2130 / 324 / 5),
    ],
)
def test_power_inequality(factory, expected):
    assert power_inequality(factory()) == {
        "power_inequality": pytest.approx(expected)
    }


def test_power_inequality_objective_only_selected_raises():
    problem = make_objective_only_variable_problem()
    with pytest.raises(ValueError, match="Selected variable p3 has no PB"):
        power_inequality(problem)


def test_power_inequality_selected_without_approver_ignored():
    # tiny w/o p1 in any objective: p1 sel but no approver -> m 0 -> 0.0
    problem = make_tiny_problem()
    for obj in problem.objectives:
        del obj[next(var for var in obj if var.name == "p1")]
    assert power_inequality(problem) == {"power_inequality": 0.0}
    # + p2 selected (v2 only): v1 0, v2 200, m 100 -> (1 + 1) / 2
    next(v for v in problem.variables() if v.name == "p2").setInitialValue(1)
    assert power_inequality(problem) == {"power_inequality": 1.0}


def test_power_inequality_zero_cost_selected():
    # tiny w/ cost[p1] 0 -> all powers 0 -> m 0 -> 0.0
    problem = make_tiny_problem()
    pb = problem.constraints["pb_constraint"]
    pb.expr[next(var for var in pb if var.name == "p1")] = 0
    assert power_inequality(problem) == {"power_inequality": 0.0}


def test_power_inequality_skips_dummy():
    # `__dummy` (value None) not selected -> tiny's 0
    problem = make_tiny_problem()
    problem.fixObjective()
    assert "__dummy" in {v.name for v in problem.variables()}
    assert power_inequality(problem) == {"power_inequality": 0.0}


# --- strong EJR+ ---------------------------------------------------------
# per unsel c: pay_i = Σ_{x in W+c, i approves x} u_xi * min(price_x,
# price_c), price_x = cost_x / Σ_{active} u_x; voters w/ pay > B/n drop
# out, repeat; c-approvers left and nobody drops -> fail. Own share of c in
# pay only for up_to_one (strong_ejr_plus), not for strict


@pytest.mark.parametrize(
    ("factory", "expected", "expected_strict"),
    [
        # B 250, n 2, thr 125; p2: sat p1 200, p2 200 -> price p2 1, p1 0.5
        #   up: v1 50, v2 50 + 200 = 250 > 125 -> v2 out, p2 sat 0 -> ok
        #   strict: v1 50, v2 50 -> nobody out -> fail
        (make_tiny_problem, 0, 1),
        # thr 62.5; p2: sat p1 200, p2 20 -> price p2 0.5, p1 0.5
        #   v1, v2 50; v3, v4 5 (up) / 0 (strict) -> nobody out -> fail
        (make_ejr_violation_problem, 1, 1),
        # none sel, thr 83.3; p1: price 100/200 0.5 -> v1, v2 50 (up) / 0
        #   -> fail; p2: price 200/400 0.5 -> up: v2, v3 100 out -> ok;
        #   strict: 0 -> fail
        (make_all_excluded_problem, 1, 2),
        # B 100, thr 33.3; p3: sat p1 20, p2 40, p3 60 -> all prices 0.5
        #   up: v1 5, v2 10 + 15, v3 5 + 10 + 15 = 30 -> nobody out -> fail
        (make_none_excluded_problem, 1, 1),
        # B 100, n 6, thr 16.7; sel p1 (sat 11), p3 (sat 5)
        #   p2 (sat 10, price 2): p1 10/11, p3 min(6, 2) = 2
        #     up: v2 20 out -> ok; strict: v1 9.1, v3 10 -> fail
        #   p4 (sat 13, price 40/13 = 3.08): up: v3 30.8, v4 24.6 out -> ok;
        #     strict: v3 15.4, v4 0 -> fail
        #   p5 (sat 6, price 8.33): up: v3 30, v5 17.6, v6 33.3 out -> ok;
        #     strict: v3 30 out (p3 sat 0), round 2: v5 0.9, v6 0 -> fail
        (make_multi_constraint_problem, 0, 3),
        # n 6, thr 41.7; p2: sat p1 3*100 + 0.5*100 = 350, p2 2.5*200 +
        #   0.5*200 = 600 -> price p2 1/3, p1 100/350 = 0.29
        #   up: T_v2 66.7, T_v3 28.6 + 66.7 out -> ok; strict: 28.6, 0 -> fail
        (make_weighted_objectives_problem, 0, 1),
        # tiny, cost p2 from PB (200); last-wins (5): price p2 0.025 -> up
        #   v2 50 + 5 = 55 <= 125 -> fail (1)
        (make_non_pb_coef_problem, 0, 1),
        # all selected -> no candidate
        (make_float_constant_problem, 0, 0),
    ],
)
def test_strong_ejr_plus(factory, expected, expected_strict):
    problem = factory()
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": expected}
    assert strong_ejr_plus_strict(problem) == {
        "strong_ejr_plus_strict": expected_strict
    }


def _strong_ejr_problem(
    objectives: Sequence[Mapping[str, float]],
    costs: Mapping[str, float],
    selected: set[str],
    budget: float,
) -> MultiObjectiveLpProblem:
    variables = {name: LpVariable(name, cat="Binary") for name in costs}
    for name, var in variables.items():
        var.setInitialValue(1 if name in selected else 0)
    problem = MultiObjectiveLpProblem(
        "strong",
        objectives=[
            LpAffineExpression({variables[x]: u for x, u in obj.items()})
            for obj in objectives
        ],
        objectives_weights={},
    )
    problem += (
        LpAffineExpression({variables[x]: c for x, c in costs.items()})
        <= budget,
        "pb_constraint",
    )
    return problem


def test_strong_ejr_plus_stronger_than_ejr_plus():
    # p1 sel ($90, v1-v4 util 90), c unsel ($4, v1, v2 util 4); B 100, n 4
    #   EJR+: v1, v2 sat 90 >= 2/4*100 (- 4) -> 0 failures (both)
    #   strong: thr 25, price c 4/8 0.5, p1 min(90/360, 0.5) 0.25
    #     v1, v2 22.5 + 2 (up) / 22.5; v3, v4 22.5 -> nobody out -> fail
    problem = _strong_ejr_problem(
        [{"p1": 90, "c": 4}] * 2 + [{"p1": 90}] * 2,
        {"p1": 90, "c": 4},
        {"p1"},
        100,
    )
    assert ejr_plus(problem) == {"ejr_plus": 0}
    assert ejr_plus_strict(problem) == {"ejr_plus_strict": 0}
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 1}
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 1}


def test_strong_ejr_plus_removal_cascades():
    # sel p1 ($66, v1-v3 util 66), p2 ($30, v3 util 30); c ($6, v1, v2
    # util 6); B 96, n 3, thr 32. price c 0.5, p1 1/3, p2 min(1, 0.5)
    #   strict round 1: v1, v2 22; v3 22 + 15 = 37 -> v3 out
    #   round 2: p1 sat 132 -> price 0.5 -> v1, v2 33 -> out -> ok -> 0
    # w/o v3's p2: round 1 nobody out -> fail -> 1
    objectives = [{"p1": 66, "c": 6}] * 2 + [{"p1": 66, "p2": 30}]
    costs = {"p1": 66, "p2": 30, "c": 6}
    problem = _strong_ejr_problem(objectives, costs, {"p1", "p2"}, 96)
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 0}
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 0}
    objectives[2] = {"p1": 66}
    problem = _strong_ejr_problem(objectives, costs, {"p1", "p2"}, 96)
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 1}


def test_strong_ejr_plus_zero_utility_no_div_by_zero():
    # sel p1 ($66): v1 util 0, v3 util 66; c ($6): v1, v2 util 6;
    # B 96, n 3, thr 32. price c 0.5, p1 min(66/66, 0.5)
    #   round 1: v3 33 -> out -> p1 sat 0
    #   round 2: v1's p1 term (u 0) skipped (pabulib: 0 * 66/0 ->
    #   ZeroDivisionError); v1, v2 3 (up) -> nobody out -> fail
    problem = _strong_ejr_problem(
        [{"p1": 0, "c": 6}, {"c": 6}, {"p1": 66}],
        {"p1": 66, "c": 6},
        {"p1"},
        96,
    )
    assert any(var.name == "p1" for var in problem.objectives[0])
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 1}
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 1}


def test_strong_ejr_plus_objective_only_selected_raises():
    problem = make_objective_only_variable_problem()
    for metric in (strong_ejr_plus, strong_ejr_plus_strict):
        with pytest.raises(ValueError, match="Selected variable p3 has no"):
            metric(problem)


def test_strong_ejr_plus_missing_pb_cost_raises(monkeypatch):
    # unreachable via LP (validate_pb_constraint needs PB over all
    # variables()) -> guard tested w/ p2 dropped from costs
    problem = make_tiny_problem()
    monkeypatch.setattr(
        "muoblpanalyzers.metrics._pb_costs", lambda _: {"p1": 100.0}
    )
    with pytest.raises(ValueError, match="Variable p2 has no PB cost"):
        strong_ejr_plus(problem)


def test_strong_ejr_plus_zero_cost():
    # tiny w/ cost[p2] 0: price p2 0 -> v2 pays 100 * min(0.5, 0) = 0
    #   -> nobody out -> fail (both)
    problem = make_tiny_problem()
    pb = problem.constraints["pb_constraint"]
    pb.expr[next(var for var in pb if var.name == "p2")] = 0
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 1}
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 1}


def test_strong_ejr_plus_zero_budget():
    # tiny w/ B 0 -> thr 0: v1 50, v2 50 (+ 200) > 0 -> both out -> ok
    problem = make_tiny_problem()
    problem.constraints["pb_constraint"].constant = 0
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 0}
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 0}


def test_strong_ejr_plus_skips_dummy():
    # `__dummy` (value None, no PB cost) skipped -> tiny's 0 / 1
    problem = make_tiny_problem()
    problem.fixObjective()
    assert "__dummy" in {v.name for v in problem.variables()}
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 0}
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 1}


# --- comparative EJR+ ----------------------------------------------------
# ts[c] (W ∪ {c}): voters pay u_x * min(price_x, price_c), price_x = cost_x
# / Σ_{active} w·u_x; pop max payer, ts = min popped pay, until no
# c-approver left. Per unsel c2, drop sel c1 by desc ts: count if c2 then
# fits and ts[c2] < ts[c1]. below_share: ts[c2] < B / n


def _ejr_timestamp_oracle(
    voters: list[tuple[float, dict[str, float]]],
    costs: Mapping[str, float],
    extended: set[str],
    candidate: str,
) -> float:
    # pabulib compute_ejr_timestamp2 (O(n²), batch rounds) w/ weights
    utilities = [
        (w, {x: u for x, u in util.items() if x in extended and u > 0})
        for w, util in voters
    ]
    sat = {
        x: sum(w * items.get(x, 0) for w, items in utilities) for x in extended
    }
    active = set(range(len(utilities)))
    approvers = {i for i in active if candidate in utilities[i][1]}
    timestamp = float("inf")
    while approvers:
        candidate_price = costs[candidate] / sat[candidate]
        pays = {
            i: sum(
                u * min(costs[x] / sat[x], candidate_price)
                for x, u in utilities[i][1].items()
            )
            for i in sorted(active)
        }
        out = {i for i, pay in pays.items() if pay >= timestamp}
        if not out:
            top = max(pays, key=lambda i: pays[i])
            timestamp = pays[top]
            out = {top}
        for i in out:
            active.remove(i)
            approvers.discard(i)
            w, items = utilities[i]
            for x, u in items.items():
                sat[x] -= w * u
    return timestamp


@pytest.mark.parametrize("seed", range(60))
def test_ejr_timestamp_matches_oracle(seed):
    # incremental repricing + lazy heap == full repricing each round
    problem = make_random_problem(seed)
    costs = _pb_costs(problem)
    selected = _selected(problem)
    voters = [
        (_weight(problem, obj), {var.name: coef for var, coef in obj.items()})
        for obj in problem.objectives
    ]
    for candidate in sorted(costs):
        extended = selected | {candidate}
        assert _ejr_timestamp(
            voters, costs, extended, candidate
        ) == pytest.approx(
            _ejr_timestamp_oracle(voters, costs, extended, candidate),
            rel=1e-12,
        ), candidate


@pytest.mark.parametrize("seed", range(40))
def test_comparative_ejr_plus_weight_is_multiplicity(seed):
    # weights doubled to ints (1..6): voter w/ weight w == w unweighted
    # copies
    weighted = make_random_problem(seed)
    weights = {name: 2 * w for name, w in weighted.objectives_weights.items()}
    weighted.set_objectives_weights(weights)
    expanded = make_random_problem(seed)
    expanded.set_objectives([
        LpAffineExpression(obj, name=f"{obj.name}_{k}")
        for obj in expanded.objectives
        for k in range(int(weights[cast(str, obj.name)]))
    ])
    expanded.set_objectives_weights({})
    assert comparative_ejr_plus(weighted) == comparative_ejr_plus(expanded)


def _party_list_problem(
    parties: Sequence[int],
    k: int,
    outcome: Sequence[int],
    weighted: bool = False,
) -> MultiObjectiveLpProblem:
    # pabulib comparative_ejr_plus_violations_test: k projects ($1) per
    # party, B k; party j voters approve (u 1) only party j's projects;
    # first outcome[j] of them selected. weighted: 1 voter / party, w = size
    projects = [
        [LpVariable(f"p{j}_{i}", cat="Binary") for i in range(k)]
        for j in range(len(parties))
    ]
    for party, chosen in zip(projects, outcome, strict=True):
        for i, var in enumerate(party):
            var.setInitialValue(1 if i < chosen else 0)
    objectives = []
    weights = {}
    for j, (size, party) in enumerate(zip(parties, projects, strict=True)):
        for i in range(1 if weighted else size):
            name = f"party{j}" if weighted else f"v{j}_{i}"
            objectives.append(
                LpAffineExpression(dict.fromkeys(party, 1), name=name)
            )
            weights[name] = size if weighted else 1
    problem = MultiObjectiveLpProblem(
        "party_list", objectives=objectives, objectives_weights=weights
    )
    problem += (
        LpAffineExpression({var: 1 for party in projects for var in party})
        <= k,
        "pb_constraint",
    )
    return problem


# parties A 20, B 30, C 50 voters; k = B = 10; n 100, share 0.1
@pytest.mark.parametrize("weighted", [False, True])
@pytest.mark.parametrize(
    ("outcome", "expected", "expected_below"),
    [
        # proportional: sel ts all 0.1 (each party pays its own share,
        #   e.g. A-sel: A 2/20, B 3*min(1/30, 1/20), C 5/50); unsel ts
        #   A 3/20, B 4/30, C 6/50 > 0.1 -> 0 / 0
        ([2, 3, 5], 0, 0),
        # sel ts: A 3/20 = .15 (A pays most), C 6/50 = .12, B 1/30 (A .1,
        #   C .12 out first). unsel ts: A 4/20 = .2; B 2/30 = .067 (C .12,
        #   A .1 out first); C 7/50 = .14
        #   order A, A, A, C x6, B: each unsel B fits after every drop
        #   and < A, C -> 9 * 9 = 81; unsel C .14 < A .15 -> 4 * 3 = 12
        #   -> 93 (pabulib comment says 81: misses C). below: 9 B
        ([3, 1, 6], 93, 9),
    ],
)
def test_comparative_ejr_plus_party_list(
    outcome, expected, expected_below, weighted
):
    problem = _party_list_problem([20, 30, 50], 10, outcome, weighted)
    assert comparative_ejr_plus(problem) == {
        "comparative_ejr_plus": expected,
        "comparative_ejr_plus_ts_below_share": expected_below,
    }


@pytest.mark.parametrize("weighted", [False, True])
def test_comparative_ejr_plus_party_list_444(weighted):
    # pabulib's [4, 2, 5] (52) exceeds B (11 > 10) -> [4, 2, 4]
    # sel ts: A 4/20 = .2, C .08 (A, C tie, both out), B 2/30 (A .13,
    #   C .08 out first). unsel ts: A 5/20; B 3/30 = .1 (A .13 out); C
    #   5/50 = .1 (A, B .08, .04)
    # order A x4, C x4, B x2: unsel B, C .1 < A .2 only, fit -> (8 + 6) * 4
    # = 56. below: ts .1 vs share .1 -> float tie, not asserted
    problem = _party_list_problem([20, 30, 50], 10, [4, 2, 4], weighted)
    assert comparative_ejr_plus(problem)["comparative_ejr_plus"] == 56


def test_comparative_ejr_plus_no_selection():
    # all_excluded (none sel, B 250, n 3): no c1 -> 0
    # ts p1 ($100, v1 v2 u 100): price .5 -> 50 each -> 50 < 83.3
    # ts p2 ($200, v2 v3 u 200): price .5 -> 100 >= 83.3 -> below 1
    assert comparative_ejr_plus(make_all_excluded_problem()) == {
        "comparative_ejr_plus": 0,
        "comparative_ejr_plus_ts_below_share": 1,
    }


def test_comparative_ejr_plus_without_approvers():
    # sel p1 ($1) no approver -> ts inf; c ($1, v1 u 1): p1 dropped,
    #   v1 pays 1 -> ts 1; d ($1) no approver -> ts inf (never counted)
    # B 1, n 1: c: drop p1 -> 0 + 1 <= 1, 1 < inf -> 1; below: 1 < 1 no
    problem = _strong_ejr_problem(
        [{"c": 1}], {"p1": 1, "c": 1, "d": 1}, {"p1"}, 1
    )
    assert comparative_ejr_plus(problem) == {
        "comparative_ejr_plus": 1,
        "comparative_ejr_plus_ts_below_share": 0,
    }


@pytest.mark.parametrize(
    ("utilities", "expected"),
    [
        # sel x ($3), y ($1): v1 u 3, 1 -> prices 1 -> ts both 4 (tie);
        # c ($2, v2 u 2): v1 4 out, v2 2 -> ts 2. B 4: by name x, y:
        #   drop x: 1 + 2 <= 4 ok, drop y: ok -> 2
        ({"x": 3, "y": 1}, 2),
        # costs swapped (x $1, y $3): drop x: 3 + 2 > 4; drop y: ok -> 1
        ({"x": 1, "y": 3}, 1),
    ],
)
def test_comparative_ejr_plus_tie_by_name(utilities, expected):
    problem = _strong_ejr_problem(
        [utilities, {"c": 2}], {**utilities, "c": 2}, {"x", "y"}, 4
    )
    assert comparative_ejr_plus(problem)["comparative_ejr_plus"] == expected


def test_comparative_ejr_plus_objective_only_selected_raises():
    with pytest.raises(ValueError, match="Selected variable p3 has no"):
        comparative_ejr_plus(make_objective_only_variable_problem())


def test_comparative_ejr_plus_missing_pb_cost_raises(monkeypatch):
    # unreachable via LP -> guard tested w/ p2 dropped from costs
    problem = make_tiny_problem()
    monkeypatch.setattr(
        "muoblpanalyzers.metrics._pb_costs", lambda _: {"p1": 100.0}
    )
    with pytest.raises(ValueError, match="Variable p2 has no PB cost"):
        comparative_ejr_plus(problem)


# --- objective weights (w = multiplicity of identical voters) ----------


@pytest.mark.parametrize(
    "factory", [make_weighted_problem, make_weighted_problem_expanded]
)
def test_weighted_metrics(factory):
    # a (p1 sel, 100) x3, b (p2 unsel) x1, B 250, cost[p2] 100:
    #   exclusion: b -> 1/4; sum: 3*100 + 0 = 300
    #   ejr p2: b sat 0, k=1: 0 >= 1/4*250 - 100 = -37.5 -> ok
    #   avg_satisfaction: 300 / 4 = 75
    #   avg_score_satisfaction: 3*100 / cost[p1] 100 = 3 -> 3 / 4
    #   avg_cumulative: (3*100/100 + 0/100) / 4 = 0.75
    #   avg_cumulative_score: (3*(100/100)/(100/100) + 0) / 4 = 0.75
    #   avg_cost: p1 sel, cost 100 / 1 = 100 (weight-free)
    #   budget_exhaustion: p1 100 / B 250 = 0.4 (weight-free)
    #   ejr strict p2: b sat 0, k=1: 0 >= 1/4*250 = 62.5 -> fail -> 1
    #   ejr up_to_best p2: b 0 + 100, k=1: 100 >= 62.5 -> ok -> 0
    #   ejr degree p2: b k=1: (0 + 100) / (1/4*250) = 1.6
    #   power: p1 ($100) A 3 -> a 100/3, b 0, m 25 -> x/m 4/3, 0
    #     -> (3*(1/3)**2 + 1) / 4 = 1/3
    #   strong p2: thr 62.5, sat p1 3*100, p2 100 -> price p1 1/3, p2 1
    #     up: a 33.3, b 100 out -> 0; strict: a 33.3, b 0 -> fail -> 1
    #   comparative: ts p1 (sat 300) a 100/3; ts p2 (price 1) b 100 out
    #     -> 100; 100 < 33.3 no -> 0; below: 100 < 62.5 no -> 0
    # (ignoring a's weight: 1/2, 100, 1, 50, 0.5, 0.5, degree 0.8, power 1,
    # strong 1 (thr 125, b 100 stays), comparative below 1 (100 < 125);
    # avg_cost, budget exhaustion same)
    problem = factory()
    assert exclusion_ratio(problem) == {"exclusion_ratio": 0.25}
    assert sum_objectives(problem) == {"sum": 300}
    assert ejr_plus(problem) == {"ejr_plus": 0}
    assert avg_satisfaction(problem) == {"avg_satisfaction": 75}
    assert avg_score_satisfaction(problem) == {"avg_score_satisfaction": 0.75}
    assert avg_cumulative_satisfaction(problem) == {
        "avg_cumulative_satisfaction": 0.75
    }
    assert avg_cumulative_score_satisfaction(problem) == {
        "avg_cumulative_score_satisfaction": 0.75
    }
    assert avg_cost(problem) == {"avg_cost": 100.0}
    assert budget_exhaustion(problem) == {"budget_exhaustion": 0.4}
    assert ejr_plus_strict(problem) == {"ejr_plus_strict": 1}
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 0}
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": pytest.approx(1.6)}
    assert power_inequality(problem) == {
        "power_inequality": pytest.approx(1 / 3)
    }
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 0}
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 1}
    assert comparative_ejr_plus(problem) == {
        "comparative_ejr_plus": 0,
        "comparative_ejr_plus_ts_below_share": 0,
    }


def test_fractional_weights():
    # weights 3, 2.5, 0.5 (total 6); T_v2 (w 2.5) is the only excluded
    # sum: 3*100 + 2.5*0 + 0.5*100 = 350; avg: 350 / 6
    # score: p1 sel (3*100 + 0.5*100) / cost 100 = 3.5 -> 3.5 / 6
    # avg_cumulative: (3*100/100 + 2.5*0/200 + 0.5*100/300) / 6
    # avg_cumulative_score: cost p1 100, p2 200: T_v1 1, T_v2 0,
    #   T_v3 (100/100) / (100/100 + 200/200) = 0.5 -> (3*1 + 0.5*0.5) / 6
    # avg_cost: p1 sel, cost 100 / 1 (weight-free)
    # budget_exhaustion: p1 100 / B 250 (weight-free)
    # ejr strict p2: T_v2 (sat 0) k=2.5: 0 >= 2.5/6*250 = 104.2 -> fail
    # ejr up_to_best p2: T_v2 0 + 200 k=2.5: 200 >= 104.2 ok;
    #   T_v3 100 + 200 k=3: 300 >= 3/6*250 = 125 ok -> 0
    # ejr degree p2 ($200): T_v2 (0) k=2.5: 200 / 104.17 = 1.92;
    #   T_v3 (100) k=3: 300 / 125 = 2.4 -> 1.92
    # power: p1 ($100) A 3 + 0.5 -> T_v1, T_v3 200/7, T_v2 0, m 50/3
    #   -> x/m 12/7, 0 -> (3.5 * (5/7)**2 + 2.5) / 6 = 5/7
    # strong p2: thr 250/6, sat p1 350, p2 600 -> price 2/7, 1/3
    #   up: T_v2 66.7, T_v3 95.2 out -> 0; strict: 28.6, 0 -> fail -> 1
    # comparative: ts p1 (price 2/7): T_v1 28.6 out, T_v3 200 out -> 28.6
    #   ts p2 (price p2 1/3, p1 2/7): T_v3 95.2 out; p1 300, p2 500 ->
    #   T_v2 200 * 0.4 = 80 out -> 80; 80 < 28.6 no -> 0; 80 < 41.7 no
    problem = make_weighted_objectives_problem()
    assert exclusion_ratio(problem) == {"exclusion_ratio": 2.5 / 6}
    assert sum_objectives(problem) == {"sum": 350}
    assert avg_satisfaction(problem) == {"avg_satisfaction": 350 / 6}
    assert avg_score_satisfaction(problem) == {
        "avg_score_satisfaction": 3.5 / 6
    }
    assert avg_cumulative_satisfaction(problem) == {
        "avg_cumulative_satisfaction": (3 + 0.5 * (100 / 300)) / 6
    }
    assert avg_cumulative_score_satisfaction(problem) == {
        "avg_cumulative_score_satisfaction": 3.25 / 6
    }
    assert avg_cost(problem) == {"avg_cost": 100.0}
    assert budget_exhaustion(problem) == {"budget_exhaustion": 0.4}
    assert ejr_plus(problem) == {"ejr_plus": 0}
    assert ejr_plus_strict(problem) == {"ejr_plus_strict": 1}
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 0}
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": pytest.approx(1.92)}
    assert power_inequality(problem) == {
        "power_inequality": pytest.approx(5 / 7)
    }
    assert strong_ejr_plus(problem) == {"strong_ejr_plus": 0}
    assert strong_ejr_plus_strict(problem) == {"strong_ejr_plus_strict": 1}
    assert comparative_ejr_plus(problem) == {
        "comparative_ejr_plus": 0,
        "comparative_ejr_plus_ts_below_share": 0,
    }


def test_weight_counts_in_ejr_coalition():
    # ejr_violation (p2 cost 10, B 250) w/ both p2 supporters merged into
    # one voter of weight 2, v1 dropped -> n = 1 + 2 = 3:
    #   v (sat 0) k=2: 0 >= 2/3*250 - 10 -> FALSE -> 1 failure
    # weight 0.1 instead -> n 1.1, k 0.1: 0 >= 0.1/1.1*250 - 10 = 12.7
    #   -> still fails; weight 0.01 -> 0.01/1.01*250 - 10 < 0 -> ok
    problem = make_ejr_violation_problem()
    v1, _, v3, _ = problem.objectives
    v1.name, v3.name = "v1", "v3"
    problem.set_objectives([v1, v3])
    for weight, expected in [(2, 1), (0.1, 1), (0.01, 0)]:
        problem.set_objectives_weights({"v3": weight})
        assert ejr_plus(problem) == {"ejr_plus": expected}, weight


def test_weight_counts_in_ejr_strict_coalition():
    # tiny (p2 unsel, B 250, approver v2 sat 100) w/ v1 weight w:
    #   n = w + 1, k = 1: 100 >= 1/(w+1)*250? w=1: 125 -> fail;
    #   w=1.5: 100 -> ok (equality); w=3: 62.5 -> ok
    problem = make_tiny_problem()
    v1, v2 = problem.objectives
    v1.name, v2.name = "v1", "v2"
    for weight, expected in [(1, 1), (1.5, 0), (3, 0)]:
        problem.set_objectives_weights({"v1": weight})
        assert ejr_plus_strict(problem) == {"ejr_plus_strict": expected}, (
            weight
        )


def test_weight_counts_in_ejr_degree_coalition():
    # ejr_violation w/ v3 weight 2, v4 dropped == expanded (0.08):
    #   n 4, v3 (sat 0) k=2: 10 / (2/4*250) = 0.08 (block end; expanded
    #   k=1 0.16 is larger)
    problem = make_ejr_violation_problem()
    v1, v2, v3, _ = problem.objectives
    v3.name = "v3"
    problem.set_objectives([v1, v2, v3])
    problem.set_objectives_weights({"v3": 2})
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": pytest.approx(0.08)}


@pytest.mark.parametrize("weight", [0, -1, float("nan"), float("inf")])
def test_invalid_weight_rejected(weight):
    problem = make_weighted_problem()
    problem.objectives_weights["b"] = weight
    for metric in (
        exclusion_ratio,
        sum_objectives,
        ejr_plus,
        ejr_plus_strict,
        ejr_plus_up_to_best,
        ejr_plus_degree,
        power_inequality,
        strong_ejr_plus,
        strong_ejr_plus_strict,
        comparative_ejr_plus,
        avg_satisfaction,
        avg_score_satisfaction,
        avg_cumulative_satisfaction,
        avg_cumulative_score_satisfaction,
    ):
        with pytest.raises(ValueError, match="Objective b has invalid"):
            metric(problem)
    # weight-free metrics unaffected
    assert instance_size(problem) == {"size": 2}
    assert total_cost(problem) == {"total_cost": 100}
    assert avg_cost(problem) == {"avg_cost": 100.0}
    assert budget_exhaustion(problem) == {"budget_exhaustion": 0.4}


def test_unnamed_or_missing_weight_defaults_to_one():
    problem = make_tiny_problem()  # unnamed objectives, v1 = v2 = 100
    problem.objectives_weights["None"] = 5
    assert sum_objectives(problem) == {"sum": 200}
    problem = make_weighted_problem()
    del problem.objectives_weights["a"]  # a -> 1, b -> 1
    assert exclusion_ratio(problem) == {"exclusion_ratio": 0.5}
    problem.objectives.append(LpAffineExpression(name="c"))  # absent -> 1
    assert exclusion_ratio(problem) == {"exclusion_ratio": 2 / 3}


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        (Metric.EXCLUSION_RATIO, exclusion_ratio),
        (Metric.SUM_OBJECTIVES, sum_objectives),
        (Metric.EJR_PLUS, ejr_plus),
        (Metric.CONSTRAINTS, invalid_constraints),
        (Metric.INSTANCE_SIZE, instance_size),
        (Metric.TOTAL_COST, total_cost),
        (Metric.AVG_SATISFACTION, avg_satisfaction),
        (Metric.AVG_SCORE_SATISFACTION, avg_score_satisfaction),
        (Metric.AVG_CUMULATIVE_SATISFACTION, avg_cumulative_satisfaction),
        (
            Metric.AVG_CUMULATIVE_SCORE_SATISFACTION,
            avg_cumulative_score_satisfaction,
        ),
        (Metric.AVG_COST, avg_cost),
        (Metric.BUDGET_EXHAUSTION, budget_exhaustion),
        (Metric.EJR_PLUS_STRICT, ejr_plus_strict),
        (Metric.EJR_PLUS_UP_TO_BEST, ejr_plus_up_to_best),
        (Metric.EJR_PLUS_DEGREE, ejr_plus_degree),
        (Metric.POWER_INEQUALITY, power_inequality),
        (Metric.STRONG_EJR_PLUS, strong_ejr_plus),
        (Metric.STRONG_EJR_PLUS_STRICT, strong_ejr_plus_strict),
        (Metric.COMPARATIVE_EJR_PLUS, comparative_ejr_plus),
    ],
)
def test_get_metric_strategy_dispatch(metric, expected):
    assert get_metric_strategy(metric) is expected


def test_every_metric_has_exactly_one_strategy():
    python, native = (
        set(PYTHON_STRATEGIES),
        set(native_metrics.NATIVE_STRATEGIES),
    )
    assert not python & native
    assert python | native == set(Metric)


def test_get_metric_strategy_unknown_raises():
    with pytest.raises(NotImplementedError, match="Metric not implemented"):
        get_metric_strategy(cast(Metric, "NOT_A_METRIC"))


def test_get_metrics_keys_results_by_metric():
    problem = make_tiny_problem()
    assert get_metrics([Metric.TOTAL_COST, Metric.INSTANCE_SIZE], problem) == {
        Metric.TOTAL_COST: {"total_cost": 100},
        Metric.INSTANCE_SIZE: {"size": 2},
    }


@pytest.mark.parametrize(
    "factory", [make_tiny_problem, make_ejr_violation_problem]
)
def test_get_metrics_native_matches_python(factory):
    result = get_metrics(
        [Metric.EXCLUSION_RATIO, Metric.EXCLUSION_RATIO_NATIVE], factory()
    )
    assert list(result) == [
        Metric.EXCLUSION_RATIO,
        Metric.EXCLUSION_RATIO_NATIVE,
    ]
    assert (
        result[Metric.EXCLUSION_RATIO_NATIVE] == result[Metric.EXCLUSION_RATIO]
    )


def test_get_metric_strategy_native_not_python_strategy():
    with pytest.raises(NotImplementedError, match="Metric not implemented"):
        get_metric_strategy(Metric.EXCLUSION_RATIO_NATIVE)


def test_handle_not_built_for_python_only_metrics(monkeypatch):
    def boom(problem):
        raise AssertionError("handle must not be built")

    monkeypatch.setattr(native_metrics, "build_solved_instance", boom)
    assert get_metrics([Metric.INSTANCE_SIZE], make_tiny_problem()) == {
        Metric.INSTANCE_SIZE: {"size": 2}
    }


def test_handle_built_once_for_native_metrics(monkeypatch):
    calls = []
    real = native_metrics.build_solved_instance

    def counting(problem):
        calls.append(problem)
        return real(problem)

    monkeypatch.setattr(native_metrics, "build_solved_instance", counting)
    get_metrics(
        [Metric.EXCLUSION_RATIO_NATIVE, Metric.EXCLUSION_RATIO_NATIVE],
        make_tiny_problem(),
    )
    assert len(calls) == 1


# --- get_metrics input guards -------------------------------------------
# order: varValue None -> negative coef -> cost-scaled warning; direct
# metric fn calls stay unguarded


def test_get_metrics_rejects_variable_without_value():
    problem = make_tiny_problem()
    p3 = LpVariable("p3", cat="Binary")  # varValue None
    problem += 10 * p3 <= 20, "extra"

    with pytest.raises(
        ValueError, match=r"^Variable p3 has no value \(varValue is None\)$"
    ):
        get_metrics([Metric.EXCLUSION_RATIO], problem)
    # unguarded direct call: None == 0 is False -> silently 0.0
    assert exclusion_ratio(problem) == {"exclusion_ratio": 0.0}


def test_get_metrics_rejects_objective_only_variable_without_value():
    problem = make_objective_only_variable_problem()
    problem.objectives[0][LpVariable("zz", cat="Binary")] = 3

    with pytest.raises(ValueError, match="^Variable zz has no value"):
        get_metrics([Metric.SUM_OBJECTIVES], problem)


def test_get_metrics_skips_dummy_without_value():
    problem = make_tiny_problem()
    problem.fixObjective()  # `__dummy`, varValue None
    assert "__dummy" in {v.name for v in problem.variables()}
    assert get_metrics([Metric.EXCLUSION_RATIO], problem) == {
        Metric.EXCLUSION_RATIO: {"exclusion_ratio": 0.0}
    }


def test_get_metrics_value_guard_before_negative_guard():
    problem = make_float_constant_problem()  # negative coefs
    problem += 10 * LpVariable("p9", cat="Binary") <= 20, "extra"

    with pytest.raises(ValueError, match="^Variable p9 has no value"):
        get_metrics([Metric.SUM_OBJECTIVES], problem)


@pytest.mark.parametrize(
    "metric", [Metric.SUM_OBJECTIVES, Metric.INSTANCE_SIZE, Metric.EJR_PLUS]
)
def test_get_metrics_rejects_negative_coefficient(metric):
    # float_constant: first objective (unnamed) {p1: 1.5, p2: -1.5}
    with pytest.raises(
        ValueError,
        match=r"^Objective #0 \(unnamed\) has negative coefficient for p2$",
    ):
        get_metrics([metric], make_float_constant_problem())


def test_get_metrics_negative_coefficient_named_and_sorted():
    # v2 {p1: 100, p2: 200} -> p2 -1, p1 -1: first by name -> p1
    problem = make_non_pb_coef_problem()
    v2 = problem.objectives[1]
    for var in v2:
        v2[var] = -1

    with pytest.raises(
        ValueError, match="^Objective v2 has negative coefficient for p1$"
    ):
        get_metrics([Metric.TOTAL_COST], problem)


def test_get_metrics_zero_coefficient_ok():
    problem = make_tiny_problem()
    v2 = problem.objectives[1]
    for var in v2:
        v2[var] = 0
    assert get_metrics([Metric.SUM_OBJECTIVES], problem) == {
        Metric.SUM_OBJECTIVES: {"sum": 100}
    }


COST_WARNING = "cost-scaled utilities"


def _no_warnings(metrics, problem):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return get_metrics(metrics, problem)


def test_ejr_family_members():
    assert {
        Metric.EJR_PLUS,
        Metric.EJR_PLUS_NATIVE,
        Metric.EJR_PLUS_STRICT,
        Metric.EJR_PLUS_STRICT_NATIVE,
        Metric.EJR_PLUS_UP_TO_BEST,
        Metric.EJR_PLUS_UP_TO_BEST_NATIVE,
        Metric.EJR_PLUS_DEGREE,
        Metric.EJR_PLUS_DEGREE_NATIVE,
        Metric.STRONG_EJR_PLUS,
        Metric.STRONG_EJR_PLUS_STRICT,
        Metric.COMPARATIVE_EJR_PLUS,
    } == EJR_FAMILY


@pytest.mark.parametrize(
    "metric", sorted(EJR_FAMILY - set(native_metrics.NATIVE_STRATEGIES))
)
def test_cost_utility_warns_once_for_ejr_family(metric):
    # tiny: every coef == PB cost (COST utility)
    with pytest.warns(RuntimeWarning, match=COST_WARNING) as record:
        get_metrics([metric, Metric.EJR_PLUS], make_tiny_problem())
    assert len(record) == 1
    # stacklevel -> caller of get_metrics
    assert record[0].filename == __file__


@pytest.mark.parametrize(
    "objectives",
    [
        # COST_ORDINAL-like: rank weights 2, 1
        [{"p1": 200, "p2": 200}],
        # COST_CUMULATIVE-like: points 3, 5
        [{"p1": 300, "p2": 1000}],
        # any objective suffices (others approval-like)
        [{"p1": 1}, {"p2": 1}, {"p1": 100}],
        # zero coef ignored
        [{"p1": 100, "p2": 0}],
    ],
)
def test_cost_scaled_utilities_warn(objectives):
    problem = _strong_ejr_problem(
        objectives, {"p1": 100, "p2": 200}, set(), 250
    )
    with pytest.warns(RuntimeWarning, match=COST_WARNING) as record:
        get_metrics([Metric.EJR_PLUS], problem)
    assert len(record) == 1


@pytest.mark.parametrize(
    ("objectives", "costs"),
    [
        # APPROVAL / ORDINAL / CUMULATIVE-like
        ([{"p1": 1, "p2": 1}, {"p2": 1}], {"p1": 100, "p2": 200}),
        ([{"p1": 2, "p2": 1}], {"p1": 100, "p2": 200}),
        # mixed: one coef not a multiple
        ([{"p1": 100, "p2": 300}], {"p1": 100, "p2": 200}),
        # below cost (ratio < 1)
        ([{"p1": 50}], {"p1": 100, "p2": 200}),
        # all-zero and empty objectives
        ([{"p1": 0}, {}], {"p1": 100, "p2": 200}),
        # PB cost 0 w/ nonzero coef
        ([{"p1": 5}], {"p1": 0, "p2": 200}),
    ],
)
def test_non_cost_utilities_do_not_warn(objectives, costs):
    problem = _strong_ejr_problem(objectives, costs, set(), 250)
    _no_warnings([Metric.EJR_PLUS], problem)


def test_cost_utility_objective_only_var_not_matching():
    # p3 in objective only (no PB cost) -> v3 {p3: 7} not cost-scaled;
    # v1 {p1: 10}, v2 {p2: 20} are (== PB cost)
    problem = make_objective_only_variable_problem()
    problem.set_objectives(problem.objectives[2:3])
    _no_warnings([Metric.EJR_PLUS], problem)


def test_cost_utility_without_ejr_family_does_not_warn():
    _no_warnings(
        [Metric.AVG_COST, Metric.SUM_OBJECTIVES, Metric.EXCLUSION_RATIO],
        make_tiny_problem(),
    )


def test_cost_utility_without_pb_constraint_skips_warning():
    # p3 outside the PB constraint -> no PB constraint; metric raises itself
    problem = make_tiny_problem()
    p3 = LpVariable("p3", cat="Binary")
    p3.setInitialValue(0)
    problem += 10 * p3 <= 20, "extra"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(PulpSolverError, match="does not have"):
            get_metrics([Metric.EJR_PLUS], problem)
