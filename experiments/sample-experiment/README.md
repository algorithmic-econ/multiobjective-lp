# Self-contained experiment example

---

### 0. Setup

Requires Python 3.13+ (CI: 3.13, 3.14), Poetry 2.x and a C++20 toolchain (bindings are built
from source, see [bindings README](../../bindings/README.md)).

```shell
$ cd {repository_root}/experiments
$ poetry install
```

### 1. Experiment is defined by configuration file

Experiment consists of set of runner configs, where, one runner config describes single instances of Multi-objective LP together with the input data.
Config schema = Pydantic models in [model.py](../src/helpers/runners/model.py); unknown keys are rejected.

#### 1.1 Example [config](experiment-config.jsonc) defines the following experiment:
* `concurrency: 3`, number of problems from runner config list to run concurrently,
* `experiment_results_base_path: "results/sample-experiment/"`, path to directory where results are going to be saved,
* `"runner_configs": [{...}, ...]`, list of configurations describing instances of Multi-objective LP.

```json
{
  "concurrency": 3,
  "experiment_results_base_path": "results/sample-experiment/",
  "runner_configs": [
    {
      "solver_type": "MES_ADD1",
      "source_type": "PABUTOOLS",
      "utility_type": "COST",
      "source_directory_path": "input/krakow_2024"
    },
    {
      "solver_type": "MES_ADD1",
      "source_type": "PABUTOOLS",
      "utility_type": "COST_ORDINAL",
      "source_directory_path": "input/krakow_2024",
      "constraints_configs_path": "empty-constraints-config.jsonc"
    }
  ]
}
```

#### 1.2 Single runner config defines the following problem and data:

* `solver_type: "MES_ADD1"` - which solver to use: `GREEDY`, `PHRAGMEN`, `SUMMING`, `MES_ADD1`, `MES_UTILS`, `MES_CONSTRAINT`, `MES_EXPONENTIAL`, `STV`, `EXPANDING_APPROVALS`, `SOLID_COALITION_REFINEMENT` (see [solver_strategy.py](../src/helpers/runners/solver_strategy.py)),
* `source_type: "PABUTOOLS"` - format and type of input data, see [source_strategy.py](../src/helpers/runners/source_strategy.py) for other values,
* `utility_type: "COST"` - optional utility function type (`COST`, `APPROVAL`, `ORDINAL`, `CUMULATIVE`, `COST_ORDINAL`, `COST_CUMULATIVE`), auto-detected from input if omitted,
* `source_directory_path: "input/krakow_2024"` - path to directory with input data, or path to single `.pb` file,
* `constraints_configs_path: "empty-constraints-config.jsonc"` - optional path to constraints config file (see 1.3),
* `constraints_configs: [...]` - optional inline constraints list, alternative to file path (see 1.3). Inline takes priority over file path.
```json
{
  "solver_type": "MES_ADD1",
  "source_type": "PABUTOOLS",
  "utility_type": "COST",
  "source_directory_path": "input/krakow_2024",
  "constraints_configs_path": "empty-constraints-config.jsonc"
}
```

