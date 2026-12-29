@echo off
chcp 65001 >nul
set "D=%LOCALAPPDATA%\Programs\PeriphericsRGB"
rem An open window would keep its file in use, and starts the service again.
taskkill /im periphericsrgb-gui.exe >nul 2>&1 && ping -n 3 127.0.0.1 >nul
rem Still there: it did not answer. Its changes were already sent.
taskkill /f /im periphericsrgb-gui.exe >nul 2>&1 && ping -n 2 127.0.0.1 >nul
if exist "%D%\periphericsrgb.exe" "%D%\periphericsrgb.exe" stop
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v PeriphericsRGB /f >nul 2>&1
del /q "%D%\periphericsrgb.exe" "%D%\periphericsrgbd.exe" "%D%\periphericsrgb-gui.exe"
if exist "%D%\*.exe" (
  echo No se pudo borrar todo. Cierra PeriphericsRGB y vuelve a abrir desinstalar.bat.
  pause
  exit /b 1
)
rmdir "%D%"
powershell -NoProfile -Command "$m=[Environment]::GetFolderPath('Programs'); Remove-Item ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'PeriphericsRGB.lnk')),($m+'\PeriphericsRGB.lnk'),($m+'\PeriphericsRGB consola.lnk') -ErrorAction SilentlyContinue"
echo Desinstalado. Tus perfiles siguen en %APPDATA%\periphericsrgb
pause
