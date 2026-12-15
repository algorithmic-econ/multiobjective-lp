import math
import warnings
from collections.abc import Callable
from typing import cast

from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from muoblpsolvers.election_solver import validate_pb_constraint
from pulp import LpAffineExpression, PulpSolverError

from muoblpanalyzers import native_metrics
from muoblpanalyzers.metric import Metric


# metrics assuming approval-like utilities (cost-scaled ones -> warning)
EJR_FAMILY: frozenset[Metric] = frozenset({
    Metric.EJR_PLUS,
    Metric.EJR_PLUS_NATIVE,
    Metric.EJR_PLUS_STRICT,
    Metric.EJR_PLUS_STRICT_NATIVE,
    Metric.EJR_PLUS_UP_TO_BEST,
    Metric.EJR_PLUS_UP_TO_BEST_NATIVE,
    Metric.EJR_PLUS_DEGREE,
    Metric.EJR_PLUS_DEGREE_NATIVE,
    Metric.STRONG_EJR_PLUS,
    Metric.STRONG_EJR_PLUS_NATIVE,
    Metric.STRONG_EJR_PLUS_STRICT,
    Metric.STRONG_EJR_PLUS_STRICT_NATIVE,
    Metric.COMPARATIVE_EJR_PLUS,
    Metric.COMPARATIVE_EJR_PLUS_NATIVE,
})

COST_UTILITY_WARNING = (
    "cost-scaled utilities detected (objective coefs are integer multiples"
    " of PB costs): EJR-family metrics assume approval-like utilities"
)


def get_metrics(
    metrics: list[Metric], problem: MultiObjectiveLpProblem
) -> dict[str, dict]:
    # input guards (direct metric fn calls stay unguarded)
    _require_values(problem)
    _require_nonnegative_utilities(problem)
    _warn_if_cost_utility(problem, metrics)
    # native handle built once per problem, only if a native metric is asked
    instance = (
        native_metrics.build_solved_instance(problem)
        if any(m in native_metrics.NATIVE_STRATEGIES for m in metrics)
        else None
    )
    results: dict[str, dict] = {}
    for metric in metrics:
        if instance is not None and metric in native_metrics.NATIVE_STRATEGIES:
            results[metric] = native_metrics.NATIVE_STRATEGIES[metric](
                instance
            )
        else:
            results[metric] = get_metric_strategy(metric)(problem)
    return results


def get_metric_strategy(
    metric: Metric,
) -> Callable[[MultiObjectiveLpProblem], dict]:
    # native metrics have no python strategy (see NATIVE_STRATEGIES)
    try:
        return PYTHON_STRATEGIES[metric]
    except KeyError:
        raise NotImplementedError("Metric not implemented") from None


def _require_values(problem: MultiObjectiveLpProblem) -> None:
    # SolvedInstance traversal order + message: variables() (name-sorted,
    # w/o pulp's `__dummy`), then objective-only vars in objectives order
    variables = [
        *(var for var in problem.variables() if var.name != "__dummy"),
        *(var for obj in problem.objectives for var in obj),
    ]
    for var in variables:
        if var.varValue is None:
            raise ValueError(
                f"Variable {var.name} has no value (varValue is None)"
            )


def _objective_label(objective: LpAffineExpression, index: int) -> str:
    if objective.name is None:
        return f"#{index} (unnamed)"
    return objective.name


def _require_nonnegative_utilities(problem: MultiObjectiveLpProblem) -> None:
    # coefs only; constants are not checked
    for index, obj in enumerate(problem.objectives):
        for var in sorted(obj, key=lambda v: v.name):
            if obj[var] < 0:
                raise ValueError(
                    f"Objective {_objective_label(obj, index)} has negative"
                    f" coefficient for {var.name}"
                )


