import logging
import re
import sys
from pathlib import Path
from typing import NamedTuple, cast

import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from muoblpanalyzers import Metric

from helpers.analyzers.model import AggregatorConfig, AnalyzerResult
from helpers.utils.utils import read_from_json

logger = logging.getLogger(__name__)

TIME_METRIC = "running time (s.)"
SUM_OBJECTIVES_LABEL = "Sum Objectives"
TOTAL_COST_LABEL = "Total Cost"
ZOOMED_COST_LABEL = f"{TOTAL_COST_LABEL} (zoomed)"


class MetricSeries(NamedTuple):
    metric: Metric
    # value key inside the metric dict (one metric may yield several)
    val_key: str
    label: str
    # bucket mode w/ normalize_baseline: divided by the baseline's value.
    # Scale-dependent magnitudes only; counts (baseline often 0) and
    # ratios stay raw
    normalize: bool = False


# plot panel order; native twins, CONSTRAINTS, INSTANCE_SIZE not plotted
METRIC_SERIES = [
    MetricSeries(Metric.EXCLUSION_RATIO, "exclusion_ratio", "Exclusion Ratio"),
    MetricSeries(
        Metric.SUM_OBJECTIVES, "sum", SUM_OBJECTIVES_LABEL, normalize=True
    ),
    MetricSeries(
        Metric.AVG_SATISFACTION, "avg_satisfaction", "Avg Satisfaction"
    ),
    MetricSeries(
        Metric.AVG_SCORE_SATISFACTION,
        "avg_score_satisfaction",
        "Avg Score Satisfaction",
    ),
    MetricSeries(
        Metric.AVG_CUMULATIVE_SATISFACTION,
        "avg_cumulative_satisfaction",
        "Avg Cumulative Satisfaction",
    ),
    MetricSeries(
        Metric.AVG_CUMULATIVE_SCORE_SATISFACTION,
        "avg_cumulative_score_satisfaction",
        "Avg Cumulative Score Satisfaction",
    ),
    MetricSeries(
        Metric.TOTAL_COST, "total_cost", TOTAL_COST_LABEL, normalize=True
    ),
    MetricSeries(Metric.AVG_COST, "avg_cost", "Avg Cost"),
    MetricSeries(
        Metric.BUDGET_EXHAUSTION, "budget_exhaustion", "Budget Exhaustion"
    ),
    MetricSeries(Metric.EJR_PLUS, "ejr_plus", "EJR Plus"),
    MetricSeries(Metric.EJR_PLUS_STRICT, "ejr_plus_strict", "EJR Plus Strict"),
    MetricSeries(
        Metric.EJR_PLUS_UP_TO_BEST,
        "ejr_plus_up_to_best",
        "EJR Plus Up To Best",
    ),
    MetricSeries(Metric.EJR_PLUS_DEGREE, "ejr_plus_degree", "EJR Plus Degree"),
    MetricSeries(Metric.STRONG_EJR_PLUS, "strong_ejr_plus", "Strong EJR Plus"),
    MetricSeries(
        Metric.STRONG_EJR_PLUS_STRICT,
        "strong_ejr_plus_strict",
        "Strong EJR Plus Strict",
    ),
    MetricSeries(
        Metric.COMPARATIVE_EJR_PLUS,
        "comparative_ejr_plus",
        "Comparative EJR Plus",
    ),
    MetricSeries(
        Metric.COMPARATIVE_EJR_PLUS,
        "comparative_ejr_plus_ts_below_share",
        "Comparative EJR Plus TS Below Share",
    ),
    MetricSeries(
        Metric.POWER_INEQUALITY, "power_inequality", "Power Inequality"
    ),
]


def load_rows(metrics_json_path: Path) -> list[AnalyzerResult]:
    raw = read_from_json(metrics_json_path)
    entries = raw if isinstance(raw, list) else [raw]

    rows = []
    for entry in entries:
        try:
            rows.append(AnalyzerResult.model_validate(entry))
        except Exception as exc:
            logger.warning("Skipping invalid row: %s", exc)
    return rows


def _solver_label(row: AnalyzerResult) -> str:
    return (
        f"{row.solver}_{row.solver_options}"
        if row.solver_options
        else str(row.solver)
    )


# pabulib source names: {city}_{year} or {city}_{year}_{district}
CITY_YEAR_PATTERN = re.compile(
    r"^(?P<city>.+?)_(?P<year>\d{4})(?:_(?P<district>.+))?$"
)


def _city_label(source: str) -> str:
    """Year-agnostic label; districts stay separate from their citywide row."""
    match = CITY_YEAR_PATTERN.match(source)
    if match is None:
        return source
    city = match["city"].capitalize()
    district = match["district"]
    return f"{city} ({district})" if district else city


