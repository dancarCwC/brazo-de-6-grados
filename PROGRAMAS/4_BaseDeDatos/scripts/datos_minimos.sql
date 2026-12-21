-- =====================================================================
--  datos_minimos.sql — Catálogo mínimo del lazo 101 (base) para la Fase 2
--  ETN-1000 · Laboratorio 4 · ejecutar después de estructura_telemetria.sql
-- =====================================================================
\encoding UTF8
\connect brazo6gdl
SET search_path TO telemetria;
BEGIN;
INSERT INTO planta (codigo, nombre, modelo) VALUES ('B6G', 'Brazo robótico de 6 GDL', 'XK-LS5B');

-- límites de la base = recorrido seguro programado en el controlador (±315°)
INSERT INTO lazo (id_lazo, id_planta, nombre, limite_inferior_deg, limite_superior_deg, pasos_por_grado) VALUES
  (100, 1, 'Coordinación',    NULL, NULL, NULL),
  (101, 1, 'Base',            -315,  315, 18.98),
  (102, 1, 'Hombro',          NULL, NULL, NULL),
  (103, 1, 'Codo',            NULL, NULL, NULL),
  (104, 1, 'Muñeca',          NULL, NULL, NULL),
  (105, 1, 'Giro de muñeca',  NULL, NULL, NULL),
  (106, 1, 'Pinza',           NULL, NULL, NULL);

INSERT INTO funcion_isa VALUES
  ('UC',  'Controlador programable'),
  ('ZY',  'Driver de posición'),
  ('ZT',  'Transmisor de posición (encoder)'),
  ('ZSH', 'Interruptor de posición alta'),
  ('HS',  'Mando manual');

INSERT INTO instrumento (codigo_funcion, id_lazo, modelo, tipo_senal, ubicacion, pin_pic, senal_tarjeta, conectado) VALUES
  ('UC',  100, 'PIC16F1946', 'SERIE',   'PIC',   NULL, 'UART',      TRUE),
  ('ZY',  101, 'DM542',      'PULSOS',  'PANEL', NULL, 'CCP1/PWM',  TRUE),
  ('ZT',  101, 'Encoder incremental A/B', 'PULSOS', 'CAMPO', 48, 'RB0/INT', TRUE),
  ('ZSH', 101, 'NJK-5002C',  'DIGITAL', 'CAMPO', 58,   'SENSOR1',   TRUE);

INSERT INTO config_driver (id_instrumento, modelo_motor, micropaso, corriente_pico_a)
  SELECT id_instrumento, 'NEMA 23 híbrido', NULL, NULL FROM instrumento WHERE tag = 'ZY-101';

-- rango_min / rango_max = rango FÍSICO posible de la medición (no el límite de seguridad)
INSERT INTO variable (id_lazo, clase, nombre, unidad, rango_min, rango_max, metodo) VALUES
  (101, 'MV', 'frecuencia_pulsos', 'Hz',      0, 5000, 'COMANDO'),
  (101, 'PV', 'posicion_base',     'deg',  -360,  360, 'MEDIDA'),
  (101, 'PV', 'velocidad_base',    'deg/s', -300,  300, 'ESTIMADA');

INSERT INTO instrumento_variable
  SELECT i.id_instrumento, v.id_variable, r.rol
    FROM (VALUES ('ZY-101','frecuencia_pulsos','ACTUA'), ('ZT-101','posicion_base','MIDE'),
                 ('ZT-101','velocidad_base','CALCULA'))   AS r(tag, var, rol)
    JOIN instrumento i ON i.tag = r.tag
    JOIN variable v    ON v.nombre = r.var AND v.id_lazo = 101;

INSERT INTO rol (nombre) VALUES ('ADMIN'), ('OPERADOR'), ('AUXILIAR');
-- cuentas genéricas de laboratorio (hash de prueba, no es una contraseña real)
INSERT INTO usuario (nombre_usuario, nombre_completo, contrasena_hash, id_rol) VALUES
  ('operador_b6g', 'Operador de la escuadra',  '$2b$12$hash.de.prueba.no.real.....................', 2),
  ('auxiliar_lab', 'Auxiliar de laboratorio',  '$2b$12$hash.de.prueba.no.real.....................', 3);
INSERT INTO sesion (id_usuario, ts_inicio, cliente, ip_origen, exitoso)
  VALUES (1, '2026-12-01 09:00:00', 'HMI', '192.168.1.20', TRUE);
COMMIT;

SELECT tag, modelo, tipo_senal, senal_tarjeta FROM instrumento ORDER BY id_instrumento;
SELECT nombre, clase, unidad, rango_min, rango_max FROM variable ORDER BY id_variable;
