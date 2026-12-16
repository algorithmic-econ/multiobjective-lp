"""Native (C++) metrics vs their python counterparts (oracle).

Generic over `PYTHON_COUNTERPART`: registering a new native metric there
(see muoblpanalyzers/native_metrics.py) puts it under every parity test
below. Exact `==` everywhere: C++ mirrors pulp's summation order, so doubles
are bit-identical.
"""

import sys
from dataclasses import dataclass
from typing import cast

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from muoblp.utils.lp_reader_utils import read_lp_file
from pulp import LpAffineExpression, LpVariable, PulpSolverError

from muoblpanalyzers import native_metrics
from muoblpanalyzers.metric import Metric
from muoblpanalyzers.metrics import (
    comparative_ejr_plus,
    ejr_plus,
    ejr_plus_degree,
    ejr_plus_up_to_best,
    exclusion_ratio,
    get_metric_strategy,
    get_metrics,
    strong_ejr_plus,
    strong_ejr_plus_strict,
)
from muoblpanalyzers.native_metrics import (
    NATIVE_STRATEGIES,
    PYTHON_COUNTERPART,
    build_solved_instance,
    comparative_ejr_plus_native,
    ejr_plus_degree_native,
    ejr_plus_native,
    ejr_plus_strict_native,
    ejr_plus_up_to_best_native,
    exclusion_ratio_native,
    strong_ejr_plus_native,
    strong_ejr_plus_strict_native,
)

from .fixtures.problem_factories import (
    HANDCRAFTED_FACTORIES,
    make_all_excluded_problem,
    make_ejr_violation_problem,
    make_float_constant_problem,
    make_multi_constraint_problem,
    make_non_pb_coef_problem,
    make_none_excluded_problem,
    make_objective_only_variable_problem,
    make_party_list_problem,
    make_random_problem,
    make_random_sparse_problem,
    make_strong_ejr_problem,
    make_tiny_problem,
    make_weighted_objectives_problem,
    make_weighted_problem,
    make_weighted_problem_expanded,
)


@dataclass(frozen=True)
class Raises:
    """Outcome of a metric raising ValueError(message)."""

    message: str


PAIRS = list(PYTHON_COUNTERPART.items())
PAIR_IDS = [native.value for native, _ in PAIRS]
RANDOM_SEEDS = range(200)

# exclusion_ratio of each handcrafted factory (computed by hand, see the
# factory docstrings); keeps parity from passing with both impls wrong
EXPECTED_EXCLUSION_RATIO = {
    make_tiny_problem: 0.0,
    make_ejr_violation_problem: 0.5,
    make_all_excluded_problem: 1.0,
    make_none_excluded_problem: 0.0,
    make_objective_only_variable_problem: 0.5,
    make_multi_constraint_problem: 0.5,
    make_weighted_objectives_problem: 2.5 / 6,  # T_v2 w 2.5 of 6
    make_weighted_problem: 0.25,  # b w 1 of 4
    make_weighted_problem_expanded: 0.25,
    make_float_constant_problem: 0.4,
    make_non_pb_coef_problem: 0.0,
}

# ejr_plus (up_to_one) of each handcrafted factory, by hand: (k / n) * B
# - cost vs satisfaction of k-th approver (ascending) of unelected projects
EXPECTED_EJR_PLUS = {
    make_tiny_problem: 0,
    make_ejr_violation_problem: 1,  # p2: 0 < 250/4 - 10
    make_all_excluded_problem: 1,  # p1, k=2: 0 < 2/3 * 250 - 100
    make_none_excluded_problem: 1,  # p3, k=2: 30 < 2/3 * 100 - 30
    make_objective_only_variable_problem: 0,
    make_multi_constraint_problem: 0,
    make_weighted_objectives_problem: 0,  # see factory docstring
    make_weighted_problem: 0,  # p2, k=1: 0 >= 1/4 * 250 - 100
    make_weighted_problem_expanded: 0,
    make_float_constant_problem: 0,  # all selected
    # p2, k=1: 100 >= 1/2 * 250 - 200 (PB cost; non-PB coef 5 ignored)
    make_non_pb_coef_problem: 0,
}

# ejr_plus_strict (no "- cost") of each handcrafted factory, by hand:
# unelected project fails if sat < (k / n) * B for its k-th approver
EXPECTED_EJR_PLUS_STRICT = {
    make_tiny_problem: 1,  # p2, k=1: 100 < 1/2 * 250
    make_ejr_violation_problem: 1,  # p2, k=1: 0 < 1/4 * 250
    make_all_excluded_problem: 2,  # p1, p2, k=1: 0 < 1/3 * 250
    make_none_excluded_problem: 1,  # p3, k=1: 20 < 1/3 * 100
    # p2, k=1: 0 < 1/4 * 25; objective-only p4 not checked
    make_objective_only_variable_problem: 1,
    # B 100 (total_budget), n 6: p2 (v2 0), p4 (v4 0), p5 (v6 0) at k=1
    make_multi_constraint_problem: 3,
    make_weighted_objectives_problem: 1,  # p2, T_v2 k=2.5: 0 < 2.5/6 * 250
    make_weighted_problem: 1,  # p2, b k=1: 0 < 1/4 * 250
    make_weighted_problem_expanded: 1,
    make_float_constant_problem: 0,  # all selected
    make_non_pb_coef_problem: 1,  # p2, k=1: 100 < 1/2 * 250
}

# ejr_plus_up_to_best: strict EJR+ w/ sat = value + max unselected coef in
# the objective (objective-only vars too); first 7 + non_pb from
# test_metrics.py::test_ejr_plus_up_to_best, rest by hand
EXPECTED_EJR_PLUS_UP_TO_BEST = {
    make_tiny_problem: 0,  # p2: v2 100 + 200 >= 1/2 * 250
    make_ejr_violation_problem: 1,  # p2: v3 0 + 10 < 1/4 * 250
    make_all_excluded_problem: 0,  # max(100, 200) for v2
    make_none_excluded_problem: 1,  # p3: v3 30 + 30 < 2/3 * 100
    make_objective_only_variable_problem: 0,  # p2: v2 0 + 20 >= 6.25
    make_multi_constraint_problem: 3,  # p2, p4, p5 (see test_metrics)
    # p2: T_v2 0 + 200 >= 2.5/6 * 250, T_v3 100 + 200 >= 3/6 * 250
    make_weighted_objectives_problem: 0,
    make_weighted_problem: 0,  # p2: b 0 + 100 >= 1/4 * 250
    make_weighted_problem_expanded: 0,
    make_float_constant_problem: 0,  # all selected
    make_non_pb_coef_problem: 0,  # = tiny
}

