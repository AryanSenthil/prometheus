@echo off
rem Prometheus: one command for the window and the tools, the same in a checkout and in the shared folder.
rem PowerShell and cmd run this file for ./run; Git Bash runs the file "run" beside it, which does the same.
rem   ./run start [port] [none]        start the window; it opens the nine-part demo unless "none"
rem                                    (the port: this copy's own, in .prometheus-port; a port given here becomes it)
rem   ./run TOOL [value] [name=value]  call one tool, for example:  ./run open_file 'C:\My parts\lid.step'
rem   ./run tools                      list the tools
rem   ./run feedback                   put the saved comments in one zip, ready to send
rem   ./run where                      say which copy of the app this folder uses
setlocal
set "R=%~dp0"
set "R=%R:~0,-1%"
set "A="
set "PY="
set "NAME="
if exist "%R%\prometheus\VERSION" set /p NAME=<"%R%\prometheus\VERSION"

rem 1. the shared folder: its own Python beside the app
if not exist "%R%\python\python.exe" goto not_shared
if not exist "%R%\prometheus\native\build\Prometheus.exe" goto not_shared
set "A=%R%"
set "PY=%R%\python\python.exe"
goto found
:not_shared
rem 2. a checkout built from source
if not exist "%R%\.venv\Scripts\python.exe" goto not_source
if not exist "%R%\prometheus\native\build\Prometheus.exe" goto not_source
set "A=%R%"
set "PY=%R%\.venv\Scripts\python.exe"
goto found
:not_source
rem 3. a checkout with the ready-built app in runtime\ (setup puts it there)
if defined NAME if exist "%R%\runtime\%NAME%\python\python.exe" if exist "%R%\runtime\%NAME%\prometheus\native\build\Prometheus.exe" set "A=%R%\runtime\%NAME%"
if not defined A for /d %%D in ("%R%\runtime\*") do if exist "%%~fD\python\python.exe" if exist "%%~fD\prometheus\native\build\Prometheus.exe" set "A=%%~fD"
if defined A set "PY=%A%\python\python.exe"
:found

if "%~1"=="" goto usage
if /i "%~1"=="help" goto usage
if not defined A goto not_set_up
if /i "%~1"=="start" goto start
if /i "%~1"=="feedback" goto feedback
if /i "%~1"=="where" goto where
if /i "%~1"=="tools" goto tools

rem a tool call: the app must be running, and be this folder's own copy; the door does not start a second one
set "PROMETHEUS_NO_START=./run start"
set "PROMETHEUS_APP=%A%"
set "PROMETHEUS_ASCII=1"
"%PY%" -B "%R%\prometheus\tool.py" %*
exit /b %errorlevel%

:tools
set "PROMETHEUS_NO_START=./run start"
set "PROMETHEUS_APP=%A%"
"%PY%" -B "%R%\prometheus\tool.py" --list
exit /b %errorlevel%

:start
rem this checkout's own launch.py, with the app's Python: it uses this copy's port (.prometheus-port, written by
rem setup), says which program holds it if one does, and writes this folder's .mcp.json
set "PROMETHEUS_NO_PAUSE=1"
set "PROMETHEUS_APP=%A%"
set "PORT=%~2"
set "NONE=%~3"
if /i "%PORT%"=="none" set "NONE=none"
if /i "%PORT%"=="none" set "PORT="
if not exist "%R%\prometheus\package\launch.py" goto no_launcher
"%PY%" -B "%R%\prometheus\package\launch.py" demo "%PORT%" "%NONE%"
if errorlevel 1 exit /b 1
exit /b 0

:no_launcher
echo This folder has no prometheus\package\launch.py to start the window with. Get the whole folder again.
exit /b 1

:feedback
if not exist "%A%\prometheus\package\feedback.py" goto no_feedback
"%PY%" -B "%A%\prometheus\package\feedback.py"
exit /b %errorlevel%
:no_feedback
echo This copy has no feedback helper. The comments are in the folder feedback beside the prometheus folder in "%A%".
exit /b 1

:where
echo Prometheus app: "%A%"
echo Python: "%PY%"
exit /b 0

:not_set_up
echo Prometheus is not set up in this folder yet. Run ./setup.bat -Check to see what is missing, then ./setup.bat to set it up.
exit /b 1

:usage
echo Prometheus, one command for the window and the tools:
echo   ./run start [port] [none]                 start the window (the nine-part demo opens unless "none")
echo   ./run open_file 'C:\My parts\lid.step'    call a tool; a first value without a name is its main argument
echo   ./run set_pull direction=+Z               name=value for the rest; directions as +Z, 0,0,1 or face
echo   ./run tools                               list the tools
echo   ./run feedback                            put the saved comments in one zip, ready to send
exit /b 0
