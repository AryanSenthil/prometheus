@echo off
setlocal
set OPENBLAS_NUM_THREADS=1
rem Called by the judge as: build.cmd <job.json> <out-folder>
rem The project's Python: .venv in the repository folder or in a folder above it, else python on the path.
set "PY="
for %%D in ("%~dp0..\.." "%~dp0..\..\.." "%~dp0..\..\..\.." "%~dp0..\..\..\..\.." "%~dp0..\..\..\..\..\.." "%~dp0..\..\..\..\..\..\..") do if not defined PY if exist "%%~fD\.venv\Scripts\python.exe" set "PY=%%~fD\.venv\Scripts\python.exe"
if not defined PY set "PY=python"
"%PY%" -B "%~dp0engine.py" %1 %2