# ejr_plus_degree: min over unselected p, prefixes of its approvers (sat
# asc) of (sat + cost_p) / ((k / n) * B); argmin from test_metrics.py::
# test_ejr_plus_degree (weighted by hand). Written in python op order ->
# exact == (e.g. all_excluded is 0.6000000000000001)
EXPECTED_EJR_PLUS_DEGREE = {
    make_tiny_problem: (100 + 200) / ((1 / 2) * 250),  # p2, v2 k=1
    make_ejr_violation_problem: (0 + 10) / ((2 / 4) * 250),  # p2, v4 k=2
    make_all_excluded_problem: (0 + 100) / ((2 / 3) * 250),  # p1, v2 k=2
    make_none_excluded_problem: (30 + 30) / ((2 / 3) * 100),  # p3, v3 k=2
    make_objective_only_variable_problem: (0 + 20) / ((1 / 4) * 25),  # p2
    make_multi_constraint_problem: (0 + 20) / ((1 / 6) * 100),  # p2, v2 k=1
    # p2: T_v2 k=2.5 (block end); T_v3 k=3: 300 / 125 = 2.4 larger
    make_weighted_objectives_problem: (0 + 200) / ((2.5 / 6) * 250),
    make_weighted_problem: (0 + 100) / ((1 / 4) * 250),  # p2, b k=1
    make_weighted_problem_expanded: (0 + 100) / ((1 / 4) * 250),
    make_float_constant_problem: None,  # all selected
    make_non_pb_coef_problem: (100 + 200) / ((1 / 2) * 250),  # PB cost
}

# strong_ejr_plus (up_to_one, strict) of each handcrafted factory; first 8
# from test_metrics.py::test_strong_ejr_plus (worked out there)
EXPECTED_STRONG_EJR_PLUS = {
    make_tiny_problem: (0, 1),
    make_ejr_violation_problem: (1, 1),
    make_all_excluded_problem: (1, 2),
    make_none_excluded_problem: (1, 1),
    make_multi_constraint_problem: (0, 3),
    make_weighted_objectives_problem: (0, 1),
    make_non_pb_coef_problem: (0, 1),
    make_float_constant_problem: (0, 0),  # all selected
    # thr 250/4; p2: sat p1 3 * 100, p2 100 -> price p2 1, p1 1/3: a pays
    #   33.3; b 100 (up) > 62.5 -> out -> ok; strict b 0 -> fail
    make_weighted_problem: (0, 1),
    make_weighted_problem_expanded: (0, 1),
    # selected objective-only p3 has no PB cost
    make_objective_only_variable_problem: (
        Raises("Selected variable p3 has no PB cost"),
    )
    * 2,
}

# comparative_ejr_plus (failures, ts_below_share) of each handcrafted factory
COMPARATIVE_KEYS = (
    "comparative_ejr_plus",
    "comparative_ejr_plus_ts_below_share",
)
EXPECTED_COMPARATIVE_EJR_PLUS = {
    # ts p1 50 (v1, v2 pay 50); p2 ($200) v2 pays 50 + 200 -> 250 > 125
    make_tiny_problem: (0, 0),
    # ts p1 50; p2 ($10): v1, v2 50 out first, v3 5 -> ts 5 < 50, 5 < 62.5
    make_ejr_violation_problem: (1, 1),
    # see test_metrics.py::test_comparative_ejr_plus_no_selection
    make_all_excluded_problem: (0, 1),
    # ts p1 10, p2 15; p3: v3 30 out, v2 50 -> ts 30 < 33.3 only below
    make_none_excluded_problem: (0, 1),
    # ts p3 30, p1 100/11; p2: v2 pays 20 -> ts 20 < 30 (drop p3: fits);
    #   p4 ts 400/13 ≈ 30.8, p5 100/3: no; share 100/6 below none
    make_multi_constraint_problem: (1, 0),
    make_weighted_objectives_problem: (0, 0),
    # ts p1 100/3 (a); p2: b pays 100 -> ts 100 > 62.5
    make_weighted_problem: (0, 0),
    make_weighted_problem_expanded: (0, 0),
    make_float_constant_problem: (0, 0),  # all selected
    make_non_pb_coef_problem: (0, 0),  # = tiny
    make_objective_only_variable_problem: Raises(
        "Selected variable p3 has no PB cost"
    ),
}


def _select(
    problem: MultiObjectiveLpProblem, selected: list[str]
) -> MultiObjectiveLpProblem:
    # what the experiments harness does with a solver result before analysis
    for variable in problem.variables():
        variable.setInitialValue(1 if variable.name in selected else 0)
    return problem


def _block_bindings(monkeypatch, module: str) -> None:
    # None in sys.modules -> import raises. An already-imported submodule
    # entry short-circuits the parent check, so evict it for the parent case.
    if module == "muoblpbindings":
        monkeypatch.delitem(
            sys.modules, "muoblpbindings.metrics", raising=False
        )
    monkeypatch.setitem(sys.modules, module, None)


def _variable(problem: MultiObjectiveLpProblem, name: str) -> LpVariable:
    return next(v for v in problem.variables() if v.name == name)


def _outcome(metric, arg) -> dict | Raises:
    try:
        return metric(arg)
    except ValueError as error:
        return Raises(str(error))


def _unguarded(
    python: Metric, native: Metric, problem: MultiObjectiveLpProblem
) -> tuple[dict | Raises, dict | Raises]:
    # direct strategy calls bypass get_metrics' input guards: handcrafted
    # factories include make_float_constant_problem (negative coefs).
    # ValueError -> Raises: parity covers message text too
    return (
        _outcome(get_metric_strategy(python), problem),
        _outcome(NATIVE_STRATEGIES[native], build_solved_instance(problem)),
    )


# --- parity -----------------------------------------------------------


@pytest.mark.parametrize(("native", "python"), PAIRS, ids=PAIR_IDS)
@pytest.mark.parametrize(
    "factory", HANDCRAFTED_FACTORIES, ids=lambda f: f.__name__
)
def test_parity_handcrafted(native, python, factory):
    python_result, native_result = _unguarded(python, native, factory())
    assert native_result == python_result


def test_handcrafted_absolute_values():
    assert set(EXPECTED_EXCLUSION_RATIO) == set(HANDCRAFTED_FACTORIES)
    for factory, expected in EXPECTED_EXCLUSION_RATIO.items():
        python_result, native_result = _unguarded(
            Metric.EXCLUSION_RATIO, Metric.EXCLUSION_RATIO_NATIVE, factory()
        )
        assert python_result == {"exclusion_ratio": expected}
        assert native_result == {"exclusion_ratio": expected}, factory.__name__


