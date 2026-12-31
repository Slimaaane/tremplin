@echo off
rem Double-clique sur ce fichier pour ouvrir Tremplin sous Windows.
rem Au premier lancement, il installe ce qu'il faut. Autres usages : installer, activer, desactiver, etat.
title Tremplin
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "windows\tremplin.ps1" %*
set CODE=%ERRORLEVEL%
if not "%CODE%"=="0" if not defined CI pause
exit /b %CODE%
