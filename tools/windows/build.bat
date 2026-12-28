@echo off
setlocal
cd /d "%~dp0"
title CM1406 - construction du .img

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto NOPYTHON

echo Lancement du builder CM1406...
echo Premier lancement: telechargement de l'image de restauration ChromeOS
echo (environ 3 Go) - patience, cela peut prendre un moment.
echo.
%PY% "%~dp0build_img.py" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo Echec (code %RC%). Relisez les messages ci-dessus.
goto END

:NOPYTHON
echo Python introuvable sur ce PC.
echo Installez Python 3 depuis https://www.python.org/downloads/
echo (pensez a cocher "Add python.exe to PATH"), puis relancez build.bat.

:END
pause