def test_handcrafted_ejr_plus_absolute_values():
    assert set(EXPECTED_EJR_PLUS) == set(HANDCRAFTED_FACTORIES)
    for factory, expected in EXPECTED_EJR_PLUS.items():
        python_result, native_result = _unguarded(
            Metric.EJR_PLUS, Metric.EJR_PLUS_NATIVE, factory()
        )
        assert python_result == {"ejr_plus": expected}
        assert native_result == {"ejr_plus": expected}, factory.__name__


def test_handcrafted_ejr_plus_strict_absolute_values():
    assert set(EXPECTED_EJR_PLUS_STRICT) == set(HANDCRAFTED_FACTORIES)
    for factory, expected in EXPECTED_EJR_PLUS_STRICT.items():
        python_result, native_result = _unguarded(
            Metric.EJR_PLUS_STRICT, Metric.EJR_PLUS_STRICT_NATIVE, factory()
        )
        assert python_result == {"ejr_plus_strict": expected}
        assert native_result == {"ejr_plus_strict": expected}, factory.__name__


def test_handcrafted_ejr_plus_up_to_best_absolute_values():
    assert set(EXPECTED_EJR_PLUS_UP_TO_BEST) == set(HANDCRAFTED_FACTORIES)
    for factory, expected in EXPECTED_EJR_PLUS_UP_TO_BEST.items():
        python_result, native_result = _unguarded(
            Metric.EJR_PLUS_UP_TO_BEST,
            Metric.EJR_PLUS_UP_TO_BEST_NATIVE,
            factory(),
        )
        expected_result = {"ejr_plus_up_to_best": expected}
        assert python_result == expected_result
        assert native_result == expected_result, factory.__name__


def test_handcrafted_ejr_plus_degree_absolute_values():
    assert set(EXPECTED_EJR_PLUS_DEGREE) == set(HANDCRAFTED_FACTORIES)
    for factory, expected in EXPECTED_EJR_PLUS_DEGREE.items():
        python_result, native_result = _unguarded(
            Metric.EJR_PLUS_DEGREE, Metric.EJR_PLUS_DEGREE_NATIVE, factory()
        )
        expected_result = {"ejr_plus_degree": expected}
        assert python_result == expected_result
        assert native_result == expected_result, factory.__name__


@pytest.mark.parametrize(
    ("native", "python", "key", "index"),
    [
        (
            Metric.STRONG_EJR_PLUS_NATIVE,
            Metric.STRONG_EJR_PLUS,
            "strong_ejr_plus",
            0,
        ),
        (
            Metric.STRONG_EJR_PLUS_STRICT_NATIVE,
            Metric.STRONG_EJR_PLUS_STRICT,
            "strong_ejr_plus_strict",
            1,
        ),
    ],
)
def test_handcrafted_strong_ejr_plus_absolute_values(
    native, python, key, index
):
    assert set(EXPECTED_STRONG_EJR_PLUS) == set(HANDCRAFTED_FACTORIES)
    for factory, expected in EXPECTED_STRONG_EJR_PLUS.items():
        python_result, native_result = _unguarded(python, native, factory())
        value = expected[index]
        expected_result = value if isinstance(value, Raises) else {key: value}
        assert python_result == expected_result
        assert native_result == expected_result, factory.__name__


def test_handcrafted_comparative_ejr_plus_absolute_values():
    assert set(EXPECTED_COMPARATIVE_EJR_PLUS) == set(HANDCRAFTED_FACTORIES)
    for factory, expected in EXPECTED_COMPARATIVE_EJR_PLUS.items():
        python_result, native_result = _unguarded(
            Metric.COMPARATIVE_EJR_PLUS,
            Metric.COMPARATIVE_EJR_PLUS_NATIVE,
            factory(),
        )
        expected_result = (
            expected
            if isinstance(expected, Raises)
            else dict(zip(COMPARATIVE_KEYS, expected, strict=True))
        )
        assert python_result == expected_result
        assert native_result == expected_result, factory.__name__


@pytest.mark.parametrize(("native", "python"), PAIRS, ids=PAIR_IDS)
def test_parity_random(native, python):
    for seed in RANDOM_SEEDS:
        result = get_metrics([python, native], make_random_problem(seed))
        assert result[native] == result[python], f"seed {seed}"


@pytest.mark.parametrize(("native", "python"), PAIRS, ids=PAIR_IDS)
def test_parity_random_sparse(native, python):
    for seed in RANDOM_SEEDS:
        problem = make_random_sparse_problem(seed)
        result = get_metrics([python, native], problem)
        assert result[native] == result[python], f"seed {seed}"


def test_random_sparse_generator_is_not_degenerate():
    up_to_best = {
        ejr_plus_up_to_best(make_random_sparse_problem(seed))[
            "ejr_plus_up_to_best"
        ]
        for seed in RANDOM_SEEDS
    }
    assert len(up_to_best - {0}) >= 1 and len(up_to_best) >= 3

    degrees = {
        ejr_plus_degree(make_random_sparse_problem(seed))["ejr_plus_degree"]
        for seed in RANDOM_SEEDS
    }
    assert None in degrees and len(degrees - {None}) >= 3

    _assert_strong_not_degenerate(make_random_sparse_problem)
    _assert_comparative_not_degenerate(make_random_sparse_problem)


def _assert_strong_not_degenerate(generator) -> None:
    for metric, key in (
        (strong_ejr_plus, "strong_ejr_plus"),
        (strong_ejr_plus_strict, "strong_ejr_plus_strict"),
    ):
        values = {metric(generator(seed))[key] for seed in RANDOM_SEEDS}
        assert len(values - {0}) >= 1 and len(values) >= 3, key


def _assert_comparative_not_degenerate(generator) -> None:
    results = [comparative_ejr_plus(generator(seed)) for seed in RANDOM_SEEDS]
    for key in COMPARATIVE_KEYS:
        values = {result[key] for result in results}
        assert len(values - {0}) >= 1 and len(values) >= 3, key


def test_random_generator_is_not_degenerate():
    ratios = {
        exclusion_ratio(make_random_problem(seed))["exclusion_ratio"]
        for seed in RANDOM_SEEDS
    }
    assert len(ratios) >= 3
    assert 0.0 in ratios and 1.0 in ratios

    violations = {
        ejr_plus(make_random_problem(seed))["ejr_plus"]
        for seed in RANDOM_SEEDS
    }
    assert 0 in violations and len(violations) >= 3

    up_to_best = {
        ejr_plus_up_to_best(make_random_problem(seed))["ejr_plus_up_to_best"]
        for seed in RANDOM_SEEDS
    }
    assert len(up_to_best - {0}) >= 1 and len(up_to_best) >= 3

    degrees = {
        ejr_plus_degree(make_random_problem(seed))["ejr_plus_degree"]
        for seed in RANDOM_SEEDS
    }
    assert None in degrees and len(degrees - {None}) >= 3

    _assert_strong_not_degenerate(make_random_problem)
    _assert_comparative_not_degenerate(make_random_problem)


