#include <algorithm>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <utility>

#include "metrics.hpp"

namespace metrics {

namespace {

constexpr size_t kNoTerm = SIZE_MAX;
constexpr double kInf = std::numeric_limits<double>::infinity();

// python _ejr_timestamp for W (selected candidate) or W ∪ {c}. Voter ids stay
// original: python's re-based indices keep voter order, and only the order
// matters (`out` / `max` scan active ascending)
class TimestampSolver {
 public:
  TimestampSolver(const SolvedInstance& instance,
                  std::vector<CandidateId> selected_ids)
      : instance_(instance),
        terms_(filtered_terms(instance, true)),
        selected_ids_(std::move(selected_ids)),
        n_(instance.voters.size()) {
    const size_t num_candidates = instance.candidate_names.size();
    base_sat_.assign(num_candidates, 0.0);
    base_left_.assign(num_candidates, 0);
    approvers_.resize(num_candidates);
    for (VoterId v = 0; v < n_; v++) {
      const double weight = instance.voters[v].weight;
      for (const UtilityTerm& t : terms_.selected[v]) {
        base_sat_[t.candidate] += weight * t.u;
        base_left_[t.candidate]++;
        approvers_[t.candidate].push_back(v);
      }
    }
    sat_.assign(num_candidates, 0.0);
    left_.assign(num_candidates, 0);
    price_.assign(num_candidates, 0.0);
    old_price_.assign(num_candidates, 0.0);
    c_pos_.assign(n_, kNoTerm);
    c_u_.assign(n_, 0.0);
    pays_.assign(n_, 0.0);
    stamp_.assign(n_, 0);
    is_active_.assign(n_, false);
    active_.reserve(n_);
    out_.reserve(n_);
    extended_.reserve(selected_ids_.size() + 1);
  }

  // ts of selected candidate (extended = W)
  double selected(CandidateId candidate) {
    extended_ = selected_ids_;
    return run(candidate, false);
  }

  // ts of unselected problem candidate c (extended = W ∪ {c})
  double unselected(CandidateId c) {
    extended_ = selected_ids_;
    extended_.push_back(c);
    sat_[c] = 0.0;
    left_[c] = 0;
    approvers_[c].clear();
    for (const CandidateTerm& ct : terms_.unselected[c]) {
      sat_[c] += instance_.voters[ct.voter].weight * ct.u;
      left_[c]++;
      approvers_[c].push_back(ct.voter);
      c_pos_[ct.voter] = ct.pos;
      c_u_[ct.voter] = ct.u;
    }
    const double ts = run(c, true);
    for (const CandidateTerm& ct : terms_.unselected[c]) {
      c_pos_[ct.voter] = kNoTerm;
    }
    return ts;
  }

 private:
  double run(CandidateId candidate, bool with_c) {
    for (CandidateId x : selected_ids_) {
      sat_[x] = base_sat_[x];
      left_[x] = base_left_[x];
    }
    if (!left_[candidate]) {
      return kInf;
    }
    c_ = with_c ? candidate : kNoCandidate;
    // python drops voters w/o items in W ∪ {c}
    active_.clear();
    for (VoterId v = 0; v < n_; v++) {
      if (!terms_.selected[v].empty() || c_pos_[v] != kNoTerm) {
        active_.push_back(v);
        is_active_[v] = true;
      }
    }
    reprice(candidate);
    for (VoterId v : active_) {
      pays_[v] = pay(v);
    }
    double timestamp = kInf;
    while (left_[candidate]) {
      out_.clear();
      for (VoterId v : active_) {
        if (pays_[v] >= timestamp) {
          out_.push_back(v);
        }
      }
      if (out_.empty()) {
        // python max(): first maximum in (ascending) set iteration
        VoterId top = active_.front();
        for (VoterId v : active_) {
          if (pays_[v] > pays_[top]) {
            top = v;
          }
        }
        timestamp = pays_[top];
        out_.push_back(top);
      }
      for (VoterId v : out_) {
        is_active_[v] = false;
        const double weight = instance_.voters[v].weight;
        for (const UtilityTerm& t : terms_.selected[v]) {
          drop(t.candidate, weight * t.u);
        }
        if (c_pos_[v] != kNoTerm) {
          drop(c_, weight * c_u_[v]);
        }
      }
      // out is an ascending subsequence of active
      size_t r = 0;
      size_t kept = 0;
      for (VoterId v : active_) {
        if (r < out_.size() && out_[r] == v) {
          r++;
        } else {
          active_[kept++] = v;
        }
      }
      active_.resize(kept);
      if (!left_[candidate]) {
        break;
      }
      for (CandidateId x : extended_) {
        old_price_[x] = price_[x];
      }
      reprice(candidate);
      size_t changed = 0;
      for (CandidateId x : extended_) {
        changed += price_[x] != old_price_[x];
      }
      if (changed == extended_.size()) {
        for (VoterId v : active_) {
          pays_[v] = pay(v);
        }
      } else if (changed) {
        // pay depends only on own items' prices -> any order, deduped
        round_++;
        for (CandidateId x : extended_) {
          if (price_[x] == old_price_[x]) {
            continue;
          }
          for (VoterId v : approvers_[x]) {
            if (is_active_[v] && stamp_[v] != round_) {
              stamp_[v] = round_;
              pays_[v] = pay(v);
            }
          }
        }
      }
    }
    for (VoterId v : active_) {
      is_active_[v] = false;
    }
    return timestamp;
  }

