#include <algorithm>
#include <cstdint>
#include <format>
#include <stdexcept>

#include "metrics.hpp"

namespace metrics {

FilteredTerms filtered_terms(const SolvedInstance& instance,
                             bool positive_only) {
  // u != 0 keeps NaN, as python's truthiness filter
  auto keep = [positive_only](double u) {
    return positive_only ? u > 0 : u != 0;
  };
  FilteredTerms result;
  result.selected.resize(instance.voters.size());
  result.unselected.resize(instance.num_problem_candidates);
  for (VoterId v = 0; v < instance.voters.size(); v++) {
    const std::vector<SolvedInstance::Term>& terms = instance.voters[v].terms;
    for (size_t pos = 0; pos < terms.size(); pos++) {
      const SolvedInstance::Term& term = terms[pos];
      if (!keep(term.coef)) {
        continue;
      }
      if (is_selected(instance, term.candidate)) {
        result.selected[v].push_back({term.candidate, term.coef, pos});
      } else if (term.candidate < instance.num_problem_candidates) {
        result.unselected[term.candidate].push_back({v, term.coef, pos});
      }
    }
  }
  return result;
}

namespace {

// python reports the first missing name in sorted order
void throw_first_missing(std::vector<std::string>& missing,
                         std::string_view prefix) {
  if (!missing.empty()) {
    throw std::invalid_argument(
        std::format("{} {} has no PB cost", prefix,
                    *std::min_element(missing.begin(), missing.end())));
  }
}

}  // namespace

size_t strong_ejr_plus(const SolvedInstance& instance, bool up_to_one) {
  // python: _pb_costs (PB validation) before the cost checks
  const double budget = checked_budget(instance);
  const size_t num_candidates = instance.candidate_names.size();
  std::vector<CandidateId> selected_ids;
  std::vector<std::string> missing;
  for (CandidateId x = 0; x < num_candidates; x++) {
    if (is_selected(instance, x)) {
      selected_ids.push_back(x);
      if (!instance.candidate_costs[x]) {
        missing.push_back(instance.candidate_names[x]);
      }
    }
  }
  throw_first_missing(missing, "Selected variable");
  // unreachable (snapshot PB covers every problem candidate)
  for (CandidateId c = 0; c < instance.num_problem_candidates; c++) {
    if (!is_selected(instance, c) && !instance.candidate_costs[c]) {
      missing.push_back(instance.candidate_names[c]);
    }
  }
  throw_first_missing(missing, "Variable");
  const size_t n = instance.voters.size();
  if (n == 0) {
    // python: ZeroDivisionError (B / 0)
    throw std::invalid_argument(
        "Cannot compute strong EJR+: no objectives");
  }
  const double threshold = budget / instance.total_weight;

  const FilteredTerms terms = filtered_terms(instance, false);
  // sat of selected x is accumulated in voter order -> same for every c
  std::vector<double> base_sat(num_candidates, 0.0);
  for (VoterId v = 0; v < n; v++) {
    const double weight = instance.voters[v].weight;
    for (const UtilityTerm& t : terms.selected[v]) {
      base_sat[t.candidate] += weight * t.u;
    }
  }

  constexpr size_t kNoTerm = SIZE_MAX;
  std::vector<double> sat(num_candidates, 0.0);
  std::vector<double> price(num_candidates, 0.0);
  std::vector<size_t> c_pos(n, kNoTerm);
  std::vector<double> c_u(n, 0.0);
  std::vector<VoterId> active;
  std::vector<VoterId> to_remove;
  active.reserve(n);
  to_remove.reserve(n);

  size_t failures = 0;
  for (CandidateId c = 0; c < instance.num_problem_candidates; c++) {
    if (is_selected(instance, c)) {
      continue;
    }
    const double cost_c = *instance.candidate_costs[c];
    for (CandidateId x : selected_ids) {
      sat[x] = base_sat[x];
    }
    sat[c] = 0.0;
    for (const CandidateTerm& ct : terms.unselected[c]) {
      sat[c] += instance.voters[ct.voter].weight * ct.u;
      c_pos[ct.voter] = ct.pos;
      c_u[ct.voter] = ct.u;
    }
    active.resize(n);
    for (VoterId v = 0; v < n; v++) {
      active[v] = v;
    }

    bool violated = false;
    while (!active.empty() && sat[c] > 0) {
      const double candidate_price = cost_c / sat[c];
      for (CandidateId x : selected_ids) {
        price[x] = sat[x] > 0
                       ? std::min(*instance.candidate_costs[x] / sat[x],
                                  candidate_price)
                       : candidate_price;
      }
      to_remove.clear();
      for (VoterId v : active) {
        // c's term summed at its objective position (python item order)
        const size_t pos = up_to_one ? c_pos[v] : kNoTerm;
        bool c_added = pos == kNoTerm;
        PythonSum pay;
        for (const UtilityTerm& t : terms.selected[v]) {
          if (!c_added && t.pos > pos) {
            pay.add(c_u[v] * candidate_price);
            c_added = true;
          }
          pay.add(t.u * price[t.candidate]);
        }
        if (!c_added) {
          pay.add(c_u[v] * candidate_price);
        }
        if (pay.value() > threshold) {
          to_remove.push_back(v);
        }
      }
      if (to_remove.empty()) {
        violated = true;
        break;
      }
      for (VoterId v : to_remove) {
        const double weight = instance.voters[v].weight;
        for (const UtilityTerm& t : terms.selected[v]) {
          sat[t.candidate] -= weight * t.u;
        }
        if (c_pos[v] != kNoTerm) {
          sat[c] -= weight * c_u[v];
        }
      }
      // to_remove is an ascending subsequence of active
      size_t r = 0;
      size_t kept = 0;
      for (VoterId v : active) {
        if (r < to_remove.size() && to_remove[r] == v) {
          r++;
        } else {
          active[kept++] = v;
        }
      }
      active.resize(kept);
    }
    if (violated) {
      failures++;
    }
    for (const CandidateTerm& ct : terms.unselected[c]) {
      c_pos[ct.voter] = kNoTerm;
    }
  }
  return failures;
}

}  // namespace metrics