def test_random_generator_is_deterministic():
    def snapshot(problem):
        return (
            [{v.name: c for v, c in o.items()} for o in problem.objectives],
            {v.name: v.varValue for v in problem.variables()},
        )

    assert snapshot(make_random_problem(7)) == snapshot(make_random_problem(7))
    assert snapshot(make_random_problem(7)) != snapshot(make_random_problem(8))


@pytest.mark.parametrize(("native", "python"), PAIRS, ids=PAIR_IDS)
@pytest.mark.parametrize(
    ("factory", "selected"),
    [
        (make_tiny_problem, ["p1"]),
        (make_ejr_violation_problem, ["p2"]),
        (make_multi_constraint_problem, ["p2", "p3", "p4"]),
        (make_weighted_objectives_problem, ["p1"]),
        (make_weighted_problem, ["p1"]),
        (make_non_pb_coef_problem, ["p1"]),
    ],
    ids=lambda x: x.__name__ if callable(x) else None,
)
def test_parity_lp_roundtrip(tmp_path, native, python, factory, selected):
    # mirrors the analysis flow: read_lp_file -> select -> metrics.
    # Factories are roundtrip-safe (positive int coefs, no empty voters,
    # no objective-only variables).
    path = tmp_path / "problem.lp"
    factory().write_lp(str(path))
    problem = _select(read_lp_file(str(path)), selected)

    result = get_metrics([python, native], problem)

    assert result[native] == result[python]
    # proper subset selected -> restored values are really applied
    all_names = {v.name for v in problem.variables()}
    assert 0 < len(selected) < len(all_names)


def test_roundtrip_absolute_value(tmp_path):
    # multi-constraint, select p2,p3,p4: v1=0 (p1), v2=10, v3=5+5, v4=8,
    # v5=0 (p1,p5), v6=0 (p5) -> 3 of 6 excluded
    path = tmp_path / "problem.lp"
    make_multi_constraint_problem().write_lp(str(path))
    problem = _select(read_lp_file(str(path)), ["p2", "p3", "p4"])
    result = get_metrics(
        [Metric.EXCLUSION_RATIO, Metric.EXCLUSION_RATIO_NATIVE], problem
    )
    assert result[Metric.EXCLUSION_RATIO] == {"exclusion_ratio": 0.5}
    assert result[Metric.EXCLUSION_RATIO_NATIVE] == {"exclusion_ratio": 0.5}


# --- handle semantics -------------------------------------------------


@pytest.mark.parametrize(("native", "python"), PAIRS, ids=PAIR_IDS)
def test_handle_reuse_gives_same_result(native, python):
    problem = make_multi_constraint_problem()
    handle = build_solved_instance(problem)
    strategy = NATIVE_STRATEGIES[native]

    assert strategy(handle) == strategy(handle)
    assert strategy(handle) == get_metrics([python], problem)[python]


@pytest.mark.parametrize(("native", "python"), PAIRS, ids=PAIR_IDS)
def test_handle_is_snapshot(native, python):
    problem = make_tiny_problem()
    strategy = NATIVE_STRATEGIES[native]
    handle = build_solved_instance(problem)
    before = strategy(handle)

    _variable(problem, "p1").setInitialValue(0)  # mutate after build

    assert strategy(handle) == before
    fresh = strategy(build_solved_instance(problem))
    assert fresh == get_metrics([python], problem)[python]


def test_snapshot_exclusion_ratio_values():
    # p1 = 1: v1 = v2 = 100 -> 0.0. After p1 = 0: v1 = v2 = 0 -> 1.0
    problem = make_tiny_problem()
    handle = build_solved_instance(problem)
    _variable(problem, "p1").setInitialValue(0)

    assert exclusion_ratio_native(handle) == {"exclusion_ratio": 0.0}
    fresh = build_solved_instance(problem)
    assert exclusion_ratio_native(fresh) == {"exclusion_ratio": 1.0}


def test_handle_counts():
    handle = build_solved_instance(make_tiny_problem())
    assert (handle.num_voters, handle.num_candidates) == (2, 2)

    # p3, p4 are in objectives only: still counted
    problem = make_objective_only_variable_problem()
    assert {v.name for v in problem.variables()} == {"p1", "p2"}
    handle = build_solved_instance(problem)
    assert (handle.num_voters, handle.num_candidates) == (4, 4)


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
def test_handle_counts_random(seed):
    problem = make_random_problem(seed)
    handle = build_solved_instance(problem)
    assert handle.num_voters == len(problem.objectives)
    assert handle.num_candidates == len(problem.variables())
    assert handle.total_weight == sum(problem.objectives_weights.values())


def test_handle_total_weight():
    # weighted: 3 + 1; expanded: 4 voters w/o weights -> 1 each
    assert build_solved_instance(make_weighted_problem()).total_weight == 4
    expanded = build_solved_instance(make_weighted_problem_expanded())
    assert (expanded.num_voters, expanded.total_weight) == (4, 4)
    # 3 + 2.5 + 0.5
    weighted = build_solved_instance(make_weighted_objectives_problem())
    assert weighted.total_weight == 6


# --- errors -----------------------------------------------------------


def test_empty_objectives_error_types():
    problem = MultiObjectiveLpProblem("empty", objectives=[])
    p1 = LpVariable("p1", cat="Binary")
    p1.setInitialValue(1)
    problem += 10 * p1 <= 20, "pb_constraint"

    with pytest.raises(ZeroDivisionError):
        get_metrics([Metric.EXCLUSION_RATIO], problem)
    with pytest.raises(ValueError):
        get_metrics([Metric.EXCLUSION_RATIO_NATIVE], problem)


def test_ejr_plus_threshold_is_not_fused():
    # (1 / 5) * 215 - 43 is 0.0 in python, 2.4e-15 with a fused
    # multiply-add -> a sat 0 approver would fail only natively
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(0)
    p2.setInitialValue(0)
    objectives = [LpAffineExpression({p1: 5})] + [
        LpAffineExpression({p2: 1}) for _ in range(4)
    ]
    problem = MultiObjectiveLpProblem(
        "fma", objectives=objectives, objectives_weights={}
    )
    problem += 43 * p1 + 500 * p2 <= 215, "pb_constraint"

    result = get_metrics([Metric.EJR_PLUS, Metric.EJR_PLUS_NATIVE], problem)
    assert result[Metric.EJR_PLUS] == {"ejr_plus": 0}
    assert result[Metric.EJR_PLUS_NATIVE] == {"ejr_plus": 0}


