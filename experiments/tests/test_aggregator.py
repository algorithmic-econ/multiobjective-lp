import json
from pathlib import Path

import pytest
from muoblp.model.multi_objective_lp import MultiObjectiveLpProblem
from muoblpanalyzers import Metric, get_metrics
from pulp import LpAffineExpression, LpVariable
from pydantic import ValidationError

from helpers.analyzers.model import AggregatorConfig, AnalyzerResult

GOLDEN_METRICS = Path(__file__).parent / "fixtures" / "golden" / "metrics.json"

# real sample-experiment values (krakow_2024 COST, MES_ADD1)
NEW_METRIC_VALUES = {
    "AVG_SATISFACTION": {"avg_satisfaction": 2070063.4303159707},
    "AVG_SCORE_SATISFACTION": {"avg_score_satisfaction": 3.330194620666349},
    "AVG_CUMULATIVE_SATISFACTION": {
        "avg_cumulative_satisfaction": 0.5706008207439878
    },
    "AVG_CUMULATIVE_SCORE_SATISFACTION": {
        "avg_cumulative_score_satisfaction": 0.5550324367777294
    },
    "AVG_COST": {"avg_cost": 191528.96218487396},
    "BUDGET_EXHAUSTION": {"budget_exhaustion": 0.9909544110770458},
    "EJR_PLUS_STRICT": {"ejr_plus_strict": 277},
    "EJR_PLUS_UP_TO_BEST": {"ejr_plus_up_to_best": 3},
    "EJR_PLUS_DEGREE": {"ejr_plus_degree": 1.7353152596487567},
    "POWER_INEQUALITY": {"power_inequality": 0.16541677791361564},
    "STRONG_EJR_PLUS": {"strong_ejr_plus": 2},
    "STRONG_EJR_PLUS_STRICT": {"strong_ejr_plus_strict": 273},
    "COMPARATIVE_EJR_PLUS": {
        "comparative_ejr_plus": 4,
        "comparative_ejr_plus_ts_below_share": 1,
    },
}


def _rows_with_time(tmp_path: Path) -> Path:
    """Golden metrics.json has `time` stripped (golden normalization) - not a
    valid AnalyzerResult on its own. Reinject a fixed value for tests that
    need to load it as real rows."""
    entries = json.loads(GOLDEN_METRICS.read_text())
    for entry in entries:
        entry["time"] = 1.0
    path = tmp_path / "metrics_with_time.json"
    path.write_text(json.dumps(entries))
    return path


def _base_config(**overrides):
    defaults = {
        "metrics_json_path": str(GOLDEN_METRICS),
        "output_path": "out.png",
        "group_by": "instance_size_bucket",
    }
    defaults.update(overrides)
    return AggregatorConfig.model_validate(defaults)


def test_minimal_config_validates():
    config = _base_config()
    assert config.bucket_size == 10
    assert config.exclude_cities == []
    assert config.include_solvers is None
    assert config.normalize_baseline is None
    assert config.clip_upper == 5.0


def test_unknown_key_rejected():
    with pytest.raises(ValidationError) as exc_info:
        AggregatorConfig.model_validate(
            {
                "metrics_json_path": "x",
                "output_path": "y",
                "group_by": "city",
                "bogus": 1,
            }
        )
    assert any(e["loc"] == ("bogus",) for e in exc_info.value.errors())


def test_bad_group_by_rejected():
    with pytest.raises(ValidationError):
        _base_config(group_by="not_a_mode")


def test_load_rows_golden_all_valid(tmp_path):
    from aggregate_results import load_rows

    rows = load_rows(_rows_with_time(tmp_path))
    assert len(rows) == 3
    assert all(isinstance(row, AnalyzerResult) for row in rows)
    assert {row.solver for row in rows} == {"GREEDY", "MES_ADD1", "MES_UTILS"}


def test_load_rows_skips_invalid(tmp_path):
    from aggregate_results import load_rows

    valid_row = json.loads(_rows_with_time(tmp_path).read_text())[0]
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(json.dumps([None, valid_row, {"not": "valid"}]))

    rows = load_rows(bad_path)
    assert len(rows) == 1
    assert rows[0].solver == "GREEDY"