##### Optional runner configuration
* `solver_options: {...}` - solver constructor kwargs, e.g., `{"use_gurobi": true}` for `SUMMING`, `{"kappa": 0.0}` for `PHRAGMEN`, `{"budget_init": 1000}` for `MES_EXPONENTIAL` (required there). See [solvers README](../../solvers/README.md#solvers) for all options.
* `deduplicate_objectives: false` - merge identical voter objectives into one weighted objective.
* `results_base_path` - override `experiment_results_base_path` for this runner config.

##### Compact config
Instead of listing `runner_configs`, set `"compact_config": true` and provide
`runner_configs_generator` (`solvers`, `source_type`, `sources`, optional
`constraints_configs_path`, `deduplicate_objectives`); runner configs are
expanded from it (`CompactExperimentConfig` in [model.py](../src/helpers/runners/model.py)).

#### 1.3 [OPTIONAL] Constraints config

* Optional list of constraints applied to the Multi-objective LP.
* Provided inline via `constraints_configs` in runner config, or via file path in `constraints_configs_path`. Inline takes priority; if neither is set, no constraints are added.
* Each constraint (`ConstraintConfig`) has fields:
  * `key`: `"CATEGORY"` or `"DISTRICT"`
  * `value`: specific category/district name or `"*"` for all
  * `bound`: `"UPPER"` or `"LOWER"`
  * `budget_ratio` (optional float): fraction of total budget
  * `strategy` (optional): dynamically computed bound, `district_budget_minus_max`, `category_vote_share` or `category_cost_share`
* Either `budget_ratio` or `strategy` must be provided.
* If given `value` is not present in the input data, the constraint is ignored.
  ```json
  [
    {"key": "CATEGORY", "value": "education", "bound": "LOWER", "budget_ratio": 0.15},
    {"key": "DISTRICT", "value": "*", "bound": "LOWER", "strategy": "district_budget_minus_max"}
  ]
  ```

### 2. Input

* Input files are stored in directory `input`.
* Source pabulib links are in `input/*/link.txt`; download other instances there or use your own data.

### 3. Run experiment
```shell
$ cd {repository_root}/experiments/sample-experiment
$ poetry run ./run.sh
```

### 4. Results
* Results are stored under the path defined in the experiment config `experiment_results_base_path` (gitignored)
* Each Multi-objective LP instance generates a run directory with two files
  * `meta.json` - metadata and results (written last, marks run complete)
  * `problem.lp` - LP definition
  * Run directory name has the following structure (see [result_naming.py](../src/helpers/utils/result_naming.py))
    ```
    {run_id}_{data_source}_{utility_type}_{solver_type}_{key_hash}/
    ```
    Where
    * `run_id` is a uuid7 - time-ordered, so dirs sort by execution datetime
    * `data_source` is the last segment of `source_directory_path` (without `.pb`)
    * `utility_type` and `solver_type` are based on runner config
    * `key_hash` is a hash of the cache key (see [result_cache.py](../src/helpers/utils/result_cache.py))
    * everything before `key_hash` is for humans only and never parsed
  * Example:
    ```
    01a192d5-3ed7-7c06-b102-5365b824df3a_krakow_2024_COST_MES_ADD1_e64b7c573f20/
      meta.json
      problem.lp
    ```
* Rerun skips already-solved problems (result cache keyed by `key_hash`); delete `results/` to force re-solve.
* Results from older layout (`meta_*.json` / `problem_*.lp`): migrate with
  `python ../src/rehash_results.py results/sample-experiment [--dry-run]`.


### 5. Define analyzer configuration
Analyzer configuration file defines (see [example](sample-analysis-config.jsonc)):
* `analyzer_result_path` - base path for saving analyzer results.
* `experiment_results_base_path` - experiment results directory as data source (from previous steps).
* `metrics` - list of metrics (`Metric` values, see [analyzers README](../../analyzers/README.md#metrics)): `EXCLUSION_RATIO`, `SUM_OBJECTIVES`, `EJR_PLUS`, `CONSTRAINTS`, `INSTANCE_SIZE`, `TOTAL_COST`,
  `AVG_SATISFACTION`, `AVG_SCORE_SATISFACTION`, `AVG_CUMULATIVE_SATISFACTION`, `AVG_CUMULATIVE_SCORE_SATISFACTION`, `AVG_COST`, `BUDGET_EXHAUSTION`,
  `EJR_PLUS_STRICT`, `EJR_PLUS_UP_TO_BEST`, `EJR_PLUS_DEGREE`, `POWER_INEQUALITY`, `STRONG_EJR_PLUS`, `STRONG_EJR_PLUS_STRICT`, `COMPARATIVE_EJR_PLUS`,
  native twins `EXCLUSION_RATIO_NATIVE`, `EJR_PLUS_NATIVE`, `EJR_PLUS_STRICT_NATIVE`, `EJR_PLUS_UP_TO_BEST_NATIVE`, `EJR_PLUS_DEGREE_NATIVE`,
  `STRONG_EJR_PLUS_NATIVE`, `STRONG_EJR_PLUS_STRICT_NATIVE`, `COMPARATIVE_EJR_PLUS_NATIVE`.
  The sample config skips python `STRONG_EJR_PLUS*` (~2 min each) and `COMPARATIVE_EJR_PLUS` (~8 h) per krakow citywide problem; native twins included (`COMPARATIVE_EJR_PLUS_NATIVE` ~1.5–2.5 min).
* `concurrency` - optional number of worker processes (default `3`).
```json
{
  "analyzer_result_path": "results/sample-analysis/",
  "experiment_results_base_path": "results/sample-experiment/",
  "metrics": [
    "EXCLUSION_RATIO", "SUM_OBJECTIVES", "EJR_PLUS", "INSTANCE_SIZE", "TOTAL_COST",
    "AVG_SATISFACTION", "AVG_SCORE_SATISFACTION", "AVG_CUMULATIVE_SATISFACTION",
    "AVG_CUMULATIVE_SCORE_SATISFACTION", "AVG_COST", "BUDGET_EXHAUSTION",
    "EJR_PLUS_STRICT", "EJR_PLUS_UP_TO_BEST", "EJR_PLUS_DEGREE", "POWER_INEQUALITY",
    "EXCLUSION_RATIO_NATIVE", "EJR_PLUS_NATIVE", "EJR_PLUS_STRICT_NATIVE",
    "EJR_PLUS_UP_TO_BEST_NATIVE", "EJR_PLUS_DEGREE_NATIVE",
    "STRONG_EJR_PLUS_NATIVE", "STRONG_EJR_PLUS_STRICT_NATIVE",
    "COMPARATIVE_EJR_PLUS_NATIVE"
  ]
}
```

### 6. Run analyzer
```shell
$ cd {repository_root}/experiments/sample-experiment
$ poetry run ./analyze.sh
```

Analyzer results are available at path provided in config `analyzer_result_path`.
Exit code is `1` if any result failed to analyze (failures are listed in the output).

### 7. Aggregate (plot)
Aggregator config (`AggregatorConfig` in [analyzers/model.py](../src/helpers/analyzers/model.py)):
* `metrics_json_path` - analyzer output json, `output_path` - plot `.png`
* `group_by`: `"city"` or `"instance_size_bucket"` (needs `INSTANCE_SIZE` metric)
* optional: `bucket_size` (10), `exclude_cities`, `include_solvers`, `normalize_baseline` (bucket mode, solver type), `clip_upper` (5.0)
* plots one panel per metric value (`METRIC_SERIES` in [aggregate_results.py](../src/aggregate_results.py)); native twins, `CONSTRAINTS`, `INSTANCE_SIZE` not plotted; `normalize_baseline` rescales only `SUM_OBJECTIVES`, `TOTAL_COST`

```json
{
  "metrics_json_path": "results/sample-analysis/metrics-sample-experiment.json",
  "output_path": "results/sample-plot.png",
  "group_by": "instance_size_bucket",
  "bucket_size": 50,
  "normalize_baseline": "MES_ADD1"
}
```
```shell
$ cd {repository_root}/experiments/sample-experiment
$ poetry run python ../src/aggregate_results.py aggregator-config.json
```
