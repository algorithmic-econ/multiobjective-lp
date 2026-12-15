import random
from collections.abc import Mapping, Sequence

from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import LpAffineExpression, LpVariable, lpSum


def make_tiny_problem() -> MultiObjectiveLpProblem:
    """2 candidates: p1 ($100, selected), p2 ($200, not selected).
    2 voters: v1 approves p1, v2 approves both."""
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(0)

    v1 = LpAffineExpression({p1: 100})
    v2 = LpAffineExpression({p1: 100, p2: 200})

    problem = MultiObjectiveLpProblem(
        "tiny", objectives=[v1, v2], objectives_weights={}
    )
    # PB constraint: covers all candidates, sense <=
    problem += 100 * p1 + 200 * p2 <= 250, "pb_constraint"
    return problem


def make_non_pb_coef_problem() -> MultiObjectiveLpProblem:
    """tiny (named voters) + non-PB constraint `5*p2 <= 5` added after the
    PB constraint: p2 cost must come from PB (200), not the last
    constraint (5). Roundtrip-safe.

    exclusion 0; EJR+ up_to_one: v2 100 >= 1/2*250 - 200 -> 0 (last-wins
    bug: 100 >= 125 - 5 -> 1); strict: 100 >= 125? no -> 1.
    """
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(0)

    v1 = LpAffineExpression({p1: 100}, name="v1")
    v2 = LpAffineExpression({p1: 100, p2: 200}, name="v2")

    problem = MultiObjectiveLpProblem(
        "non_pb_coef", objectives=[v1, v2], objectives_weights={}
    )
    problem += 100 * p1 + 200 * p2 <= 250, "pb_constraint"
    problem += 5 * p2 <= 5, "p2_cap"
    return problem


def make_ejr_violation_problem() -> MultiObjectiveLpProblem:
    """4 voters, budget 250. p1 ($100, selected), p2 ($10, NOT selected).

    v1/v2 approve only p1 (satisfaction 100 each); v3/v4 approve only p2
    (satisfaction 0 each, since p2 is unselected). p2 is cheap and has a
    2-voter support group that got nothing -> EJR+ violation.
    """
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(0)

    v1 = LpAffineExpression({p1: 100})
    v2 = LpAffineExpression({p1: 100})
    v3 = LpAffineExpression({p2: 10})
    v4 = LpAffineExpression({p2: 10})

    problem = MultiObjectiveLpProblem(
        "ejr_violation", objectives=[v1, v2, v3, v4], objectives_weights={}
    )
    problem += 100 * p1 + 10 * p2 <= 250, "pb_constraint"
    return problem


def make_all_excluded_problem() -> MultiObjectiveLpProblem:
    """Nothing selected -> every voter's objective is 0 (ratio 1.0)."""
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(0)
    p2.setInitialValue(0)

    v1 = LpAffineExpression({p1: 100})
    v2 = LpAffineExpression({p1: 100, p2: 200})
    v3 = LpAffineExpression({p2: 200})

    problem = MultiObjectiveLpProblem(
        "all_excluded", objectives=[v1, v2, v3], objectives_weights={}
    )
    problem += 100 * p1 + 200 * p2 <= 250, "pb_constraint"
    return problem


