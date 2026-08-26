@echo off
rem Launch myAIDE with the project virtualenv.
rem
rem   myaide                     open with an empty document
rem   myaide tests\sample.cpp    open a file
rem   myaide /mock               use the stub client (no API key needed)
rem
rem Uses python.exe rather than pythonw.exe on purpose: a traceback stays
rem visible in this console instead of the window vanishing without a trace.

setlocal
set "PROJECT_DIR=%~dp0"
set "VENV_PY=%PROJECT_DIR%.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo [myaide] Virtualenv not found: %VENV_PY%
    echo.
    echo Create it first:
    echo     py -3.12 -m venv .venv
    echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
    exit /b 1
)

rem Walk the arguments one at a time. A shift loop avoids delayed expansion,
rem which would mangle both the accumulator and any path containing "!".
set "ARGS="
:parse_args
if "%~1"=="" goto args_done
if /I "%~1"=="/mock" (
    set "MYAIDE_MOCK=1"
) else (
    set "ARGS=%ARGS% "%~1""
)
shift
goto parse_args
:args_done

if defined MYAIDE_MOCK echo [myaide] stub client enabled ^(no API calls^)

pushd "%PROJECT_DIR%"
"%VENV_PY%" main.py%ARGS%
set "EXIT_CODE=%ERRORLEVEL%"
popd

endlocal & exit /b %EXIT_CODE%
