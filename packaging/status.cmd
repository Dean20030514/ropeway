@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
rem Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

rem DazBlenderMCP: check the installation, read only (dbmcp.exe status, through install.cmd).
setlocal EnableExtensions
set "DBMCP_ACTION=status"
call "%~dp0install.cmd" %*
exit /b %ERRORLEVEL%
