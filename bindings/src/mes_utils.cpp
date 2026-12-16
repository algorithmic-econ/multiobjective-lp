#include "methods.hpp"

#include <vector>
#include <unordered_map>
#include <algorithm>
#include <string>
#include <set>
#include <ranges>
#include <limits>

using namespace std;

using VoterId = string;
using CandidateId = string;
using Utility = long long;  // per-voter utility (int, B6); prices are double
using Cost = double;

// Method of Equal Shares, fixed budget, additive cardinal utilities
// (Peters, Pierczyński, Skowron 2021; == pabutools `method_of_equal_shares`
// with `Additive_Cardinal_Sat`, satisfaction = objective coefficient u).
//
// Each round selects the affordable candidate with minimal price per unit of
// utility ρ: supporters pay min(ρ·u, budget) and the payments sum to cost.
// Ties: cheaper -> larger total utility -> smallest name.
//
// Satisfaction per experiments `Utility` (coefficient of a voter's objective):
//   APPROVAL        1                    (pabutools Cardinality_Sat)
//   COST            cost                 (pabutools Cost_Sat)
//   ORDINAL         len(ballot) - rank
//   CUMULATIVE      points
//   COST_ORDINAL    cost * (len(ballot) - rank)
//   COST_CUMULATIVE cost * points
// (Before bindings 0.0.27 the rule was max cost/ρ, i.e. satisfaction u·cost.)

namespace {

CandidateId break_ties(const unordered_map<CandidateId, Cost>& cost,
                       const unordered_map<CandidateId, double>& total_utility,
                       vector<CandidateId> choices) {
    // COST
    double best_cost = cost.at(*ranges::min_element(choices, [&](const CandidateId& a, const CandidateId& b) {
        return cost.at(a) < cost.at(b);
    }));
    auto filtered_by_cost = choices | views::filter([&](const CandidateId& candidate) {
        return cost.at(candidate) == best_cost;
    });
    choices = vector<CandidateId>(filtered_by_cost.begin(), filtered_by_cost.end()); // Assign back to choices

    // UTILITY
    double best_utility = total_utility.at(*ranges::max_element(choices, [&](const CandidateId& a, const CandidateId& b) {
        return total_utility.at(a) < total_utility.at(b);
    }));
    auto filtered_by_utility = choices | views::filter([&](const CandidateId& candidate) {
        return total_utility.at(candidate) == best_utility;
    });
    choices = vector<CandidateId>(filtered_by_utility.begin(), filtered_by_utility.end()); // Assign back to choices

    // NAME: deterministic (choices order = unordered_map iteration)
    return ranges::min(choices);
}

}

vector<CandidateId> equal_shares_utils(
    const unordered_map<VoterId, double>& voters,
    const vector<CandidateId>& projects,
    const unordered_map<CandidateId, Cost>& cost,
    const unordered_map<CandidateId, vector<pair<VoterId, Utility>>>& approvals_utilities,
    const unordered_map<CandidateId, double>& total_utility,
    double total_budget) {

    // Weighted voter == weight identical copies, each with own budget.
    double total_weight = 0.0;
    for (const auto& [_, weight] : voters) {
        total_weight += weight;
    }

    unordered_map<VoterId, double> budget;
    for (const auto& [voter, _] : voters) {
        budget[voter] = total_budget / total_weight;
    }

    // candidate -> lower bound of its current ρ: the previous ρ (budgets only
    // shrink, so ρ only grows), initially cost / total utility (nobody capped)
    unordered_map<CandidateId, double> min_rho;
    for (const auto& candidate : projects) {
        if (cost.at(candidate) > 0 && total_utility.at(candidate) > 0) {
            min_rho[candidate] = cost.at(candidate) / total_utility.at(candidate);
        }
    }

    vector<CandidateId> winners;
    while (!min_rho.empty()) {
        vector<CandidateId> best_candidates;
        double best_rho = numeric_limits<double>::infinity();

        // Scan remaining candidates by increasing previous ρ
        vector<CandidateId> remaining_sorted;
        remaining_sorted.reserve(min_rho.size());
        for (const auto& [candidate, _] : min_rho) {
            remaining_sorted.push_back(candidate);
        }
        sort(remaining_sorted.begin(), remaining_sorted.end(),
             [&](const CandidateId& a, const CandidateId& b) { return min_rho[a] < min_rho[b]; });

        set<CandidateId> unaffordable_candidates;

        for (const auto& candidate : remaining_sorted) {
            if (min_rho[candidate] > best_rho) {
                // Cannot be better than the best so far
                break;
            }

            // Check if candidate is affordable
            double money_behind_now = 0.0;
            for (const auto& [voter, _] : approvals_utilities.at(candidate)) {
                money_behind_now += voters.at(voter) * budget[voter];
            }
            if (money_behind_now < cost.at(candidate)) {
                unaffordable_candidates.insert(candidate);
                continue;
            }

            // Supporters by increasing budget / utility (first to be capped)
            vector<pair<VoterId, Utility>> current_approvers_utilities = approvals_utilities.at(candidate);
            sort(current_approvers_utilities.begin(), current_approvers_utilities.end(),
                      [&](const auto& a, const auto& b) {
                          const auto& [voter_a, utility_a] = a;
                          const auto& [voter_b, utility_b] = b;
                          return (budget[voter_a] / utility_a) < (budget[voter_b] / utility_b);
                      });

            double paid_so_far = 0.0;
            double denominator = total_utility.at(candidate);

            for (const auto& [voter, utility] : current_approvers_utilities) {
                // price per unit of utility if this and later supporters pay ρ·u
                double rho = (cost.at(candidate) - paid_so_far) / denominator;

                if (rho * utility > budget[voter]) {
                    // capped: pays whole budget
                    double weight = voters.at(voter);
                    paid_so_far += weight * budget[voter];
                    denominator -= weight * static_cast<double>(utility);
                } else {
                    min_rho[candidate] = rho;
                    if (rho < best_rho) {
                        best_rho = rho;
                        best_candidates = {candidate};
                    } else if (rho == best_rho) {
                        best_candidates.push_back(candidate);
                    }
                    break;
                }
            }
        }
        // Remove candidates that were marked for removal in this iteration
        for (const auto& candidate_to_remove : unaffordable_candidates) {
            min_rho.erase(candidate_to_remove);
        }

        if (best_candidates.empty()) {
            break;
        }

        CandidateId selected_candidate = break_ties(cost, total_utility, best_candidates);
        winners.push_back(selected_candidate);
        min_rho.erase(selected_candidate);

        // Charge approvers: min(ρ·u, budget)
        for (const auto& [voter, utility] : approvals_utilities.at(selected_candidate)) {
            double payment = best_rho * utility;
            budget[voter] -= min(payment, budget[voter]);
        }
    }

    return winners;
}
