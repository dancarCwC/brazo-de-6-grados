@echo off
setlocal
REM =====================================================================
REM  ejecutar_todo.bat - Instala y prueba la base de datos del brazo (Fase 2)
REM  ETN-1000 Bases de Datos - UMSA - Gestion II/2026
REM
REM  Se puede ejecutar con doble clic o desde cualquier consola.
REM  Lea INSTALACION_WINDOWS.txt antes de usarlo.
REM =====================================================================

REM ---------------- CONFIGURACION: CAMBIE SOLO ESTAS LINEAS ----------------
REM  Version de PostgreSQL instalada (el numero de la carpeta en Program Files)
set PG_VERSION=19
REM  Usuario de PostgreSQL (normalmente postgres)
set PG_USUARIO=postgres
REM  Contrasena que puso al instalar PostgreSQL.
REM  Si la deja vacia, psql la pedira en cada paso.
set PG_CONTRASENA=
REM  Puerto del servidor (5432 por defecto)
set PG_PUERTO=5432
REM -------------------------------------------------------------------------

chcp 65001 >nul
set PGCLIENTENCODING=UTF8
set PGPORT=%PG_PUERTO%
if not "%PG_CONTRASENA%"=="" set PGPASSWORD=%PG_CONTRASENA%
set PATH=%PATH%;C:\Program Files\PostgreSQL\%PG_VERSION%\bin
set U=%PG_USUARIO%

REM Ir a la carpeta raiz (dos niveles arriba de este archivo), desde donde se le llame
cd /d "%~dp0..\.."

where psql >nul 2>&1
if errorlevel 1 (
  echo ERROR: no se encontro psql en "C:\Program Files\PostgreSQL\%PG_VERSION%\bin".
  echo Revise PG_VERSION en este archivo.
  goto :fin_error
)
if not exist control\fase2_etn902\ensayo\todas_las_pruebas.csv (
  echo ERROR: falta la carpeta "control" junto a "database". Descomprima el zip completo.
  goto :fin_error
)
psql -X -At -U %U% -d postgres -c "select 1" >nul 2>&1
if errorlevel 1 (
  echo ERROR: no se pudo conectar a PostgreSQL como "%U%" en el puerto %PG_PUERTO%.
  echo Revise PG_CONTRASENA y que el servicio postgresql-x64-%PG_VERSION% este iniciado.
  goto :fin_error
)

if not exist database\registros mkdir database\registros
echo Instalando la base brazo6gdl en PostgreSQL %PG_VERSION% ...
echo.
call :paso estructura_telemetria.sql registro_estructura.txt 1 || goto :fin_error
call :paso datos_minimos.sql registro_datos_minimos.txt 1 || goto :fin_error
call :paso cargar_ensayo.sql registro_carga_ensayo.txt 1 || goto :fin_error
call :paso pruebas_integridad.sql registro_pruebas_integridad.txt 0 || goto :fin_error
call :paso logica_servidor.sql registro_logica_servidor.txt 1 || goto :fin_error
call :paso pruebas_triggers.sql registro_pruebas_triggers.txt 0 || goto :fin_error
call :paso fase3_estructura.sql registro_fase3_estructura.txt 1 || goto :fin_error
call :paso pruebas_fase3.sql registro_pruebas_fase3.txt 0 || goto :fin_error
echo.
echo Listo. Los registros estan en %CD%\database\registros\
echo.
echo Comprobacion rapida:
psql -X -U %U% -d brazo6gdl -c "SELECT count(*) AS ensayos, (SELECT count(*) FROM telemetria.ensayo_muestra) AS muestras, (SELECT count(*) FROM telemetria.evento_alarma) AS alarmas FROM telemetria.ensayo_escalon;"
set PGPASSWORD=
pause
exit /b 0

:paso
echo # %date% %time% > database\registros\%2
psql -X -At -U %U% -d postgres -c "select version()" >> database\registros\%2 2>&1
echo $ psql -U %U% -f database/scripts/%1 >> database\registros\%2
psql -X -U %U% -v ON_ERROR_STOP=%3 -f database/scripts/%1 >> database\registros\%2 2>&1
if errorlevel 1 (
  echo   FALLO  %1  - revise database\registros\%2
  exit /b 1
)
echo   ok  %1  -^>  database\registros\%2
exit /b 0

:fin_error
set PGPASSWORD=
echo.
pause
exit /b 1
