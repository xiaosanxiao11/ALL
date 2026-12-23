@echo off
chcp 65001 >nul
title AutoAtlasLayout
cd /d "%~dp0"
set "AAL_PY=D:\Python\python.exe"
if not exist "%AAL_PY%" set "AAL_PY=python"
"%AAL_PY%" -X utf8 "%~dp0src\aal_ui\启动工作台.py" %*
