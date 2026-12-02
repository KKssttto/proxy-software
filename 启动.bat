@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PYW="
for %%P in ("%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe" "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe") do (
    if exist %%P set "PYW=%%~P"
)
if not defined PYW (
    where pythonw >nul 2>nul && set "PYW=pythonw"
)
if not defined PYW (
    echo [错误] 没找到 pythonw.exe，请确认已安装 Python 3.10+。
    pause
    exit /b 1
)

start "" "%PYW%" "%~dp0main.py"