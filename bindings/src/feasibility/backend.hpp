#pragma once

// Completion MIP backends: model (binary columns, obj 0, rows) built once,
// each solve only changes column lower bounds.

#include <memory>
#include <string>
#include <vector>

#include "oracle.hpp"

namespace feasibility {

enum class Status { Feasible, Infeasible };

class CompletionBackend {
 public:
  virtual ~CompletionBackend() = default;
  // fixed[j] != 0 -> column j lower bound 1, else 0. Feasible -> witness
  // filled with rounded 0/1 column values.
  virtual Status solve(const std::vector<char>& fixed,
                       std::vector<char>& witness) = 0;
  // tightest feasibility / integrality tolerances (witness mismatch retry)
  virtual void tighten() = 0;
};

std::unique_ptr<CompletionBackend> make_highs_backend(
    const std::vector<Row>& rows, size_t n_columns);

// throws std::runtime_error (library missing, license, size limit) before
// any solve: ctor loads library, builds model and probe-optimizes it
std::unique_ptr<CompletionBackend> make_gurobi_backend(
    const std::vector<Row>& rows, size_t n_columns,
    const std::string& library);

}  // namespace feasibility
