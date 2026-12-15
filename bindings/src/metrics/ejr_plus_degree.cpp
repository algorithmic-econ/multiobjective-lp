#include <algorithm>
#include <format>
#include <stdexcept>

#include "metrics.hpp"

namespace metrics {

std::optional<double> ejr_plus_degree(const SolvedInstance& instance) {
  const double budget = checked_budget(instance);
  if (budget == 0) {
    throw std::invalid_argument("PB constraint has budget 0");
  }
  // unreachable (snapshot PB covers every problem candidate); python
  // reports the first missing name in sorted order
  std::vector<std::string> missing;
  for (CandidateId c = 0; c < instance.num_problem_candidates; c++) {
    if (!is_selected(instance, c) && !instance.candidate_costs[c]) {
      missing.push_back(instance.candidate_names[c]);
    }
  }
  if (!missing.empty()) {
    throw std::invalid_argument(
        std::format("Variable {} has no PB cost",
                    *std::min_element(missing.begin(), missing.end())));
  }

  const double total_weight = instance.total_weight;
  const std::vector<std::vector<Approver>> approvers =
      sorted_approvers(instance, voter_values(instance));

  std::optional<double> lowest;
  for (CandidateId c = 0; c < instance.num_problem_candidates; c++) {
    if (is_selected(instance, c)) {
      continue;
    }
    const double cost = *instance.candidate_costs[c];
    double coalition = 0.0;
    // every prefix, not only the full coalition (no break)
    for (const Approver& approver : approvers[c]) {
      coalition += approver.weight;
      const double degree = (approver.satisfaction + cost) /
                            ((coalition / total_weight) * budget);
      if (!lowest.has_value() || degree < *lowest) {
        lowest = degree;
      }
    }
  }
  return lowest;
}

}  // namespace metrics
