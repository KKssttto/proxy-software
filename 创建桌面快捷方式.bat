@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "TARGET=%~dp0dist\ProxySoftware.exe"
if not exist "%TARGET%" (
    echo 还没有打包，先运行 build.bat 生成 exe。
    pause
    exit /b 1
)

powershell -NoProfile -Command ^
  "$w=New-Object -ComObject WScript.Shell;" ^
  "$l=$w.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Proxy Software.lnk');" ^
  "$l.TargetPath='%TARGET%';" ^
  "$l.WorkingDirectory='%~dp0dist';" ^
  "$l.IconLocation='%TARGET%,0';" ^
  "$l.Description='按软件分配代理端口';" ^
  "$l.Save()"

echo 已在桌面创建「Proxy Software」快捷方式。
pause