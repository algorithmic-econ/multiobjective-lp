from pulp import LpProblem

class SolvedInstance:
    """
    Opaque snapshot of a solved MuoblpProblem (variable values + objectives)
    """

    def __init__(self, prob: LpProblem) -> None: ...
    @property
    def num_voters(self) -> int: ...
    @property
    def num_candidates(self) -> int: ...
    @property
    def total_weight(self) -> float:
        """Sum of voter weights (objectives_weights, default 1)"""

def exclusion_ratio(instance: SolvedInstance) -> float:
    """
    Weighted fraction of voters with zero objective value
    """

def ejr_plus(instance: SolvedInstance, up_to_one: bool = True) -> int:
    """
    Number of unelected candidates violating EJR+ (up to one if
    `up_to_one`), voters weighted. Raises ValueError without a unique PB
    constraint
    """

def ejr_plus_up_to_best(instance: SolvedInstance) -> int:
    """
    Number of unelected candidates violating strict EJR+ when each voter's
    satisfaction is raised by the max coefficient of an unselected candidate
    in its objective (objective-only ones included). Voters weighted. Raises
    ValueError without a unique PB constraint
    """

def ejr_plus_degree(instance: SolvedInstance) -> float | None:
    """
    pabulib EJR+ degree: min over unselected candidates c and every prefix
    of c's approvers (ascending satisfaction, k = summed weight) of
    (sat + cost_c) / ((k / n) * budget); None if no unselected candidate is
    approved. Raises ValueError without a unique PB constraint or on budget 0
    """

def strong_ejr_plus(instance: SolvedInstance, up_to_one: bool = True) -> int:
    """
    pabulib strong EJR+ failures: unselected candidates c for which, with
    W ∪ {c}, voters paying for each x in proportion to utility at price
    min(cost_x / sat_x, cost_c / sat_c) (dropping those paying > B / n and
    repricing) leave an approver of c active with nobody to drop; c's own
    share in the pay only if `up_to_one`. Voters weighted. Raises ValueError
    without a unique PB constraint, if a selected variable has no PB cost,
    or without objectives
    """

def comparative_ejr_plus(instance: SolvedInstance) -> tuple[int, int]:
    """
    pabulib comparative EJR+ as (failures, ts_below_share). EJR timestamp
    ts of c: per-voter pay at which c's approvers buy c (W for selected c,
    W ∪ {c} otherwise; voters paying >= ts drop in rounds, none -> ts = max
    pay). failures: pairs (unselected c2, selected c1) where, dropping
    selected by descending ts (tie: name), c2 fits in budget after c1 and
    ts[c2] < ts[c1]; ts_below_share: unselected c with ts < B / n. Voters
    weighted. Raises ValueError without a unique PB constraint, if a
    selected variable has no PB cost, or without objectives
    """
