#!/usr/bin/env bash
# respaldo.sh — respaldo programado de brazo6gdl (formato custom de pg_dump, comprimido)
# Conserva los últimos N respaldos y anota cada ejecución en telemetria.respaldo.
# La contraseña se toma de ~/.pgpass o de PGPASSWORD (nunca se escribe aquí).
# cron (todos los días a las 02:30):
#   30 2 * * *  /ruta/al/repo/database/respaldo/respaldo.sh >> /var/log/respaldo_b6g.log 2>&1
set -euo pipefail
DIR=${B6G_DIR_RESPALDO:-$HOME/respaldos_b6g}
CONSERVAR=${B6G_CONSERVAR:-14}
U=${PGUSER:-postgres}; H=${PGHOST:-localhost}
mkdir -p "$DIR"
INI=$(date '+%Y-%m-%d %H:%M:%S')
ARCH="$DIR/brazo6gdl_$(date '+%Y%m%d_%H%M%S').dump"
if pg_dump -h "$H" -U "$U" -Fc -Z 6 -f "$ARCH" brazo6gdl && pg_restore -l "$ARCH" > /dev/null; then
  RES=OK; BYTES=$(stat -c %s "$ARCH")
else
  RES=FALLA; BYTES=NULL
fi
psql -h "$H" -U "$U" -d brazo6gdl -qAt -c "INSERT INTO telemetria.respaldo (ts_inicio, ts_fin, archivo, bytes, resultado)
  VALUES ('$INI', localtimestamp, '$ARCH', $BYTES, '$RES')"
# rotación: se borran los más antiguos
ls -1t "$DIR"/brazo6gdl_*.dump 2>/dev/null | tail -n +$((CONSERVAR + 1)) | xargs -r rm --
echo "$INI respaldo $RES -> $ARCH"
[ "$RES" = OK ]