def test_ejr_plus_up_to_one_false():
    from muoblpbindings.metrics import ejr_plus as native_ejr_plus

    # all_excluded, no cost slack: p1 and p2 fail at k=1 (0 < 250/3)
    handle = build_solved_instance(make_all_excluded_problem())
    assert native_ejr_plus(handle, up_to_one=False) == 2
    assert native_ejr_plus(handle) == 1
    assert ejr_plus_native(handle) == {"ejr_plus": 1}
    assert ejr_plus_strict_native(handle) == {"ejr_plus_strict": 2}


def test_ejr_plus_cost_from_pb_constraint_only():
    from muoblpbindings.metrics import ejr_plus as native_ejr_plus

    # p2 cost from PB (200), not the later `5*p2 <= 5` (last-wins bug ->
    # 1): up_to_one 100 >= 125 - 200 -> 0; strict 100 < 125 -> 1
    problem = make_non_pb_coef_problem()
    handle = build_solved_instance(problem)
    assert native_ejr_plus(handle) == 0
    assert native_ejr_plus(handle, up_to_one=False) == 1
    assert get_metrics(
        [Metric.EJR_PLUS_STRICT, Metric.EJR_PLUS_STRICT_NATIVE], problem
    ) == {
        Metric.EJR_PLUS_STRICT: {"ejr_plus_strict": 1},
        Metric.EJR_PLUS_STRICT_NATIVE: {"ejr_plus_strict": 1},
    }


def test_ejr_plus_empty_objectives():
    problem = MultiObjectiveLpProblem("empty", objectives=[])
    p1 = LpVariable("p1", cat="Binary")
    p1.setInitialValue(0)
    problem += 10 * p1 <= 20, "pb_constraint"

    result = get_metrics([Metric.EJR_PLUS, Metric.EJR_PLUS_NATIVE], problem)
    assert result[Metric.EJR_PLUS] == {"ejr_plus": 0}
    assert result[Metric.EJR_PLUS_NATIVE] == {"ejr_plus": 0}


def test_ejr_plus_without_pb_constraint():
    # no LE constraint covers all candidates (GE one does not count)
    problem = make_tiny_problem()
    p1, p2 = _variable(problem, "p1"), _variable(problem, "p2")
    problem = MultiObjectiveLpProblem(
        "no_pb", objectives=problem.objectives, objectives_weights={}
    )
    problem += 100 * p1 <= 250, "district_a"
    problem += 200 * p2 <= 250, "district_b"
    problem += 100 * p1 + 200 * p2 >= 50, "lower"

    with pytest.raises(PulpSolverError, match="does not have"):
        get_metrics([Metric.EJR_PLUS], problem)
    with pytest.raises(ValueError, match="does not have"):
        get_metrics([Metric.EJR_PLUS_NATIVE], problem)
    with pytest.raises(ValueError, match="does not have"):
        get_metrics([Metric.EJR_PLUS_UP_TO_BEST_NATIVE], problem)
    with pytest.raises(ValueError, match="does not have"):
        get_metrics([Metric.EJR_PLUS_DEGREE_NATIVE], problem)
    for native in (
        Metric.STRONG_EJR_PLUS_NATIVE,
        Metric.STRONG_EJR_PLUS_STRICT_NATIVE,
        Metric.COMPARATIVE_EJR_PLUS_NATIVE,
    ):
        with pytest.raises(ValueError, match="does not have"):
            get_metrics([native], problem)
    # budget is only needed by ejr_plus: same handle serves exclusion ratio
    assert get_metrics([Metric.EXCLUSION_RATIO_NATIVE], problem) == {
        Metric.EXCLUSION_RATIO_NATIVE: {"exclusion_ratio": 0.0}
    }


def test_ejr_plus_too_many_pb_constraints():
    problem = make_tiny_problem()
    p1, p2 = _variable(problem, "p1"), _variable(problem, "p2")
    problem += 100 * p1 + 200 * p2 <= 300, "pb_constraint_2"

    with pytest.raises(PulpSolverError, match="too many"):
        get_metrics([Metric.EJR_PLUS], problem)
    with pytest.raises(ValueError, match="too many"):
        get_metrics([Metric.EJR_PLUS_NATIVE], problem)
    with pytest.raises(ValueError, match="too many"):
        get_metrics([Metric.EJR_PLUS_UP_TO_BEST_NATIVE], problem)
    with pytest.raises(ValueError, match="too many"):
        get_metrics([Metric.EJR_PLUS_DEGREE_NATIVE], problem)
    for native in (
        Metric.STRONG_EJR_PLUS_NATIVE,
        Metric.STRONG_EJR_PLUS_STRICT_NATIVE,
        Metric.COMPARATIVE_EJR_PLUS_NATIVE,
    ):
        with pytest.raises(ValueError, match="too many"):
            get_metrics([native], problem)


def _up_to_best_native(problem: MultiObjectiveLpProblem) -> int:
    instance = build_solved_instance(problem)
    return ejr_plus_up_to_best_native(instance)["ejr_plus_up_to_best"]


def test_ejr_plus_up_to_best_max_not_sum():
    # mirrors test_metrics: v2 = {p1: 100, p2: 100} -> max 100 -> 1 (sum: 0)
    problem = make_all_excluded_problem()
    problem.objectives[1][_variable(problem, "p2")] = 100
    assert _up_to_best_native(problem) == 1


def test_ejr_plus_up_to_best_objective_only_var_counts_in_max():
    # mirrors test_metrics: v2 = {p2: 1} -> 1; + unselected objective-only
    # p4: 9 -> v2 0 + 9 >= 6.25 -> 0
    problem = make_objective_only_variable_problem()
    variables = {v.name: v for obj in problem.objectives for v in obj}
    v2 = problem.objectives[1]
    v2[variables["p2"]] = 1
    assert _up_to_best_native(problem) == 1
    v2[variables["p4"]] = 9
    assert _up_to_best_native(problem) == 0


def test_ejr_plus_up_to_best_selected_objective_only_var_not_in_max():
    # v2 = {p2: 1, p3: 4}, p3 selected objective-only: 4 + max(1) = 5
    #   < 6.25 -> 1 (p3 in the max would give 4 + 4 = 8 -> 0)
    problem = make_objective_only_variable_problem()
    variables = {v.name: v for obj in problem.objectives for v in obj}
    v2 = problem.objectives[1]
    v2[variables["p2"]] = 1
    v2[variables["p3"]] = 4
    assert _up_to_best_native(problem) == 1
    assert ejr_plus_up_to_best(problem) == {"ejr_plus_up_to_best": 1}


