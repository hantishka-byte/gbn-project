@echo off
REM ============================================================
REM  Build script for the GBN Reliable File Transfer executable.
REM  Run this ON WINDOWS (Windows 10), inside the unzipped project
REM  folder, by double-clicking it or running it from cmd.exe.
REM
REM  It produces:  dist\1820269129GBNFileTransfer.exe
REM  (studentID + projectName, per the course naming convention,
REM   no Chinese characters in the filename)
REM ============================================================

setlocal

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python was not found on PATH. Install Python 3.9+ from
    echo https://www.python.org/downloads/windows/ and check "Add to PATH"
    echo during setup, then re-run this script.
    pause
    exit /b 1
)

echo [1/3] Installing PyInstaller (only needs to happen once)...
python -m pip install --upgrade pyinstaller

echo [2/3] Building the single-file executable...
cd /d "%~dp0..\src"
python -m PyInstaller --onefile --console --name 1820269129GBNFileTransfer ^
    --distpath "%~dp0..\dist" --workpath "%~dp0build_work" --specpath "%~dp0" ^
    main.py

if errorlevel 1 (
    echo.
    echo Build FAILED - see the PyInstaller output above.
    pause
    exit /b 1
)

echo [3/3] Copying a sample config.ini next to the executable...
copy /Y "%~dp0..\src\config_host1.ini" "%~dp0..\dist\config.ini" >nul

echo.
echo ============================================================
echo  Build complete:  dist\1820269129GBNFileTransfer.exe
echo  Edit dist\config.ini (ports, peer IP, send/recv file paths)
echo  before running it, or pass a config file as an argument:
echo      1820269129GBNFileTransfer.exe  C:\path\to\config.ini
echo ============================================================
pause
