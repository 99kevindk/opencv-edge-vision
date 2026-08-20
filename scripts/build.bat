@echo off
rem 通用构建脚本：Windows (MSVC / MinGW) 原生构建
rem 用法: scripts\build.bat [build_dir]

setlocal
set "ROOT=%~dp0.."
set "BUILD_DIR=%1"
if "%BUILD_DIR%"=="" set "BUILD_DIR=build"

cmake -S "%ROOT%" -B "%BUILD_DIR%" -DCMAKE_BUILD_TYPE=Release
if errorlevel 1 exit /b 1

cmake --build "%BUILD_DIR%" --config Release
if errorlevel 1 exit /b 1

echo Built: %BUILD_DIR%\bin\opencv_edge_vision.exe
endlocal