  void drop(CandidateId x, double share) {
    left_[x]--;
    // exact 0 once nobody approves x (python: no float residue)
    sat_[x] = left_[x] ? sat_[x] - share : 0.0;
  }

  void reprice(CandidateId candidate) {
    if (sat_[candidate] == 0) {
      // python: ZeroDivisionError (approvers left, but sat cancelled to 0)
      throw std::invalid_argument(
          "Cannot compute comparative EJR+: float division by zero");
    }
    const double candidate_price =
        *instance_.candidate_costs[candidate] / sat_[candidate];
    for (CandidateId x : extended_) {
      const double s = sat_[x];
      price_[x] = s > 0 ? std::min(*instance_.candidate_costs[x] / s,
                                   candidate_price)
                        : candidate_price;
    }
  }

  double pay(VoterId v) const {
    // c's term summed at its objective position (python item order)
    const size_t pos = c_pos_[v];
    bool c_added = pos == kNoTerm;
    PythonSum sum;
    for (const UtilityTerm& t : terms_.selected[v]) {
      if (!c_added && t.pos > pos) {
        sum.add(c_u_[v] * price_[c_]);
        c_added = true;
      }
      sum.add(t.u * price_[t.candidate]);
    }
    if (!c_added) {
      sum.add(c_u_[v] * price_[c_]);
    }
    return sum.value();
  }

  static constexpr CandidateId kNoCandidate =
      std::numeric_limits<CandidateId>::max();

  const SolvedInstance& instance_;
  const FilteredTerms terms_;
  const std::vector<CandidateId> selected_ids_;
  const size_t n_;
  std::vector<double> base_sat_;
  std::vector<size_t> base_left_;
  // approvers_[x]: voters w/ u > 0 for x, ascending (c's rebuilt per run)
  std::vector<std::vector<VoterId>> approvers_;
  std::vector<double> sat_;
  std::vector<size_t> left_;
  std::vector<double> price_;
  std::vector<double> old_price_;
  std::vector<size_t> c_pos_;
  std::vector<double> c_u_;
  std::vector<double> pays_;
  std::vector<uint64_t> stamp_;
  uint64_t round_ = 0;
  std::vector<bool> is_active_;
  std::vector<VoterId> active_;
  std::vector<VoterId> out_;
  std::vector<CandidateId> extended_;
  CandidateId c_ = kNoCandidate;
};

}  // namespace

ComparativeEjrPlus comparative_ejr_plus(const SolvedInstance& instance) {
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
  if (instance.voters.empty()) {
    // python: ZeroDivisionError (B / 0)
    throw std::invalid_argument(
        "Cannot compute comparative EJR+: no objectives");
  }
  const double share = budget / instance.total_weight;

  TimestampSolver solver(instance, selected_ids);
  std::vector<double> timestamp(num_candidates, 0.0);
  for (CandidateId x : selected_ids) {
    timestamp[x] = solver.selected(x);
  }
  // python sorted(key=(-ts, name)); names unique, byte order == code points
  std::vector<CandidateId> by_timestamp = selected_ids;
  std::sort(by_timestamp.begin(), by_timestamp.end(),
            [&](CandidateId a, CandidateId b) {
              if (timestamp[a] != timestamp[b]) {
                return timestamp[a] > timestamp[b];
              }
              return instance.candidate_names[a] < instance.candidate_names[b];
            });
  PythonSum selected_cost;
  for (CandidateId x : by_timestamp) {
    selected_cost.add(*instance.candidate_costs[x]);
  }
  // total after dropping by_timestamp[0..k] (same ops for every c)
  std::vector<double> totals(by_timestamp.size());
  double total = selected_cost.value();
  for (size_t k = 0; k < by_timestamp.size(); k++) {
    total -= *instance.candidate_costs[by_timestamp[k]];
    totals[k] = total;
  }

  ComparativeEjrPlus result{0, 0};
  for (CandidateId c = 0; c < instance.num_problem_candidates; c++) {
    if (is_selected(instance, c)) {
      continue;
    }
    const double cost_c = *instance.candidate_costs[c];
    const double ts = solver.unselected(c);
    for (size_t k = 0; k < by_timestamp.size(); k++) {
      if (totals[k] + cost_c <= budget && ts < timestamp[by_timestamp[k]]) {
        result.failures++;
      }
    }
    if (ts < share) {
      result.below_share++;
    }
  }
  return result;
}

}  // namespace metrics
