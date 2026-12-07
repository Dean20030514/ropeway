@echo off
rem DazBlenderMCP: remove what install.cmd installed (same Python search, then install.py uninstall).
setlocal EnableExtensions
set "DBMCP_ACTION=uninstall"
call "%~dp0install.cmd" %*
exit /b %ERRORLEVEL%
