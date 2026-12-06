// Gurobi completion backend (opt-in). libgurobi is loaded at runtime
// (dlopen / LoadLibrary): no build-time Gurobi dependency, own minimal
// prototypes + constants instead of gurobi_c.h.

#include <stdexcept>
#include <string>

#include "backend.hpp"

#ifdef _WIN32
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#endif

namespace feasibility {

namespace {

struct GRBenv;
struct GRBmodel;

constexpr char kLessEqual = '<';
constexpr char kGreaterEqual = '>';
constexpr char kEqual = '=';
constexpr char kBinary = 'B';
constexpr int kStatusOptimal = 2;
constexpr int kStatusInfeasible = 3;
constexpr int kStatusInfOrUnbd = 4;
constexpr int kErrorNoLicense = 10009;
constexpr int kErrorSizeLimit = 10010;

const std::string kHint =
    " Use feasibility_backend='highs' (default), or fix gurobi_library / "
    "the Gurobi license.";

class Library {
 public:
  explicit Library(const std::string& path) {
    if (path.empty()) {
      throw std::runtime_error("Gurobi: no library path given." + kHint);
    }
#ifdef _WIN32
    handle_ = LoadLibraryA(path.c_str());
#else
    handle_ = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
#endif
    if (handle_ == nullptr) {
      std::string reason;
#ifndef _WIN32
      if (const char* error = dlerror()) {
        reason = std::string(": ") + error;
      }
#endif
      throw std::runtime_error("Gurobi: cannot load library '" + path + "'" +
                               reason + "." + kHint);
    }
  }
  ~Library() {
#ifdef _WIN32
    FreeLibrary(static_cast<HMODULE>(handle_));
#else
    dlclose(handle_);
#endif
  }
  Library(const Library&) = delete;
  Library& operator=(const Library&) = delete;

  template <typename F>
  F symbol(const char* name) const {
#ifdef _WIN32
    void* address = reinterpret_cast<void*>(
        GetProcAddress(static_cast<HMODULE>(handle_), name));
#else
    void* address = dlsym(handle_, name);
#endif
    if (address == nullptr) {
      throw std::runtime_error(std::string("Gurobi: missing symbol ") + name +
                               "." + kHint);
    }
    return reinterpret_cast<F>(address);
  }

 private:
  void* handle_ = nullptr;
};

struct Api {
  int (*emptyenv)(GRBenv**);
  int (*startenv)(GRBenv*);
  void (*freeenv)(GRBenv*);
  int (*setintparam)(GRBenv*, const char*, int);
  int (*setdblparam)(GRBenv*, const char*, double);
  const char* (*geterrormsg)(GRBenv*);
  int (*newmodel)(GRBenv*, GRBmodel**, const char*, int, double*, double*,
                  double*, char*, char**);
  GRBenv* (*get_env)(GRBmodel*);
  int (*addconstr)(GRBmodel*, int, int*, double*, char, double, const char*);
  int (*updatemodel)(GRBmodel*);
  int (*setdblattrarray)(GRBmodel*, const char*, int, int, double*);
  int (*getdblattrarray)(GRBmodel*, const char*, int, int, double*);
  int (*getintattr)(GRBmodel*, const char*, int*);
  int (*optimize)(GRBmodel*);
  void (*freemodel)(GRBmodel*);

  explicit Api(const Library& lib)
      : emptyenv(lib.symbol<decltype(emptyenv)>("GRBemptyenv")),
        startenv(lib.symbol<decltype(startenv)>("GRBstartenv")),
        freeenv(lib.symbol<decltype(freeenv)>("GRBfreeenv")),
        setintparam(lib.symbol<decltype(setintparam)>("GRBsetintparam")),
        setdblparam(lib.symbol<decltype(setdblparam)>("GRBsetdblparam")),
        geterrormsg(lib.symbol<decltype(geterrormsg)>("GRBgeterrormsg")),
        newmodel(lib.symbol<decltype(newmodel)>("GRBnewmodel")),
        get_env(lib.symbol<decltype(get_env)>("GRBgetenv")),
        addconstr(lib.symbol<decltype(addconstr)>("GRBaddconstr")),
        updatemodel(lib.symbol<decltype(updatemodel)>("GRBupdatemodel")),
        setdblattrarray(
            lib.symbol<decltype(setdblattrarray)>("GRBsetdblattrarray")),
        getdblattrarray(
            lib.symbol<decltype(getdblattrarray)>("GRBgetdblattrarray")),
        getintattr(lib.symbol<decltype(getintattr)>("GRBgetintattr")),
        optimize(lib.symbol<decltype(optimize)>("GRBoptimize")),
        freemodel(lib.symbol<decltype(freemodel)>("GRBfreemodel")) {}
};

class GurobiBackend final : public CompletionBackend {
 public:
  GurobiBackend(const std::vector<Row>& rows, size_t n_columns,
                const std::string& path)
      : library_(path), api_(library_), n_columns_(n_columns) {
    try {
      build(rows);
    } catch (...) {
      release();
      throw;
    }
  }
  ~GurobiBackend() override { release(); }

