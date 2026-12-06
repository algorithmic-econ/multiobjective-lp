"""Helpers for native (C++) solvers using the bindings feasibility oracle.

GE (lower-bound) feasibility in C++ = completion MIP (as python
``FeasibilityChecker``) via a bundled HiGHS (default) or a user Gurobi
library loaded at runtime (``feasibility_backend="gurobi"``).
"""

import importlib.util
import os
import re
from pathlib import Path
from typing import TypedDict

from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from pulp import PulpSolverError

FEASIBILITY_BACKENDS = ("highs", "gurobi")

# (sense -1/0/1, constant, [(variable name, coef)]) in pulp order
NativeConstraint = tuple[int, float, list[tuple[str, float]]]


def flatten_constraints(lp: MultiObjectiveLpProblem) -> list[NativeConstraint]:
    return [
        (
            constraint.sense,
            constraint.constant,
            [(var.name, coef) for var, coef in constraint.items()],
        )
        for constraint in lp.constraints.values()
    ]


_GUROBI_LIBRARY = re.compile(r"^(lib)?gurobi\d+\.(so(\.[\d.]+)?|dylib|dll)$")


def _gurobi_libraries(directory: Path) -> list[str]:
    # os.walk, not glob: gurobipy ships the library in hidden `.libs/`
    return sorted(
        os.path.join(root, name)
        for root, _, names in os.walk(directory)
        for name in names
        if _GUROBI_LIBRARY.match(name)
    )


def resolve_gurobi_library(option: str | None = None) -> str:
    """``option`` -> ``$GUROBI_HOME/{lib,bin}`` -> ``gurobipy`` package libs."""
    if option is not None:
        if not Path(option).is_file():
            raise PulpSolverError(f"gurobi_library '{option}' does not exist")
        return option

    candidates: list[str] = []
    if home := os.environ.get("GUROBI_HOME"):
        for sub in ("lib", "bin"):
            candidates += _gurobi_libraries(Path(home) / sub)
    if not candidates:
        spec = importlib.util.find_spec("gurobipy")
        if spec is not None and spec.submodule_search_locations:
            for location in spec.submodule_search_locations:
                candidates += _gurobi_libraries(Path(location))
    if not candidates:
        raise PulpSolverError(
            "Gurobi library not found: pass gurobi_library=<path to "
            "libgurobi>, set GUROBI_HOME or pip install gurobipy; or use "
            "feasibility_backend='highs'"
        )
    return candidates[-1]  # highest version


class FeasibilityKwargs(TypedDict):
    feasibility_backend: str
    gurobi_library: str | None


def feasibility_kwargs(
    backend: str, gurobi_library: str | None = None
) -> FeasibilityKwargs:
    """Validated ``feasibility_backend`` / ``gurobi_library`` binding kwargs."""
    if backend not in FEASIBILITY_BACKENDS:
        raise PulpSolverError(
            f"Unknown feasibility_backend '{backend}'; "
            f"expected one of {FEASIBILITY_BACKENDS}"
        )
    library = (
        resolve_gurobi_library(gurobi_library) if backend == "gurobi" else None
    )
    return {"feasibility_backend": backend, "gurobi_library": library}
