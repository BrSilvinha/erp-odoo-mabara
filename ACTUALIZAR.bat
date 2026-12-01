@echo off
rem ACTUALIZAR = EMPEZAR LIMPIO: descarga cambios, guarda copia de seguridad, BORRA la base de este proyecto
rem (ordenes, compras, clientes, movimientos) y vuelve a cargar los datos nuevos.
cd /d "%~dp0"
echo ==============================================
echo   Actualizacion ERP MABARA (base nueva)
echo ==============================================

docker info >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Docker Desktop no esta encendido. Abralo, espere a que diga "Engine running" y vuelva a ejecutar.
  pause
  exit /b 1
)
where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] No se encontro Python.
  pause
  exit /b 1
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

echo.
echo ATENCION: se BORRARAN las ordenes de servicio, compras, clientes, proveedores y movimientos registrados.
echo Se cargaran de nuevo los materiales, el inventario del Excel, las reglas y el proveedor general.
echo Antes se guarda una copia de seguridad en la carpeta "respaldos".
echo.
set RESPUESTA=
set /p RESPUESTA=Escriba SI y presione Enter para continuar:
if /i not "%RESPUESTA%"=="SI" (
  echo Cancelado. No se modifico nada.
  pause
  exit /b 1
)

rem Instalacion nueva en esta carpeta: no hay nada que respaldar
if not exist ".env" goto reconstruir

echo Guardando copia de seguridad de la base actual...
if not exist respaldos mkdir respaldos
docker compose up -d db
set INTENTOS=0
:esperadb
set /a INTENTOS+=1
powershell -NoProfile -Command "Start-Sleep 3"
docker exec mabara_db pg_isready -U odoo >nul 2>&1
if errorlevel 1 if %INTENTOS% lss 20 goto esperadb
docker exec mabara_db pg_dump -U odoo -Fc -f /tmp/antes_actualizar.dump mabara_erp
if errorlevel 1 goto sinrespaldo
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set FECHA=%%i
docker cp mabara_db:/tmp/antes_actualizar.dump "respaldos\mabara_erp_%FECHA%.dump"
if errorlevel 1 goto sinrespaldo
goto reconstruir

:sinrespaldo
echo [AVISO] No se pudo guardar la copia de seguridad (la base puede estar incompleta o no existir).
set SEGUIR=
set /p SEGUIR=Escriba SI para continuar SIN copia de seguridad:
if /i not "%SEGUIR%"=="SI" (
  echo Cancelado. No se modifico nada.
  pause
  exit /b 1
)

:reconstruir
echo Reconstruyendo (puede tardar 10 a 20 minutos, no cierre esta ventana)...
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_all.ps1 -Reset
if errorlevel 1 (
  echo [ERROR] La actualizacion termino con errores. Envie una captura de esta ventana.
  pause
  exit /b 1
)
echo.
echo Actualizacion terminada: base limpia con los datos nuevos.
echo Registre un cliente en Ventas - Clientes antes de crear una Orden de Servicio.
start http://localhost:8069
pause
