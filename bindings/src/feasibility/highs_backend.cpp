// HiGHS completion backend (bundled, default).

#include <Highs.h>

#include <stdexcept>
#include <string>

#include "backend.hpp"

namespace feasibility {

namespace {

class HighsBackend final : public CompletionBackend {
 public:
  HighsBackend(const std::vector<Row>& rows, size_t n_columns)
      : n_columns_(n_columns), lower_(n_columns, 0) {
    HighsLp lp;
    lp.num_col_ = static_cast<HighsInt>(n_columns);
    lp.num_row_ = static_cast<HighsInt>(rows.size());
    lp.col_cost_.assign(n_columns, 0);
    lp.col_lower_.assign(n_columns, 0);
    lp.col_upper_.assign(n_columns, 1);
    lp.integrality_.assign(n_columns, HighsVarType::kInteger);
    lp.a_matrix_.format_ = MatrixFormat::kRowwise;
    lp.a_matrix_.num_col_ = lp.num_col_;
    lp.a_matrix_.num_row_ = lp.num_row_;
    // assign, not push_back: default matrix already holds start_ {0}
    lp.a_matrix_.start_.assign(1, 0);
    for (const Row& row : rows) {
      const double rhs = -row.constant;
      lp.row_lower_.push_back(row.sense == Sense::LE ? -kHighsInf : rhs);
      lp.row_upper_.push_back(row.sense == Sense::GE ? kHighsInf : rhs);
      for (const auto& [c, coef] : row.items) {
        lp.a_matrix_.index_.push_back(static_cast<HighsInt>(c));
        lp.a_matrix_.value_.push_back(coef);
      }
      lp.a_matrix_.start_.push_back(
          static_cast<HighsInt>(lp.a_matrix_.index_.size()));
    }

    set_option("output_flag", false);
    set_option("presolve", std::string("off"));
    set_option("threads", 1);
    if (highs_.passModel(std::move(lp)) == HighsStatus::kError) {
      throw std::runtime_error("HiGHS: passModel failed");
    }
  }

  Status solve(const std::vector<char>& fixed,
               std::vector<char>& witness) override {
    // only bounds that changed since the last solve
    std::vector<HighsInt> changed;
    std::vector<double> lower;
    std::vector<double> upper;
    for (size_t j = 0; j < n_columns_; j++) {
      const double lb = fixed[j] ? 1 : 0;
      if (lb != lower_[j]) {
        lower_[j] = lb;
        changed.push_back(static_cast<HighsInt>(j));
        lower.push_back(lb);
        upper.push_back(1);
      }
    }
    if (!changed.empty() &&
        highs_.changeColsBounds(static_cast<HighsInt>(changed.size()),
                                changed.data(), lower.data(), upper.data()) ==
            HighsStatus::kError) {
      throw std::runtime_error("HiGHS: changeColsBounds failed");
    }
    if (highs_.run() == HighsStatus::kError) {
      throw std::runtime_error("HiGHS: run failed");
    }

    const HighsModelStatus status = highs_.getModelStatus();
    if (status == HighsModelStatus::kInfeasible) {
      return Status::Infeasible;
    }
    if (status != HighsModelStatus::kOptimal &&
        status != HighsModelStatus::kModelEmpty) {
      throw std::runtime_error("HiGHS: unexpected model status " +
                               highs_.modelStatusToString(status));
    }
    const std::vector<double>& x = highs_.getSolution().col_value;
    witness.assign(n_columns_, 0);
    for (size_t j = 0; j < n_columns_; j++) {
      witness[j] = j < x.size() ? x[j] > 0.5 : fixed[j];
    }
    return Status::Feasible;
  }

  void tighten() override {
    set_option("mip_feasibility_tolerance", 1e-10);
    set_option("primal_feasibility_tolerance", 1e-10);
  }

 private:
  template <typename T>
  void set_option(const std::string& name, T value) {
    if (highs_.setOptionValue(name, value) == HighsStatus::kError) {
      throw std::runtime_error("HiGHS: cannot set option " + name);
    }
  }

  Highs highs_;
  size_t n_columns_;
  std::vector<double> lower_;
};

}  // namespace

std::unique_ptr<CompletionBackend> make_highs_backend(
    const std::vector<Row>& rows, size_t n_columns) {
  return std::make_unique<HighsBackend>(rows, n_columns);
}

}  // namespace feasibility
