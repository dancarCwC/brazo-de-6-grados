-- =====================================================================
--  cargar_ensayo.sql — Inyección de los 29 ensayos escalón del 1/12/2026,
--  de los modelos identificados y de los modelos discretos (Fase 2)
--  ETN-1000 · Laboratorio 4 (tarea 8) y Laboratorio 5
--  Ejecutar DESDE LA RAÍZ DEL REPOSITORIO (las rutas del \copy son relativas):
--    psql -U postgres -v ON_ERROR_STOP=1 -f database/scripts/cargar_ensayo.sql
-- =====================================================================
\encoding UTF8
\connect brazo6gdl
SET search_path TO telemetria;
BEGIN;

-- 1. Áreas de paso (se borran solas al terminar la transacción)
CREATE TEMP TABLE stg_muestra (prueba SMALLINT, frecuencia_hz FLOAT, sentido CHAR(1), tiempo_s FLOAT,
   entrada_hz FLOAT, cuenta_encoder INTEGER, posicion_grados FLOAT, velocidad_grados_s FLOAT) ON COMMIT DROP;
CREATE TEMP TABLE stg_resumen (prueba SMALLINT, frecuencia_hz FLOAT, sentido CHAR(1), limpia VARCHAR(2),
   muestras INTEGER, muestras_esperadas INTEGER, giro_grados FLOAT, velocidad_regimen FLOAT, k FLOAT,
   l_ms FLOAT, tau_smith_ms FLOAT, td_smith_ms FLOAT, archivo VARCHAR(120)) ON COMMIT DROP;
CREATE TEMP TABLE stg_fit (prueba SMALLINT, f_hz FLOAT, limpia VARCHAR(5), pos_g1 FLOAT, vel_g1 FLOAT,
   pos_g2 FLOAT, vel_g2 FLOAT, pos_smith FLOAT, vel_smith FLOAT, pos_sund FLOAT, vel_sund FLOAT) ON COMMIT DROP;

\copy stg_muestra FROM 'control/fase2_etn902/ensayo/todas_las_pruebas.csv' WITH (FORMAT csv, HEADER true)
\copy stg_resumen FROM 'control/fase2_etn902/ensayo/resumen_pruebas.csv'   WITH (FORMAT csv, HEADER true)
\copy stg_fit     FROM 'control/fase2_etn902/resultados/fit_por_prueba.csv' WITH (FORMAT csv, HEADER true)

-- 2. Cabeceras de los ensayos
INSERT INTO ensayo_escalon (id_lazo, id_sesion, id_usuario_aprueba, fecha, n_prueba, sentido,
       frecuencia_final_hz, t_escalon_on_s, t_escalon_off_s, periodo_muestreo_s, firmware,
       archivo_csv, limpia, observaciones)
SELECT 101, 1, (SELECT id_usuario FROM usuario WHERE nombre_usuario = 'auxiliar_lab'),
       DATE '2026-12-01', r.prueba, r.sentido, r.frecuencia_hz, 0.200, 1.700, 0.005, 'escalon_base.c',
       'control/fase2_etn902/ensayo/pruebas/' || r.archivo, r.limpia = 'si',
       CASE WHEN r.muestras < r.muestras_esperadas
            THEN format('muestras perdidas: %s de %s', r.muestras, r.muestras_esperadas)
            WHEN r.limpia = 'no' THEN format('retardo de arranque %s ms (holgura de la correa)', r.l_ms)
       END
  FROM stg_resumen r ORDER BY r.prueba;

-- 3. Curvas de reacción (n = índice de muestra dentro de cada prueba)
INSERT INTO ensayo_muestra (id_ensayo, n, t_s, entrada_hz, cuenta_encoder, posicion_deg, velocidad_deg_s)
SELECT e.id_ensayo, row_number() OVER (PARTITION BY s.prueba ORDER BY s.tiempo_s) - 1,
       s.tiempo_s, s.entrada_hz, s.cuenta_encoder, s.posicion_grados, s.velocidad_grados_s
  FROM stg_muestra s
  JOIN ensayo_escalon e ON e.id_lazo = 101 AND e.fecha = DATE '2026-12-01' AND e.n_prueba = s.prueba;