def _is_cost_scaled(
    objective: LpAffineExpression, costs: dict[str, float]
) -> bool:
    # COST / COST_ORDINAL / COST_CUMULATIVE (experiments pabutools_to_molp):
    # coef = PB cost * k, k int >= 1 (rank weight / points). Zero coefs
    # ignored; >= 1 nonzero required; var w/o positive PB cost -> no.
    # rel_tol absorbs LP-file float rounding
    nonzero = [(var.name, coef) for var, coef in objective.items() if coef]
    if not nonzero:
        return False
    for name, coef in nonzero:
        cost = costs.get(name, 0)
        if cost <= 0:
            return False
        ratio = coef / cost
        k = round(ratio)
        if k < 1 or not math.isclose(ratio, k, rel_tol=1e-9):
            return False
    return True


def _warn_if_cost_utility(
    problem: MultiObjectiveLpProblem, metrics: list[Metric]
) -> None:
    # any cost-scaled objective -> one warning per call. Known false
    # positive: approval/ordinal/cumulative voter whose every coef is a
    # multiple of the cost (e.g. only cost-1 projects)
    if EJR_FAMILY.isdisjoint(metrics):
        return
    try:
        costs = _pb_costs(problem)
    except PulpSolverError:
        return  # no unique PB constraint: metrics raise their own error
    if any(_is_cost_scaled(obj, costs) for obj in problem.objectives):
        # stacklevel 3 -> caller of get_metrics
        warnings.warn(COST_UTILITY_WARNING, RuntimeWarning, stacklevel=3)


def _weight(
    problem: MultiObjectiveLpProblem, objective: LpAffineExpression
) -> float:
    # voter multiplicity (deduplicated identical voters); unnamed objective
    # or name missing from objectives_weights -> 1
    name = objective.name
    if name is None:
        return 1
    weight = problem.objectives_weights.get(name, 1)
    if not (math.isfinite(weight) and weight > 0):
        raise ValueError(
            f"Objective {name} has invalid weight {weight} (expected finite"
            " and > 0)"
        )
    return weight


def _voter_count(problem: MultiObjectiveLpProblem) -> float:
    # summed in objectives order (native mirrors it -> bit-identical)
    return sum(_weight(problem, obj) for obj in problem.objectives)


def _pb_costs(problem: MultiObjectiveLpProblem) -> dict[str, float]:
    return {
        candidate.name: cost
        for candidate, cost in validate_pb_constraint(problem).items()
    }


def _budget(problem: MultiObjectiveLpProblem) -> float:
    # PB rhs (= Σ district budgets); 0 not rejected here, caller decides
    return abs(validate_pb_constraint(problem).constant)


def _selected(problem: MultiObjectiveLpProblem) -> set[str]:
    # objective-only vars (in no constraint) are missing from variables()
    variables = [
        *problem.variables(),
        *(var for obj in problem.objectives for var in obj),
    ]
    return {var.name for var in variables if var.value() == 1}


def exclusion_ratio(problem: MultiObjectiveLpProblem) -> dict:
    zero_weight = sum(
        _weight(problem, obj) for obj in problem.objectives if obj.value() == 0
    )
    return {
        "exclusion_ratio": zero_weight / _voter_count(problem),
    }


def sum_objectives(problem: MultiObjectiveLpProblem) -> dict:
    # expects a solved problem: every variable has a value, so value() is
    # never None here
    return {
        "sum": sum(
            _weight(problem, obj) * cast(float, obj.value())
            for obj in problem.objectives
        ),
    }