def test_ejr_plus_up_to_best_all_selected():
    problem = make_tiny_problem()
    _variable(problem, "p2").setInitialValue(1)
    assert _up_to_best_native(problem) == 0


def test_ejr_plus_up_to_best_skips_dummy():
    problem = make_tiny_problem()
    problem.fixObjective()
    assert "__dummy" in {v.name for v in problem.variables()}
    assert _up_to_best_native(problem) == 0


def test_ejr_plus_up_to_best_weighted_equals_expanded():
    assert (
        _up_to_best_native(make_weighted_problem())
        == _up_to_best_native(make_weighted_problem_expanded())
        == ejr_plus_up_to_best(make_weighted_problem())["ejr_plus_up_to_best"]
    )


def _degree_native(problem: MultiObjectiveLpProblem) -> float | None:
    instance = build_solved_instance(problem)
    return ejr_plus_degree_native(instance)["ejr_plus_degree"]


def test_ejr_plus_degree_min_over_all_prefixes():
    # mirrors test_metrics: p2 v2 k=1 0.5 < v1 k=2 0.75 -> 0.5 (non-final
    # prefix); + p3 ($20) approved by v2: 20 / 100 = 0.2 (later candidate)
    p1, p2, p3 = (LpVariable(f"p{i}", cat="Binary") for i in (1, 2, 3))
    for var, value in ((p1, 1), (p2, 0), (p3, 0)):
        var.setInitialValue(value)
    v1 = LpAffineExpression({p1: 100, p2: 50})
    v2 = LpAffineExpression({p2: 50})
    problem = MultiObjectiveLpProblem(
        "prefix", objectives=[v1, v2], objectives_weights={}
    )
    problem += 100 * p1 + 50 * p2 <= 200, "pb_constraint"
    assert _degree_native(problem) == 0.5
    v2[p3] = 20
    problem.constraints["pb_constraint"].expr[p3] = 20
    assert _degree_native(problem) == 0.2


def test_ejr_plus_degree_no_unselected_candidate():
    problem = make_tiny_problem()
    _variable(problem, "p2").setInitialValue(1)
    assert _degree_native(problem) is None


def test_ejr_plus_degree_no_approved_unselected_candidate():
    # tiny w/o v2's approval of p2: p2 unselected, no approver
    problem = make_tiny_problem()
    del problem.objectives[1][_variable(problem, "p2")]
    assert _degree_native(problem) is None
    assert ejr_plus_degree(problem) == {"ejr_plus_degree": None}


def test_ejr_plus_degree_zero_budget_raises():
    problem = make_tiny_problem()
    problem.constraints["pb_constraint"].constant = 0
    for metric in (Metric.EJR_PLUS_DEGREE, Metric.EJR_PLUS_DEGREE_NATIVE):
        with pytest.raises(ValueError, match="^PB constraint has budget 0$"):
            get_metrics([metric], problem)


def test_ejr_plus_degree_zero_cost():
    # tiny w/ cost[p2] 0: (100 + 0) / 125 = 0.8
    problem = make_tiny_problem()
    problem.constraints["pb_constraint"].expr[_variable(problem, "p2")] = 0
    assert _degree_native(problem) == 0.8


def test_ejr_plus_degree_skips_dummy():
    problem = make_tiny_problem()
    problem.fixObjective()
    assert "__dummy" in {v.name for v in problem.variables()}
    assert _degree_native(problem) == 2.4


def test_ejr_plus_degree_weight_counts_in_coalition():
    # mirrors test_metrics: ejr_violation w/ v3 weight 2, v4 dropped: v3
    # (sat 0) k=2: 10 / (2/4 * 250) = 0.08 (expanded k=1 0.16 larger)
    problem = make_ejr_violation_problem()
    v1, v2, v3, _ = problem.objectives
    v3.name = "v3"
    problem.set_objectives([v1, v2, v3])
    problem.set_objectives_weights({"v3": 2})
    assert _degree_native(problem) == 0.08


def test_ejr_plus_degree_weighted_equals_expanded():
    assert (
        _degree_native(make_weighted_problem())
        == _degree_native(make_weighted_problem_expanded())
        == ejr_plus_degree(make_weighted_problem())["ejr_plus_degree"]
    )


def _strong_native(problem: MultiObjectiveLpProblem) -> tuple[int, int]:
    instance = build_solved_instance(problem)
    return (
        strong_ejr_plus_native(instance)["strong_ejr_plus"],
        strong_ejr_plus_strict_native(instance)["strong_ejr_plus_strict"],
    )


def _strong_python(problem: MultiObjectiveLpProblem) -> tuple[int, int]:
    return (
        strong_ejr_plus(problem)["strong_ejr_plus"],
        strong_ejr_plus_strict(problem)["strong_ejr_plus_strict"],
    )


def test_strong_ejr_plus_stronger_than_ejr_plus():
    # mirrors test_metrics: EJR+ 0, strong 1 / 1
    problem = make_strong_ejr_problem(
        [{"p1": 90, "c": 4}] * 2 + [{"p1": 90}] * 2,
        {"p1": 90, "c": 4},
        {"p1"},
        100,
    )
    assert _strong_native(problem) == (1, 1)


def test_strong_ejr_plus_removal_cascades():
    # mirrors test_metrics: v3 out, round 2 v1, v2 out -> 0; w/o v3's p2
    # nobody out in round 1 -> strict 1
    objectives = [{"p1": 66, "c": 6}] * 2 + [{"p1": 66, "p2": 30}]
    costs = {"p1": 66, "p2": 30, "c": 6}
    problem = make_strong_ejr_problem(objectives, costs, {"p1", "p2"}, 96)
    assert _strong_native(problem) == (0, 0)
    objectives[2] = {"p1": 66}
    problem = make_strong_ejr_problem(objectives, costs, {"p1", "p2"}, 96)
    assert _strong_native(problem)[1] == 1


def test_strong_ejr_plus_zero_utility_no_div_by_zero():
    # mirrors test_metrics: v1's p1 term (u 0) skipped after p1 sat -> 0
    problem = make_strong_ejr_problem(
        [{"p1": 0, "c": 6}, {"c": 6}, {"p1": 66}],
        {"p1": 66, "c": 6},
        {"p1"},
        96,
    )
    assert _strong_native(problem) == (1, 1)