-- 4. Modelos identificados del lazo 101 (Laboratorio 4, tarea 3) y modelo confirmado
--    con el ensayo independiente del 8/12/2026 (Laboratorio 5), que es el adoptado
INSERT INTO modelo_identificado (id_lazo, metodo, orden, ganancia_k, tau_s, retardo_s, zeta, wn_rad_s, adoptado) VALUES
  (101, 'SMITH',             1, 0.0530, 0.0324, 0.0175, NULL, NULL, FALSE),
  (101, 'SUNDARESAN',        1, 0.0530, 0.0184, 0.0243, NULL, NULL, FALSE),
  (101, 'PRIMER_ORDEN_MC',   1, 0.0527, 0.0072, 0.0250, NULL, NULL, FALSE),
  (101, 'SEGUNDO_ORDEN_MC',  2, 0.0527, NULL,   0,      0.29, 27.0, FALSE),
  (101, 'SEGUNDO_ORDEN_VAL', 2, 0.0536, NULL,   0.074,  0.29, 27.0, TRUE);

-- 5. Ajuste (FIT) de cada modelo a cada prueba
INSERT INTO validacion_modelo (id_modelo, id_ensayo, fit_posicion_pct, fit_velocidad_pct)
SELECT m.id_modelo, e.id_ensayo, v.pos, v.vel
  FROM stg_fit f
  JOIN ensayo_escalon e ON e.n_prueba = f.prueba AND e.fecha = DATE '2026-12-01'
  CROSS JOIN LATERAL (VALUES ('SMITH', f.pos_smith, f.vel_smith), ('SUNDARESAN', f.pos_sund, f.vel_sund),
                             ('PRIMER_ORDEN_MC', f.pos_g1, f.vel_g1), ('SEGUNDO_ORDEN_MC', f.pos_g2, f.vel_g2)) AS v(met, pos, vel)
  JOIN modelo_identificado m ON m.id_lazo = 101 AND m.metodo = v.met;

-- 6. Modelos discretos con ZOH, Ts = 15 ms (Laboratorio 5, tareas 17 y 18)
--    PRIMER_ORDEN_MC: transformada Z modificada (td = 25 ms = 1 muestra + 10 ms, m = 1/3)
--    SEGUNDO_ORDEN_VAL: el retardo de 74 ms se redondea a 5 muestras (z^-5 en el denominador)
INSERT INTO modelo_discreto (id_modelo, salida, periodo_muestreo_s)
SELECT id_modelo, s, 0.015 FROM modelo_identificado, (VALUES ('VELOCIDAD'), ('POSICION')) AS x(s)
 WHERE metodo IN ('SEGUNDO_ORDEN_MC', 'PRIMER_ORDEN_MC', 'SEGUNDO_ORDEN_VAL');

