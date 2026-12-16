from pulp import LpProblem

def equal_shares_utils(
    voters: dict[str, float],
    projects: list[str],
    cost: dict[str, float],
    approvals_utilities: dict[str, list[tuple[str, int]]],
    total_utility: dict[str, float],
    total_budget: float,
) -> list[str]:
    """
    Equal shares baseline
    """

def equal_shares_add1(
    voters: dict[str, float],
    projects: list[str],
    cost: dict[str, float],
    approvals_utilities: dict[str, list[tuple[str, int]]],
    total_utility: dict[str, float],
    total_budget: float,
) -> list[str]:
    """
    Equal shares Add1
    """

def expanding_approvals(prob: LpProblem):
    """
    Expanding approvals rule
    """

def single_transferable_vote(prob: LpProblem):
    """
    Single transferable vote
    """

def solid_coalition_refinement(prob: LpProblem):
    """
    Solid coalition refinement
    """

Constraint = tuple[int, float, list[tuple[str, float]]]

def phragmen(
    voters: list[tuple[str, float]],
    profile: list[tuple[str, list[tuple[str, float]]]],
    costs: dict[str, float],
    constraints: list[Constraint],
    *,
    increasing_scalings: bool = False,
    kappa: float = 1.0,
    bos_version: bool = False,
    eps: float = 1e-6,
    time_limit: float | None = None,
    feasibility_backend: str = "highs",
    gurobi_library: str | None = None,
) -> tuple[list[str], bool, int]:
    """
    Phragmen (cardinal), port of muoblpsolvers phragmen_cardinal.
    constraints: (sense -1/0/1, constant, [(variable, coef)]); GE ->
    completion MIP via feasibility_backend ("highs" | "gurobi").
    Returns (rank, timed_out, feasibility_mismatches).
    """

class FeasibilityOracle:
    """
    Native completion feasibility (mirrors python FeasibilityChecker):
    no GE -> lp.valid() of selected + candidate; GE -> exists 0/1
    completion with selected + candidate = 1.
    """

    def __init__(
        self,
        constraints: list[Constraint],
        candidates: list[str],
        *,
        backend: str = "highs",
        gurobi_library: str | None = None,
        shortcuts: bool = True,
        _force_mismatch: int = 0,
    ) -> None: ...
    def check(self, candidate: str) -> bool: ...
    def select(self, candidate: str) -> None: ...
    @property
    def has_lower_bound(self) -> bool: ...
    @property
    def mismatches(self) -> int: ...
    @property
    def backend_solves(self) -> int: ...