def test_strong_ejr_plus_pay_is_compensated_sum():
    # pay = python sum() (Neumaier since 3.12): 0.1 + 0.2 (c) + 0.3 is 0.6
    # == thr -> nobody out -> fail; left-to-right `+` gives
    # 0.6000000000000001 > 0.6 -> v out -> ok (0)
    problem = make_strong_ejr_problem(
        [{"p1": 1, "c": 0.5, "p2": 1}],
        {"p1": 0.1, "p2": 0.3, "c": 0.2},
        {"p1", "p2"},
        0.6,
    )
    assert _strong_python(problem) == _strong_native(problem) == (1, 1)


def test_strong_ejr_plus_candidate_share_at_objective_position():
    # u 1, prices = costs (c's highest): pay = sum(costs in objective
    # order). c first: 3.5066972806399572e16 > thr -> out -> ok (0); c
    # summed last would give thr itself -> fail (1)
    costs = {
        "c": 2.630022960479967e16,
        "p1": 6.7,
        "p2": 8766743201599891.0,
        "p3": 0.3,
    }
    problem = make_strong_ejr_problem(
        [dict.fromkeys(costs, 1)],
        costs,
        {"p1", "p2", "p3"},
        3.506697280639957e16,
    )
    assert next(iter(problem.objectives[0])).name == "c"
    assert _strong_python(problem) == _strong_native(problem) == (0, 1)


def test_strong_ejr_plus_objective_only_selected_raises():
    instance = build_solved_instance(make_objective_only_variable_problem())
    for metric in (strong_ejr_plus_native, strong_ejr_plus_strict_native):
        with pytest.raises(
            ValueError, match="^Selected variable p3 has no PB cost$"
        ):
            metric(instance)


def test_strong_ejr_plus_zero_cost():
    # mirrors test_metrics: price p2 0 -> nobody out -> fail (both)
    problem = make_tiny_problem()
    problem.constraints["pb_constraint"].expr[_variable(problem, "p2")] = 0
    assert _strong_native(problem) == (1, 1)


def test_strong_ejr_plus_zero_budget():
    # mirrors test_metrics: thr 0 -> v1, v2 out -> ok (both)
    problem = make_tiny_problem()
    problem.constraints["pb_constraint"].constant = 0
    assert _strong_native(problem) == (0, 0)


def test_strong_ejr_plus_skips_dummy():
    problem = make_tiny_problem()
    problem.fixObjective()
    assert "__dummy" in {v.name for v in problem.variables()}
    assert _strong_native(problem) == (0, 1)


def test_strong_ejr_plus_empty_objectives():
    # python divides B by 0 voters
    problem = MultiObjectiveLpProblem("empty", objectives=[])
    p1 = LpVariable("p1", cat="Binary")
    p1.setInitialValue(0)
    problem += 10 * p1 <= 20, "pb_constraint"
    with pytest.raises(ZeroDivisionError):
        get_metrics([Metric.STRONG_EJR_PLUS], problem)
    for native in (
        Metric.STRONG_EJR_PLUS_NATIVE,
        Metric.STRONG_EJR_PLUS_STRICT_NATIVE,
    ):
        with pytest.raises(ValueError, match="no objectives"):
            get_metrics([native], problem)


@pytest.mark.parametrize("seed", range(20))
def test_strong_ejr_plus_weighted_equals_expanded(seed):
    # weight 2w == 2w identical voters (same pay -> dropped together)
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
    assert (
        _strong_native(weighted)
        == _strong_native(expanded)
        == _strong_python(weighted)
    )


def _comparative_native(problem: MultiObjectiveLpProblem) -> dict:
    return comparative_ejr_plus_native(build_solved_instance(problem))


@pytest.mark.parametrize("weighted", [False, True])
@pytest.mark.parametrize(
    ("outcome", "expected"),
    [([2, 3, 5], (0, 0)), ([3, 1, 6], (93, 9))],
)
def test_comparative_ejr_plus_party_list(outcome, expected, weighted):
    # mirrors test_metrics (worked out there)
    problem = make_party_list_problem([20, 30, 50], 10, outcome, weighted)
    assert _comparative_native(problem) == dict(
        zip(COMPARATIVE_KEYS, expected, strict=True)
    )


@pytest.mark.parametrize("weighted", [False, True])
def test_comparative_ejr_plus_party_list_444(weighted):
    # mirrors test_metrics: 56; below = float tie ts .1 vs share .1 -> parity
    problem = make_party_list_problem([20, 30, 50], 10, [4, 2, 4], weighted)
    result = _comparative_native(problem)
    assert result["comparative_ejr_plus"] == 56
    assert result == comparative_ejr_plus(problem)


def test_comparative_ejr_plus_without_approvers():
    # mirrors test_metrics: sel p1 / unsel d w/o approver -> ts inf
    problem = make_strong_ejr_problem(
        [{"c": 1}], {"p1": 1, "c": 1, "d": 1}, {"p1"}, 1
    )
    assert _comparative_native(problem) == dict(
        zip(COMPARATIVE_KEYS, (1, 0), strict=True)
    )


@pytest.mark.parametrize(
    ("utilities", "expected"),
    [({"x": 3, "y": 1}, 2), ({"x": 1, "y": 3}, 1)],
)
def test_comparative_ejr_plus_tie_by_name(utilities, expected):
    # mirrors test_metrics: sel x, y ts tie (4) -> dropped by name
    problem = make_strong_ejr_problem(
        [utilities, {"c": 2}], {**utilities, "c": 2}, {"x", "y"}, 4
    )
    assert _comparative_native(problem)["comparative_ejr_plus"] == expected


def test_comparative_ejr_plus_objective_only_selected_raises():
    with pytest.raises(
        ValueError, match="^Selected variable p3 has no PB cost$"
    ):
        _comparative_native(make_objective_only_variable_problem())


def test_comparative_ejr_plus_empty_objectives():
    # python divides B by 0 voters
    problem = MultiObjectiveLpProblem("empty", objectives=[])
    p1 = LpVariable("p1", cat="Binary")
    p1.setInitialValue(0)
    problem += 10 * p1 <= 20, "pb_constraint"
    with pytest.raises(ZeroDivisionError):
        get_metrics([Metric.COMPARATIVE_EJR_PLUS], problem)
    with pytest.raises(ValueError, match="no objectives"):
        get_metrics([Metric.COMPARATIVE_EJR_PLUS_NATIVE], problem)


