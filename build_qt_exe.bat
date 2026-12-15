@echo off
title Building Stack Chat (.exe)
cd /d "%~dp0"
echo ============================================================
echo   Building Stack Chat  -  this takes 2-5 minutes
echo ============================================================
echo.

if not exist "whatsapp_dashboard_qt.py" (
  echo ERROR: whatsapp_dashboard_qt.py is not in this folder.
  echo Put this .bat file next to whatsapp_dashboard_qt.py and wa_core.py.
  pause
  exit /b 1
)
if not exist "stack_chat.ico" (
  echo ERROR: stack_chat.ico is not in this folder.
  pause
  exit /b 1
)
if not exist "version_info.txt" (
  echo ERROR: version_info.txt is not in this folder.
  pause
  exit /b 1
)

set PY=python
where python >nul 2>&1 || set PY=py

echo [1/3] Installing / updating the build tools...
%PY% -m pip install --retries 10 --timeout 60 pyinstaller PySide6 selenium mysql-connector-python pillow
if errorlevel 1 (
  echo.
  echo WARNING: could not check/install the tools - trying to build with what is installed...
)
echo.
echo Database drivers (any that fail are skipped - the rest still work^)...
for %%D in (pyodbc python-tds psycopg2-binary pg8000 oracledb) do (
  %PY% -m pip install --retries 5 --timeout 60 --only-binary=:all: %%D >nul 2>&1 && (echo    OK      %%D) || (echo    skipped %%D)
)

echo.
echo Direct mode - WhatsApp without Chrome (if this fails, Chrome mode still works^)...
%PY% -m pip install --retries 5 --timeout 60 neonize segno >nul 2>&1 && (echo    OK      neonize) || (echo    skipped neonize)
%PY% -m pip uninstall -y python-magic >nul 2>&1
%PY% -m pip install --retries 5 --timeout 60 python-magic-bin >nul 2>&1 && (echo    OK      python-magic-bin) || (echo    skipped python-magic-bin)
set NEO_ARGS=
%PY% -c "import neonize.client, segno" >nul 2>&1 && set NEO_ARGS=--collect-all neonize --collect-all segno
if defined NEO_ARGS %PY% -c "import magic" >nul 2>&1 && set NEO_ARGS=%NEO_ARGS% --collect-all magic
if defined NEO_ARGS set NEO_ARGS=%NEO_ARGS% --collect-all cryptography
rem Python's stable-ABI DLLs (python3.dll, and python3t.dll on Python 3.15+) - PyInstaller can miss them
set PY3DLL=
set PY3TDLL=
for /f "usebackq delims=" %%P in (`%PY% -c "import sys,os;b=sys.base_prefix;c=[os.path.join(b,x,'python3.dll') for x in ('','DLLs')];print(next((q for q in c if os.path.exists(q)),''))"`) do set PY3DLL=%%P
for /f "usebackq delims=" %%P in (`%PY% -c "import sys,os;b=sys.base_prefix;print(next((os.path.join(r,'python3t.dll') for r,d,f in os.walk(b) if 'python3t.dll' in f),''))"`) do set PY3TDLL=%%P
if defined NEO_ARGS if defined PY3DLL set NEO_ARGS=%NEO_ARGS% --add-binary "%PY3DLL%;."
if defined NEO_ARGS if defined PY3TDLL set NEO_ARGS=%NEO_ARGS% --add-binary "%PY3TDLL%;."
if defined PY3TDLL (echo    Found %PY3TDLL%) else (echo    python3t.dll not found)
if defined NEO_ARGS (echo    Direct mode will be included.) else (echo    Direct mode NOT included - neonize did not load.)

echo.
echo [2/3] Building the .exe ...
%PY% -m PyInstaller --noconfirm --onefile --windowed --clean ^
  --collect-all selenium --collect-all mysql.connector ^
  --collect-all oracledb --collect-all pytds --collect-all pg8000 ^
  --hidden-import pyodbc --hidden-import psycopg2 --hidden-import wa_direct %NEO_ARGS% ^
  --exclude-module pandas --exclude-module pyarrow --exclude-module scipy --exclude-module matplotlib ^
  --icon stack_chat.ico --add-data "stack_chat.ico;." ^
  --version-file version_info.txt ^
  --workpath "%TEMP%\StackChat_build" --distpath "%TEMP%\StackChat_dist" ^
  --name StackChat whatsapp_dashboard_qt.py
if errorlevel 1 goto :fail

echo.
echo [3/3] Copying the .exe next to your settings and WhatsApp login...
copy /y "%TEMP%\StackChat_dist\StackChat.exe" "StackChat.exe" >nul
if errorlevel 1 goto :fail

echo.
echo ============================================================
echo   DONE!  StackChat.exe is now in this folder.
echo   Double-click it to open the dashboard.
echo   (You can delete the "build" and "dist" folders and the .spec file.)
echo ============================================================
pause
exit /b 0

:fail
echo.
echo ************************************************************
echo   Something went wrong - take a screenshot of this window
echo   and send it to Claude.
echo ************************************************************
pause
exit /b 1
