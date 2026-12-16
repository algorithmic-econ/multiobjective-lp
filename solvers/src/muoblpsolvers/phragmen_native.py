import logging
import warnings

from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import (
    LpSolver,
    LpStatusNotSolved,
    LpStatusOptimal,
    PulpSolverError,
)

from muoblpsolvers.election_solver import (
    molp_to_simple_election,
    validate_election_program,
)
from muoblpsolvers.native_feasibility import (
    feasibility_kwargs,
    flatten_constraints,
)
from muoblpsolvers.utils import bindings_available, set_solved

logger = logging.getLogger(__name__)


class PhragmenNativeSolver(LpSolver):
    """C++ port of ``PhragmenSolver`` (identical selection, rank order).

    Feasibility mirrors python ``FeasibilityChecker``: no GE constraint ->
    ``lp.valid()``; GE (lower-bound) constraints -> exact completion check
    in C++ (shortcuts + MIP). ``feasibility_backend``: ``"highs"`` (bundled,
    default) or ``"gurobi"`` (libgurobi loaded at runtime from
    ``gurobi_library``, ``$GUROBI_HOME`` or the ``gurobipy`` package;
    unusable library / license / size limit raises before solving).
    """

    name = "PhragmenNative"

    def __init__(
        self,
        mip=True,
        msg=True,
        options=None,
        timeLimit=None,
        *,
        increasing_scalings: bool = False,
        kappa: float = 1.0,
        bos_version: bool = False,
        eps: float = 1e-6,
        feasibility_backend: str = "highs",
        gurobi_library: str | None = None,
        **kwargs,
    ):
        super().__init__(
            mip=mip,
            msg=msg,
            options=options,
            timeLimit=timeLimit,
            increasing_scalings=increasing_scalings,
            kappa=kappa,
            bos_version=bos_version,
            eps=eps,
            feasibility_backend=feasibility_backend,
            gurobi_library=gurobi_library,
            **kwargs,
        )

    def available(self) -> bool:
        return bindings_available()

    def actualSolve(self, lp: MultiObjectiveLpProblem, **_):
        pb_constraint = validate_election_program(
            lp, allow_lower_bound=True, solver_name=self.name
        )
        from muoblpbindings import phragmen

        # pulp drops None kwargs from optionsDict -> .get
        feasibility = feasibility_kwargs(
            self.optionsDict.get("feasibility_backend", "highs"),
            self.optionsDict.get("gurobi_library"),
        )

        election = molp_to_simple_election(lp, pb_constraint)
        # as ElectionSolver: fully-defined 0 assignment (incl. pulp __dummy)
        for var in lp.variables():
            var.varValue = 0
        profile = [
            (candidate, list(utilities.items()))
            for candidate, utilities in election["profile"].items()
        ]
        constraints = flatten_constraints(lp)

        if self.msg:
            logger.info(
                "SOLVER START",
                extra={"options": self.optionsDict, "instance": lp.name},
            )
        try:
            selected, timed_out, mismatches = phragmen(
                list(election["voters"].items()),
                profile,
                election["candidates"],
                constraints,
                increasing_scalings=self.optionsDict["increasing_scalings"],
                kappa=self.optionsDict["kappa"],
                bos_version=self.optionsDict["bos_version"],
                eps=self.optionsDict["eps"],
                time_limit=self.timeLimit,
                **feasibility,
            )
        except RuntimeError as error:
            raise PulpSolverError(str(error)) from error
        if mismatches:
            warnings.warn(
                f"PhragmenNative: {mismatches} feasibility MIP witness(es) "
                "failed the exact check; re-solved with tight tolerances",
                RuntimeWarning,
                stacklevel=2,
            )
        if self.msg:
            logger.info(
                "SOLVER END",
                extra={"instance": lp.name, "selected": len(selected)},
            )

        set_solved(
            lp, selected, LpStatusNotSolved if timed_out else LpStatusOptimal
        )
        return lp.status
