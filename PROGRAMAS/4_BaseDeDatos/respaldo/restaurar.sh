#!/usr/bin/env bash
# restaurar.sh <archivo.dump> — restaura un respaldo en una base nueva brazo6gdl_restaurada
# para verificarlo sin tocar la base en producción.
set -euo pipefail
U=${PGUSER:-postgres}; H=${PGHOST:-localhost}
dropdb -h "$H" -U "$U" --if-exists brazo6gdl_restaurada
createdb -h "$H" -U "$U" brazo6gdl_restaurada
pg_restore -h "$H" -U "$U" -d brazo6gdl_restaurada "$1"
psql -h "$H" -U "$U" -d brazo6gdl_restaurada -c "SELECT count(*) AS muestras FROM telemetria.historico_telemetria"
