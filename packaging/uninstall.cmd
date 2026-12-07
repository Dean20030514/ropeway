@echo off
rem Ferry: remove what install.cmd installed (same Python search, then install.py uninstall).
setlocal EnableExtensions
set "FERRY_ACTION=uninstall"
call "%~dp0install.cmd" %*
exit /b %ERRORLEVEL%
