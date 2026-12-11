@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
rem Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

rem DazBlenderMCP: run dbmcp.exe, next to this file, with "install" (or the action given first).
rem uninstall.cmd and status.cmd set DBMCP_ACTION; DBMCP_NO_PAUSE=1 skips the final pause (tests).
setlocal EnableExtensions
set "OLDCP="
for /f "tokens=*" %%a in ('chcp') do for %%b in (%%a) do set "OLDCP=%%b"
if defined OLDCP set "OLDCP=%OLDCP:.=%"
chcp 65001 >nul
if not defined DBMCP_ACTION set "DBMCP_ACTION=install"
rem "install.cmd status" (or install/uninstall) names the action itself
for %%a in (install uninstall status) do if /i "%~1"=="%%a" set "DBMCP_ACTION="
set "RC=2"
if not exist "%~dp0dbmcp.exe" goto :noexe
"%~dp0dbmcp.exe" %DBMCP_ACTION% %*
set "RC=%ERRORLEVEL%"
goto :end
:noexe
echo 发布包里没有 dbmcp.exe（可能被杀毒软件或智能应用控制删掉了）。请重新解压发布包，再运行一次。
:end
if not defined DBMCP_NO_PAUSE pause
if defined OLDCP chcp %OLDCP% >nul
exit /b %RC%