  Status solve(const std::vector<char>& fixed,
               std::vector<char>& witness) override {
    std::vector<double> lower(n_columns_);
    for (size_t j = 0; j < n_columns_; j++) {
      lower[j] = fixed[j] ? 1 : 0;
    }
    if (n_columns_ > 0) {
      check(api_.setdblattrarray(model_, "LB", 0, columns(), lower.data()),
            "set LB");
    }
    const int status = optimize();
    if (status == kStatusInfeasible || status == kStatusInfOrUnbd) {
      return Status::Infeasible;
    }
    if (status != kStatusOptimal) {
      throw std::runtime_error("Gurobi: unexpected status " +
                               std::to_string(status));
    }
    std::vector<double> x(n_columns_);
    if (n_columns_ > 0) {
      check(api_.getdblattrarray(model_, "X", 0, columns(), x.data()),
            "get X");
    }
    witness.assign(n_columns_, 0);
    for (size_t j = 0; j < n_columns_; j++) {
      witness[j] = x[j] > 0.5;
    }
    return Status::Feasible;
  }

  void tighten() override {
    GRBenv* model_env = api_.get_env(model_);
    check(api_.setdblparam(model_env, "FeasibilityTol", 1e-9),
          "FeasibilityTol");
    check(api_.setdblparam(model_env, "IntFeasTol", 1e-9), "IntFeasTol");
  }

 private:
  int columns() const { return static_cast<int>(n_columns_); }

  void build(const std::vector<Row>& rows) {
    // env per oracle (one solve call); params before model creation (the
    // model copies the env)
    if (api_.emptyenv(&env_) != 0 || env_ == nullptr) {
      fail("create environment", -1);
    }
    check(api_.setintparam(env_, "OutputFlag", 0), "OutputFlag");
    check(api_.setintparam(env_, "Threads", 1), "Threads");
    check(api_.startenv(env_), "start environment (license)");

    std::vector<double> lb(n_columns_, 0);
    std::vector<double> ub(n_columns_, 1);
    std::vector<double> obj(n_columns_, 0);
    std::vector<char> vtype(n_columns_, kBinary);
    check(api_.newmodel(env_, &model_, "feasibility", columns(), obj.data(),
                        lb.data(), ub.data(), vtype.data(), nullptr),
          "new model");
    for (const Row& row : rows) {
      std::vector<int> index;
      std::vector<double> value;
      for (const auto& [c, coef] : row.items) {
        index.push_back(static_cast<int>(c));
        value.push_back(coef);
      }
      const char sense = row.sense == Sense::LE   ? kLessEqual
                         : row.sense == Sense::GE ? kGreaterEqual
                                                  : kEqual;
      check(api_.addconstr(model_, static_cast<int>(index.size()),
                           index.data(), value.data(), sense, -row.constant,
                           nullptr),
            "add constraint");
    }
    check(api_.updatemodel(model_), "update model");
    // probe: size limit (pip license) / license errors surface here,
    // before the caller starts solving
    optimize();
  }

  int optimize() {
    check(api_.optimize(model_), "optimize");
    int status = 0;
    check(api_.getintattr(model_, "Status", &status), "get Status");
    return status;
  }

  void check(int error, const char* what) {
    if (error != 0) {
      fail(what, error);
    }
  }

  [[noreturn]] void fail(const char* what, int error) {
    std::string message = "Gurobi: " + std::string(what) + " failed";
    if (error > 0) {
      message += " (error " + std::to_string(error) + ")";
    }
    if (env_ != nullptr) {
      const char* detail = api_.geterrormsg(env_);
      if (detail != nullptr && *detail != '\0') {
        message += ": " + std::string(detail);
      }
    }
    if (error == kErrorSizeLimit) {
      message += ". Model too large for this Gurobi license (pip license: "
                 "<= 2000 variables / constraints).";
    } else if (error == kErrorNoLicense) {
      message += ". No valid Gurobi license.";
    } else {
      message += ".";
    }
    throw std::runtime_error(message + kHint);
  }

  void release() {
    if (model_ != nullptr) {
      api_.freemodel(model_);
      model_ = nullptr;
    }
    if (env_ != nullptr) {
      api_.freeenv(env_);
      env_ = nullptr;
    }
  }

  Library library_;
  Api api_;
  size_t n_columns_;
  GRBenv* env_ = nullptr;
  GRBmodel* model_ = nullptr;
};

}  // namespace

std::unique_ptr<CompletionBackend> make_gurobi_backend(
    const std::vector<Row>& rows, size_t n_columns,
    const std::string& library) {
  return std::make_unique<GurobiBackend>(rows, n_columns, library);
}

}  // namespace feasibility
