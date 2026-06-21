@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "GUI_SCRIPT=%SCRIPT_DIR%mixpre_iso_extractor_gui.py"

where python.exe >nul 2>nul
if %ERRORLEVEL%==0 (
  python.exe "%GUI_SCRIPT%"
  goto :end
)

where py.exe >nul 2>nul
if %ERRORLEVEL%==0 (
  py.exe "%GUI_SCRIPT%"
  goto :end
)

echo Python est introuvable.
echo Installe Python 3, puis relance cet outil.
pause

:end
endlocal