def _rows_to_frame(rows: list[AnalyzerResult], group_by: str) -> pd.DataFrame:
    records = []
    for row in rows:
        solver_label = _solver_label(row)
        if group_by == "city":
            city_display = _city_label(row.city)
        else:
            city_display = row.city

        for series in METRIC_SERIES:
            metric_dict = getattr(row, series.metric)
            # None (e.g. ejr_plus_degree w/o candidate) -> no record, not 0
            val = metric_dict.get(series.val_key) if metric_dict else None
            if val is None:
                continue
            record = {
                "City": city_display,
                "Solver": solver_label,
                "Metric": series.label,
                "Value": val,
            }
            if group_by == "instance_size_bucket":
                instance_size = (
                    row.INSTANCE_SIZE.get("size")
                    if row.INSTANCE_SIZE
                    else None
                )
                record["Instance Size"] = instance_size
            records.append(record)

        time_record = {
            "City": city_display,
            "Solver": solver_label,
            "Metric": TIME_METRIC,
            "Value": row.time,
        }
        if group_by == "instance_size_bucket":
            instance_size = (
                row.INSTANCE_SIZE.get("size") if row.INSTANCE_SIZE else None
            )
            time_record["Instance Size"] = instance_size
        records.append(time_record)

    return pd.DataFrame(records)


def _apply_filters(df: pd.DataFrame, config: AggregatorConfig) -> pd.DataFrame:
    if config.exclude_cities:
        df = df.loc[~df["City"].isin(config.exclude_cities)]
    if config.include_solvers is not None:
        df = df.loc[df["Solver"].isin(config.include_solvers)]
    return df


def _normalize_relative_to_baseline(
    df: pd.DataFrame,
    metric_label: str,
    baseline_solver: str,
    clip_upper: float,
    new_label: str,
) -> pd.DataFrame:
    mask = df["Metric"] == metric_label
    metric_df = df.loc[mask]
    # groupby+mean (not set_index) so duplicate City rows (e.g. multiple
    # utilities/instance sizes sharing a city) collapse to one scalar
    # baseline instead of crashing the per-row division below.
    baseline = (
        metric_df.loc[metric_df["Solver"].str.startswith(baseline_solver)]
        .groupby("City")["Value"]
        .mean()
    )

    df.loc[mask, "Value"] = df.loc[mask].apply(
        lambda row: (
            row["Value"] / baseline[row["City"]]
            if row["City"] in baseline.index
            else row["Value"]
        ),
        axis=1,
    )
    df.loc[mask, "Value"] = df.loc[mask, "Value"].clip(upper=clip_upper)
    df.loc[mask, "Metric"] = new_label
    return df


def _relative_label(metric_label: str, baseline: str) -> str:
    return f"{metric_label} (rel. to {baseline})"


def _add_zoomed_cost_panel(
    df_agg: pd.DataFrame, cost_label: str
) -> pd.DataFrame:
    cost_rows = df_agg.loc[df_agg["Metric"] == cost_label].copy()
    if cost_rows.empty:
        return df_agg
    q1 = cost_rows["Value"].quantile(0.25)
    q3 = cost_rows["Value"].quantile(0.75)
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    zoomed = cost_rows.loc[
        (cost_rows["Value"] >= lo) & (cost_rows["Value"] <= hi)
    ].copy()
    zoomed["Metric"] = ZOOMED_COST_LABEL
    return pd.concat([df_agg, zoomed], ignore_index=True)


def _mean_value(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    # as_index=False yields a DataFrame at runtime; pandas' inline hints
    # widen groupby reductions to an NDFrame/Series union
    return cast(pd.DataFrame, df.groupby(keys, as_index=False)["Value"].mean())


def _build_bucket_dataframe(
    df: pd.DataFrame, config: AggregatorConfig
) -> pd.DataFrame:
    if config.normalize_baseline is not None:
        baseline = str(config.normalize_baseline)
        for series in METRIC_SERIES:
            if series.normalize:
                df = _normalize_relative_to_baseline(
                    df,
                    series.label,
                    baseline,
                    config.clip_upper,
                    _relative_label(series.label, baseline),
                )

    if df.empty:
        return df

    df["Bucket"] = (
        df["Instance Size"] // config.bucket_size
    ) * config.bucket_size
    df_agg = _mean_value(df, ["Bucket", "Solver", "Metric"])
    df_agg = df_agg.sort_values(by="Bucket")

    if config.normalize_baseline is not None:
        df_agg = _add_zoomed_cost_panel(
            df_agg,
            _relative_label(TOTAL_COST_LABEL, str(config.normalize_baseline)),
        )

    return df_agg


def _build_city_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df_agg = _mean_value(df, ["City", "Solver", "Metric"])
    return df_agg.sort_values(by="City")


def build_dataframe(
    rows: list[AnalyzerResult], config: AggregatorConfig
) -> pd.DataFrame:
    df = _rows_to_frame(rows, config.group_by)
    if df.empty:
        return df

    df = _apply_filters(df, config)
    if df.empty:
        return df

    if config.group_by == "instance_size_bucket":
        return _build_bucket_dataframe(df, config)
    return _build_city_dataframe(df)


def _metric_col_order(df_agg: pd.DataFrame, baseline: str | None) -> list[str]:
    """METRIC_SERIES order (relative labels if normalized, zoomed cost
    right after total cost), time last; only metrics present in df_agg."""
    order = []
    for series in METRIC_SERIES:
        if baseline is not None and series.normalize:
            order.append(_relative_label(series.label, baseline))
            if series.label == TOTAL_COST_LABEL:
                order.append(ZOOMED_COST_LABEL)
        else:
            order.append(series.label)
    order.append(TIME_METRIC)
    present = set(df_agg["Metric"])
    return [metric for metric in order if metric in present]


def _apply_style() -> None:
    sns.set_theme(style="whitegrid", rc={"grid.linestyle": ":"})
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "DejaVu Serif", "serif"],
            "axes.labelsize": 12,
            "axes.titlesize": 12,
            "font.size": 11,
            "legend.fontsize": 11,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "axes.edgecolor": "black",
            "axes.linewidth": 1.0,
        }
    )


