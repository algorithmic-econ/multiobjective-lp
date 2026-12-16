"""E2E parity: native metrics == python counterparts over a real pipeline.

Runs experiment_runner -> analyzer_runner on the tiny krakow fixture
(3 solvers x 2 utilities = 6 results) requesting every python counterpart
and every native metric, then compares them row by row, exactly.

To cover a new native metric: register it in `PYTHON_COUNTERPART`
(muoblpanalyzers, analyzers/src/muoblpanalyzers/native_metrics.py); METRICS below is derived from it.
"""

import json
from pathlib import Path

import pytest

from muoblpanalyzers import PYTHON_COUNTERPART, Metric

pytestmark = pytest.mark.e2e

FIXTURE = Path(__file__).parent / "fixtures" / "input" / "krakow_2024_mini"
SOLVERS = ["GREEDY", "MES_UTILS", "MES_ADD1"]
UTILITIES = ["COST_ORDINAL", "APPROVAL"]
METRICS = [
    *(python.value for python in PYTHON_COUNTERPART.values()),
    *(native.value for native in PYTHON_COUNTERPART),
]

ALL_ZERO_ON_FIXTURE = {Metric.STRONG_EJR_PLUS, Metric.COMPARATIVE_EJR_PLUS}


def test_e2e_native_parity(tmp_path):
    import analyzer_runner
    import experiment_runner

    results_path = f"{tmp_path}/results/"
    analysis_path = f"{tmp_path}/analysis/"

    experiment = {
        "concurrency": 1,
        "experiment_results_base_path": results_path,
        "runner_configs": [
            {
                "solver_type": solver,
                "solver_options": {},
                "source_type": "PABUTOOLS",
                "utility_type": utility,
                "source_directory_path": str(FIXTURE),
                "constraints_configs": [],
            }
            for solver in SOLVERS
            for utility in UTILITIES
        ],
    }
    experiment_runner.main(experiment)

    analyzer = {
        "analyzer_result_path": analysis_path,
        "experiment_results_base_path": results_path,
        "metrics": METRICS,
    }
    assert analyzer_runner.main(analyzer) == (6, 0)

    rows = json.loads(
        (Path(analysis_path) / "metrics-results.json").read_text()
    )
    assert len(rows) == 6
    assert not any("error_type" in row for row in rows)

    for row in rows:
        for native, python in PYTHON_COUNTERPART.items():
            label = f"{row['solver']}/{row['utility']}/{native.value}"
            # JSON round-trip of identical doubles is identical
            assert row[native.value] == row[python.value], label

    # parity on all-zero values would be a weak signal (STRONG_EJR_PLUS and
    # COMPARATIVE_EJR_PLUS are 0 on every mini row, strict 3-6; unit random
    # parity covers nonzero)
    for python in set(PYTHON_COUNTERPART.values()) - ALL_ZERO_ON_FIXTURE:
        assert any(
            value > 0 for row in rows for value in row[python.value].values()
        ), python.value
