cmake_minimum_required(VERSION 3.20)
project(ticket_priority_service LANGUAGES CXX)

find_package(CURL REQUIRED)
find_package(PkgConfig REQUIRED)
pkg_check_modules(HTTPLIB REQUIRED IMPORTED_TARGET cpp-httplib)
find_package(nlohmann_json CONFIG REQUIRED)

add_executable(priority-service src/main.cpp)
target_compile_features(priority-service PRIVATE cxx_std_20)
target_compile_options(priority-service PRIVATE -Wall -Wextra -Wpedantic)
target_link_libraries(priority-service PRIVATE
    CURL::libcurl
    PkgConfig::HTTPLIB
    nlohmann_json::nlohmann_json
)
