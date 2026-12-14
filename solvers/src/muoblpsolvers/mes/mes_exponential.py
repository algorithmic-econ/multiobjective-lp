import logging
import math
import time

from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import (
    LpSolver,
    LpStatusNotSolved,
    LpStatusOptimal,
    PulpSolverError,
)

from muoblpsolvers.election_solver import (
    FeasibilityChecker,
    validate_election_program,
)
from muoblpsolvers.types import CandidateId, Utility, VoterId
from muoblpsolvers.utils import set_solved

from .common import prepare_mes_parameters

logger = logging.getLogger(__name__)


def break_ties(
    cost: dict[CandidateId, float],
    total_utility: dict[CandidateId, Utility],
    choices: list[CandidateId],
    msg: bool = True,
) -> CandidateId:
    remaining = choices.copy()
    best_cost = min(cost[c] for c in remaining)
    remaining = [c for c in remaining if cost[c] == best_cost]
    best_count = max(total_utility[c] for c in remaining)
    remaining = [c for c in remaining if total_utility[c] == best_count]
    if len(remaining) > 1 and msg:
        logger.warning(
            "Tie-breaking failed: tie between projects. Selecting smallest name.",
            extra={"remaining": remaining},
        )
    return min(remaining)


def equal_shares_exponential(
    voters: dict[VoterId, float],
    projects: list[CandidateId],
    cost: dict[CandidateId, float],
    approvals_utilities: dict[CandidateId, list[tuple[VoterId, Utility]]],
    total_utility: dict[CandidateId, Utility],
    lp: MultiObjectiveLpProblem,
    budget_init: float,
    deadline: float | None = None,
    msg: bool = True,
):
    """MES with growing budgets: each outer round tops every voter up by a
    doubling increment, then runs MES rounds (min ρ, same rule as native
    `equal_shares_utils`, see solvers README) until nothing is affordable;
    a winner breaking feasibility is dropped uncharged."""
    checker = FeasibilityChecker(lp)
    budget: dict[VoterId, float] = {voter: budget_init for voter in voters}
    # candidate -> lower bound of its current ρ (price per unit of utility)
    min_rho: dict[CandidateId, float] = {
        candidate: cost[candidate] / total_utility[candidate]
        for candidate in projects
        if cost[candidate] > 0 and total_utility[candidate] > 0
    }
    winners = []
    i = 0
    while len(min_rho):
        if deadline is not None and time.monotonic() > deadline:
            break
        i += 1
        budget_init *= 2
        try:
            for voter in voters:
                budget[voter] += budget_init
        except OverflowError:
            if msg:
                logger.warning(
                    "budget overflow after %d doublings, stopping", i
                )
            break
        # cached ρ is a lower bound only while budgets shrink; the top-up
        # lowers prices -> reset to the a priori bound (nobody capped)
        for candidate in min_rho:
            min_rho[candidate] = cost[candidate] / total_utility[candidate]

        while len(min_rho):
            if deadline is not None and time.monotonic() > deadline:
                break
            best: list[CandidateId] = []
            best_rho = math.inf
            # scan by increasing lower bound; stop once it exceeds best ρ
            for candidate in sorted(min_rho, key=lambda c: min_rho[c]):
                if min_rho[candidate] > best_rho:
                    break
                money_behind_now = sum(
                    voters[voter] * budget[voter]
                    for voter, _ in approvals_utilities[candidate]
                )
                if money_behind_now < cost[candidate]:
                    # not affordable in this round - retry after the top-up
                    continue

                # supporters by increasing budget / utility (capped first)
                approvals_utilities[candidate].sort(
                    key=lambda voter_utility: (
                        budget[voter_utility[0]] / voter_utility[1]
                    )
                )
                paid_so_far = 0
                denominator = total_utility[candidate]  # Σw·u
                for voter, utility in approvals_utilities[candidate]:
                    # price if this and later supporters pay ρ·u
                    rho = (cost[candidate] - paid_so_far) / denominator
                    if rho * utility > budget[voter]:
                        # capped: pays whole budget
                        paid_so_far += voters[voter] * budget[voter]
                        denominator -= voters[voter] * utility
                    else:
                        min_rho[candidate] = rho
                        if rho < best_rho:
                            best_rho = rho
                            best = [candidate]
                        elif rho == best_rho:
                            best.append(candidate)
                        break
            if not best:
                # no remaining candidates are affordable
                break
            selected = break_ties(cost, total_utility, best, msg)
            ### Try selecting best
            candidate_variable = [
                variable
                for variable in lp.variables()
                if variable.name == selected
            ][0]
            candidate_variable.setInitialValue(1)

            ### remove if selecting c breaks feasibility
            if not checker.check():
                candidate_variable.setInitialValue(0)
                del min_rho[selected]
                continue

            winners.append(selected)
            del min_rho[selected]
            # charge the supporters of selected: min(ρ·u, budget)
            for voter, utility in approvals_utilities[selected]:
                payment = best_rho * utility
                budget[voter] -= min(payment, budget[voter])

    return winners


class MethodOfEqualSharesExponentialSolver(LpSolver):
    name = "MethodOfEqualSharesExponential"

    def __init__(
        self,
        mip=True,
        msg=True,
        options=None,
        timeLimit=None,
        *,
        budget_init: int | None = None,
        **kwargs,
    ):
        # budget_init=None is dropped from optionsDict by pulp (None kwargs
        # filtered); required at solve time, no tuned default exists
        super().__init__(
            mip=mip,
            msg=msg,
            options=options,
            timeLimit=timeLimit,
            budget_init=budget_init,
            **kwargs,
        )

    def available(self) -> bool:
        return True

    def actualSolve(self, lp: MultiObjectiveLpProblem, **_):
        pb_constraint = validate_election_program(
            lp, allow_lower_bound=True, solver_name=self.name
        )
        if "budget_init" not in self.optionsDict:
            raise PulpSolverError(
                "MethodOfEqualSharesExponentialSolver requires budget_init"
            )
        if self.msg:
            logger.info("SOLVER START", extra={"options": self.optionsDict})

        (
            projects,
            costs,
            voters,
            approvals_utilities,
            total_utilities,
            total_budget,
        ) = prepare_mes_parameters(lp, pb_constraint, msg=self.msg)

        deadline = (
            time.monotonic() + self.timeLimit
            if self.timeLimit is not None
            else None
        )
        selected = equal_shares_exponential(
            voters,
            projects,
            costs,
            approvals_utilities,
            total_utilities,
            lp,
            self.optionsDict["budget_init"],
            deadline=deadline,
            msg=self.msg,
        )
        status = LpStatusOptimal
        if deadline is not None and time.monotonic() > deadline:
            status = LpStatusNotSolved

        if self.msg:
            logger.info("SOLVER END")

        set_solved(lp, selected, status)
        return lp.status
