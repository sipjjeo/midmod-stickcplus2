@echo off
set PORT=%1
if "%PORT%"=="" set PORT=COM3
python -m platformio run -d "%~dp0" -e stickcplus2 -t uploadfs --upload-port %PORT%
