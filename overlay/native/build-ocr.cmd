@echo off
setlocal
pushd "%~dp0..\.."
if not exist .local mkdir .local
where cl.exe >nul 2>&1
if errorlevel 1 (
    for /f "usebackq tokens=*" %%I in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do call "%%I\VC\Auxiliary\Build\vcvars64.bat" >nul
)
cl /nologo /std:c++20 /EHsc /O2 /DNOMINMAX /Fo.local\cs3-ocr.obj /Fe.local\cs3-ocr.exe shizuru\engines\phyre\sen3\native\cs3-ocr.cpp windowsapp.lib d3d11.lib dwmapi.lib user32.lib
exit /b %errorlevel%
