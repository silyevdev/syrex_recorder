@echo off
chcp 65001 >nul
cd /d "%~dp0"
title SYREX REC - build installer

echo [1/4] Installing Python packages...
python -m pip install --upgrade pyside6-essentials pyinstaller
if errorlevel 1 goto :err

echo [2/4] Checking ffmpeg...
set "FFCACHE=%LOCALAPPDATA%\SYREX REC\ffmpeg.exe"
if not exist ffmpeg.exe (
  if exist "%FFCACHE%" (
    for %%A in ("%FFCACHE%") do if %%~zA GTR 10000000 copy /y "%FFCACHE%" ffmpeg.exe >nul
  )
)
call :checkff
if "%FFOK%"=="1" goto :ffready
echo      Downloading ffmpeg once; future builds reuse the local cache...
curl.exe -L --retry 3 -o ff.zip https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip
call :tryzip
call :checkff
if "%FFOK%"=="1" goto :ffready
curl.exe -L --retry 3 -o ff.zip https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip
call :tryzip
call :checkff
if "%FFOK%"=="1" goto :ffready
echo [!] ffmpeg download failed. Put ffmpeg.exe next to this file manually, then run again.
goto :err
:ffready
if not exist "%LOCALAPPDATA%\SYREX REC" mkdir "%LOCALAPPDATA%\SYREX REC"
copy /y ffmpeg.exe "%FFCACHE%" >nul

choice /c YN /n /m "Test the app before building? [Y/N] "
if errorlevel 2 goto :build
echo Launching preview - close the app window when you are done...
python app.py
choice /c YN /n /m "Continue and build the installer? [Y/N] "
if errorlevel 2 goto :cancel

:build
echo [3/4] Building SyrexRec.exe...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
python -m PyInstaller --noconfirm --clean --noconsole --onedir --name SyrexRec --icon icon.ico --add-data "icon.ico;." --add-data "logo.png;." --add-data "ffmpeg.exe;." --add-data "fonts;fonts" --add-data "assets;assets" app.py
if errorlevel 1 goto :err
if not exist "dist\SyrexRec\SyrexRec.exe" goto :broken
for %%A in ("dist\SyrexRec\SyrexRec.exe") do if %%~zA LSS 500000 goto :broken

echo [4/4] Creating installer...
set "ISCC="
for %%V in (7 6 5) do (
  for %%B in ("%ProgramFiles%" "%ProgramFiles(x86)%" "%LocalAppData%\Programs") do (
    if not defined ISCC if exist "%%~B\Inno Setup %%V\ISCC.exe" set "ISCC=%%~B\Inno Setup %%V\ISCC.exe"
  )
)
if not defined ISCC (
  echo [!] Inno Setup not found. Install it from https://jrsoftware.org/isdl.php and run again.
  goto :err
)
if exist installer rmdir /s /q installer
"%ISCC%" installer.iss
if errorlevel 1 goto :err
if not exist "installer\SyrexRec_Setup.exe" goto :broken
for %%A in ("installer\SyrexRec_Setup.exe") do if %%~zA LSS 5000000 goto :broken

echo.
echo ==========================================
echo  DONE!  installer\SyrexRec_Setup.exe
echo ==========================================
explorer installer
pause
exit /b 0

:cancel
echo Build cancelled.
pause
exit /b 0

:broken
echo.
echo [!] The output file is missing or too small.
echo     Check antivirus quarantine and verify file source before restoring anything.
goto :err

:checkff
set FFOK=0
if exist ffmpeg.exe for %%A in (ffmpeg.exe) do if %%~zA GTR 10000000 set FFOK=1
exit /b

:tryzip
if not exist ff.zip exit /b
powershell -NoProfile -Command "try { Expand-Archive -Force ff.zip ffx; $f = Get-ChildItem ffx -Recurse -Filter ffmpeg.exe | Select-Object -First 1; Copy-Item $f.FullName ffmpeg.exe -Force } catch {}"
if exist ffx rmdir /s /q ffx
del ff.zip
exit /b

:err
echo.
echo Build failed.
pause
exit /b 1
