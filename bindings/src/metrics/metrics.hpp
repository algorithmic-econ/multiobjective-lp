#pragma once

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

// Candidate is selected iff its value is exactly 1 (= python `_selected`);
// valid for every id, objective-only ones included
inline bool is_selected(const SolvedInstance& instance, CandidateId id) {
  return instance.candidate_values[id] == 1;
}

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

}  // namespace metrics
