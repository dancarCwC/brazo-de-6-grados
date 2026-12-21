-- =====================================================================
--  pruebas_triggers.sql — Inyección de transacciones válidas e inválidas
--  contra verificar_limites_variables() (Guía 5, tareas 22 y 25)
--  ETN-1000 · Laboratorio 5
--    psql -U postgres -f database/scripts/pruebas_triggers.sql
--  Cada prueba indica el resultado esperado; el registro de la ejecución
--  queda en database/registros/registro_pruebas_triggers.txt
-- =====================================================================
\encoding UTF8
\connect brazo6gdl
SET search_path TO telemetria;
\set ON_ERROR_STOP 0
\pset footer off

-- identificadores de las variables del lazo 101
SELECT id_variable AS pos FROM variable WHERE nombre = 'posicion_base'     \gset
SELECT id_variable AS vel FROM variable WHERE nombre = 'velocidad_base'    \gset
SELECT id_variable AS frq FROM variable WHERE nombre = 'frecuencia_pulsos' \gset

\echo
\echo '=== P1. Muestra normal (posición 45°): debe entrar con calidad BUENA'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.000', 45.0);

\echo
\echo '=== P2. Colisión angular (posición 318°): entra con calidad ALARMA y abre LIMITE_ALTO'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.020', 318.0);

\echo
\echo '=== P3. Sigue sobre el límite (322°): entra como ALARMA, pero NO abre un segundo evento'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.040', 322.0);

\echo
\echo '=== P4. Baja a 312° (dentro de la banda muerta de 5°): el evento sigue abierto'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.060', 312.0);
SELECT tipo, valor_disparo, ts_activacion FROM v_alarmas_activas WHERE variable = 'posicion_base';

\echo
\echo '=== P5. Regresa a 300°: el trigger cierra el evento'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.080', 300.0);
SELECT tipo, valor_disparo, ts_activacion, ts_cierre, duracion FROM v_historial_alarmas WHERE variable = 'posicion_base';

\echo
\echo '=== P6. Valor NaN (encoder desconectado): se aísla en cuarentena, no entra al histórico'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.100', 'NaN');

\echo
\echo '=== P7. Valor NULL: el trigger lo aísla antes de que actúe la restricción NOT NULL'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:vel, '2026-12-01 11:00:00.100', NULL);

\echo
\echo '=== P8. Lectura imposible (posición 9999°, fuera del rango físico): cuarentena + FUERA_DE_RANGO'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.120', 9999);

\echo
\echo '=== P9. Instante en el futuro (reloj desincronizado): cuarentena'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, localtimestamp + INTERVAL '1 day', 10);

\echo
\echo '=== P10. Frecuencia de paso 1500 Hz (sobre 1225 Hz): entra como ALARMA'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:frq, '2026-12-01 11:00:00.140', 1500);

\echo
\echo '=== P11. Variable inexistente (id 999): la sentencia se RECHAZA con error'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (999, '2026-12-01 11:00:00.160', 1);

\echo
\echo '=== P12. Lote mixto de 5 filas en UNA sentencia (2 inválidas): entran 3, se aíslan 2,'
\echo '         y la transacción NO se aborta'
BEGIN;
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES
  (:pos, '2026-12-01 11:00:01.000',  50.0),
  (:pos, '2026-12-01 11:00:01.020', 'Infinity'),
  (:pos, '2026-12-01 11:00:01.040',  51.0),
  (:vel, '2026-12-01 11:00:01.040', -800.0),
  (:vel, '2026-12-01 11:00:01.060',  25.0);
COMMIT;

\echo
\echo '=== P13. Muestra duplicada (misma variable e instante que P1): la rechaza la UNIQUE'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 11:00:00.000', 46.0);

\echo
\echo '=== P14. Intento de "corregir" un dato histórico (UPDATE): se RECHAZA'
UPDATE historico_telemetria SET valor = 300 WHERE ts = '2026-12-01 11:00:00.020' AND id_variable = :pos;

\echo
\echo '=== P15. Intento de borrar la evidencia de una alarma (DELETE): se RECHAZA'
DELETE FROM historico_telemetria WHERE calidad = 'ALARMA';

\echo
\echo '=== P16. Reproducción del ensayo real 27 (1225 Hz) a través del trigger: sin alarmas'
SELECT id_ensayo AS e27 FROM ensayo_escalon WHERE n_prueba = 27 AND fecha = '2026-12-01' \gset
SELECT * FROM reproducir_ensayo(:e27, '2026-12-01 12:00:00');

\echo
\echo '=== P17. El mismo ensayo, pero iniciando en +250°: al pasar +315° se abre la alarma de'
\echo '         colisión; la base se detiene en ~346°, fuera del recorrido seguro, y la alarma sigue abierta'
SELECT * FROM reproducir_ensayo(:e27, '2026-12-01 12:10:00', 250);
SELECT variable, tipo, round(valor_disparo::numeric, 2) AS valor_disparo,
       ts_activacion, ts_cierre, duracion
  FROM v_historial_alarmas WHERE ts_activacion >= '2026-12-01 12:10:00';

\echo
\echo '=== P18. El operador reconoce todas las alarmas abiertas: las de datos se cierran,'
\echo '         la de colisión queda reconocida pero abierta mientras la base siga fuera de límite'
SELECT id_evento, variable, tipo, reconocer_alarma(id_evento, 1, '2026-12-01 12:15:00') AS resultado
  FROM v_alarmas_activas ORDER BY id_evento;

\echo
\echo '=== P19. La base regresa a 0°: el trigger cierra la alarma de colisión'
INSERT INTO historico_telemetria (id_variable, ts, valor) VALUES (:pos, '2026-12-01 12:20:00', 0.0);
SELECT count(*) AS alarmas_abiertas FROM v_alarmas_activas;

\echo
\echo '=== Resumen final'
SELECT calidad, count(*) AS muestras FROM historico_telemetria GROUP BY calidad ORDER BY calidad;
SELECT v.nombre AS variable, c.motivo, c.valor_recibido, c.ts
  FROM telemetria_cuarentena c JOIN variable v USING (id_variable) ORDER BY c.id_cuarentena;
SELECT h.variable, h.tipo, h.severidad, round(h.valor_disparo::numeric, 2) AS valor_disparo,
       h.ts_activacion, (e.ts_reconocimiento IS NOT NULL) AS reconocida,
       COALESCE(h.ts_cierre::text, 'ABIERTA') AS cierre
  FROM v_historial_alarmas h JOIN evento_alarma e USING (id_evento) ORDER BY h.id_evento;
