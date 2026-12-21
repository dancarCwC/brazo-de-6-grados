#!/usr/bin/env bash
# ejecutar_todo.sh — crea la base, carga el ensayo, instala la lógica de servidor y
# corre las pruebas, guardando el registro de cada paso en database/registros/.
# Uso (desde la raíz del repositorio):  bash database/scripts/ejecutar_todo.sh [usuario_pg]
set -e
U=${1:-postgres}
R=database/registros
mkdir -p "$R"
paso() {  # paso <archivo.sql> <registro.txt> <detener_si_error>
  { echo "# $(date '+%Y-%m-%d %H:%M:%S %z') — $(psql -X -At -U "$U" -d postgres -c 'select version()')"
    echo "\$ psql -U $U -f database/scripts/$1"; } > "$R/$2"
  psql -X -U "$U" -v ON_ERROR_STOP=$3 -f "database/scripts/$1" >> "$R/$2" 2>&1
  echo "  ok  $1  ->  $R/$2"
}
paso estructura_telemetria.sql registro_estructura.txt   1
paso datos_minimos.sql         registro_datos_minimos.txt 1
paso cargar_ensayo.sql         registro_carga_ensayo.txt  1
paso pruebas_integridad.sql    registro_pruebas_integridad.txt 0
paso logica_servidor.sql       registro_logica_servidor.txt 1
paso pruebas_triggers.sql      registro_pruebas_triggers.txt 0
paso fase3_estructura.sql      registro_fase3_estructura.txt 1
paso pruebas_fase3.sql         registro_pruebas_fase3.txt 0
