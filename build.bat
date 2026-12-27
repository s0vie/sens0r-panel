@echo off
REM Builds dist\sensor_v2.exe (single file, no console window).
cd /d "%~dp0"
python -m pip install --quiet PySide6-Essentials psutil pyinstaller
python make_icon.py
set ICON=
if exist sensor.ico set ICON=--icon sensor.ico
python -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name sensor_v2 %ICON% ^
  --exclude-module tkinter --exclude-module PyQt6 --exclude-module PySide6.QtNetwork ^
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtPdf ^
  --exclude-module PySide6.QtSvg --exclude-module PySide6.QtMultimedia ^
  --add-data "app\assets;app\assets" ^
  sensor_gui.py
echo.
echo built: %~dp0dist\sensor_v2.exe