def _plot_bucket(
    df_agg: pd.DataFrame, output_path: Path, baseline: str | None
) -> None:
    _apply_style()
    plt.rcParams.update({"lines.linewidth": 1.5, "lines.markersize": 7})

    unique_solvers = sorted(df_agg["Solver"].unique())
    markers_list = ["D", "o", "s", "^", "v", "X", "*"]
    col_order = _metric_col_order(df_agg, baseline)

    g = sns.relplot(
        data=df_agg,
        x="Bucket",
        y="Value",
        col="Metric",
        col_order=col_order,
        hue="Solver",
        style="Solver",
        kind="line",
        markers=markers_list[: len(unique_solvers)],
        dashes=False,
        col_wrap=2,
        height=5,
        aspect=1.5,
        facet_kws={"sharey": False, "sharex": False, "legend_out": False},
        alpha=0.85,
    )

    for ax in g.axes.flat:
        title = ax.get_title()
        clean_title = title.split("=")[-1].strip()
        ax.set_title("")
        ax.set_ylabel(clean_title, fontweight="bold")
        ax.set_xlabel("instance size (grouped by bucket)", fontweight="bold")
        if TIME_METRIC in clean_title.lower():
            ax.set_yscale("log")
        ax.set_axisbelow(True)

    if g.legend:
        g.legend.remove()
    handles, labels = g.axes[0].get_legend_handles_labels()
    g.fig.legend(
        handles,
        labels,
        # just below the grid (fixed bottom margin leaves a gap on tall
        # grids); bbox_inches="tight" keeps it in the saved figure
        loc="upper center",
        bbox_to_anchor=(0.5, 0.0),
        ncol=len(unique_solvers),
        frameon=True,
        edgecolor="black",
        fancybox=False,
    )
    g.fig.subplots_adjust(wspace=0.25, hspace=0.3)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(g.fig)
    logger.info("Chart saved to %s", output_path)


def _plot_city(df_agg: pd.DataFrame, output_path: Path) -> None:
    _apply_style()

    g = sns.catplot(
        data=df_agg,
        x="City",
        y="Value",
        col="Metric",
        # normalization is bucket-mode only
        col_order=_metric_col_order(df_agg, None),
        hue="Solver",
        kind="bar",
        col_wrap=2,
        height=4,
        aspect=2.0,
        sharey=False,
        sharex=True,
        legend_out=True,
        palette="viridis",
        edgecolor="black",
        alpha=0.9,
    )

    for ax in g.axes.flat:
        title = ax.get_title()
        clean_title = title.split("=")[-1].strip()
        ax.set_title("")
        ax.set_ylabel(clean_title, fontweight="bold")
        ax.set_xlabel("City (Avg. over available years)", fontweight="bold")
        if TIME_METRIC in clean_title.lower():
            ax.set_yscale("log")
        ax.set_axisbelow(True)

    if g.legend:
        g.legend.set_title("Solver")
    g.fig.subplots_adjust(top=0.9, hspace=0.3)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(g.fig)
    logger.info("Chart saved to %s", output_path)


def plot(df: pd.DataFrame, config: AggregatorConfig) -> None:
    if df.empty:
        logger.warning("No data found to plot.")
        return

    output_path = Path(config.output_path)
    if config.group_by == "instance_size_bucket":
        baseline = (
            str(config.normalize_baseline)
            if config.normalize_baseline is not None
            else None
        )
        _plot_bucket(df, output_path, baseline)
    else:
        _plot_city(df, output_path)


def main(config_path: Path) -> Path:
    config = AggregatorConfig.model_validate(read_from_json(config_path))
    rows = load_rows(Path(config.metrics_json_path))
    df = build_dataframe(rows, config)
    plot(df, config)
    return Path(config.output_path)


if __name__ == "__main__":
    result_path = main(Path(sys.argv[1]))
    logger.info("Chart saved", extra={"result_path": str(result_path)})