def avg_satisfaction(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib avg_satisfaction; n = total weight (not pabulib's voters w/
    # >=1 positive utility)
    return {
        "avg_satisfaction": sum_objectives(problem)["sum"]
        / _voter_count(problem),
    }


def avg_score_satisfaction(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib avg_score_satisfaction: Σ_{p sel} Σ_v w·u_pv / cost_p / n.
    # Meaningful only for cost-based utilities (LP has no utility-mode info)
    costs = _pb_costs(problem)
    selected = _selected(problem)
    for name in sorted(selected):
        if name not in costs:
            raise ValueError(f"Selected variable {name} has no PB cost")
        if costs[name] == 0:
            raise ValueError(f"Selected variable {name} has PB cost 0")
    # PB-constraint order -> deterministic float summation
    score = {name: 0.0 for name in costs if name in selected}
    for voter in problem.objectives:
        weight = _weight(problem, voter)
        for var, utility in voter.items():
            if var.name in score:
                score[var.name] += weight * utility
    return {
        "avg_score_satisfaction": sum(
            score[name] / costs[name] for name in score
        )
        / _voter_count(problem),
    }


def avg_cumulative_satisfaction(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib avg_cumulative_satisfaction: w-weighted mean of each voter's
    # share of max achievable utility (sum of coefs), over ALL objectives
    # (pabulib reads only the last district's profile). Constant ignored
    # (not a project utility). Sum of coefs 0 (empty objective) -> 0, its
    # weight stays in n
    total = 0.0
    for obj in problem.objectives:
        weight = _weight(problem, obj)
        max_utility = sum(obj.values())
        if max_utility == 0:
            continue
        gained = sum(
            coef * cast(float, var.value()) for var, coef in obj.items()
        )
        total += weight * (gained / max_utility)
    return {"avg_cumulative_satisfaction": total / _voter_count(problem)}


def avg_cumulative_score_satisfaction(
    problem: MultiObjectiveLpProblem,
) -> dict:
    # pabulib avg_cumulative_score_satisfaction: w-weighted mean of each
    # voter's share Σ_{p sel} u/cost / Σ_{p in obj} u/cost (pabulib's
    # Σ u/(tot·cost) is the same). Meaningful only for cost-based utilities
    # (LP has no utility-mode info). Over ALL objectives (pabulib reads only
    # the last district's profile). Constant ignored; share sum 0 (empty
    # objective) -> 0, its weight stays in n
    costs = _pb_costs(problem)
    # denominator needs the cost of every objective var, selected or not
    names = {var.name for obj in problem.objectives for var in obj}
    for name in sorted(names):
        if name not in costs:
            raise ValueError(f"Variable {name} has no PB cost")
        if costs[name] == 0:
            raise ValueError(f"Variable {name} has PB cost 0")
    selected = _selected(problem)
    total = 0.0
    for obj in problem.objectives:
        weight = _weight(problem, obj)
        scores = {
            var.name: coef / costs[var.name] for var, coef in obj.items()
        }
        max_score = sum(scores.values())
        if max_score == 0:
            continue
        gained = sum(
            score for name, score in scores.items() if name in selected
        )
        total += weight * (gained / max_score)
    return {"avg_cumulative_score_satisfaction": total / _voter_count(problem)}


def avg_cost(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib avg_cost: Σ_{p sel} cost_p / #sel; no selection -> 0.0.
    # Voter weights irrelevant (mean over projects); cost 0 allowed
    costs = _pb_costs(problem)
    selected = _selected(problem)
    for name in sorted(selected):
        if name not in costs:
            raise ValueError(f"Selected variable {name} has no PB cost")
    if not selected:
        return {"avg_cost": 0.0}
    # PB-constraint order -> deterministic float summation
    return {
        "avg_cost": sum(
            cost for name, cost in costs.items() if name in selected
        )
        / len(selected),
    }


def budget_exhaustion(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib budget_exhaustion: Σ_{p sel} cost_p / B. Voter weights
    # irrelevant; cost 0 allowed
    costs = _pb_costs(problem)
    selected = _selected(problem)
    for name in sorted(selected):
        if name not in costs:
            raise ValueError(f"Selected variable {name} has no PB cost")
    budget = _budget(problem)
    if budget == 0:
        raise ValueError("PB constraint has budget 0")
    # PB-constraint order -> deterministic float summation
    return {
        "budget_exhaustion": sum(
            cost for name, cost in costs.items() if name in selected
        )
        / budget,
    }


def total_cost(problem: MultiObjectiveLpProblem) -> dict:
    costs = _pb_costs(problem)
    selected = [v for v in problem.variables() if v.value() == 1.0]
    return {
        "total_cost": sum(costs[c.name] for c in selected),
    }


def invalid_constraints(problem: MultiObjectiveLpProblem) -> dict:
    total_budget_constraint = validate_pb_constraint(problem)
    return {
        "pb_constraint": total_budget_constraint.valid(),
        "invalid_count": sum(
            1 if not c.valid() else 0 for c in problem.constraints.values()
        ),
    }


def instance_size(problem: MultiObjectiveLpProblem) -> dict:
    return {"size": len(problem.variables())}


def _ejr_plus_failures(
    problem: MultiObjectiveLpProblem,
    up_to_one: bool,
    satisfaction: list[float] | None = None,
) -> list[str]:
    # pabulib ejr_plus_violations: unselected p fails if some coalition of
    # its approvers (k lowest-satisfied, k = Σ w) has sat < k/n·B (- cost_p
    # if up_to_one). `satisfaction` aligned w/ problem.objectives (default
    # obj.value()). Objective-only vars ignored (as native). Costs from the
    # PB constraint only (other constraints may use other coefs)
    costs = _pb_costs(problem) if up_to_one else {}
    budget = _budget(problem)
    if satisfaction is None:
        satisfaction = [cast(float, obj.value()) for obj in problem.objectives]
    # (voter, satisfaction, weight); weight w == w identical voters
    voter_satisfaction = sorted(
        [
            (voter, sat, _weight(problem, voter))
            for voter, sat in zip(
                problem.objectives, satisfaction, strict=True
            )
        ],
        key=lambda v_sat_w: v_sat_w[1],
    )
    voter_count = _voter_count(problem)
    failures = []

    for project in problem.variables():
        if project.name == "__dummy" or project.value() == 1:
            continue
        cost = costs[project.name] if up_to_one else 0
        coalition_size = 0
        for voter, sat, weight in voter_satisfaction:
            # if voter approved of project
            if project in voter:
                # w identical voters share satisfaction: checking only the
                # largest coalition (strictest threshold) is equivalent
                coalition_size += weight
                ejr_satisfied = (
                    sat >= (coalition_size / voter_count) * budget - cost
                )
                if not ejr_satisfied:
                    failures.append(project.name)
                    break

    return failures


def ejr_plus(problem: MultiObjectiveLpProblem) -> dict:
    # EJR+ up to one project
    return {"ejr_plus": len(_ejr_plus_failures(problem, up_to_one=True))}


def ejr_plus_strict(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib ejr_plus_violations(up_to_one=False): no "- cost_p"
    return {
        "ejr_plus_strict": len(_ejr_plus_failures(problem, up_to_one=False))
    }


def ejr_plus_up_to_best(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib ejr_plus_violations_up_to_best: sat_v + max util of an
    # unselected approved var (floored at 0 = pabulib init), then strict
    # EJR+. Unselected objective-only vars count in the max, but are not
    # checked as projects (as 07); objective-only vars in max util:
    # user-confirmed (B7)
    selected = _selected(problem)
    satisfaction = [
        cast(float, obj.value())
        + max([0.0, *(c for v, c in obj.items() if v.name not in selected)])
        for obj in problem.objectives
    ]
    failures = _ejr_plus_failures(
        problem, up_to_one=False, satisfaction=satisfaction
    )
    return {"ejr_plus_up_to_best": len(failures)}


def ejr_plus_degree(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib ejr_plus_degree: min over unselected p and prefixes of its
    # approvers (sorted by sat asc, k = Σ w) of (sat + cost_p) / (k/n·B);
    # >= 1 -> EJR+ up to one holds. Every prefix (no break). Evaluated at
    # each voter's block end == w expanded voters (degree decreasing in k
    # for sat + cost_p >= 0). No unselected approved candidate -> None.
    # Objective-only vars ignored (as `_ejr_plus_failures`); cost 0 ok
    budget = _budget(problem)
    if budget == 0:
        raise ValueError("PB constraint has budget 0")
    costs = _pb_costs(problem)
    candidates = [
        var
        for var in problem.variables()
        if var.name != "__dummy" and var.value() != 1
    ]
    for name in sorted(var.name for var in candidates):
        if name not in costs:
            raise ValueError(f"Variable {name} has no PB cost")
    voter_satisfaction = sorted(
        [
            (voter, cast(float, voter.value()), _weight(problem, voter))
            for voter in problem.objectives
        ],
        key=lambda v_sat_w: v_sat_w[1],
    )
    voter_count = _voter_count(problem)
    lowest: float | None = None
    for candidate in candidates:
        cost = costs[candidate.name]
        coalition_size = 0.0
        for voter, sat, weight in voter_satisfaction:
            if candidate in voter:
                coalition_size += weight
                degree = (sat + cost) / (
                    (coalition_size / voter_count) * budget
                )
                if lowest is None or degree < lowest:
                    lowest = degree
    return {"ejr_plus_degree": lowest}


def power_inequality(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib power_inequality w/ approval term (pabulib's u·cost = cost²
    # under Cost_Sat): power_v = Σ_{p sel, p in v} cost_p / A_p, A_p = Σ w
    # of objectives containing p (key presence, as EJR+). Result = w-weighted
    # mean over ALL objectives of (power_v / m - 1)², m = w-weighted mean
    # power; m 0 -> 0.0. Selected var w/o approver ignored; cost 0 ok
    costs = _pb_costs(problem)
    selected = _selected(problem)
    for name in sorted(selected):
        if name not in costs:
            raise ValueError(f"Selected variable {name} has no PB cost")
    weights = [_weight(problem, obj) for obj in problem.objectives]
    approvers: dict[str, float] = {}
    for obj, weight in zip(problem.objectives, weights, strict=True):
        for var in obj:
            if var.name in selected:
                approvers[var.name] = approvers.get(var.name, 0.0) + weight
    powers = [
        sum(
            costs[var.name] / approvers[var.name]
            for var in obj
            if var.name in selected
        )
        for obj in problem.objectives
    ]
    voter_count = _voter_count(problem)
    mean = (
        sum(w * power for w, power in zip(weights, powers, strict=True))
        / voter_count
    )
    if mean == 0:
        return {"power_inequality": 0.0}
    return {
        "power_inequality": sum(
            w * (power / mean - 1) ** 2
            for w, power in zip(weights, powers, strict=True)
        )
        / voter_count,
    }


def _strong_ejr_plus_violated(
    voters: list[tuple[float, dict[str, float]]],
    costs: dict[str, float],
    extended: set[str],
    candidate: str,
    threshold: float,
    up_to_one: bool,
) -> bool:
    # pabulib strong_ejr_plus_violation. Voters pay for x in W ∪ {c} in
    # proportion to utility among active voters, at price per utility
    # capped by c's; voters paying > B/n drop out (raising prices for the
    # rest). Some active approvers of c left and nobody drops -> violated.
    # c's own share in the pay only if up_to_one (verbatim pabulib). Weight
    # w == w identical voters (same pay -> dropped together). u == 0 terms
    # skipped; price of x w/ no utility left -> c's (never div-by-0)
    utilities = [
        (weight, [(x, u) for x, u in util.items() if x in extended and u])
        for weight, util in voters
    ]
    sat_map = dict.fromkeys(extended, 0.0)
    for weight, items in utilities:
        for x, u in items:
            sat_map[x] += weight * u
    active = set(range(len(utilities)))
    while active and sat_map[candidate] > 0:
        candidate_price = costs[candidate] / sat_map[candidate]
        prices = {
            x: min(costs[x] / sat, candidate_price)
            if sat > 0
            else candidate_price
            for x, sat in sat_map.items()
        }
        to_remove = [
            i
            for i in sorted(active)
            if sum(
                u * prices[x]
                for x, u in utilities[i][1]
                if x != candidate or up_to_one
            )
            > threshold
        ]
        if not to_remove:
            return True
        for i in to_remove:
            active.remove(i)
            weight, items = utilities[i]
            for x, u in items:
                sat_map[x] -= weight * u
    return False


def _strong_ejr_plus_failures(
    problem: MultiObjectiveLpProblem, up_to_one: bool
) -> list[str]:
    # pabulib strong_ejr_plus_violations: unselected p fails if
    # `_strong_ejr_plus_violated`. threshold = B / Σ w. Candidates as
    # `_ejr_plus_failures` (objective-only vars not checked); selected var
    # w/o PB cost -> ValueError; cost 0 and budget 0 ok
    costs = _pb_costs(problem)
    selected = _selected(problem)
    for name in sorted(selected):
        if name not in costs:
            raise ValueError(f"Selected variable {name} has no PB cost")
    candidates = [
        var.name
        for var in problem.variables()
        if var.name != "__dummy" and var.value() != 1
    ]
    # unreachable (validate_pb_constraint covers variables()), defensive
    for name in sorted(candidates):
        if name not in costs:
            raise ValueError(f"Variable {name} has no PB cost")
    threshold = _budget(problem) / _voter_count(problem)
    voters = [
        (_weight(problem, obj), {var.name: coef for var, coef in obj.items()})
        for obj in problem.objectives
    ]
    return [
        candidate
        for candidate in candidates
        if _strong_ejr_plus_violated(
            voters,
            costs,
            selected | {candidate},
            candidate,
            threshold,
            up_to_one,
        )
    ]


def strong_ejr_plus(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib strong_ejr_plus_violations(up_to_one=True)
    return {
        "strong_ejr_plus": len(
            _strong_ejr_plus_failures(problem, up_to_one=True)
        )
    }


def strong_ejr_plus_strict(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib strong_ejr_plus_violations(up_to_one=False): c's own share
    # not in the pay
    return {
        "strong_ejr_plus_strict": len(
            _strong_ejr_plus_failures(problem, up_to_one=False)
        )
    }


def _ejr_timestamp(
    voters: list[tuple[float, dict[str, float]]],
    costs: dict[str, float],
    extended: set[str],
    candidate: str,
) -> float:
    # pabulib compute_ejr_timestamp(include_cand=True): per-voter pay at
    # which c's approvers buy c. Voters pay u_x * q_x for x in W ∪ {c}, q_x
    # = min(cost_x / Σ_{active} w·u_x, c's). Rounds (= pabulib): drop all
    # voters paying >= ts; none -> ts = max pay, drop that voter; until no
    # approver of c is left. Weight w == w identical voters (same pay,
    # dropped together; prices only rise -> same fixpoints). Only voters
    # w/ a changed q_x repriced (a lazy heap bloated w/ stale entries: 10^8
    # pushes on waw 2023). u <= 0 terms skipped (pabulib sat > 0); c w/o
    # approver -> inf
    utilities = [
        (weight, [(x, u) for x, u in util.items() if x in extended and u > 0])
        for weight, util in voters
    ]
    utilities = [(weight, items) for weight, items in utilities if items]
    sat = dict.fromkeys(extended, 0.0)
    approvers: dict[str, list[int]] = {x: [] for x in extended}
    for i, (weight, items) in enumerate(utilities):
        for x, u in items:
            sat[x] += weight * u
            approvers[x].append(i)
    left = {x: len(voters_x) for x, voters_x in approvers.items()}
    if not left[candidate]:
        return math.inf

    def prices() -> dict[str, float]:
        candidate_price = costs[candidate] / sat[candidate]
        return {
            x: min(costs[x] / s, candidate_price) if s > 0 else candidate_price
            for x, s in sat.items()
        }

    def pay(i: int) -> float:
        return sum(u * price[x] for x, u in utilities[i][1])

    price = prices()
    pays = [pay(i) for i in range(len(utilities))]
    # set of 0..n-1 iterates ascending (hash(i) = i, removals keep slot
    # order) -> `out` and max() tie-break in index order; the native twin
    # scans ascending (out order = sat subtraction order: float-exact)
    active = set(range(len(utilities)))
    timestamp = math.inf
    while left[candidate]:
        out = [i for i in active if pays[i] >= timestamp]
        if not out:
            top = max(active, key=pays.__getitem__)
            timestamp = pays[top]
            out = [top]
        for i in out:
            active.remove(i)
            weight, items = utilities[i]
            for x, u in items:
                left[x] -= 1
                # exact 0 once nobody approves x (no float residue)
                sat[x] = sat[x] - weight * u if left[x] else 0.0
        if not left[candidate]:
            break
        old, price = price, prices()
        changed = [x for x in extended if price[x] != old[x]]
        if len(changed) == len(extended):
            affected = active
        else:
            affected = {j for x in changed for j in approvers[x]} & active
        for j in affected:
            pays[j] = pay(j)
    return timestamp


def comparative_ejr_plus(problem: MultiObjectiveLpProblem) -> dict:
    # pabulib comparative_ejr_plus_violations. ts = `_ejr_timestamp` (W for
    # selected, W ∪ {c} for unselected c). Per unsel c2, drop sel c1 by
    # desc ts (tie: name, = pabulib Project order): count c1 if c2 then
    # fits in B and ts[c2] < ts[c1]. ts_below_share: unsel c2 w/ ts <
    # B / Σ w (pabulib `strong_ejr_failures_up_to_one`, renamed: not
    # metric-11's strong EJR+). Candidates as `_strong_ejr_plus_failures`
    costs = _pb_costs(problem)
    selected = _selected(problem)
    for name in sorted(selected):
        if name not in costs:
            raise ValueError(f"Selected variable {name} has no PB cost")
    candidates = [
        var.name
        for var in problem.variables()
        if var.name != "__dummy" and var.value() != 1
    ]
    # unreachable (validate_pb_constraint covers variables()), defensive
    for name in sorted(candidates):
        if name not in costs:
            raise ValueError(f"Variable {name} has no PB cost")
    budget = _budget(problem)
    share = budget / _voter_count(problem)
    voters = [
        (_weight(problem, obj), {var.name: coef for var, coef in obj.items()})
        for obj in problem.objectives
    ]
    timestamps = {
        name: _ejr_timestamp(voters, costs, selected, name)
        for name in selected
    }
    by_timestamp = sorted(selected, key=lambda name: (-timestamps[name], name))
    selected_cost = sum(costs[name] for name in by_timestamp)
    failures = 0
    below_share = 0
    for candidate in candidates:
        timestamp = _ejr_timestamp(
            voters, costs, selected | {candidate}, candidate
        )
        total = selected_cost
        for name in by_timestamp:
            total -= costs[name]
            if (
                total + costs[candidate] <= budget
                and timestamp < timestamps[name]
            ):
                failures += 1
        if timestamp < share:
            below_share += 1
    return {
        "comparative_ejr_plus": failures,
        "comparative_ejr_plus_ts_below_share": below_share,
    }


PYTHON_STRATEGIES: dict[Metric, Callable[[MultiObjectiveLpProblem], dict]] = {
    Metric.EXCLUSION_RATIO: exclusion_ratio,
    Metric.SUM_OBJECTIVES: sum_objectives,
    Metric.EJR_PLUS: ejr_plus,
    Metric.CONSTRAINTS: invalid_constraints,
    Metric.INSTANCE_SIZE: instance_size,
    Metric.TOTAL_COST: total_cost,
    Metric.AVG_SATISFACTION: avg_satisfaction,
    Metric.AVG_SCORE_SATISFACTION: avg_score_satisfaction,
    Metric.AVG_CUMULATIVE_SATISFACTION: avg_cumulative_satisfaction,
    Metric.AVG_CUMULATIVE_SCORE_SATISFACTION: (
        avg_cumulative_score_satisfaction
    ),
    Metric.AVG_COST: avg_cost,
    Metric.BUDGET_EXHAUSTION: budget_exhaustion,
    Metric.EJR_PLUS_STRICT: ejr_plus_strict,
    Metric.EJR_PLUS_UP_TO_BEST: ejr_plus_up_to_best,
    Metric.EJR_PLUS_DEGREE: ejr_plus_degree,
    Metric.POWER_INEQUALITY: power_inequality,
    Metric.STRONG_EJR_PLUS: strong_ejr_plus,
    Metric.STRONG_EJR_PLUS_STRICT: strong_ejr_plus_strict,
    Metric.COMPARATIVE_EJR_PLUS: comparative_ejr_plus,
}
