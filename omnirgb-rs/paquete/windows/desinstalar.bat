@echo off
chcp 65001 >nul
set "D=%LOCALAPPDATA%\Programs\OmniRGB"
if exist "%D%\omnirgb.exe" "%D%\omnirgb.exe" stop
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v OmniRGB /f >nul 2>&1
del /q "%D%\omnirgb.exe" "%D%\omnirgbd.exe"
rmdir "%D%"
powershell -NoProfile -Command "Remove-Item ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'OmniRGB.lnk')) -ErrorAction SilentlyContinue"
echo Desinstalado. Tus perfiles siguen en %APPDATA%\omnirgb
pause