def make_none_excluded_problem() -> MultiObjectiveLpProblem:
    """p1, p2 selected, p3 not; every voter approves a selected candidate
    (ratio 0.0)."""
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p3 = LpVariable("p3", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(1)
    p3.setInitialValue(0)

    v1 = LpAffineExpression({p1: 10})
    v2 = LpAffineExpression({p2: 20, p3: 30})
    v3 = LpAffineExpression({p1: 10, p2: 20, p3: 30})

    problem = MultiObjectiveLpProblem(
        "none_excluded", objectives=[v1, v2, v3], objectives_weights={}
    )
    problem += 10 * p1 + 20 * p2 + 30 * p3 <= 100, "pb_constraint"
    return problem


def make_objective_only_variable_problem() -> MultiObjectiveLpProblem:
    """p3 (selected), p4 (not selected) appear in objectives only, in no
    constraint -> `problem.variables()` lists just p1, p2.

    v1 = 10 (p1 sel), v2 = 0 (p2 unsel), v3 = 7 (p3 sel, objective-only),
    v4 = 0 (p4 unsel, objective-only) -> ratio 0.5. Ignoring p3 would give
    0.75.
    """
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p3 = LpVariable("p3", cat="Binary")
    p4 = LpVariable("p4", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(0)
    p3.setInitialValue(1)
    p4.setInitialValue(0)

    v1 = LpAffineExpression({p1: 10})
    v2 = LpAffineExpression({p2: 20})
    v3 = LpAffineExpression({p3: 7})
    v4 = LpAffineExpression({p4: 9})

    problem = MultiObjectiveLpProblem(
        "objective_only", objectives=[v1, v2, v3, v4], objectives_weights={}
    )
    problem += 10 * p1 + 20 * p2 <= 25, "pb_constraint"
    return problem


def make_multi_constraint_problem() -> MultiObjectiveLpProblem:
    """5 candidates, 4 constraints: total budget + district caps (<=) +
    one lower-bound (>=). p1, p3 selected; positive int coefficients and
    non-empty named objectives (survives the LP roundtrip).

    v1 = 10, v2 = 0 (p2), v3 = 5 (p3), v4 = 0 (p4), v5 = 1 (p1),
    v6 = 0 (p5) -> 3 of 6 excluded -> 0.5.
    """
    p = {i: LpVariable(f"p{i}", cat="Binary") for i in range(1, 6)}
    for i, var in p.items():
        var.setInitialValue(1 if i in (1, 3) else 0)

    objectives = [
        LpAffineExpression({p[1]: 10}, name="v1"),
        LpAffineExpression({p[2]: 10}, name="v2"),
        LpAffineExpression({p[3]: 5, p[4]: 5}, name="v3"),
        LpAffineExpression({p[4]: 8}, name="v4"),
        LpAffineExpression({p[1]: 1, p[5]: 2}, name="v5"),
        LpAffineExpression({p[5]: 4}, name="v6"),
    ]
    problem = MultiObjectiveLpProblem(
        "multi_constraint", objectives=objectives, objectives_weights={}
    )
    problem += (
        10 * p[1] + 20 * p[2] + 30 * p[3] + 40 * p[4] + 50 * p[5] <= 100,
        "total_budget",
    )
    problem += 10 * p[1] + 20 * p[2] <= 25, "district_a"
    problem += 30 * p[3] + 40 * p[4] + 50 * p[5] <= 80, "district_b"
    problem += 30 * p[3] + 40 * p[4] >= 20, "district_b_min"
    return problem


def make_weighted_objectives_problem() -> MultiObjectiveLpProblem:
    """Named objectives with float `objectives_weights` != 1 (as after
    deduplicate_objectives, but fractional). Total weight 3 + 2.5 + 0.5 = 6.

    T_v1 = 100, T_v2 = 0, T_v3 = 100 (p1 selected) -> excluded weight 2.5
    -> 2.5 / 6. Sum = 3 * 100 + 2.5 * 0 + 0.5 * 100 = 350.
    EJR+ p2 (cost 200, B 250): T_v2 (sat 0) k=2.5: 2.5/6 * 250 - 200 < 0;
    T_v3 (sat 100) k=3: 3/6 * 250 - 200 < 0 -> 0 failures.
    """
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(0)

    objectives = [
        LpAffineExpression({p1: 100}, name="T_v1"),
        LpAffineExpression({p2: 200}, name="T_v2"),
        LpAffineExpression({p1: 100, p2: 200}, name="T_v3"),
    ]
    problem = MultiObjectiveLpProblem(
        "weighted",
        objectives=objectives,
        objectives_weights={"T_v1": 3, "T_v2": 2.5, "T_v3": 0.5},
    )
    problem += 100 * p1 + 200 * p2 <= 250, "pb_constraint"
    return problem


def make_weighted_problem() -> MultiObjectiveLpProblem:
    """p1 ($100, selected), p2 ($100, not selected), budget 250.
    a = {p1: 100} weight 3, b = {p2: 100} weight 1 -> 4 voters.

    exclusion: b (w 1) of 4 -> 0.25 (ignoring weights: 0.5).
    sum: 3 * 100 + 0 = 300 (ignoring weights: 100).
    EJR+ p2, b (sat 0) k=1: 1/4 * 250 - 100 = -37.5 <= 0 -> 0 failures
    (ignoring weights: 1/2 * 250 - 100 = 25 > 0 -> 1 failure).
    Same metrics as `make_weighted_problem_expanded`.
    """
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(0)

    objectives = [
        LpAffineExpression({p1: 100}, name="a"),
        LpAffineExpression({p2: 100}, name="b"),
    ]
    problem = MultiObjectiveLpProblem(
        "weighted_dedup",
        objectives=objectives,
        objectives_weights={"a": 3, "b": 1},
    )
    problem += 100 * p1 + 100 * p2 <= 250, "pb_constraint"
    return problem


def make_weighted_problem_expanded() -> MultiObjectiveLpProblem:
    """`make_weighted_problem` with weight-3 voter `a` copied 3 times and
    no weights -> identical metrics (0.25, 300, 0)."""
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p1.setInitialValue(1)
    p2.setInitialValue(0)

    objectives = [
        LpAffineExpression({p1: 100}, name="a1"),
        LpAffineExpression({p1: 100}, name="a2"),
        LpAffineExpression({p1: 100}, name="a3"),
        LpAffineExpression({p2: 100}, name="b"),
    ]
    problem = MultiObjectiveLpProblem(
        "weighted_expanded", objectives=objectives, objectives_weights={}
    )
    problem += 100 * p1 + 100 * p2 <= 250, "pb_constraint"
    return problem


def make_float_constant_problem() -> MultiObjectiveLpProblem:
    """Float coefficients + constants; all of p1, p2, p3 selected.

    a: 1.5 - 1.5 = 0 exactly -> excluded
    b: 2.5 + 0.5 = 3.0 -> kept
    c: constant-only 3.0 -> kept
    d: constant-only 0 -> excluded
    e: 0.1 + 0.2 - 0.3 = 5.55e-17 (float rounding, NOT 0) -> kept
    -> 2 of 5 excluded -> 0.4.
    """
    p1 = LpVariable("p1", cat="Binary")
    p2 = LpVariable("p2", cat="Binary")
    p3 = LpVariable("p3", cat="Binary")
    for var in (p1, p2, p3):
        var.setInitialValue(1)

    objectives = [
        LpAffineExpression({p1: 1.5, p2: -1.5}),
        LpAffineExpression({p1: 0.5}, constant=2.5),
        LpAffineExpression(constant=3.0),
        LpAffineExpression(constant=0),
        LpAffineExpression({p1: 0.1, p2: 0.2, p3: -0.3}),
    ]
    problem = MultiObjectiveLpProblem(
        "float_constant", objectives=objectives, objectives_weights={}
    )
    problem += 10 * p1 + 10 * p2 + 10 * p3 <= 100, "pb_constraint"
    return problem


def make_random_problem(seed: int) -> MultiObjectiveLpProblem:
    """Deterministic per seed: 1-40 voters, 1-15 candidates, each voter
    approves a random (possibly empty) subset with int utilities 1-100;
    selection is none / all / random; one budget constraint; named voters
    with float weights in {0.5, 1, ..., 3} (drawn last: rest of the problem
    does not depend on them)."""
    rng = random.Random(seed)
    n_voters = rng.randint(1, 40)
    n_candidates = rng.randint(1, 15)

    candidates = [
        LpVariable(f"p{j}", cat="Binary") for j in range(n_candidates)
    ]
    mode = rng.choice(["none", "all", "random"])
    for candidate in candidates:
        if mode == "none":
            selected = 0
        elif mode == "all":
            selected = 1
        else:
            selected = rng.randint(0, 1)
        candidate.setInitialValue(selected)

    objectives = []
    for i in range(n_voters):
        approved = rng.sample(candidates, rng.randint(0, n_candidates))
        objectives.append(
            LpAffineExpression(
                {candidate: rng.randint(1, 100) for candidate in approved},
                name=f"v{i}",
            )
        )

    problem = MultiObjectiveLpProblem(
        f"random_{seed}", objectives=objectives, objectives_weights={}
    )
    costs = [rng.randint(1, 100) for _ in candidates]
    problem += (
        lpSum(cost * c for cost, c in zip(costs, candidates))
        <= sum(costs) // 2 + 1,
        "pb_constraint",
    )
    problem.set_objectives_weights({
        f"v{i}": rng.randint(1, 6) / 2 for i in range(n_voters)
    })
    return problem


def make_random_sparse_problem(seed: int) -> MultiObjectiveLpProblem:
    """Like `make_random_problem` but tuned for selection-sensitive checks:
    always mixed selection (>= 1 selected, >= 1 not), 2-30 voters each
    approving 1-3 of 3-10 candidates (int utilities 1-100), budget = sum
    of costs (high EJR+ thresholds -> satisfaction near them). Catches e.g.
    selected coefs leaking into EJR_PLUS_UP_TO_BEST's max, which
    `make_random_problem` misses."""
    rng = random.Random(seed)
    n_voters = rng.randint(2, 30)
    n_candidates = rng.randint(3, 10)

    candidates = [
        LpVariable(f"p{j}", cat="Binary") for j in range(n_candidates)
    ]
    selected = set(
        rng.sample(range(n_candidates), rng.randint(1, n_candidates - 1))
    )
    for j, candidate in enumerate(candidates):
        candidate.setInitialValue(1 if j in selected else 0)

    objectives = [
        LpAffineExpression(
            {
                candidate: rng.randint(1, 100)
                for candidate in rng.sample(candidates, rng.randint(1, 3))
            },
            name=f"v{i}",
        )
        for i in range(n_voters)
    ]

    problem = MultiObjectiveLpProblem(
        f"random_sparse_{seed}", objectives=objectives, objectives_weights={}
    )
    costs = [rng.randint(1, 100) for _ in candidates]
    problem += (
        lpSum(cost * c for cost, c in zip(costs, candidates)) <= sum(costs),
        "pb_constraint",
    )
    problem.set_objectives_weights({
        f"v{i}": rng.randint(1, 6) / 2 for i in range(n_voters)
    })
    return problem


def make_strong_ejr_problem(
    objectives: Sequence[Mapping[str, float]],
    costs: Mapping[str, float],
    selected: set[str],
    budget: float,
) -> MultiObjectiveLpProblem:
    """Selected variables of `costs` = 1 else 0; objectives unnamed
    (weight 1) as `{name: utility}`; PB constraint `costs <= budget`."""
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


def make_party_list_problem(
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


HANDCRAFTED_FACTORIES = (
    make_tiny_problem,
    make_ejr_violation_problem,
    make_all_excluded_problem,
    make_none_excluded_problem,
    make_objective_only_variable_problem,
    make_multi_constraint_problem,
    make_weighted_objectives_problem,
    make_weighted_problem,
    make_weighted_problem_expanded,
    make_float_constant_problem,
    make_non_pb_coef_problem,
)
