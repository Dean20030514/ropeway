# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

# The DazBlenderBridge plugin for Daz Studio 6: listens on the one-click mailbox (format/SPEC.md "Mailbox").
# Build with cargo xtask build-daz-plugin (Release only). Without DAZ_SDK_DIR only the mailbox core and its test are
# built.
cmake_minimum_required(VERSION 3.28)
project(DazBlenderBridgePlugin VERSION 0.4.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
# Daz Studio and its Qt are release builds: always the release C runtime
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

find_package(Qt6 REQUIRED COMPONENTS Core Test)
# Daz Studio 6.26 ships Qt 6.10.3: build against the same minor version
if(NOT Qt6_VERSION VERSION_GREATER_EQUAL 6.10 OR Qt6_VERSION VERSION_GREATER_EQUAL 6.11)
    message(FATAL_ERROR "Qt ${Qt6_VERSION} found; Daz Studio 6.26 needs Qt 6.10")
endif()

# The mailbox core is the Rust static library in mailbox/ (plan item 28), behind src/DbbMailbox.h. cargo builds it on
# every build (it decides what is stale) into this build folder, apart from the Cargo workspace's target/ (the
# DazBlender repository root's, root plan item 56; its Cargo.lock is the one --locked checks); release only,
# with the release C runtime the C++ targets bring (/MD). It is the only Rust library in the DLL: two in one MSVC
# binary clash (rust-lang/rust#143931).
find_program(DBB_CARGO cargo REQUIRED)
find_program(DBB_RUSTC rustc REQUIRED)
set(DBB_RUST_DIR "${CMAKE_BINARY_DIR}/rust")
set(DBB_MAILBOX_LIB
    "${DBB_RUST_DIR}/release/${CMAKE_STATIC_LIBRARY_PREFIX}dbb_mailbox${CMAKE_STATIC_LIBRARY_SUFFIX}")
# The system libraries the Rust standard library needs (the library itself uses no other crate), as rustc lists them
# for an empty static library, without the C runtime it names (the C++ targets choose that).
set(probe "${CMAKE_BINARY_DIR}/rust-probe")
file(WRITE "${probe}/probe.rs" "")
execute_process(COMMAND "${DBB_RUSTC}" --crate-type staticlib --crate-name dbb_probe --print native-static-libs
        -o "${probe}/probe${CMAKE_STATIC_LIBRARY_SUFFIX}" "${probe}/probe.rs"
    RESULT_VARIABLE probe_result OUTPUT_VARIABLE probe_out ERROR_VARIABLE probe_out)
if(NOT probe_result EQUAL 0)
    message(FATAL_ERROR "rustc failed on an empty static library:\n${probe_out}")
endif()
if(NOT probe_out MATCHES "native-static-libs: ([^\r\n]*)")
    message(FATAL_ERROR "rustc did not list the Rust standard library's system libraries:\n${probe_out}")
endif()
separate_arguments(DBB_RUST_SYSTEM_LIBS NATIVE_COMMAND "${CMAKE_MATCH_1}")
list(FILTER DBB_RUST_SYSTEM_LIBS EXCLUDE REGEX "^(msvcrt\\.lib|/defaultlib:msvcrt)$")
message(STATUS "Rust standard library needs: ${DBB_RUST_SYSTEM_LIBS}")

add_custom_target(dbb_mailbox_rust
    COMMAND "${DBB_CARGO}" build --package dbb-mailbox --release --locked --target-dir "${DBB_RUST_DIR}"
    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/mailbox"
    BYPRODUCTS "${DBB_MAILBOX_LIB}"
    COMMENT "cargo build --package dbb-mailbox --release"
    VERBATIM)
add_library(dbb_mailbox INTERFACE)
add_dependencies(dbb_mailbox dbb_mailbox_rust)  # followed by everything that links dbb_mailbox
target_include_directories(dbb_mailbox INTERFACE "${CMAKE_CURRENT_SOURCE_DIR}/src"
    "${CMAKE_CURRENT_SOURCE_DIR}/mailbox/include")
target_link_libraries(dbb_mailbox INTERFACE "${DBB_MAILBOX_LIB}" ${DBB_RUST_SYSTEM_LIBS} Qt6::Core)

add_executable(dbb_mailbox_test tests/DbbMailboxTest.cpp)
set_target_properties(dbb_mailbox_test PROPERTIES AUTOMOC ON)
target_link_libraries(dbb_mailbox_test PRIVATE dbb_mailbox Qt6::Test)

# The plugin itself needs the Daz Studio 6 SDK (kept outside this repository: it is Daz's licensed code).
# Only its headers and import libraries are used, not its CMakeLists (that one wants Qt modules the plugin never uses).
set(DAZ_SDK_DIR "" CACHE PATH "Daz Studio 6 SDK folder (with include/ and x64/lib/)")
if(DAZ_SDK_DIR)
    if(NOT WIN32)
        message(FATAL_ERROR "the plugin is built for Windows only so far")
    endif()
    foreach(f include/dzplugin.h include/dzsdkmemorydefines.cpp x64/lib/dzcore.lib x64/lib/dzsdkmemory.lib)
        if(NOT EXISTS "${DAZ_SDK_DIR}/${f}")
            message(FATAL_ERROR "${DAZ_SDK_DIR}/${f} not found: is DAZ_SDK_DIR the SDK's top folder?")
        endif()
    endforeach()
    find_package(Qt6 REQUIRED COMPONENTS Core5Compat Gui Widgets Qml)

    add_library(dzcore SHARED IMPORTED)
    set_target_properties(dzcore PROPERTIES IMPORTED_IMPLIB "${DAZ_SDK_DIR}/x64/lib/dzcore.lib"
        INTERFACE_INCLUDE_DIRECTORIES "${DAZ_SDK_DIR}/include")
    add_library(dzsdkmemory SHARED IMPORTED)
    set_target_properties(dzsdkmemory PROPERTIES IMPORTED_IMPLIB "${DAZ_SDK_DIR}/x64/lib/dzsdkmemory.lib")

    add_library(dbb_plugin SHARED src/DbbPlugin.cpp src/DbbActions.cpp src/DbbActions.h src/DazBlenderBridge.def
        "${DAZ_SDK_DIR}/include/dzsdkmemorydefines.cpp")
    set_target_properties(dbb_plugin PROPERTIES AUTOMOC ON)  # the menu actions are QObjects (DbbActions.h)
    target_link_libraries(dbb_plugin PRIVATE dbb_mailbox dzcore dzsdkmemory
        Qt6::Core Qt6::Core5Compat Qt6::Gui Qt6::Widgets Qt6::Qml)
    # the SDK's own build settings: its headers still carry Qt 5 migration code (DZ_QT_MIGRATION), and a std::mutex
    # built by a newer compiler crashes on the older MSVC runtime Daz Studio may load (_DISABLE_CONSTEXPR_...)
    target_compile_definitions(dbb_plugin PRIVATE DZ_QT_MIGRATION _DISABLE_CONSTEXPR_MUTEX_CONSTRUCTOR
        DBB_PLUGIN_VERSION="${PROJECT_VERSION}" DBB_VERSION_MAJOR=${PROJECT_VERSION_MAJOR}
        DBB_VERSION_MINOR=${PROJECT_VERSION_MINOR} DBB_VERSION_PATCH=${PROJECT_VERSION_PATCH})
    target_compile_options(dbb_plugin PRIVATE /U_DEBUG)
    set_target_properties(dbb_plugin PROPERTIES OUTPUT_NAME dsp_DazBlenderBridge)
endif()
