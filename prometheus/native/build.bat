@echo off
rem Builds Prometheus.exe into prometheus\native\build\. Run from anywhere: build.bat
rem Needs the Visual Studio Build Tools (C++) and vcpkg with the libraries listed in README.md beside this file.
rem Installs nothing. The vcpkg folder is PROMETHEUS_VCPKG if that is set; otherwise a folder named vcpkg or
rem .swarm\vcpkg, looked for in the repository folder and up to three folders above it.
setlocal
set HERE=%~dp0
set "VCPKG=%PROMETHEUS_VCPKG%"
for %%D in ("%HERE%..\.." "%HERE%..\..\.." "%HERE%..\..\..\.." "%HERE%..\..\..\..\..") do (
  if not defined VCPKG if exist "%%~fD\.swarm\vcpkg\scripts\buildsystems\vcpkg.cmake" set "VCPKG=%%~fD\.swarm\vcpkg"
  if not defined VCPKG if exist "%%~fD\vcpkg\scripts\buildsystems\vcpkg.cmake" set "VCPKG=%%~fD\vcpkg"
)
if not defined VCPKG (
  echo No vcpkg folder found. Set PROMETHEUS_VCPKG to yours; see README.md beside this file.
  exit /b 1
)
if not exist "%VCPKG%\scripts\buildsystems\vcpkg.cmake" (
  echo The libraries are not where this file expects them: %VCPKG%
  exit /b 1
)
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\Tools\VsDevCmd.bat" -arch=x64 -host_arch=x64 >nul || exit /b 1
cmake -S "%HERE%." -B "%HERE%build" -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo ^
  "-DCMAKE_TOOLCHAIN_FILE=%VCPKG%/scripts/buildsystems/vcpkg.cmake" ^
  -DVCPKG_TARGET_TRIPLET=x64-windows-release -DVCPKG_HOST_TRIPLET=x64-windows-release || exit /b 1
cmake --build "%HERE%build" || exit /b 1
echo Built: %HERE%build\Prometheus.exe
