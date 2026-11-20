@echo off
chcp 65001 >nul
rem Builds the portable Кадромат folder in dist\Кадромат (no installation needed).
setlocal
cd /d "%~dp0"
set "APP=Кадромат"
if not exist .venv\Scripts\python.exe (
  echo Missing .venv - create it first, see README.md
  exit /b 1
)
.venv\Scripts\python.exe tools\make_icon.py && .venv\Scripts\python.exe tools\make_version.py || exit /b 1
rem keep the user's settings / session / logs if the program is used from dist
if exist "dist\%APP%\data" (
  if exist "data_keep" rmdir /s /q "data_keep"
  move "dist\%APP%\data" "data_keep" >nul
)
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed ^
  --name "%APP%" ^
  --icon resources\icon.ico --noupx --version-file build\version_info.txt ^
  --add-data "resources;resources" ^
  --paths src ^
  --exclude-module tkinter ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtPdf ^
  --exclude-module PySide6.QtMultimedia --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtCharts ^
  --distpath dist --workpath build ^
  src\Kadromat.py
set BUILD_ERR=%ERRORLEVEL%
if exist "data_keep" move "data_keep" "dist\%APP%\data" >nul
if not "%BUILD_ERR%"=="0" exit /b %BUILD_ERR%
copy /y "README.md" "dist\%APP%\README.md" >nul
copy /y "LICENSE" "dist\%APP%\LICENSE" >nul
echo.
echo Done: dist\%APP%\%APP%.exe
