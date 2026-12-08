@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
rem Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

rem DazBlenderMCP: find a Python 3.13 or newer (py, python, then the one inside Blender) and run install.py.
rem uninstall.cmd sets DBMCP_ACTION=uninstall; DBMCP_NO_PAUSE=1 skips the final pause (tests).
rem The registered Python is the one found here: Blender's own only when no other is installed.
setlocal EnableExtensions
set "OLDCP="
for /f "tokens=*" %%a in ('chcp') do for %%b in (%%a) do set "OLDCP=%%b"
if defined OLDCP set "OLDCP=%OLDCP:.=%"
chcp 65001 >nul
set "HERE=%~dp0"
if not defined DBMCP_ACTION set "DBMCP_ACTION=install"
rem "install.cmd status" (or install/uninstall) names the action itself
for %%a in (install uninstall status) do if /i "%~1"=="%%a" set "DBMCP_ACTION="
set "CHECK=import sys; sys.exit(0 if sys.version_info[:2] >= (3, 13) else 1)"
set "PY="
py -3 -I -c "%CHECK%" >nul 2>&1 && set "PY=py -3"
if not defined PY python -I -c "%CHECK%" >nul 2>&1 && set "PY=python"
if not defined PY for /d %%D in ("%ProgramFiles%\Blender Foundation\Blender *") do for /d %%V in ("%%~D\*") do if exist "%%~V\python\bin\python.exe" set PY="%%~V\python\bin\python.exe"
set "RC=2"
if not defined PY goto :nopython
%PY% -I "%HERE%install.py" %DBMCP_ACTION% %*
set "RC=%ERRORLEVEL%"
goto :end
:nopython
echo 没有找到 Python 3.13 或更新的版本。请从 https://www.python.org 安装（或装 Blender 5.2 以上），再运行一次。
:end
if not defined DBMCP_NO_PAUSE pause
if defined OLDCP chcp %OLDCP% >nul
exit /b %RC%
