#pragma once

// Exact completion feasibility over binary PB programs (no pybind inside:
// runs with GIL released). Mirrors solvers election_solver.py
// FeasibilityChecker: no GE row -> lp.valid() of the current assignment;
// GE present -> does a 0/1 completion exist with selected + candidate = 1
// (completion MIP, rows without items dropped, as python does).

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace feasibility {

using Index = uint32_t;

enum class Sense { LE, EQ, GE };

// pulp LpConstraint: value = constant + sum(coef * x); LE: value <= 0,
// EQ: value == 0, GE: value >= 0.
struct Row {
  Sense sense;
  double constant;
  std::vector<std::pair<Index, double>> items;  // (column, coef)
};

enum class BackendKind { Highs, Gurobi };

struct BackendConfig {
  BackendKind kind = BackendKind::Highs;
  std::string gurobi_library;  // path to libgurobi (Gurobi only)
  bool shortcuts = true;       // exact prefilter / witness pool / repair
  int force_mismatch = 0;      // test hook: treat N MIP witnesses as wrong
};

// Witness recheck tolerance: |violation| <= kRelTol * max(1, |constant|).
constexpr double kRelTol = 1e-9;

class CompletionBackend;

class FeasibilityOracle {
 public:
  // columns 0..n_columns-1; only some of them are ever selected
  FeasibilityOracle(std::vector<Row> rows, size_t n_columns,
                    BackendConfig config);
  ~FeasibilityOracle();
  FeasibilityOracle(const FeasibilityOracle&) = delete;
  FeasibilityOracle& operator=(const FeasibilityOracle&) = delete;

  // feasible with selected + `candidate` set to 1
  bool check(Index candidate);
  void select(Index candidate);

  bool has_lower_bound() const { return has_ge_; }
  int mismatches() const { return mismatches_; }
  int backend_solves() const { return backend_solves_; }

 private:
  bool check_valid(Index candidate) const;
  bool prefilter_infeasible(Index candidate) const;
  bool witness_pool_hit(Index candidate);
  bool greedy_repair(Index candidate);
  bool backend_check(Index candidate);
  bool verify(const std::vector<char>& x) const;
  void add_witness(std::vector<char> witness);

  // verified completion + its per-row values (constant + sum)
  struct Witness {
    std::vector<char> x;
    std::vector<double> value;
  };
  bool extends(const Witness& witness, Index candidate) const;
  static void extend(Witness& witness, Index candidate,
                     const std::vector<std::pair<size_t, double>>& column);

  std::vector<Row> rows_;  // all rows (no-GE path)
  size_t n_columns_;
  BackendConfig config_;
  bool has_ge_ = false;
  std::vector<char> selected_;

  // GE path
  std::vector<Row> mip_rows_;  // rows with items
  std::vector<char> prefilter_row_;  // LE/EQ row with all coefs >= 0
  std::vector<double> selected_value_;  // per mip row: constant + selected
  std::vector<std::vector<std::pair<size_t, double>>> columns_;  // (row, coef)
  std::vector<Witness> witnesses_;  // verified, contain selected_
  std::unique_ptr<CompletionBackend> backend_;
  int forced_left_ = 0;
  int mismatches_ = 0;
  int backend_solves_ = 0;
};

}  // namespace feasibility
