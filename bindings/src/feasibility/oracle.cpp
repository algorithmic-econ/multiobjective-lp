#include "oracle.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

#include "backend.hpp"

namespace feasibility {

namespace {

constexpr size_t kWitnessPoolSize = 32;

inline double row_tol(const Row& row) {
  return kRelTol * std::max(1.0, std::abs(row.constant));
}

inline bool row_ok(const Row& row, double value) {
  const double tol = row_tol(row);
  switch (row.sense) {
    case Sense::LE:
      return value <= tol;
    case Sense::EQ:
      return std::abs(value) <= tol;
    case Sense::GE:
      return value >= -tol;
  }
  return false;
}

}  // namespace

FeasibilityOracle::FeasibilityOracle(std::vector<Row> rows, size_t n_columns,
                                     BackendConfig config)
    : rows_(std::move(rows)),
      n_columns_(n_columns),
      config_(std::move(config)),
      selected_(n_columns, 0) {
  for (const Row& row : rows_) {
    for (const auto& [c, coef] : row.items) {
      if (c >= n_columns_) {
        throw std::invalid_argument("feasibility: column out of range");
      }
    }
    has_ge_ = has_ge_ || row.sense == Sense::GE;
  }
  if (!has_ge_) {
    return;
  }

  // python FeasibilityChecker: rows without variables are not added
  for (const Row& row : rows_) {
    if (!row.items.empty()) {
      mip_rows_.push_back(row);
    }
  }
  columns_.resize(n_columns_);
  for (size_t r = 0; r < mip_rows_.size(); r++) {
    const Row& row = mip_rows_[r];
    bool nonnegative = row.sense != Sense::GE;
    for (const auto& [c, coef] : row.items) {
      columns_[c].emplace_back(r, coef);
      nonnegative = nonnegative && coef >= 0;
    }
    prefilter_row_.push_back(nonnegative);
    selected_value_.push_back(row.constant);
  }

  forced_left_ = config_.force_mismatch;
  backend_ = config_.kind == BackendKind::Gurobi
                 ? make_gurobi_backend(mip_rows_, n_columns_,
                                       config_.gurobi_library)
                 : make_highs_backend(mip_rows_, n_columns_);
}

FeasibilityOracle::~FeasibilityOracle() = default;

bool FeasibilityOracle::check(Index candidate) {
  if (candidate >= n_columns_) {
    throw std::invalid_argument("feasibility: candidate out of range");
  }
  if (!has_ge_) {
    return check_valid(candidate);
  }
  if (config_.shortcuts) {
    if (prefilter_infeasible(candidate)) {
      return false;
    }
    if (witness_pool_hit(candidate) || greedy_repair(candidate)) {
      return true;
    }
  }
  return backend_check(candidate);
}

void FeasibilityOracle::select(Index candidate) {
  if (candidate >= n_columns_) {
    throw std::invalid_argument("feasibility: candidate out of range");
  }
  if (selected_[candidate]) {
    return;
  }
  selected_[candidate] = 1;
  if (!has_ge_) {
    return;
  }
  for (const auto& [r, coef] : columns_[candidate]) {
    selected_value_[r] += coef;
  }
  // keep witnesses alive: extend by `candidate` where still feasible
  std::vector<Witness> kept;
  for (Witness& witness : witnesses_) {
    if (!witness.x[candidate]) {
      if (!extends(witness, candidate)) {
        continue;
      }
      extend(witness, candidate, columns_[candidate]);
    }
    kept.push_back(std::move(witness));
  }
  witnesses_ = std::move(kept);
}

// lp.valid() with selected + candidate = 1, rest 0 (LE / EQ only, strict)
bool FeasibilityOracle::check_valid(Index candidate) const {
  for (const Row& row : rows_) {
    double value = row.constant;
    for (const auto& [c, coef] : row.items) {
      if (selected_[c] || c == candidate) {
        value += coef;
      }
    }
    const bool valid =
        row.sense == Sense::EQ ? std::abs(value) <= 0 : value <= 0;
    if (!valid) {
      return false;
    }
  }
  return true;
}

// LE / EQ row with coefs >= 0 already above its bound: no completion fixes it
bool FeasibilityOracle::prefilter_infeasible(Index candidate) const {
  std::vector<double> value = selected_value_;
  if (!selected_[candidate]) {
    for (const auto& [r, coef] : columns_[candidate]) {
      value[r] += coef;
    }
  }
  for (size_t r = 0; r < mip_rows_.size(); r++) {
    if (prefilter_row_[r] && value[r] > row_tol(mip_rows_[r])) {
      return true;
    }
  }
  return false;
}

// some witness W (contains selected) with candidate in W, or W + candidate
// still satisfying every row of candidate's column (other rows unchanged)
bool FeasibilityOracle::witness_pool_hit(Index candidate) {
  for (const Witness& witness : witnesses_) {
    if (witness.x[candidate]) {
      return true;
    }
  }
  for (const Witness& witness : witnesses_) {
    if (extends(witness, candidate)) {
      Witness extended = witness;
      extend(extended, candidate, columns_[candidate]);
      witnesses_.push_back(std::move(extended));
      if (witnesses_.size() > kWitnessPoolSize) {
        witnesses_.erase(witnesses_.begin());
      }
      return true;
    }
  }
  return false;
}

bool FeasibilityOracle::extends(const Witness& witness,
                                Index candidate) const {
  for (const auto& [r, coef] : columns_[candidate]) {
    if (!row_ok(mip_rows_[r], witness.value[r] + coef)) {
      return false;
    }
  }
  return true;
}

void FeasibilityOracle::extend(
    Witness& witness, Index candidate,
    const std::vector<std::pair<size_t, double>>& column) {
  witness.x[candidate] = 1;
  for (const auto& [r, coef] : column) {
    witness.value[r] += coef;
  }
}

// Add columns covering GE deficits (best deficit cover per LE slack used)
// while every LE row stays within bound; exact verify of the result.
bool FeasibilityOracle::greedy_repair(Index candidate) {
  std::vector<char> x = selected_;
  std::vector<double> value = selected_value_;
  if (!x[candidate]) {
    x[candidate] = 1;
    for (const auto& [r, coef] : columns_[candidate]) {
      value[r] += coef;
    }
  }

  const size_t rows = mip_rows_.size();
  std::vector<Index> pool;  // free columns helping some deficit GE row
  std::vector<char> pooled(n_columns_, 0);
  while (true) {
    pool.clear();
    for (size_t r = 0; r < rows; r++) {
      const Row& row = mip_rows_[r];
      if (row.sense != Sense::GE || row_ok(row, value[r])) {
        continue;
      }
      for (const auto& [c, coef] : row.items) {
        if (coef > 0 && !x[c] && !pooled[c]) {
          pooled[c] = 1;
          pool.push_back(c);
        }
      }
    }
    if (pool.empty()) {
      break;  // no deficit left (or none coverable: verify decides)
    }
    std::ranges::sort(pool);  // lowest index wins ties
    for (const Index c : pool) {
      pooled[c] = 0;
    }

    double best_score = 0;
    size_t best = n_columns_;
    for (const Index j : pool) {
      double reduction = 0;
      double usage = 0;
      bool allowed = true;
      for (const auto& [r, coef] : columns_[j]) {
        const Row& row = mip_rows_[r];
        const double after = value[r] + coef;
        if (row.sense == Sense::GE) {
          if (value[r] < 0 && coef > 0) {
            reduction += std::min(coef, -value[r]);
          }
        } else if (row.sense == Sense::LE) {
          if (!row_ok(row, after)) {
            allowed = false;
            break;
          }
          if (coef > 0) {
            usage = std::max(usage, coef / std::max(-value[r], 1e-300));
          }
        } else if (prefilter_row_[r] && !row_ok(row, after)) {
          allowed = false;  // EQ row with coefs >= 0 would overshoot
          break;
        }
      }
      if (!allowed || reduction <= 0) {
        continue;
      }
      const double score = reduction / (usage + 1e-12);
      if (score > best_score) {
        best_score = score;
        best = j;
      }
    }
    if (best == n_columns_) {
      return false;
    }
    x[best] = 1;
    for (const auto& [r, coef] : columns_[best]) {
      value[r] += coef;
    }
  }

  if (!verify(x)) {
    return false;
  }
  add_witness(std::move(x));
  return true;
}

bool FeasibilityOracle::backend_check(Index candidate) {
  std::vector<char> fixed = selected_;
  fixed[candidate] = 1;
  std::vector<char> witness;

  const auto witness_ok = [&]() {
    bool ok = verify(witness);
    for (size_t j = 0; ok && j < n_columns_; j++) {
      ok = !fixed[j] || witness[j];
    }
    if (forced_left_ > 0) {
      forced_left_--;
      ok = false;
    }
    return ok;
  };

  backend_solves_++;
  if (backend_->solve(fixed, witness) == Status::Infeasible) {
    return false;
  }
  if (!witness_ok()) {
    // solver tolerance accepted an exactly-infeasible point: retry tight
    mismatches_++;
    backend_->tighten();
    backend_solves_++;
    if (backend_->solve(fixed, witness) == Status::Infeasible) {
      return false;
    }
    if (!witness_ok()) {
      throw std::runtime_error(
          "feasibility: MIP witness fails exact check after tightened "
          "re-solve (numerically ill-posed constraints)");
    }
  }
  if (config_.shortcuts) {
    add_witness(std::move(witness));
  }
  return true;
}

bool FeasibilityOracle::verify(const std::vector<char>& x) const {
  for (const Row& row : mip_rows_) {
    double value = row.constant;
    for (const auto& [c, coef] : row.items) {
      if (x[c]) {
        value += coef;
      }
    }
    if (!row_ok(row, value)) {
      return false;
    }
  }
  return true;
}

void FeasibilityOracle::add_witness(std::vector<char> witness) {
  if (witnesses_.size() >= kWitnessPoolSize) {
    witnesses_.erase(witnesses_.begin());
  }
  Witness entry{std::move(witness), {}};
  for (const Row& row : mip_rows_) {
    double value = row.constant;
    for (const auto& [c, coef] : row.items) {
      if (entry.x[c]) {
        value += coef;
      }
    }
    entry.value.push_back(value);
  }
  witnesses_.push_back(std::move(entry));
}

}  // namespace feasibility
