# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

# The DazBlenderBridge plugin for Daz Studio 6: listens on the one-click mailbox (format/SPEC.md "Mailbox").
# Build with cargo xtask build-daz-plugin. Without DAZ_SDK_DIR only the mailbox core and its test are built.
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

add_library(dbb_mailbox STATIC src/DbbMailbox.cpp src/DbbMailbox.h)
target_include_directories(dbb_mailbox PUBLIC src)
target_link_libraries(dbb_mailbox PUBLIC Qt6::Core)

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
