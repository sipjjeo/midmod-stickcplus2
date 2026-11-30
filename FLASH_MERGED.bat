@echo off
set PORT=%1
if "%PORT%"=="" set PORT=COM3
set ESPTOOL=%USERPROFILE%\.platformio\packages\tool-esptoolpy\esptool.py
python "%ESPTOOL%" --chip esp32 --port %PORT% write_flash --flash_mode dio --flash_size 8MB 0x0 "%~dp0release\merged-midmod-plus2-8mb.bin"
