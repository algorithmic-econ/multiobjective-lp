import pytest
from pabutools.election import Profile

from helpers.runners.model import ConstraintConfig, Utility
from helpers.transformers.pabutools_to_molp import (
    pabutools_to_multi_objective_lp,
)

from .fixtures.pabutools_factories import (
    make_approval_profile,
    make_instance,
    make_project,
)


def test_variable_count(single_district_setup):
    instances, profiles, _, _ = single_district_setup

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, [], Utility.APPROVAL
    )

    assert len(problem.variables()) == 3


def test_objective_count(single_district_setup):
    instances, profiles, _, _ = single_district_setup

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, [], Utility.APPROVAL
    )

    # 2 voters → 2 objectives
    assert len(problem.objectives) == 2


def test_baseline_constraint_present(single_district_setup):
    instances, profiles, _, _ = single_district_setup

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, [], Utility.APPROVAL
    )

    constraint_names = list(problem.constraints.keys())
    budget_constraints = [n for n in constraint_names if "total_budget" in n]
    assert len(budget_constraints) == 1


def test_additional_constraints_from_config(single_district_setup):
    instances, profiles, _, _ = single_district_setup
    configs = [
        ConstraintConfig(
            key="CATEGORY",
            value="edu",
            bound="UPPER",
            budget_ratio=0.5,
        )
    ]

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, configs, Utility.APPROVAL
    )

    constraint_names = list(problem.constraints.keys())
    # 1 baseline + 1 additional
    assert len(constraint_names) == 2


def test_objective_weights_are_integers(single_district_setup):
    # MES bindings require integer utilities (long long); float weights
    # (e.g. 1.0) propagate into total_utilities and fail pybind casting
    instances, profiles, _, _ = single_district_setup

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, [], Utility.APPROVAL
    )

    weights = problem.objectives_weights
    assert len(weights) == 2
    assert all(isinstance(w, int) for w in weights.values())


def test_multi_district_constraints(multi_district_setup):
    instances, profiles, _, _ = multi_district_setup

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, [], Utility.APPROVAL
    )

    constraint_names = list(problem.constraints.keys())
    # 2 per-district + 1 total = 3
    assert len(constraint_names) == 3


def test_district_upper_config_colliding_with_baseline_raises(
    multi_district_setup,
):
    # multi-district baseline already caps each district at its budget
    instances, profiles, _, _ = multi_district_setup
    configs = [
        ConstraintConfig(
            key="DISTRICT", value="d1", bound="UPPER", budget_ratio=0.5
        )
    ]

    with pytest.raises(ValueError, match="'C_ub_d1' duplicates a baseline"):
        pabutools_to_multi_objective_lp(
            instances, profiles, configs, Utility.APPROVAL
        )


def test_district_lower_config_does_not_collide(multi_district_setup):
    instances, profiles, _, _ = multi_district_setup
    configs = [
        ConstraintConfig(
            key="DISTRICT", value="d1", bound="LOWER", budget_ratio=0.1
        )
    ]

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, configs, Utility.APPROVAL
    )

    # 2 per-district + 1 total + 1 lower bound
    assert len(problem.constraints) == 4


def test_single_district_upper_config_covering_all_projects_raises(
    single_district_setup,
):
    # single-district baseline = total_budget only (all projects <= B)
    instances, profiles, _, _ = single_district_setup
    configs = [
        ConstraintConfig(
            key="DISTRICT", value="d1", bound="UPPER", budget_ratio=0.5
        )
    ]

    with pytest.raises(
        ValueError, match="constraint 'C_ub_d1' covers all projects"
    ):
        pabutools_to_multi_objective_lp(
            instances, profiles, configs, Utility.APPROVAL
        )


def test_category_upper_config_covering_all_projects_raises():
    p1 = make_project("p1", 100, {"edu"})
    p2 = make_project("p2", 200, {"edu", "env"})
    by_name = {p.name: p for p in [p1, p2]}
    instances = {"d1": make_instance([p1, p2], 300)}
    profiles: dict[str, Profile] = {
        "d1": make_approval_profile({"v1": ["p1", "p2"]}, by_name)
    }
    configs = [
        ConstraintConfig(
            key="CATEGORY", value="edu", bound="UPPER", budget_ratio=0.5
        )
    ]

    with pytest.raises(
        ValueError, match="constraint 'C_ub_edu' covers all projects"
    ):
        pabutools_to_multi_objective_lp(
            instances, profiles, configs, Utility.APPROVAL
        )


def test_single_district_lower_config_covering_all_projects_ok(
    single_district_setup,
):
    instances, profiles, _, _ = single_district_setup
    configs = [
        ConstraintConfig(
            key="DISTRICT", value="d1", bound="LOWER", budget_ratio=0.1
        )
    ]

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, configs, Utility.APPROVAL
    )

    # total_budget + lower bound
    assert set(problem.constraints) == {"C_ub_total_budget", "C_lb_d1"}


def test_single_district_partial_category_upper_ok(single_district_setup):
    # edu = p1, p3 (not p2)
    instances, profiles, _, _ = single_district_setup
    configs = [
        ConstraintConfig(
            key="CATEGORY", value="edu", bound="UPPER", budget_ratio=0.5
        )
    ]

    problem = pabutools_to_multi_objective_lp(
        instances, profiles, configs, Utility.APPROVAL
    )

    assert set(problem.constraints) == {"C_ub_total_budget", "C_ub_edu"}
