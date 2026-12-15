cmake_minimum_required(VERSION 3.15...3.27)

project(
  ${SKBUILD_PROJECT_NAME}
  VERSION ${SKBUILD_PROJECT_VERSION}
  LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# HiGHS (MIP for GE feasibility): system/brew/conda package first, else
# fetch pinned release tarball (static, no tests/examples/apps).
find_package(highs CONFIG QUIET)
if(highs_FOUND)
  message(STATUS "HiGHS: system package ${highs_VERSION}")
else()
  message(STATUS "HiGHS: FetchContent v1.16.0")
  include(FetchContent)
  set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
  set(BUILD_SHARED_EXTRAS_LIB OFF CACHE BOOL "" FORCE)
  set(BUILD_CXX_EXE OFF CACHE BOOL "" FORCE)
  set(BUILD_TESTING OFF CACHE BOOL "" FORCE)
  set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
  set(FAST_BUILD ON CACHE BOOL "" FORCE)
  set(ZLIB OFF CACHE BOOL "" FORCE)
  FetchContent_Declare(
    highs
    URL https://github.com/ERGO-Code/HiGHS/archive/refs/tags/v1.16.0.tar.gz
    URL_HASH SHA256=0fa9da512955fb08c6cca7bfb274ca12e8a0e8a12e44189bd6e0c355ce7701bc
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
  FetchContent_MakeAvailable(highs)
endif()

# GE (lower-bound) feasibility oracle: shortcuts + HiGHS / Gurobi (dlopen)
add_library(feasibility STATIC
  src/feasibility/oracle.cpp
  src/feasibility/highs_backend.cpp
  src/feasibility/gurobi_backend.cpp)
set_target_properties(feasibility PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_link_libraries(feasibility PRIVATE highs::highs ${CMAKE_DL_LIBS})

add_library(methods STATIC
  src/common.cpp
  src/mes_add1.cpp
  src/mes_utils.cpp
  src/expanding_approvals.cpp
  src/single_transferable_vote.cpp
  src/solid_coalition_refinement.cpp
  src/phragmen.cpp)
set_target_properties(methods PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_link_libraries(methods PUBLIC feasibility)
# phragmen: bit parity with python phragmen.py (no fused multiply-add)
set_source_files_properties(src/phragmen.cpp PROPERTIES COMPILE_OPTIONS
  "$<IF:$<CXX_COMPILER_ID:MSVC>,/fp:precise,-ffp-contract=off>")

add_library(metrics STATIC
  src/metrics/solved_instance.cpp
  src/metrics/exclusion_ratio.cpp
  src/metrics/ejr_plus.cpp
  src/metrics/ejr_plus_degree.cpp
  src/metrics/strong_ejr_plus.cpp
  src/metrics/comparative_ejr_plus.cpp)
set_target_properties(metrics PROPERTIES POSITION_INDEPENDENT_CODE ON)
# no fused multiply-add: python rounds every * and +, parity is bit-exact
target_compile_options(metrics PRIVATE
  $<IF:$<CXX_COMPILER_ID:MSVC>,/fp:precise,-ffp-contract=off>)

find_package(Python REQUIRED COMPONENTS Interpreter Development.Module)
find_package(pybind11 CONFIG REQUIRED)

include_directories(${pybind11_INCLUDE_DIRS})

python_add_library(muoblpbindings MODULE src/binder.cpp WITH_SOABI)
target_link_libraries(muoblpbindings PRIVATE pybind11::headers)
target_link_libraries(muoblpbindings PRIVATE methods)
target_link_libraries(muoblpbindings PRIVATE metrics)

target_compile_definitions(muoblpbindings PRIVATE VERSION_INFO=${PROJECT_VERSION})

# own component only: keeps HiGHS install rules out of the wheel
install(TARGETS muoblpbindings DESTINATION muoblpbindings COMPONENT python)