def test_build_dataframe_bucket_mode_row_count_and_bucket_value(tmp_path):
    from aggregate_results import build_dataframe, load_rows

    rows = load_rows(_rows_with_time(tmp_path))
    config = _base_config(bucket_size=10)
    df = build_dataframe(rows, config)

    # 4 metrics (EXCLUSION_RATIO, SUM_OBJECTIVES, TOTAL_COST, EJR_PLUS) + 1 time row, per solver
    assert len(df) == 3 * 5
    assert set(df["Bucket"].unique()) == {10}


def test_build_dataframe_normalization_and_clip(tmp_path):
    from aggregate_results import build_dataframe, load_rows

    rows = load_rows(_rows_with_time(tmp_path))
    config = _base_config(normalize_baseline="GREEDY", clip_upper=1.05)
    df = build_dataframe(rows, config)

    sum_rows = df.loc[df["Metric"] == "Sum Objectives (rel. to GREEDY)"]
    greedy_val = sum_rows.loc[sum_rows["Solver"] == "GREEDY", "Value"].iloc[0]
    assert greedy_val == pytest.approx(1.0)
    assert (sum_rows["Value"] <= 1.05).all()


def test_build_dataframe_normalization_with_duplicate_city_baseline(tmp_path):
    """Regression: the baseline solver having >1 row for the same city
    - the real shape, one row per utility - used to raise
    `ValueError: truth value of a Series is ambiguous`. The 1-row-per-city
    golden fixture never hit it."""
    from aggregate_results import build_dataframe

    template = json.loads(_rows_with_time(tmp_path).read_text())[0]

    def _row(solver: str, utility: str, total: float) -> AnalyzerResult:
        entry = dict(template)
        entry["solver"] = solver
        entry["utility"] = utility
        entry["SUM_OBJECTIVES"] = {"sum": total}
        return AnalyzerResult.model_validate(entry)

    rows = [
        # two GREEDY rows, same city, different utilities -> baseline mean 200
        _row("GREEDY", "COST", 100.0),
        _row("GREEDY", "COST_ORDINAL", 300.0),
        _row("MES_ADD1", "COST", 400.0),
    ]

    df = build_dataframe(rows, _base_config(normalize_baseline="GREEDY"))

    sum_rows = df[df["Metric"] == "Sum Objectives (rel. to GREEDY)"]
    values = dict(zip(sum_rows["Solver"], sum_rows["Value"]))
    # GREEDY: mean(100/200, 300/200) == 1.0; MES_ADD1: 400/200 == 2.0
    assert values["GREEDY"] == pytest.approx(1.0)
    assert values["MES_ADD1"] == pytest.approx(2.0)


def test_build_dataframe_label_names_non_greedy_baseline(tmp_path):
    from aggregate_results import build_dataframe, load_rows

    rows = load_rows(_rows_with_time(tmp_path))
    df = build_dataframe(rows, _base_config(normalize_baseline="MES_ADD1"))

    metrics = set(df["Metric"])
    assert "Sum Objectives (rel. to MES_ADD1)" in metrics
    assert "Total Cost (rel. to MES_ADD1)" in metrics
    assert not any("GREEDY" in m or "Greedy" in m for m in metrics)


def test_build_dataframe_filters(tmp_path):
    from aggregate_results import build_dataframe, load_rows

    rows = load_rows(_rows_with_time(tmp_path))

    excluded = build_dataframe(
        rows, _base_config(exclude_cities=["krakow_2024_mini"])
    )
    assert excluded.empty

    included = build_dataframe(rows, _base_config(include_solvers=["GREEDY"]))
    assert set(included["Solver"].unique()) == {"GREEDY"}


