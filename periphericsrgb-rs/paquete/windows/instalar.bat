@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "D=%LOCALAPPDATA%\Programs\PeriphericsRGB"
if not exist periphericsrgbd.exe (
  echo Primero descomprime el ZIP completo en una carpeta.
  pause
  exit /b 1
)
if exist "%D%\periphericsrgb.exe" "%D%\periphericsrgb.exe" stop
if not exist "%D%" mkdir "%D%"
copy /y periphericsrgb.exe "%D%" >nul || goto error
copy /y periphericsrgbd.exe "%D%" >nul || goto error
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v PeriphericsRGB /t REG_SZ /d "\"%D%\periphericsrgbd.exe\"" /f >nul || goto error
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'PeriphericsRGB.lnk')); $s.TargetPath=$env:LOCALAPPDATA+'\Programs\PeriphericsRGB\periphericsrgb.exe'; $s.Save()"
echo.
echo Listo. Se abre el menu; luego usa el icono PeriphericsRGB del escritorio.
start "" "%D%\periphericsrgb.exe"
exit /b 0
:error
echo No se pudo instalar. Cierra PeriphericsRGB e intenta otra vez.
pause
exit /b 1
