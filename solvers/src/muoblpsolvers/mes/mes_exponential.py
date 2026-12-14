import logging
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
            "Tie-breaking failed: tie between projects. Selecting first one.",
            extra={"remaining": remaining},
        )
    return remaining[0]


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
    checker = FeasibilityChecker(lp)
    budget: dict[VoterId, float] = {voter: budget_init for voter in voters}
    remaining = {}  # remaining candidate -> previous effective vote count Dict[CandidateId, int]
    for candidate in projects:
        if cost[candidate] > 0 and len(approvals_utilities[candidate]) > 0:
            remaining[candidate] = total_utility[candidate]
    winners = []
    i = 0
    while len(remaining) and max(remaining.values()) > 0:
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

        while len(remaining):
            if deadline is not None and time.monotonic() > deadline:
                break
            best: list[CandidateId] = []
            best_eff_vote_count = 0
            # go through remaining candidates in order of decreasing previous effective vote count
            remaining_sorted = sorted(
                remaining, key=lambda c: remaining[c], reverse=True
            )
            for candidate in remaining_sorted:
                previous_eff_vote_count = remaining[candidate]
                if previous_eff_vote_count < best_eff_vote_count:
                    # c cannot be better than the best so far
                    break
                money_behind_now = sum(
                    voters[voter] * budget[voter]
                    for voter, _ in approvals_utilities[candidate]
                )
                if money_behind_now < cost[candidate]:
                    # c is not affordable in this round - try again after increasing budgets
                    # del remaining[c]
                    continue

                # calculate the effective vote count of c
                approvals_utilities[candidate].sort(
                    key=lambda voter_utility: (
                        budget[voter_utility[0]] / voter_utility[1]
                    )
                )
                paid_so_far = 0
                # Σw·u of c; remaining[c] is only the cached eff vote count
                denominator = total_utility[candidate]
                for voter, utility in approvals_utilities[candidate]:
                    # compute payment if remaining approvers pay proportional to their utility
                    max_payment = (cost[candidate] - paid_so_far) / denominator
                    eff_vote_count = cost[candidate] / max_payment
                    if max_payment * utility > budget[voter]:
                        # voter cannot afford the payment, so pays entire remaining budget
                        paid_so_far += voters[voter] * budget[voter]
                        denominator -= voters[voter] * utility
                    else:
                        # i (and all later approvers) can afford the payment; stop here
                        # TODO: make sure not to drop eff_vote_count below zero
                        remaining[candidate] = eff_vote_count
                        if eff_vote_count > best_eff_vote_count:
                            best_eff_vote_count = eff_vote_count
                            best = [candidate]
                        elif eff_vote_count == best_eff_vote_count:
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
                del remaining[selected]
                continue

            winners.append(selected)
            del remaining[selected]
            # charge the approvers of selected
            best_max_payment = cost[selected] / best_eff_vote_count
            for voter, utility in approvals_utilities[selected]:
                payment = best_max_payment * utility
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