def test_build_dataframe_city_mode_mean_over_years(tmp_path):
    from aggregate_results import build_dataframe

    rows_raw = json.loads(_rows_with_time(tmp_path).read_text())[:1]
    row_2023 = dict(rows_raw[0])
    row_2023["city"] = "krakow_2023"
    row_2023["SUM_OBJECTIVES"] = {"sum": 100.0}
    row_2024 = dict(rows_raw[0])
    row_2024["city"] = "krakow_2024"
    row_2024["SUM_OBJECTIVES"] = {"sum": 200.0}

    rows = [
        AnalyzerResult.model_validate(row_2023),
        AnalyzerResult.model_validate(row_2024),
    ]
    df = build_dataframe(rows, _base_config(group_by="city"))

    assert "Bucket" not in df.columns
    sum_rows = df.loc[df["Metric"] == "Sum Objectives"]
    assert sum_rows["City"].tolist() == ["Krakow"]
    assert sum_rows["Value"].iloc[0] == pytest.approx(150.0)


@pytest.mark.parametrize(
    ("source", "label"),
    [
        ("krakow_2024", "Krakow"),
        ("poland_krakow_2024", "Poland_krakow"),
        ("poland_krakow_2024_bronowice", "Poland_krakow (bronowice)"),
        ("krakow_2024_mini", "Krakow (mini)"),
        ("no_year_here", "no_year_here"),
    ],
)
def test_city_label(source, label):
    from aggregate_results import _city_label

    assert _city_label(source) == label


@pytest.mark.parametrize("group_by", ["instance_size_bucket", "city"])
def test_plot_smoke(tmp_path, monkeypatch, group_by):
    monkeypatch.setenv("MPLBACKEND", "Agg")
    from aggregate_results import build_dataframe, load_rows, plot

    rows = load_rows(_rows_with_time(tmp_path))
    output_path = tmp_path / "out.png"
    config = _base_config(
        group_by=group_by,
        output_path=str(output_path),
        normalize_baseline="GREEDY"
        if group_by == "instance_size_bucket"
        else None,
    )
    df = build_dataframe(rows, config)
    plot(df, config)

    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_main_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("MPLBACKEND", "Agg")
    from aggregate_results import main

    metrics_path = _rows_with_time(tmp_path)
    output_path = tmp_path / "out.png"
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "metrics_json_path": str(metrics_path),
                "output_path": str(output_path),
                "group_by": "city",
            }
        )
    )

    result = main(config_path)
    assert result == output_path
    assert output_path.exists()


def _row(tmp_path: Path, solver: str = "GREEDY", **metrics) -> AnalyzerResult:
    entry = json.loads(_rows_with_time(tmp_path).read_text())[0]
    entry["solver"] = solver
    entry.update(metrics)
    return AnalyzerResult.model_validate(entry)


def _values(df, label: str) -> dict:
    rows = df.loc[df["Metric"] == label]
    return dict(zip(rows["Solver"], rows["Value"], strict=True))


def _tiny_solved_problem() -> MultiObjectiveLpProblem:
    """Approval utilities (no cost-scaling warning). p1, p3 selected, p2
    unselected but approved -> every metric has a value."""
    p1, p2, p3 = (LpVariable(f"p{i}", cat="Binary") for i in (1, 2, 3))
    p1.setInitialValue(1)
    p2.setInitialValue(0)
    p3.setInitialValue(1)
    voters = [
        LpAffineExpression({p1: 1}, name="v1"),
        LpAffineExpression({p1: 1, p2: 1}, name="v2"),
        LpAffineExpression({p2: 1, p3: 1}, name="v3"),
    ]
    problem = MultiObjectiveLpProblem(
        "tiny", objectives=voters, objectives_weights={}
    )
    problem += 100 * p1 + 200 * p2 + 50 * p3 <= 300, "pb_constraint"
    return problem


def test_metric_series_cover_all_plottable_metrics():
    from aggregate_results import METRIC_SERIES

    plotted = {series.metric for series in METRIC_SERIES}
    not_plotted = {
        metric for metric in Metric if metric.value.endswith("_NATIVE")
    } | {Metric.CONSTRAINTS, Metric.INSTANCE_SIZE}
    assert plotted == set(Metric) - not_plotted
    labels = [series.label for series in METRIC_SERIES]
    assert len(labels) == len(set(labels))


def test_metric_series_val_keys_match_get_metrics():
    from aggregate_results import METRIC_SERIES

    metrics = list(dict.fromkeys(series.metric for series in METRIC_SERIES))
    results = get_metrics(metrics, _tiny_solved_problem())
    for metric in metrics:
        val_keys = {s.val_key for s in METRIC_SERIES if s.metric == metric}
        assert val_keys == set(results[metric]), metric


