@echo off
setlocal
set "PYTHONPATH=%~dp0..\..;%PYTHONPATH%"
rem The project's Python: .venv in the repository folder or in a folder above it, else python on the path.
set "PY="
for %%D in ("%~dp0..\.." "%~dp0..\..\.." "%~dp0..\..\..\.." "%~dp0..\..\..\..\.." "%~dp0..\..\..\..\..\.." "%~dp0..\..\..\..\..\..\..") do if not defined PY if exist "%%~fD\.venv\Scripts\python.exe" set "PY=%%~fD\.venv\Scripts\python.exe"
if not defined PY set "PY=python"
"%PY%" -B -m prometheus.engine %*
