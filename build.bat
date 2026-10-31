@echo off
setlocal
cd /d "%~dp0"

where dart >nul 2>nul
if errorlevel 1 (
  echo Dart SDK not found in PATH. 1>&2
  exit /b 1
)

if not exist "bin\main.dart" (
  echo Cannot find bin\main.dart. 1>&2
  exit /b 1
)

if not exist "bin\yt-dlp" (
  echo Cannot find bin\yt-dlp. 1>&2
  exit /b 1
)

dart pub get
if errorlevel 1 exit /b 1

if not exist "build" mkdir "build"

if exist "build\yt-dlp.exe" attrib -R "build\yt-dlp.exe" >nul

dart compile exe "bin\main.dart" -o "build\yt-dlp.exe"
if errorlevel 1 exit /b 1

if exist "build\yt-dlp" rmdir /s /q "build\yt-dlp"
robocopy "bin\yt-dlp" "build\yt-dlp" /E /XD cache .temp temp logs /XF cookies.txt ytdlp.config.json /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo Failed to copy runtime folder. 1>&2
  exit /b 1
)

echo Build completed: build\yt-dlp.exe
endlocal
