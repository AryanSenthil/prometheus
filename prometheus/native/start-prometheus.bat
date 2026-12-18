@echo off
rem Starts the Prometheus app window for the owner, on his usual port. The window starts the tool server itself
rem if it is not already running, and stops it again on close only if it started it.
start "" "%~dp0build\Prometheus.exe" --port 8765
