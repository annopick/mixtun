cmake_minimum_required(VERSION 3.28)
project(mixtun_probe LANGUAGES C CXX)

add_library(mixtun_probe SHARED probe.cpp module.cpp)
target_compile_features(mixtun_probe PRIVATE cxx_std_20)
set_target_properties(mixtun_probe PROPERTIES CXX_VISIBILITY_PRESET hidden)
target_link_options(mixtun_probe PRIVATE -Wl,--no-undefined)
target_link_libraries(mixtun_probe PRIVATE libace_napi.z.so)

add_executable(check_abi check.c)
target_compile_features(check_abi PRIVATE c_std_11)
target_link_libraries(check_abi PRIVATE mixtun_probe)
