@echo on
: Clean build artifacts, then build.
poetry run pyinstaller pyrun.spec --clean --noconfirm

echo.
if exist dist\PYRUN.exe (
    echo Build succeeded: dist\PYRUN.exe
) else if exist dist\PYRUN\PYRUN.exe (
    echo Build succeeded: dist\PYRUN\PYRUN.exe
) else (
    echo Build may have failed. Check output above.
    exit /b 1
)
