@echo off
chcp 65001 >nul
title Administrador del catalogo
cd /d "%~dp0"
echo Iniciando el administrador del catalogo...
echo Cuando termines, cerra esta ventana o apreta Ctrl+C.
echo.
python admin-catalogo.py
if errorlevel 1 py admin-catalogo.py
echo.
echo El administrador se cerro. Si hubo un error, copialo o sacale una captura.
pause
