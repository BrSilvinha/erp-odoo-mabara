@echo off
rem Actualiza una instalacion EXISTENTE con los datos nuevos, SIN borrar nada (no usa -Reset).
rem Hace una copia de seguridad de la base en la carpeta "respaldos" antes de cambiar algo.
cd /d "%~dp0"
echo ==============================================
echo   Actualizacion de datos ERP MABARA
echo ==============================================

if not exist ".env" (
  echo [ERROR] No hay archivo .env en esta carpeta. Ejecute este archivo en la carpeta donde instalo el sistema.
  echo         Si descargo un ZIP nuevo, copie su contenido ENCIMA de la carpeta anterior y ejecutelo alli.
  pause & exit /b 1
)
docker info >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Docker Desktop no esta encendido. Abralo, espere a que diga "Engine running" y vuelva a ejecutar.
  pause & exit /b 1
)
where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] No se encontro Python.
  pause & exit /b 1
)

if exist ".git" if not "%1"=="sinpull" (
  echo Descargando cambios del repositorio...
  git pull --ff-only
  if errorlevel 1 (
    echo [ERROR] git pull fallo. No se modifico ningun dato.
    pause
    exit /b 1
  )
  call "%~f0" sinpull
  exit /b
)

docker compose up -d
echo Esperando a Odoo...
:espera
timeout /t 3 /nobreak >nul
powershell -NoProfile -Command "try { if ((Invoke-WebRequest http://localhost:8069/web/login -UseBasicParsing).StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if errorlevel 1 goto espera

echo Creando copia de seguridad...
if not exist respaldos mkdir respaldos
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set FECHA=%%i
docker exec mabara_db pg_dump -U odoo -Fc -f /tmp/respaldo.dump mabara_erp
if errorlevel 1 (
  echo [ERROR] No se pudo crear la copia de seguridad. No se modifico ningun dato.
  pause & exit /b 1
)
docker cp mabara_db:/tmp/respaldo.dump "respaldos\mabara_erp_%FECHA%.dump"
if errorlevel 1 (
  echo [ERROR] No se pudo guardar la copia de seguridad. No se modifico ningun dato.
  pause & exit /b 1
)

set MABARA_SIN_STOCK=
python scripts\02_configure_and_load.py
if errorlevel 1 (
  echo [ERROR] La actualizacion termino con errores. La copia de seguridad esta en la carpeta respaldos.
  pause & exit /b 1
)
echo.
echo Actualizacion terminada.
start http://localhost:8069
pause
