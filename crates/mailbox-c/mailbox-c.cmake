# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

# The mailbox for the Daz Studio plugin: the Rust static library of this folder (Ferry plan item 28, root plan item 69)
# as the target ropeway_mailbox, behind qt/RopewayMailbox.h, and its test ropeway_mailbox_test. The plugin's
# CMakeLists.txt includes this after it found Qt6 (Core, Test) and chose the release C runtime.
# cargo builds the library on every build (it decides what is stale) into the plugin's build folder, apart from the
# Cargo workspace's target/ (its Cargo.lock is the one --locked checks); release only, with the release C runtime the C++
# targets bring (/MD). It is the only Rust library in the DLL: two in one MSVC binary clash (rust-lang/rust#143931).
find_program(ROPEWAY_CARGO cargo REQUIRED)
find_program(ROPEWAY_RUSTC rustc REQUIRED)
set(ROPEWAY_RUST_DIR "${CMAKE_BINARY_DIR}/rust")
set(ROPEWAY_MAILBOX_LIB
    "${ROPEWAY_RUST_DIR}/release/${CMAKE_STATIC_LIBRARY_PREFIX}ropeway_mailbox${CMAKE_STATIC_LIBRARY_SUFFIX}")
# The system libraries the Rust standard library needs (the library and its crates use no others), as rustc lists them
# for an empty static library, without the C runtime it names (the C++ targets choose that).
set(probe "${CMAKE_BINARY_DIR}/rust-probe")
file(WRITE "${probe}/probe.rs" "")
execute_process(COMMAND "${ROPEWAY_RUSTC}" --crate-type staticlib --crate-name ropeway_probe --print native-static-libs
        -o "${probe}/probe${CMAKE_STATIC_LIBRARY_SUFFIX}" "${probe}/probe.rs"
    RESULT_VARIABLE probe_result OUTPUT_VARIABLE probe_out ERROR_VARIABLE probe_out)
if(NOT probe_result EQUAL 0)
    message(FATAL_ERROR "rustc failed on an empty static library:\n${probe_out}")
endif()
if(NOT probe_out MATCHES "native-static-libs: ([^\r\n]*)")
    message(FATAL_ERROR "rustc did not list the Rust standard library's system libraries:\n${probe_out}")
endif()
separate_arguments(ROPEWAY_RUST_SYSTEM_LIBS NATIVE_COMMAND "${CMAKE_MATCH_1}")
list(FILTER ROPEWAY_RUST_SYSTEM_LIBS EXCLUDE REGEX "^(msvcrt\\.lib|/defaultlib:msvcrt)$")
message(STATUS "Rust standard library needs: ${ROPEWAY_RUST_SYSTEM_LIBS}")

add_custom_target(ropeway_mailbox_rust
    COMMAND "${ROPEWAY_CARGO}" build --package dazblender-mailbox-c --release --locked --target-dir "${ROPEWAY_RUST_DIR}"
    WORKING_DIRECTORY "${CMAKE_CURRENT_LIST_DIR}"
    BYPRODUCTS "${ROPEWAY_MAILBOX_LIB}"
    COMMENT "cargo build --package dazblender-mailbox-c --release"
    VERBATIM)
add_library(ropeway_mailbox INTERFACE)
add_dependencies(ropeway_mailbox ropeway_mailbox_rust)  # followed by everything that links ropeway_mailbox
target_include_directories(ropeway_mailbox INTERFACE "${CMAKE_CURRENT_LIST_DIR}/include" "${CMAKE_CURRENT_LIST_DIR}/qt")
target_link_libraries(ropeway_mailbox INTERFACE "${ROPEWAY_MAILBOX_LIB}" ${ROPEWAY_RUST_SYSTEM_LIBS} Qt6::Core)

add_executable(ropeway_mailbox_test "${CMAKE_CURRENT_LIST_DIR}/qt/RopewayMailboxTest.cpp")
set_target_properties(ropeway_mailbox_test PROPERTIES AUTOMOC ON)
target_link_libraries(ropeway_mailbox_test PRIVATE ropeway_mailbox Qt6::Test)
