@echo off
chcp 65001 >nul
set "D=%LOCALAPPDATA%\Programs\PeriphericsRGB"
if exist "%D%\periphericsrgb.exe" "%D%\periphericsrgb.exe" stop
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v PeriphericsRGB /f >nul 2>&1
del /q "%D%\periphericsrgb.exe" "%D%\periphericsrgbd.exe" "%D%\periphericsrgb-gui.exe"
rmdir "%D%"
powershell -NoProfile -Command "Remove-Item ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'PeriphericsRGB.lnk')) -ErrorAction SilentlyContinue"
echo Desinstalado. Tus perfiles siguen en %APPDATA%\periphericsrgb
pause
