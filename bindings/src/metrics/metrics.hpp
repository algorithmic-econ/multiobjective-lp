#pragma once

#include <optional>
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

}  // namespace metrics
