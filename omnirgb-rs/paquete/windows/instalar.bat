@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "D=%LOCALAPPDATA%\Programs\OmniRGB"
if not exist omnirgbd.exe (
  echo Primero descomprime el ZIP completo en una carpeta.
  pause
  exit /b 1
)
if exist "%D%\omnirgb.exe" "%D%\omnirgb.exe" stop
if not exist "%D%" mkdir "%D%"
copy /y omnirgb.exe "%D%" >nul || goto error
copy /y omnirgbd.exe "%D%" >nul || goto error
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v OmniRGB /t REG_SZ /d "\"%D%\omnirgbd.exe\"" /f >nul || goto error
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'OmniRGB.lnk')); $s.TargetPath=$env:LOCALAPPDATA+'\Programs\OmniRGB\omnirgb.exe'; $s.Save()"
echo.
echo Listo. Se abre el menu; luego usa el icono OmniRGB del escritorio.
start "" "%D%\omnirgb.exe"
exit /b 0
:error
echo No se pudo instalar. Cierra OmniRGB e intenta otra vez.
pause
exit /b 1
