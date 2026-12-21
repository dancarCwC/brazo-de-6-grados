@echo off
REM respaldo.bat - respaldo programado de brazo6gdl en Windows
REM Programar (una vez, en una consola como administrador):
REM   schtasks /Create /SC DAILY /ST 02:30 /TN "Respaldo B6G" /TR "C:\ruta\al\repo\database\respaldo\respaldo.bat"
REM La contrasena va en %APPDATA%\postgresql\pgpass.conf (localhost:5432:*:postgres:CLAVE), no en este archivo.
setlocal
set PG_VERSION=19
set PG_BIN=C:\Program Files\PostgreSQL\%PG_VERSION%\bin
set DIR=%USERPROFILE%\respaldos_b6g
set CONSERVAR=14
if not exist "%DIR%" mkdir "%DIR%"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set SELLO=%%i
for /f "delims=" %%i in ('powershell -NoProfile -Command "Get-Date -Format \"yyyy-MM-dd HH:mm:ss\""') do set INI=%%i
set ARCH=%DIR%\brazo6gdl_%SELLO%.dump
"%PG_BIN%\pg_dump.exe" -h localhost -U postgres -Fc -Z 6 -f "%ARCH%" brazo6gdl
if errorlevel 1 (set RES=FALLA) else (set RES=OK)
"%PG_BIN%\psql.exe" -h localhost -U postgres -d brazo6gdl -qAt -c "INSERT INTO telemetria.respaldo (ts_inicio, ts_fin, archivo, resultado) VALUES ('%INI%', localtimestamp, '%ARCH:\=/%', '%RES%')"
powershell -NoProfile -Command "Get-ChildItem '%DIR%\brazo6gdl_*.dump' | Sort-Object LastWriteTime -Descending | Select-Object -Skip %CONSERVAR% | Remove-Item"
echo %INI% respaldo %RES% -^> %ARCH%
endlocal