@pytest.mark.parametrize("group_by", ["instance_size_bucket", "city"])
def test_build_dataframe_new_metrics(tmp_path, group_by):
    from aggregate_results import METRIC_SERIES, build_dataframe

    rows = [_row(tmp_path, **NEW_METRIC_VALUES)]
    df = build_dataframe(rows, _base_config(group_by=group_by))

    for series in METRIC_SERIES:
        if series.metric.value not in NEW_METRIC_VALUES:
            continue
        expected = NEW_METRIC_VALUES[series.metric.value][series.val_key]
        assert _values(df, series.label) == {"GREEDY": pytest.approx(expected)}


def test_build_dataframe_multi_key_metric_two_series(tmp_path):
    from aggregate_results import build_dataframe

    rows = [
        _row(
            tmp_path,
            COMPARATIVE_EJR_PLUS=NEW_METRIC_VALUES["COMPARATIVE_EJR_PLUS"],
        )
    ]
    df = build_dataframe(rows, _base_config(group_by="city"))

    assert _values(df, "Comparative EJR Plus") == {"GREEDY": 4}
    assert _values(df, "Comparative EJR Plus TS Below Share") == {"GREEDY": 1}


def test_build_dataframe_none_value_skipped(tmp_path):
    """ejr_plus_degree None (no unselected approved candidate) -> no
    record, not 0: the other row's value is the mean on its own."""
    from aggregate_results import build_dataframe

    rows = [
        _row(tmp_path, "GREEDY", EJR_PLUS_DEGREE={"ejr_plus_degree": None}),
        _row(tmp_path, "GREEDY", EJR_PLUS_DEGREE={"ejr_plus_degree": 2.0}),
        _row(tmp_path, "MES_ADD1", EJR_PLUS_DEGREE={"ejr_plus_degree": None}),
    ]
    for group_by in ("instance_size_bucket", "city"):
        df = build_dataframe(rows, _base_config(group_by=group_by))
        assert _values(df, "EJR Plus Degree") == {"GREEDY": 2.0}


def test_build_dataframe_only_marked_metrics_normalized(tmp_path):
    """Counts stay raw: GREEDY baseline 0 would give inf / NaN."""
    from aggregate_results import build_dataframe

    rows = [
        _row(tmp_path, "GREEDY", **NEW_METRIC_VALUES),
        _row(
            tmp_path,
            "MES_ADD1",
            **{**NEW_METRIC_VALUES, "EJR_PLUS_STRICT": {"ejr_plus_strict": 0}},
        ),
    ]
    df = build_dataframe(rows, _base_config(normalize_baseline="GREEDY"))

    relative = {m for m in df["Metric"] if "(rel. to" in m}
    assert relative == {
        "Sum Objectives (rel. to GREEDY)",
        "Total Cost (rel. to GREEDY)",
    }
    assert _values(df, "EJR Plus Strict") == {"GREEDY": 277, "MES_ADD1": 0}
    assert _values(df, "Avg Cost") == {
        "GREEDY": pytest.approx(191528.96218487396),
        "MES_ADD1": pytest.approx(191528.96218487396),
    }


@pytest.mark.parametrize("baseline", [None, "GREEDY"])
def test_metric_col_order_follows_series_list(tmp_path, baseline):
    from aggregate_results import (
        METRIC_SERIES,
        TIME_METRIC,
        ZOOMED_COST_LABEL,
        _metric_col_order,
        _relative_label,
        build_dataframe,
    )

    rows = [_row(tmp_path, **NEW_METRIC_VALUES)]
    df = build_dataframe(rows, _base_config(normalize_baseline=baseline))

    expected = []
    for series in METRIC_SERIES:
        if baseline is not None and series.normalize:
            expected.append(_relative_label(series.label, baseline))
            if series.metric == Metric.TOTAL_COST:
                expected.append(ZOOMED_COST_LABEL)
        else:
            expected.append(series.label)
    expected.append(TIME_METRIC)
    assert _metric_col_order(df, baseline) == expected
