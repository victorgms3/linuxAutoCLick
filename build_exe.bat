@echo off
echo ============================================
echo   Skeez Click - Build standalone .exe
echo ============================================
echo.

echo [1/3] Installing dependencies...
pip install -q pynput customtkinter pyinstaller pillow
echo  Done.
echo.

echo [2/3] Generating icon...
python create_icon.py
echo.

echo [3/3] Building Skeez Click.exe...
python -m PyInstaller --onefile --windowed ^
    --name "Skeez Click" ^
    --icon=icon.ico ^
    --add-data "icon.ico;." ^
    --hidden-import pynput.keyboard ^
    --hidden-import pynput.mouse ^
    --collect-all customtkinter ^
    autoclick.py

echo.
if exist "dist\Skeez Click.exe" (
    echo  ============================================
    echo   SUCCESS!
    echo   dist\Skeez Click.exe is ready.
    echo   Move it anywhere — no Python needed.
    echo  ============================================
) else (
    echo   Build failed. Check errors above.
)
echo.
pause
