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
