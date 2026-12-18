@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Copyright (C) 2026 Dean20030514 and Ferry contributors
rem Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

rem Ferry: run ferry-install.exe, next to this file (plan item 22; no Python needed since then).
rem "install.cmd status" shows what is installed, "install.cmd diagnose" why it may not work (read only, plan
rem item 30); uninstall.cmd sets FERRY_ACTION=uninstall.
rem FERRY_NO_PAUSE=1 skips the final pause (tests).
setlocal EnableExtensions
if not defined FERRY_ACTION set "FERRY_ACTION=install"
rem "install.cmd status" (or install/uninstall/diagnose) names the action itself
for %%a in (install uninstall status diagnose) do if /i "%~1"=="%%a" set "FERRY_ACTION="
"%~dp0ferry-install.exe" %FERRY_ACTION% %*
set "RC=%ERRORLEVEL%"
if not defined FERRY_NO_PAUSE pause
exit /b %RC%
