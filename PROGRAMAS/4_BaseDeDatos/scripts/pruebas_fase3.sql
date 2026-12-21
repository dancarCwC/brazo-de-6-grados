-- =====================================================================
--  pruebas_fase3.sql — Verificación de las tablas y funciones de la Fase III
--  Cada prueba imprime "Tn OK" o "Tn FALLA". Se ejecuta dentro de una
--  transacción que se deshace al final: no deja datos de prueba.
-- =====================================================================
\encoding UTF8
\connect brazo6gdl
SET search_path TO telemetria;
SET client_min_messages TO NOTICE;
BEGIN;

-- T1: la matriz RBAC deja a PUBLICO e INVESTIGADOR sin permisos de escritura
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM rol r JOIN rol_permiso USING (id_rol) JOIN permiso p USING (id_permiso)
                 WHERE r.nombre IN ('PUBLICO','INVESTIGADOR')
                   AND p.codigo IN ('SP_ESCRIBIR','MODO_ESCRIBIR','COMANDO_ENVIAR','GANANCIAS_ESCRIBIR'))
     AND (SELECT count(*) FROM rol_permiso rp JOIN rol r USING (id_rol) WHERE r.nombre = 'ADMIN')
         = (SELECT count(*) FROM permiso)
  THEN RAISE NOTICE 'T1 OK   lectores sin escritura; ADMIN con todos los permisos';
  ELSE RAISE NOTICE 'T1 FALLA matriz de permisos'; END IF;
END $$;

-- T2: un comando a un registro inexistente (40100) se rechaza en la base
DO $$ BEGIN
  INSERT INTO comando_planta (id_sesion, id_lazo, tipo, registro, valores, descripcion)
  VALUES (1, 101, 'CONSIGNA', 99, '{0}', 'registro inválido');
  RAISE NOTICE 'T2 FALLA aceptó un registro fuera del mapa';
EXCEPTION WHEN check_violation THEN RAISE NOTICE 'T2 OK   registro fuera del mapa rechazado';
END $$;

-- T3: un comando sin valores se rechaza
DO $$ BEGIN
  INSERT INTO comando_planta (id_sesion, id_lazo, tipo, registro, valores, descripcion)
  VALUES (1, 101, 'CONSIGNA', 3, '{}', 'vacío');
  RAISE NOTICE 'T3 FALLA aceptó un comando vacío';
EXCEPTION WHEN check_violation THEN RAISE NOTICE 'T3 OK   comando sin valores rechazado';
END $$;

-- T4: estadística incoherente (más respuestas que peticiones) se rechaza
DO $$ BEGIN
  INSERT INTO estadistica_comunicacion (id_lazo, ts, peticiones, respuestas_ok, errores_crc,
         sin_respuesta, excepciones, duplicadas) VALUES (101, localtimestamp, 10, 10, 1, 0, 0, 0);
  RAISE NOTICE 'T4 FALLA aceptó conteos imposibles';
EXCEPTION WHEN check_violation THEN RAISE NOTICE 'T4 OK   conteos de red incoherentes rechazados';
END $$;

-- T5: KPI con datos sintéticos: 4 instantes en CONTROL (3 dentro de ±1°) y 1 en REPOSO
DO $$
DECLARE r RECORD;
BEGIN
  INSERT INTO historico_telemetria (id_variable, ts, valor)
  SELECT v.id_variable, d.ts, CASE v.nombre WHEN 'posicion_base' THEN d.pv
                                            WHEN 'consigna_base' THEN d.sp ELSE d.est END
    FROM (VALUES ('2026-01-05 10:00:00'::timestamp, 10.0, 10.2, 2.0), ('2026-01-05 10:00:01', 10.0, 9.5, 2.0),
                 ('2026-01-05 10:00:02', 10.0, 10.9, 2.0), ('2026-01-05 10:00:03', 10.0, 14.0, 2.0),
                 ('2026-01-05 10:00:04', 10.0, 30.0, 0.0)) AS d(ts, sp, pv, est)
    CROSS JOIN variable v
   WHERE v.id_lazo = 101 AND v.nombre IN ('posicion_base', 'consigna_base', 'estado_base');
  SELECT * INTO r FROM kpi_eficiencia_homeostatica('2026-01-05 10:00', '2026-01-05 10:01', 1.0);
  IF r.muestras = 4 AND r.dentro = 3 AND r.eficiencia_pct = 75.00 AND r.error_max_deg = 4.000
  THEN RAISE NOTICE 'T5 OK   eficiencia homeostática = % %% (% de % muestras)', r.eficiencia_pct, r.dentro, r.muestras;
  ELSE RAISE NOTICE 'T5 FALLA KPI = %', r; END IF;
