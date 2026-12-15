#include <algorithm>
#include <format>
#include <numeric>
#include <stdexcept>

#include "metrics.hpp"

namespace metrics {

namespace {

double checked_budget(const SolvedInstance& instance) {
  if (!instance.total_budget.has_value()) {
    throw std::invalid_argument(instance.budget_error);
  }
  return *instance.total_budget;
}

// EJR+ failure count for given per-voter satisfaction (aligned with
// instance.voters; mirrors python _ejr_plus_failures)
size_t ejr_plus_failures(const SolvedInstance& instance, double budget,
                         const std::vector<double>& satisfaction,
                         bool up_to_one) {
  const size_t n = instance.voters.size();
  const double total_weight = instance.total_weight;

  std::vector<VoterId> order(n);
  std::iota(order.begin(), order.end(), 0);
  std::stable_sort(order.begin(), order.end(), [&](VoterId a, VoterId b) {
    return satisfaction[a] < satisfaction[b];
  });

  // approvers[c] = (satisfaction, weight) of voters with c in their
  // objective, ascending satisfaction (filled in sorted voter order)
  struct Approver {
    double satisfaction;
    double weight;
  };
  std::vector<std::vector<Approver>> approvers(
      instance.num_problem_candidates);
  for (VoterId v : order) {
    for (const SolvedInstance::Term& term : instance.voters[v].terms) {
      if (term.candidate < instance.num_problem_candidates) {
        approvers[term.candidate].push_back(
            {satisfaction[v], instance.voters[v].weight});
      }
    }
  }

  size_t failures = 0;
  for (CandidateId c = 0; c < instance.num_problem_candidates; c++) {
    if (is_selected(instance, c) || approvers[c].empty()) {
      continue;
    }
    double cost = 0;
    if (up_to_one) {
      if (!instance.candidate_costs[c].has_value()) {
        throw std::invalid_argument(std::format(
            "Candidate {} has no cost (not in PB constraint)",
            instance.candidate_names[c]));
      }
      cost = *instance.candidate_costs[c];
    }
    // weight w == w identical voters: checking only the largest coalition
    // (strictest threshold) is equivalent
    double coalition = 0;
    for (const Approver& approver : approvers[c]) {
      coalition += approver.weight;
      const double threshold = (coalition / total_weight) * budget - cost;
      if (!(approver.satisfaction >= threshold)) {
        failures++;
        break;
      }
    }
  }
  return failures;
}

}  // namespace

size_t ejr_plus(const SolvedInstance& instance, bool up_to_one) {
  const double budget = checked_budget(instance);
  const size_t n = instance.voters.size();
  std::vector<double> satisfaction(n);
  for (size_t i = 0; i < n; i++) {
    satisfaction[i] = voter_value(instance, instance.voters[i]);
  }
  return ejr_plus_failures(instance, budget, satisfaction, up_to_one);
}

size_t ejr_plus_up_to_best(const SolvedInstance& instance) {
  const double budget = checked_budget(instance);
  const size_t n = instance.voters.size();
  std::vector<double> satisfaction(n);
  for (size_t i = 0; i < n; i++) {
    const SolvedInstance::Voter& voter = instance.voters[i];
    // python max([0.0, *coefs]): first maximum wins, as std::max
    double best = 0.0;
    for (const SolvedInstance::Term& term : voter.terms) {
      if (!is_selected(instance, term.candidate)) {
        best = std::max(best, term.coef);
      }
    }
    satisfaction[i] = voter_value(instance, voter) + best;
  }
  return ejr_plus_failures(instance, budget, satisfaction, false);
}

}  // namespace metrics
