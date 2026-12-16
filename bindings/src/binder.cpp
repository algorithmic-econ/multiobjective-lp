#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "methods.hpp"
#include "metrics/metrics.hpp"
#include "metrics/solved_instance.hpp"
#include "feasibility/oracle.hpp"
#include "phragmen.hpp"

#include <memory>
#include <optional>
#include <stdexcept>
#include <string>
#include <tuple>
#include <unordered_map>
#include <utility>
#include <vector>

namespace {

using NamedUtilities = std::vector<std::pair<std::string, double>>;
// pulp constraint: (sense, constant, [(variable name, coef)])
using NamedConstraint = std::tuple<int, double, NamedUtilities>;

constexpr int kSenseLE = -1;
constexpr int kSenseEQ = 0;
constexpr int kSenseGE = 1;

// pulp constraints -> oracle rows. Columns: `ids` (selectable candidates,
// grown with the other PB variables, never selected); pulp `__dummy` skipped.
std::vector<feasibility::Row> to_rows(
    const std::vector<NamedConstraint>& constraints,
    std::unordered_map<std::string, feasibility::Index>& ids,
    std::vector<std::string>& names) {
  std::vector<feasibility::Row> rows;
  for (const auto& [sense, constant, items] : constraints) {
    feasibility::Row& row = rows.emplace_back();
    switch (sense) {
      case kSenseLE:
        row.sense = feasibility::Sense::LE;
        break;
      case kSenseEQ:
        row.sense = feasibility::Sense::EQ;
        break;
      case kSenseGE:
        row.sense = feasibility::Sense::GE;
        break;
      default:
        throw std::invalid_argument("Unknown constraint sense " +
                                    std::to_string(sense));
    }
    row.constant = constant;
    for (const auto& [name, coef] : items) {
      if (name == "__dummy") {
        continue;
      }
      auto [it, inserted] =
          ids.emplace(name, static_cast<feasibility::Index>(names.size()));
      if (inserted) {
        names.push_back(name);
      }
      row.items.emplace_back(it->second, coef);
    }
  }
  return rows;
}

feasibility::BackendConfig backend_config(
    const std::string& backend, const std::optional<std::string>& library,
    bool shortcuts, int force_mismatch) {
  feasibility::BackendConfig config;
  if (backend == "highs") {
    config.kind = feasibility::BackendKind::Highs;
  } else if (backend == "gurobi") {
    config.kind = feasibility::BackendKind::Gurobi;
    config.gurobi_library = library.value_or("");
  } else {
    throw std::invalid_argument("Unknown feasibility_backend '" + backend +
                                "' (expected 'highs' or 'gurobi')");
  }
  config.shortcuts = shortcuts;
  config.force_mismatch = force_mismatch;
  return config;
}

// Python-facing oracle (tests, future native solvers' parity checks).
class PyFeasibilityOracle {
 public:
  PyFeasibilityOracle(const std::vector<NamedConstraint>& constraints,
                      const std::vector<std::string>& candidates,
                      const std::string& backend,
                      const std::optional<std::string>& gurobi_library,
                      bool shortcuts, int force_mismatch) {
    for (const std::string& candidate : candidates) {
      if (!ids_.emplace(candidate, names_.size()).second) {
        throw std::invalid_argument("Duplicate candidate " + candidate);
      }
      names_.push_back(candidate);
    }
    auto rows = to_rows(constraints, ids_, names_);
    const auto config =
        backend_config(backend, gurobi_library, shortcuts, force_mismatch);
    py::gil_scoped_release release;
    oracle_ = std::make_unique<feasibility::FeasibilityOracle>(
        std::move(rows), names_.size(), config);
  }

  bool check(const std::string& candidate) {
    const feasibility::Index id = index(candidate);
    py::gil_scoped_release release;
    return oracle_->check(id);
  }
  void select(const std::string& candidate) {
    oracle_->select(index(candidate));
  }
  bool has_lower_bound() const { return oracle_->has_lower_bound(); }
  int mismatches() const { return oracle_->mismatches(); }
  int backend_solves() const { return oracle_->backend_solves(); }

 private:
  feasibility::Index index(const std::string& candidate) const {
    auto it = ids_.find(candidate);
    if (it == ids_.end()) {
      throw std::invalid_argument("Unknown candidate " + candidate);
    }
    return it->second;
  }