END $$;

-- T6: la misma muestra enviada dos veces no se duplica (auditoría de duplicados)
DO $$
DECLARE n INTEGER;
BEGIN
  INSERT INTO historico_telemetria (id_variable, ts, valor)
  SELECT id_variable, '2026-01-05 10:00:00', 10.2 FROM variable WHERE nombre = 'posicion_base'
  ON CONFLICT (id_variable, ts) DO NOTHING;
  SELECT count(*) INTO n FROM historico_telemetria h JOIN variable v USING (id_variable)
   WHERE v.nombre = 'posicion_base' AND h.ts = '2026-01-05 10:00:00';
  IF n = 1 THEN RAISE NOTICE 'T6 OK   muestra repetida descartada';
  ELSE RAISE NOTICE 'T6 FALLA % copias', n; END IF;
END $$;

-- T7: los comandos que nadie atiende caducan
DO $$
DECLARE n INTEGER;
BEGIN
  INSERT INTO comando_planta (id_sesion, id_lazo, tipo, registro, valores, descripcion, ts_solicitud)
  VALUES (1, 101, 'CONSIGNA', 3, '{1000}', 'SP 10 olvidada', localtimestamp - interval '2 minutes');
  n := caducar_comandos(30);
  IF n >= 1 AND EXISTS (SELECT 1 FROM comando_planta WHERE descripcion = 'SP 10 olvidada' AND estado = 'CADUCADO')
  THEN RAISE NOTICE 'T7 OK   % comando(s) caducado(s)', n;
  ELSE RAISE NOTICE 'T7 FALLA no caducó'; END IF;
END $$;

-- T8: parámetro de sintonía con nombre desconocido se rechaza
DO $$ BEGIN
  INSERT INTO sintonia_parametro VALUES (1, 'Kp', 1.0);
  RAISE NOTICE 'T8 FALLA aceptó un parámetro desconocido';
EXCEPTION WHEN check_violation THEN RAISE NOTICE 'T8 OK   parámetro de sintonía desconocido rechazado';
END $$;

-- T9: frecuencia negativa (sentido R) válida; -6000 Hz va a cuarentena
DO $$
DECLARE n_ok INTEGER; n_q INTEGER;
BEGIN
  INSERT INTO historico_telemetria (id_variable, ts, valor)
  SELECT id_variable, '2026-01-05 11:00:00', -900 FROM variable WHERE nombre = 'frecuencia_pulsos';
  INSERT INTO historico_telemetria (id_variable, ts, valor)
  SELECT id_variable, '2026-01-05 11:00:01', -6000 FROM variable WHERE nombre = 'frecuencia_pulsos';
  SELECT count(*) INTO n_ok FROM historico_telemetria WHERE ts IN ('2026-01-05 11:00:00', '2026-01-05 11:00:01');
  SELECT count(*) INTO n_q FROM telemetria_cuarentena WHERE ts = '2026-01-05 11:00:01';
  IF n_ok = 1 AND n_q = 1 THEN RAISE NOTICE 'T9 OK   -900 Hz aceptado, -6000 Hz aislado en cuarentena';
  ELSE RAISE NOTICE 'T9 FALLA ok=% cuarentena=%', n_ok, n_q; END IF;
END $$;

ROLLBACK;