def test_comparative_ejr_plus_drop_rule_is_ge():
    # found by random search vs a python `>` mutant: with `>` voters paying
    # == ts drop a round later (same ts, other subtraction order) -> ts p1
    # 1.9999999999999993 < ts p2 2.0 -> 2 (exact: 2.0, not <)
    problem = make_strong_ejr_problem(
        [
            {"p0": 1, "p1": 2, "p3": 0.1},
            {"p0": 0.1, "p1": 0.3, "p2": 3, "p3": 3},
            {"p1": 0.7, "p3": 0.1},
            {"p1": 3, "p2": 3},
            {"p0": 1, "p2": 0.2, "p3": 3},
        ],
        {"p0": 5, "p1": 2, "p2": 4, "p3": 5},
        {"p0", "p2"},
        16,
    )
    expected = dict(zip(COMPARATIVE_KEYS, (1, 1), strict=True))
    assert comparative_ejr_plus(problem) == expected
    assert _comparative_native(problem) == expected


def test_comparative_ejr_plus_max_tie_first_in_voter_order():
    # found by random search vs a python mutant taking the last max: other
    # voter drops first -> ts p1 1.9999999999999982 (exact
    # 2.0000000000000013) flips p1 vs unselected p4's ts 2.0 -> 7
    problem = make_strong_ejr_problem(
        [
            {"p1": 0.1, "p2": 0.7, "p3": 3},
            {"p0": 0.3, "p1": 3, "p3": 1, "p4": 1, "p5": 0.7},
            {"p0": 1, "p5": 2},
            {"p0": 3, "p1": 0.3, "p2": 0.1, "p5": 0.7},
        ],
        {"p0": 3, "p1": 2, "p2": 2.4, "p3": 1, "p4": 0.4, "p5": 3},
        {"p0", "p1", "p5"},
        11.8,
    )
    expected = dict(zip(COMPARATIVE_KEYS, (8, 3), strict=True))
    assert comparative_ejr_plus(problem) == expected
    assert _comparative_native(problem) == expected


@pytest.mark.parametrize("seed", range(20))
def test_comparative_ejr_plus_weighted_equals_expanded(seed):
    # mirrors test_metrics weight_is_multiplicity: weight 2w == 2w exact
    # twins (equal pays -> max() tie path)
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
    assert (
        _comparative_native(weighted)
        == _comparative_native(expanded)
        == comparative_ejr_plus(weighted)
    )


def test_variable_without_value_is_rejected():
    # get_metrics rejects it upfront for python and native metrics alike
    # (same message as SolvedInstance). Direct calls stay unguarded: the
    # python fn counts such a voter as non-excluded (None == 0 is False),
    # the native handle refuses the whole problem.
    problem = make_tiny_problem()
    p3 = LpVariable("p3", cat="Binary")  # varValue None
    problem += 10 * p3 <= 20, "extra"

    message = r"^Variable p3 has no value \(varValue is None\)$"
    with pytest.raises(ValueError, match=message):
        build_solved_instance(problem)
    for metric in (Metric.EXCLUSION_RATIO, Metric.EXCLUSION_RATIO_NATIVE):
        with pytest.raises(ValueError, match=message):
            get_metrics([metric], problem)
    assert exclusion_ratio(problem) == {"exclusion_ratio": 0.0}


def test_value_guard_runs_before_handle_build(monkeypatch):
    def boom(problem):
        raise AssertionError("handle must not be built")

    monkeypatch.setattr(native_metrics, "build_solved_instance", boom)
    problem = make_tiny_problem()
    problem += 10 * LpVariable("p3", cat="Binary") <= 20, "extra"
    with pytest.raises(ValueError, match="^Variable p3 has no value"):
        get_metrics([Metric.EXCLUSION_RATIO_NATIVE], problem)


@pytest.mark.parametrize("native", list(NATIVE_STRATEGIES))
def test_negative_coefficient_rejected_for_native(native):
    # native handle itself accepts it (see parity on float_constant)
    with pytest.raises(
        ValueError,
        match=r"^Objective #0 \(unnamed\) has negative coefficient for p2$",
    ):
        get_metrics([native], make_float_constant_problem())


@pytest.mark.parametrize(
    "native", [Metric.EJR_PLUS_NATIVE, Metric.EJR_PLUS_STRICT_NATIVE]
)
def test_cost_utility_warns_once_for_native_ejr_family(native):
    with pytest.warns(RuntimeWarning, match="cost-scaled utilities") as rec:
        get_metrics([native, Metric.EJR_PLUS], make_tiny_problem())
    assert len(rec) == 1


@pytest.mark.parametrize("weight", [0, -1, float("nan"), float("inf")])
def test_invalid_weight_rejected(weight):
    problem = make_weighted_problem()
    problem.objectives_weights["b"] = weight

    with pytest.raises(ValueError, match="Objective b has invalid weight"):
        build_solved_instance(problem)
    for metric in (Metric.EXCLUSION_RATIO, Metric.EJR_PLUS):
        with pytest.raises(ValueError, match="Objective b has invalid"):
            get_metrics([metric], problem)


def test_unnamed_or_missing_weight_defaults_to_one():
    # weights keyed by name: unnamed objective / absent name -> 1
    problem = make_tiny_problem()  # unnamed objectives
    problem.objectives_weights["None"] = 5
    assert build_solved_instance(problem).total_weight == 2
    problem = make_weighted_problem()
    del problem.objectives_weights["a"]
    assert build_solved_instance(problem).total_weight == 2


# --- fail loudly ------------------------------------------------------


@pytest.mark.parametrize(
    "module", ["muoblpbindings", "muoblpbindings.metrics"]
)
def test_missing_bindings_raise_import_error(monkeypatch, module):
    _block_bindings(monkeypatch, module)
    problem = make_tiny_problem()

    with pytest.raises(ImportError):
        get_metrics([Metric.EXCLUSION_RATIO_NATIVE], problem)
    # python-only metrics are unaffected
    assert get_metrics(
        [Metric.EXCLUSION_RATIO, Metric.INSTANCE_SIZE, Metric.TOTAL_COST],
        problem,
    ) == {
        Metric.EXCLUSION_RATIO: {"exclusion_ratio": 0.0},
        Metric.INSTANCE_SIZE: {"size": 2},
        Metric.TOTAL_COST: {"total_cost": 100},
    }


# --- registry ---------------------------------------------------------


def test_registries_are_consistent():
    assert set(NATIVE_STRATEGIES) == set(PYTHON_COUNTERPART)
    for native, python in PYTHON_COUNTERPART.items():
        assert python not in NATIVE_STRATEGIES
        get_metric_strategy(python)  # python oracle: must not raise
        with pytest.raises(NotImplementedError):
            get_metric_strategy(native)  # native has no python strategy
    assert native_metrics.NATIVE_STRATEGIES is NATIVE_STRATEGIES