INSERT INTO coeficiente_discreto (id_discreto, polinomio, potencia_z, valor)
SELECT d.id_discreto, c.pol, c.pot, c.val
  FROM (VALUES
   ('SEGUNDO_ORDEN_MC','VELOCIDAD','NUM',1,0.00394907010459156),
   ('SEGUNDO_ORDEN_MC','VELOCIDAD','NUM',0,0.00365020000651029),
   ('SEGUNDO_ORDEN_MC','VELOCIDAD','DEN',2,1),
   ('SEGUNDO_ORDEN_MC','VELOCIDAD','DEN',1,-1.64645123683173),
   ('SEGUNDO_ORDEN_MC','VELOCIDAD','DEN',0,0.790649910666684),
   ('SEGUNDO_ORDEN_MC','POSICION','NUM',2,2.02351984057714e-05),
   ('SEGUNDO_ORDEN_MC','POSICION','NUM',1,7.57663203097003e-05),
   ('SEGUNDO_ORDEN_MC','POSICION','NUM',0,1.79875329514578e-05),
   ('SEGUNDO_ORDEN_MC','POSICION','DEN',3,1),
   ('SEGUNDO_ORDEN_MC','POSICION','DEN',2,-2.64645123683173),
   ('SEGUNDO_ORDEN_MC','POSICION','DEN',1,2.43710114749842),
   ('SEGUNDO_ORDEN_MC','POSICION','DEN',0,-0.790649910666685),
   ('PRIMER_ORDEN_MC','VELOCIDAD','NUM',1,0.0263841607408181),
   ('PRIMER_ORDEN_MC','VELOCIDAD','NUM',0,0.0197539266140766),
   ('PRIMER_ORDEN_MC','VELOCIDAD','DEN',3,1),
   ('PRIMER_ORDEN_MC','VELOCIDAD','DEN',2,-0.124514471444123),
   ('PRIMER_ORDEN_MC','POSICION','NUM',2,7.35340426661093e-05),
   ('PRIMER_ORDEN_MC','POSICION','NUM',1,0.000541928122487013),
   ('PRIMER_ORDEN_MC','POSICION','NUM',0,7.66091451702986e-05),
   ('PRIMER_ORDEN_MC','POSICION','DEN',4,1),
   ('PRIMER_ORDEN_MC','POSICION','DEN',3,-1.12451447144412),
   ('PRIMER_ORDEN_MC','POSICION','DEN',2,0.124514471444123),
   ('SEGUNDO_ORDEN_VAL','VELOCIDAD','NUM',1,0.00401651152952766),
   ('SEGUNDO_ORDEN_VAL','VELOCIDAD','NUM',0,0.00371253738802565),
   ('SEGUNDO_ORDEN_VAL','VELOCIDAD','DEN',7,1),
   ('SEGUNDO_ORDEN_VAL','VELOCIDAD','DEN',6,-1.64645123683173),
   ('SEGUNDO_ORDEN_VAL','VELOCIDAD','DEN',5,0.790649910666684),
   ('SEGUNDO_ORDEN_VAL','POSICION','NUM',2,2.05807710544903e-05),
   ('SEGUNDO_ORDEN_VAL','POSICION','NUM',1,7.70602422868194e-05),
   ('SEGUNDO_ORDEN_VAL','POSICION','NUM',0,1.82947204221406e-05),
   ('SEGUNDO_ORDEN_VAL','POSICION','DEN',8,1),
   ('SEGUNDO_ORDEN_VAL','POSICION','DEN',7,-2.64645123683173),
   ('SEGUNDO_ORDEN_VAL','POSICION','DEN',6,2.43710114749842),
   ('SEGUNDO_ORDEN_VAL','POSICION','DEN',5,-0.790649910666685)
  ) AS c(met, sal, pol, pot, val)
  JOIN modelo_identificado m ON m.metodo = c.met AND m.id_lazo = 101
  JOIN modelo_discreto d ON d.id_modelo = m.id_modelo AND d.salida = c.sal;

COMMIT;

-- Comprobación de la carga
SELECT count(*) AS ensayos, count(*) FILTER (WHERE limpia) AS limpios,
       (SELECT count(*) FROM ensayo_muestra) AS muestras
  FROM ensayo_escalon;
SELECT m.metodo, round(avg(v.fit_posicion_pct)::numeric, 1) AS fit_medio_limpias,
       round(min(v.fit_posicion_pct)::numeric, 1) AS fit_minimo
  FROM modelo_identificado m JOIN validacion_modelo v USING (id_modelo)
  JOIN ensayo_escalon e USING (id_ensayo)
 WHERE e.limpia
 GROUP BY m.metodo ORDER BY fit_medio_limpias DESC;

-- Modelo adoptado y su G(z) de velocidad
SELECT m.metodo, m.ganancia_k, m.wn_rad_s, m.zeta, m.retardo_s, d.periodo_muestreo_s AS ts,
       string_agg(format('%s z^%s', round(c.valor::numeric, 6), c.potencia_z), ' + ' ORDER BY c.potencia_z DESC)
         FILTER (WHERE c.polinomio = 'NUM') AS numerador,
       string_agg(format('%s z^%s', round(c.valor::numeric, 6), c.potencia_z), ' + ' ORDER BY c.potencia_z DESC)
         FILTER (WHERE c.polinomio = 'DEN') AS denominador
  FROM modelo_identificado m JOIN modelo_discreto d USING (id_modelo) JOIN coeficiente_discreto c USING (id_discreto)
 WHERE m.adoptado AND d.salida = 'VELOCIDAD'
 GROUP BY m.metodo, m.ganancia_k, m.wn_rad_s, m.zeta, m.retardo_s, d.periodo_muestreo_s;
