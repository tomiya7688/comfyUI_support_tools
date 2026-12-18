@echo off
setlocal
cd /d "%~dp0\..\.."

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHON_CMD=python"
if exist ".venv\Scripts\python.exe" set "PYTHON_CMD=.venv\Scripts\python.exe"

%PYTHON_CMD% -c "import sys; raise SystemExit(0 if sys.implementation.name == 'cpython' and sys.version_info >= (3, 11, 18) and sys.version_info < (3, 13) else 1)" >nul 2>nul
if errorlevel 1 goto try_python_launcher
goto runtime_selected

:try_python_launcher
where py >nul 2>nul
if errorlevel 1 goto unsupported_runtime
set "PYTHON_CMD=py -3.12"
%PYTHON_CMD% -c "import sys; raise SystemExit(0 if sys.implementation.name == 'cpython' and sys.version_info >= (3, 11, 18) and sys.version_info < (3, 13) else 1)" >nul 2>nul
if not errorlevel 1 goto runtime_selected
set "PYTHON_CMD=py -3.11"
%PYTHON_CMD% -c "import sys; raise SystemExit(0 if sys.implementation.name == 'cpython' and sys.version_info >= (3, 11, 18) and sys.version_info < (3, 13) else 1)" >nul 2>nul
if errorlevel 1 goto unsupported_runtime

:runtime_selected

echo Installing Kadoka Tools runtime dependencies...
REM Upgrade bootstrap pip via the SHA-256 URL published by Python.org.
call :configure_bootstrap_trust
if errorlevel 1 goto build_failed
%PYTHON_CMD% -m pip install --disable-pip-version-check "pip @ https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl#sha256=5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb"
if errorlevel 1 goto build_failed

%PYTHON_CMD% -m pip config --site set global.use-deprecated legacy-certs
if errorlevel 1 goto build_failed

%PYTHON_CMD% -m pip install --disable-pip-version-check "certifi>=2026.11.20"
if errorlevel 1 goto build_failed

%PYTHON_CMD% -m pip install --disable-pip-version-check -r requirements-kadoka-tools.txt
if errorlevel 1 goto build_failed

%PYTHON_CMD% tools\security\check_python_ca.py
if errorlevel 1 goto build_failed

echo Installing PyInstaller...
%PYTHON_CMD% -m pip install --disable-pip-version-check -r tools\build\requirements.txt
if errorlevel 1 goto build_failed

echo Building KadokaTools one-dir distribution...
%PYTHON_CMD% tools\build\build_one_dir.py --smoke-test
if errorlevel 1 goto build_failed

%PYTHON_CMD% tools\security\check_python_ca.py --distribution-root dist\KadokaTools
if errorlevel 1 goto build_failed

echo.
echo Build completed: dist\KadokaTools\
exit /b 0

:build_failed
echo.
echo KadokaTools one-dir build failed.
exit /b 1

:unsupported_runtime
echo CPython 3.11.18 through 3.12 is required. Recreate .venv or install the runtime with the py launcher.
goto build_failed

:configure_bootstrap_trust
%PYTHON_CMD% -c "import pip; raise SystemExit(0 if tuple(map(int, pip.__version__.split('.')[:2])) >= (24, 2) else 1)" >nul 2>nul
if errorlevel 1 exit /b 0
%PYTHON_CMD% -m pip config --site set global.use-deprecated legacy-certs
exit /b %ERRORLEVEL%
