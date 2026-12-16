"""Native metrics: C++ implementations from `muoblpbindings.metrics`.

Each has its own Metric name and a python counterpart (oracle) for parity
tests. Imports are lazy: python-only analysis works without the metrics
module, and a native request fails loudly with ImportError.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING

from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem

from muoblpanalyzers.metric import Metric

if TYPE_CHECKING:
    from muoblpbindings.metrics import SolvedInstance


def build_solved_instance(
    problem: MultiObjectiveLpProblem,
) -> "SolvedInstance":
    from muoblpbindings.metrics import SolvedInstance

    return SolvedInstance(problem)


def exclusion_ratio_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import exclusion_ratio

    # same inner key as python metric -> values compare directly
    return {"exclusion_ratio": exclusion_ratio(instance)}


def ejr_plus_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import ejr_plus

    # up_to_one=True, same as the python metric
    return {"ejr_plus": ejr_plus(instance, up_to_one=True)}


def ejr_plus_strict_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import ejr_plus

    # up_to_one=False, same key as the python EJR_PLUS_STRICT metric
    return {"ejr_plus_strict": ejr_plus(instance, up_to_one=False)}


def ejr_plus_up_to_best_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import ejr_plus_up_to_best

    return {"ejr_plus_up_to_best": ejr_plus_up_to_best(instance)}


def ejr_plus_degree_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import ejr_plus_degree

    return {"ejr_plus_degree": ejr_plus_degree(instance)}


def strong_ejr_plus_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import strong_ejr_plus

    return {"strong_ejr_plus": strong_ejr_plus(instance, up_to_one=True)}


def strong_ejr_plus_strict_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import strong_ejr_plus

    return {
        "strong_ejr_plus_strict": strong_ejr_plus(instance, up_to_one=False)
    }


def comparative_ejr_plus_native(instance: "SolvedInstance") -> dict:
    from muoblpbindings.metrics import comparative_ejr_plus

    failures, below_share = comparative_ejr_plus(instance)
    return {
        "comparative_ejr_plus": failures,
        "comparative_ejr_plus_ts_below_share": below_share,
    }


NATIVE_STRATEGIES: dict[Metric, Callable[["SolvedInstance"], dict]] = {
    Metric.EXCLUSION_RATIO_NATIVE: exclusion_ratio_native,
    Metric.EJR_PLUS_NATIVE: ejr_plus_native,
    Metric.EJR_PLUS_STRICT_NATIVE: ejr_plus_strict_native,
    Metric.EJR_PLUS_UP_TO_BEST_NATIVE: ejr_plus_up_to_best_native,
    Metric.EJR_PLUS_DEGREE_NATIVE: ejr_plus_degree_native,
    Metric.STRONG_EJR_PLUS_NATIVE: strong_ejr_plus_native,
    Metric.STRONG_EJR_PLUS_STRICT_NATIVE: strong_ejr_plus_strict_native,
    Metric.COMPARATIVE_EJR_PLUS_NATIVE: comparative_ejr_plus_native,
}

# parity tests iterate this map: every native metric must be registered here
PYTHON_COUNTERPART: dict[Metric, Metric] = {
    Metric.EXCLUSION_RATIO_NATIVE: Metric.EXCLUSION_RATIO,
    Metric.EJR_PLUS_NATIVE: Metric.EJR_PLUS,
    Metric.EJR_PLUS_STRICT_NATIVE: Metric.EJR_PLUS_STRICT,
    Metric.EJR_PLUS_UP_TO_BEST_NATIVE: Metric.EJR_PLUS_UP_TO_BEST,
    Metric.EJR_PLUS_DEGREE_NATIVE: Metric.EJR_PLUS_DEGREE,
    Metric.STRONG_EJR_PLUS_NATIVE: Metric.STRONG_EJR_PLUS,
    Metric.STRONG_EJR_PLUS_STRICT_NATIVE: Metric.STRONG_EJR_PLUS_STRICT,
    Metric.COMPARATIVE_EJR_PLUS_NATIVE: Metric.COMPARATIVE_EJR_PLUS,
}
