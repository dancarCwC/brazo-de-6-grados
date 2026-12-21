-- =====================================================================
--  pruebas_integridad.sql — Comprobación de ON DELETE RESTRICT,
--  ON UPDATE CASCADE, CHECK, NOT NULL y UNIQUE sobre el esquema cargado
--  ETN-1000 · Laboratorio 4 (tarea 7)
--    psql -U postgres -f database/scripts/pruebas_integridad.sql
-- =====================================================================
\encoding UTF8
\connect brazo6gdl
SET search_path TO telemetria;
\set ON_ERROR_STOP 0
\pset footer off

\echo '=== I1. Borrar el lazo 101, que tiene instrumentos, variables, ensayos y modelos (debe fallar)'
DELETE FROM lazo WHERE id_lazo = 101;

\echo '=== I2. Borrar un ensayo que ya tiene muestras (debe fallar)'
DELETE FROM ensayo_escalon WHERE n_prueba = 27;

\echo '=== I3. Borrar el modelo de 2.º orden del Lab 4, que tiene validaciones y G(z) (debe fallar)'
DELETE FROM modelo_identificado WHERE metodo = 'SEGUNDO_ORDEN_MC';

\echo '=== I4. Renumerar el lazo 101 -> 151: el cambio se propaga en cascada (se revierte al final)'
BEGIN;
UPDATE lazo SET id_lazo = 151 WHERE id_lazo = 101;
SELECT tag, id_lazo FROM instrumento WHERE id_lazo = 151 ORDER BY id_instrumento;
SELECT 'variable' AS tabla_hija, count(*) AS filas_con_151 FROM variable WHERE id_lazo = 151
UNION ALL SELECT 'ensayo_escalon', count(*) FROM ensayo_escalon WHERE id_lazo = 151
UNION ALL SELECT 'modelo_identificado', count(*) FROM modelo_identificado WHERE id_lazo = 151;
ROLLBACK;

\echo '=== I5. Escalón de 1500 Hz, sobre el límite seguro de 1225 Hz (debe fallar por CHECK)'
INSERT INTO ensayo_escalon (id_lazo, id_sesion, id_usuario_aprueba, fecha, n_prueba, sentido,
       frecuencia_final_hz, t_escalon_on_s, t_escalon_off_s, periodo_muestreo_s, firmware, archivo_csv, limpia)
VALUES (101, 1, 2, '2026-12-01', 30, 'L', 1500, 0.2, 1.7, 0.005, 'escalon_base.c', 'prueba_30.csv', FALSE);

\echo '=== I6. Sentido de giro inválido (debe fallar por CHECK)'
INSERT INTO ensayo_escalon (id_lazo, id_sesion, id_usuario_aprueba, fecha, n_prueba, sentido,
       frecuencia_final_hz, t_escalon_on_s, t_escalon_off_s, periodo_muestreo_s, firmware, archivo_csv, limpia)
VALUES (101, 1, 2, '2026-12-01', 31, 'X', 500, 0.2, 1.7, 0.005, 'escalon_base.c', 'prueba_31.csv', FALSE);

\echo '=== I7. Muestra de un ensayo inexistente (debe fallar por FOREIGN KEY)'
INSERT INTO ensayo_muestra VALUES (999, 0, 0.0, 0.0, 0, 0.0, NULL);

\echo '=== I8. Campo obligatorio vacío (debe fallar por NOT NULL)'
INSERT INTO lazo (id_lazo, id_planta, nombre) VALUES (107, 1, NULL);

\echo '=== I9. Adoptar un segundo modelo para el mismo lazo (debe fallar por índice único parcial)'
UPDATE modelo_identificado SET adoptado = TRUE WHERE metodo = 'SMITH';

\echo '=== I10. Prueba repetida con el mismo número y fecha (debe fallar por UNIQUE)'
INSERT INTO ensayo_escalon (id_lazo, id_sesion, id_usuario_aprueba, fecha, n_prueba, sentido,
       frecuencia_final_hz, t_escalon_on_s, t_escalon_off_s, periodo_muestreo_s, firmware, archivo_csv, limpia)
VALUES (101, 1, 2, '2026-12-01', 27, 'L', 1225, 0.2, 1.7, 0.005, 'escalon_base.c', 'otra.csv', FALSE);

\echo '=== Estado final: nada cambió'
SELECT count(*) AS ensayos, (SELECT count(*) FROM ensayo_muestra) AS muestras,
       (SELECT count(*) FROM modelo_identificado) AS modelos,
       (SELECT metodo FROM modelo_identificado WHERE adoptado) AS modelo_adoptado
  FROM ensayo_escalon;
