# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

# The Ropeway plugin for Daz Studio 6, dsp_Ropeway.dll: listens on the mailbox (spec/MAILBOX.md) for tool calls and
# packages, and adds the menu items of both.
# Build with cargo xtask build-daz-plugin (Release only). Without DAZ_SDK_DIR only the mailbox library, the dialog reader
# and their tests are built.
cmake_minimum_required(VERSION 3.28)
project(RopewayPlugin VERSION 0.5.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
# Daz Studio and its Qt are release builds: always the release C runtime
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

find_package(Qt6 REQUIRED COMPONENTS Core Test Widgets)
# Daz Studio 6.26 ships Qt 6.10.3: build against the same minor version
if(NOT Qt6_VERSION VERSION_GREATER_EQUAL 6.10 OR Qt6_VERSION VERSION_GREATER_EQUAL 6.11)
    message(FATAL_ERROR "Qt ${Qt6_VERSION} found; Daz Studio 6.26 needs Qt 6.10")
endif()

# the mailbox library, as the target ropeway_mailbox, and its test
include("${CMAKE_CURRENT_SOURCE_DIR}/../../crates/mailbox-c/mailbox-c.cmake")

# what a modal dialog says, for the presence's busy_reason (D2, M13): Qt Widgets only, tested on real widgets
add_library(dbmcp_busy STATIC src/DbmcpBusy.cpp src/DbmcpBusy.h)
target_include_directories(dbmcp_busy PUBLIC src)
target_link_libraries(dbmcp_busy PUBLIC Qt6::Core Qt6::Widgets)

add_executable(dbmcp_busy_test tests/DbmcpBusyTest.cpp)
set_target_properties(dbmcp_busy_test PROPERTIES AUTOMOC ON)
target_link_libraries(dbmcp_busy_test PRIVATE dbmcp_busy Qt6::Test)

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

    # the tool script is built into the DLL (src/dbmcp.qrc); the transfer's scripts (daz/scripts) are files in a content
    # directory: other scripts and the user run them too
    add_library(ropeway_plugin SHARED src/RopewayPlugin.cpp src/RopewayCommon.h src/DbbActions.cpp src/DbbActions.h
        src/DbmcpScriptsAction.cpp src/DbmcpScriptsAction.h src/dbmcp.qrc src/Ropeway.def
        "${DAZ_SDK_DIR}/include/dzsdkmemorydefines.cpp")
    set_target_properties(ropeway_plugin PROPERTIES AUTOMOC ON AUTORCC ON OUTPUT_NAME dsp_Ropeway)
    set_property(SOURCE src/dbmcp.qrc APPEND PROPERTY OBJECT_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/scripts/dbmcp_tools.dsa")
    target_link_libraries(ropeway_plugin PRIVATE ropeway_mailbox dbmcp_busy dzcore dzsdkmemory
        Qt6::Core Qt6::Core5Compat Qt6::Gui Qt6::Widgets Qt6::Qml)
    # the SDK's own build settings: its headers still carry Qt 5 migration code (DZ_QT_MIGRATION), and a std::mutex
    # built by a newer compiler crashes on the older MSVC runtime Daz Studio may load (_DISABLE_CONSTEXPR_...)
    target_compile_definitions(ropeway_plugin PRIVATE DZ_QT_MIGRATION _DISABLE_CONSTEXPR_MUTEX_CONSTRUCTOR
        ROPEWAY_PLUGIN_VERSION="${PROJECT_VERSION}" ROPEWAY_VERSION_MAJOR=${PROJECT_VERSION_MAJOR}
        ROPEWAY_VERSION_MINOR=${PROJECT_VERSION_MINOR} ROPEWAY_VERSION_PATCH=${PROJECT_VERSION_PATCH})
    target_compile_options(ropeway_plugin PRIVATE /U_DEBUG /utf-8)
endif()
