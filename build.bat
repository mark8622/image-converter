@echo off
title Image Batch Converter Builder
echo ==============================================
echo  Image Batch Converter - PyInstaller Packager
echo ==============================================
echo.
echo Installing PyInstaller if not present...
pip install pyinstaller

echo.
echo Cleaning up previous builds...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist ImageBatchConverter.spec del ImageBatchConverter.spec

echo.
echo Packaging application to a single executable...
pyinstaller --noconsole --onefile --collect-data tkinterdnd2 --name ImageBatchConverter main.py

echo.
if %ERRORLEVEL% equ 0 (
    echo ==============================================
    echo  SUCCESS: Executable created in 'dist' folder.
    echo ==============================================
) else (
    echo ==============================================
    echo  ERROR: Packaging failed. Please check errors.
    echo ==============================================
)
echo.
pause
