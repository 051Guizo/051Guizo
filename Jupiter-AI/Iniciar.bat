@echo off
setlocal
title Jupiter - Inicializacao
cd /d "%~dp0"
if not exist "jupiter.py" (
 echo Extraia todos os arquivos do ZIP antes de iniciar.
 pause
 exit /b 1
)
set "PYTHONUTF8=1"
py -3 -c "import sys,tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
 py -3 -c "import sys,subprocess,pathlib; w=pathlib.Path(sys.executable).with_name('pythonw.exe'); subprocess.Popen([str(w),str(pathlib.Path('jupiter.py').absolute())])"
 goto fim
)
python -c "import sys,tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
 python -c "import sys,subprocess,pathlib; w=pathlib.Path(sys.executable).with_name('pythonw.exe'); subprocess.Popen([str(w),str(pathlib.Path('jupiter.py').absolute())])"
 goto fim
)
echo Instale Python 3.10 ou superior com Tcl/Tk e adicione Python ao PATH.
echo https://www.python.org/downloads/windows/
pause
exit /b 1
:fim
if errorlevel 1 pause
