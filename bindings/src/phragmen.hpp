#pragma once

// Pure core (no pybind / Python API inside: runs with GIL released).
// 1:1 port of solvers muoblpsolvers/phragmen.py::phragmen_cardinal.

#include <cstdint>
#include <optional>
#include <utility>
#include <vector>

#include "feasibility/oracle.hpp"

namespace phragmen {

using Index = feasibility::Index;

struct Input {
  std::vector<double> weights;  // per voter
  // per candidate, in python `election["profile"]` order
  std::vector<double> costs;
  std::vector<std::vector<std::pair<Index, double>>> profile;  // (voter, u)
  // pulp constraints over columns: 0..m-1 = profile candidates, m.. =
  // other PB variables (never selected, free in the GE completion MIP).
  // No GE -> lp.valid() (strict); GE -> completion feasibility.
  std::vector<feasibility::Row> constraints;
  size_t n_columns = 0;  // >= profile.size()
  feasibility::BackendConfig feasibility;
};

struct Options {
  bool increasing_scalings = false;
  double kappa = 1.0;
  bool bos_version = false;
  double eps = 1e-6;
  std::optional<double> time_limit;  // seconds
};

struct Result {
  std::vector<Index> rank;  // candidate indices, selection order
  bool timed_out = false;
  int feasibility_mismatches = 0;  // MIP witness re-solves (warn)
};

Result solve(const Input& input, const Options& options);

}  // namespace phragmen