  std::unordered_map<std::string, feasibility::Index> ids_;
  std::vector<std::string> names_;
  std::unique_ptr<feasibility::FeasibilityOracle> oracle_;
};

// Ordered (list) inputs: python profile / constraint item order drives
// tie-breaking and float summation order -> parity with phragmen.py.
std::tuple<std::vector<std::string>, bool, int> phragmen_binding(
    const std::vector<std::pair<std::string, double>>& voters,
    const std::vector<std::pair<std::string, NamedUtilities>>& profile,
    const std::unordered_map<std::string, double>& costs,
    const std::vector<NamedConstraint>& constraints, bool increasing_scalings,
    double kappa, bool bos_version, double eps,
    std::optional<double> time_limit, const std::string& feasibility_backend,
    const std::optional<std::string>& gurobi_library) {
  phragmen::Input input;
  std::unordered_map<std::string, phragmen::Index> voter_ids;
  for (const auto& [voter, weight] : voters) {
    if (!voter_ids.emplace(voter, input.weights.size()).second) {
      throw std::invalid_argument("Duplicate voter " + voter);
    }
    input.weights.push_back(weight);
  }

  std::unordered_map<std::string, phragmen::Index> candidate_ids;
  std::vector<std::string> candidate_names;
  for (const auto& [candidate, utilities] : profile) {
    if (!candidate_ids.emplace(candidate, candidate_names.size()).second) {
      throw std::invalid_argument("Duplicate candidate " + candidate);
    }
    candidate_names.push_back(candidate);
    input.costs.push_back(costs.at(candidate));
    auto& supporters = input.profile.emplace_back();
    for (const auto& [voter, utility] : utilities) {
      supporters.emplace_back(voter_ids.at(voter), utility);
    }
  }

  // non-profile PB variables -> extra columns (free in GE completion)
  std::vector<std::string> column_names = candidate_names;
  input.constraints = to_rows(constraints, candidate_ids, column_names);
  input.n_columns = column_names.size();
  input.feasibility =
      backend_config(feasibility_backend, gurobi_library, true, 0);

  phragmen::Options options{increasing_scalings, kappa, bos_version, eps,
                            time_limit};
  phragmen::Result result;
  {
    py::gil_scoped_release release;
    result = phragmen::solve(input, options);
  }

  std::vector<std::string> rank;
  rank.reserve(result.rank.size());
  for (const phragmen::Index c : result.rank) {
    rank.push_back(candidate_names[c]);
  }
  return {rank, result.timed_out, result.feasibility_mismatches};
}

}  // namespace

PYBIND11_MODULE(muoblpbindings, m) {
  m.def("equal_shares_add1", &equal_shares_add1);
  m.def("equal_shares_utils", &equal_shares_utils);
  m.def("expanding_approvals", &expanding_approvals);
  m.def("single_transferable_vote", &single_transferable_vote);
  m.def("solid_coalition_refinement", &solid_coalition_refinement);
  m.def("phragmen", &phragmen_binding, py::arg("voters"), py::arg("profile"),
        py::arg("costs"), py::arg("constraints"), py::kw_only(),
        py::arg("increasing_scalings") = false, py::arg("kappa") = 1.0,
        py::arg("bos_version") = false, py::arg("eps") = 1e-6,
        py::arg("time_limit") = py::none(),
        py::arg("feasibility_backend") = "highs",
        py::arg("gurobi_library") = py::none());
  py::class_<PyFeasibilityOracle>(m, "FeasibilityOracle")
      .def(py::init<const std::vector<NamedConstraint>&,
                    const std::vector<std::string>&, const std::string&,
                    const std::optional<std::string>&, bool, int>(),
           py::arg("constraints"), py::arg("candidates"), py::kw_only(),
           py::arg("backend") = "highs", py::arg("gurobi_library") = py::none(),
           py::arg("shortcuts") = true, py::arg("_force_mismatch") = 0)
      .def("check", &PyFeasibilityOracle::check, py::arg("candidate"))
      .def("select", &PyFeasibilityOracle::select, py::arg("candidate"))
      .def_property_readonly("has_lower_bound",
                             &PyFeasibilityOracle::has_lower_bound)
      .def_property_readonly("mismatches", &PyFeasibilityOracle::mismatches)
      .def_property_readonly("backend_solves",
                             &PyFeasibilityOracle::backend_solves);

  py::module_ metrics_module =
      m.def_submodule("metrics", "Native metrics over solved instances");
  py::class_<metrics::SolvedInstance>(metrics_module, "SolvedInstance")
      .def(py::init(&metrics::SolvedInstance::from_MuoblpProblem))
      .def_property_readonly(
          "num_voters",
          [](const metrics::SolvedInstance& inst) {
            return inst.voters.size();
          })
      .def_property_readonly("num_candidates",
                             [](const metrics::SolvedInstance& inst) {
                               return inst.candidate_names.size();
                             })
      .def_property_readonly("total_weight",
                             [](const metrics::SolvedInstance& inst) {
                               return inst.total_weight;
                             });
  metrics_module.def("exclusion_ratio",
                     [](const metrics::SolvedInstance& inst) {
                       py::gil_scoped_release release;
                       return metrics::exclusion_ratio(inst);
                     });
  metrics_module.def(
      "ejr_plus",
      [](const metrics::SolvedInstance& inst, bool up_to_one) {
        py::gil_scoped_release release;
        return metrics::ejr_plus(inst, up_to_one);
      },
      py::arg("instance"), py::arg("up_to_one") = true);
  metrics_module.def(
      "ejr_plus_up_to_best",
      [](const metrics::SolvedInstance& inst) {
        py::gil_scoped_release release;
        return metrics::ejr_plus_up_to_best(inst);
      },
      py::arg("instance"));
  metrics_module.def(
      "ejr_plus_degree",
      [](const metrics::SolvedInstance& inst) {
        py::gil_scoped_release release;
        return metrics::ejr_plus_degree(inst);
      },
      py::arg("instance"));
  metrics_module.def(
      "strong_ejr_plus",
      [](const metrics::SolvedInstance& inst, bool up_to_one) {
        py::gil_scoped_release release;
        return metrics::strong_ejr_plus(inst, up_to_one);
      },
      py::arg("instance"), py::arg("up_to_one") = true);
  metrics_module.def(
      "comparative_ejr_plus",
      [](const metrics::SolvedInstance& inst) {
        metrics::ComparativeEjrPlus result;
        {
          py::gil_scoped_release release;
          result = metrics::comparative_ejr_plus(inst);
        }
        return std::make_tuple(result.failures, result.below_share);
      },
      py::arg("instance"));
}
