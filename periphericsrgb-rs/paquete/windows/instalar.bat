@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "D=%LOCALAPPDATA%\Programs\PeriphericsRGB"
if not exist periphericsrgbd.exe (
  echo Primero descomprime el ZIP completo en una carpeta.
  pause
  exit /b 1
)
rem An open window would keep its file in use, and starts the service again.
taskkill /im periphericsrgb-gui.exe >nul 2>&1 && ping -n 3 127.0.0.1 >nul
rem Still there: it did not answer. Its changes were already sent.
taskkill /f /im periphericsrgb-gui.exe >nul 2>&1 && ping -n 2 127.0.0.1 >nul
if exist "%D%\periphericsrgb.exe" "%D%\periphericsrgb.exe" stop
rem The program was called OmniRGB: two services must not drive the same keyboard.
set "O=%LOCALAPPDATA%\Programs\OmniRGB"
if exist "%O%\omnirgb.exe" (
  "%O%\omnirgb.exe" stop
  reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v OmniRGB /f >nul 2>&1
  del /q "%O%\omnirgb.exe" "%O%\omnirgbd.exe"
  rmdir "%O%"
  powershell -NoProfile -Command "Remove-Item ([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'OmniRGB.lnk')) -ErrorAction SilentlyContinue"
)
if not exist "%D%" mkdir "%D%"
copy /y periphericsrgb.exe "%D%" >nul || goto error
copy /y periphericsrgbd.exe "%D%" >nul || goto error
copy /y periphericsrgb-gui.exe "%D%" >nul || goto error
start "" "%D%\periphericsrgbd.exe"
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v PeriphericsRGB /t REG_SZ /d "\"%D%\periphericsrgbd.exe\"" /f >nul || goto error
powershell -NoProfile -Command "$d=$env:LOCALAPPDATA+'\Programs\PeriphericsRGB\'; $m=[Environment]::GetFolderPath('Programs'); $w=New-Object -ComObject WScript.Shell; foreach($x in @(@([Environment]::GetFolderPath('Desktop'),'PeriphericsRGB','periphericsrgb-gui.exe'),@($m,'PeriphericsRGB','periphericsrgb-gui.exe'),@($m,'PeriphericsRGB consola','periphericsrgb.exe'))){ $s=$w.CreateShortcut([IO.Path]::Combine($x[0],$x[1]+'.lnk')); $s.TargetPath=$d+$x[2]; $s.Save() }"
echo.
echo Listo. Se abre la ventana; luego busca PeriphericsRGB en el escritorio o en el menu Inicio.
echo El menu de consola se llama "PeriphericsRGB consola".
start "" "%D%\periphericsrgb-gui.exe"
exit /b 0
:error
echo No se pudo instalar. Cierra PeriphericsRGB e intenta otra vez.
pause
exit /b 1
