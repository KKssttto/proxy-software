@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo [1/2] 检查依赖...
python -m pip install --quiet PyQt6 pyinstaller || goto :fail

echo [2/2] 打包中（约 1~3 分钟）...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name ProxySoftware ^
  --icon "assets\app.ico" ^
  --add-data "assets\app.ico;assets" ^
  --exclude-module tkinter ^
  --exclude-module PyQt6.QtWebEngineCore ^
  --exclude-module PyQt6.QtQuick ^
  main.py || goto :fail

echo.
echo 完成：dist\ProxySoftware.exe
pause
exit /b 0

:fail
echo.
echo 打包失败，请查看上面的错误信息。
pause
exit /b 1