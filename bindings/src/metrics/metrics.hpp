#pragma once

#include <cmath>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "solved_instance.hpp"

namespace metrics {

// Objective value of a voter: constant + sum of varValue * coef, accumulated
// in pulp dict order (same as LpAffineExpression.value() -> bit-identical)
inline double voter_value(const SolvedInstance& instance,
                          const SolvedInstance::Voter& voter) {
  double s = voter.constant;
  for (const SolvedInstance::Term& term : voter.terms) {
    s += instance.candidate_values[term.candidate] * term.coef;
  }
  return s;
}

// python builtin sum() of floats (start int 0). CPython >= 3.12 uses
// Neumaier compensated summation, not left-to-right `+`: same ops in the
// same order -> bit-identical (0.1, 0.2, 0.3 -> 0.6, naive 0.6000000000000001)
class PythonSum {
 public:
  void add(double x) {
    if (!started_) {
      sum_ = 0.0 + x;
      started_ = true;
      return;
    }
    const double t = sum_ + x;
    if (std::fabs(sum_) >= std::fabs(x)) {
      compensation_ += (sum_ - t) + x;
    } else {
      compensation_ += (x - t) + sum_;
    }
    sum_ = t;
  }
  double value() const {
    return compensation_ != 0 && std::isfinite(compensation_)
               ? sum_ + compensation_
               : sum_;
  }

 private:
  double sum_ = 0.0;
  double compensation_ = 0.0;
  bool started_ = false;
};

// = python `_selected`
inline bool is_selected(const SolvedInstance& instance, CandidateId id) {
  return instance.candidate_values[id] == 1;
}

// --- shared EJR+ helpers (ejr_plus.cpp) ---

// PB budget; throws std::invalid_argument(budget_error) if none/ambiguous
double checked_budget(const SolvedInstance& instance);

// voter_value of every voter, in voter order
std::vector<double> voter_values(const SolvedInstance& instance);

struct Approver {
  double satisfaction;
  double weight;
};

// approvers[c] for c < num_problem_candidates: voters with c in their
// objective (key presence), ascending satisfaction, ties in voter order
// (python stable sort)
std::vector<std::vector<Approver>> sorted_approvers(
    const SolvedInstance& instance, const std::vector<double>& satisfaction);

// --- shared strong / comparative EJR+ helpers (strong_ejr_plus.cpp) ---

// objective term kept by filtered_terms; pos = index in voter.terms
struct UtilityTerm {
  CandidateId candidate;
  double u;
  size_t pos;
};

// a voter's term for one unselected problem candidate
struct CandidateTerm {
  VoterId voter;
  double u;
  size_t pos;
};

// Terms with u != 0 (positive_only: u > 0), split for W ∪ {c} sweeps:
// selected[v] = voter v's terms of selected candidates (ALL ids, incl.
// objective-only) in objective order; unselected[c] (c <
// num_problem_candidates, unselected) = c's terms, ascending voter.
// Splicing c's term at its pos into selected[v] rebuilds python's
// `[(x, u) for x, u in util.items() if x in W ∪ {c}]` order.
struct FilteredTerms {
  std::vector<std::vector<UtilityTerm>> selected;
  std::vector<std::vector<CandidateTerm>> unselected;
};
FilteredTerms filtered_terms(const SolvedInstance& instance,
                             bool positive_only);

// ValueError "<prefix> <name> has no PB cost" for the first missing name in
// sorted order (python checks names sorted); no-op if none missing
void throw_first_missing(const std::vector<std::string>& missing,
                         std::string_view prefix);

// --- metrics ---

// Fraction of voters whose objective value is exactly zero.
// Pybind-free: safe to call with the GIL released.
double exclusion_ratio(const SolvedInstance& instance);

// Number of unelected candidates (from prob.variables()) violating EJR+:
// walking approvers by ascending satisfaction, the k-th one has
// satisfaction < (k / n) * budget - (up_to_one ? cost : 0).
// Pybind-free: safe to call with the GIL released.
size_t ejr_plus(const SolvedInstance& instance, bool up_to_one);

// Strict EJR+ failures (no cost subtracted) where voter satisfaction is
// voter_value + max(0, max coef of an unselected candidate in the
// objective), objective-only candidates included in the max (pabulib
// ejr_plus_violations_up_to_best).
// Pybind-free: safe to call with the GIL released.
size_t ejr_plus_up_to_best(const SolvedInstance& instance);

// pabulib ejr_plus_degree: min over unselected problem candidates c and
// every prefix of c's approvers (ascending satisfaction, k = sum of
// weights) of (sat + cost_c) / ((k / n) * budget); nullopt if no
// unselected candidate has an approver. Throws on budget 0.
// Pybind-free: safe to call with the GIL released.
std::optional<double> ejr_plus_degree(const SolvedInstance& instance);

// pabulib strong_ejr_plus_violations: unselected problem candidates c for
// which, with W ∪ {c}, voters paying for every x ∝ utility at price
// min(cost_x / sat_x, cost_c / sat_c) leave some approver of c active
// while nobody pays more than budget / n (c's own share in the pay only if
// up_to_one). Throws if a selected candidate has no PB cost or there are
// no voters.
// Pybind-free: safe to call with the GIL released.
size_t strong_ejr_plus(const SolvedInstance& instance, bool up_to_one);

struct ComparativeEjrPlus {
  size_t failures;
  size_t below_share;
};

// pabulib comparative_ejr_plus_violations. EJR timestamp ts of c = per-voter
// pay at which c's approvers buy c (W for selected c, W ∪ {c} otherwise;
// voters pay u_x * min(cost_x / sat_x, c's) for x, rounds drop voters paying
// >= ts, none -> ts = max pay, until no approver of c is left; inf if c has
// no approver). failures: pairs (unselected c2, selected c1) where, dropping
// selected by descending ts (tie: name), c2 fits in budget after c1 and
// ts[c2] < ts[c1]; below_share: unselected c with ts < budget / n. Throws
// as strong_ejr_plus.
// Pybind-free: safe to call with the GIL released.
ComparativeEjrPlus comparative_ejr_plus(const SolvedInstance& instance);

}  // namespace metrics
