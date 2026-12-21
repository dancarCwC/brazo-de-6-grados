-- =====================================================================
--  fase3_estructura.sql — Ampliación del esquema para la Fase III
--  Brazo Robótico de 6 GDL (XK-LS5B) · lazo 101 (base) · UMSA II/2026
--  ETN-1000 Bases de Datos — Laboratorios 6, 7 y 8
--
--  Ejecutar después de los scripts de la Fase II (ejecutar_todo.*):
--    psql -U postgres -v ON_ERROR_STOP=1 -f database/scripts/fase3_estructura.sql
--
--  Contenido:
--    1. Variables nuevas del lazo 101 (SP, DV, estado) y frecuencia con signo
--    2. Roles PUBLICO e INVESTIGADOR y matriz de permisos (RBAC)
--    3. Tokens de la API (revocación) y sesiones por API
--    4. Cola de comandos hacia la planta (la API escribe, el middleware ejecuta)
--    5. Historial de sintonía (ganancias D(z) y LQR)
--    6. Estadística de comunicación Modbus y registro de respaldos
--    7. KPI de Eficiencia Homeostática y vistas para la API
-- =====================================================================
\encoding UTF8
\connect brazo6gdl
SET search_path TO telemetria;
-- hora de Bolivia (UTC-4, sin horario de verano) para todas las conexiones
ALTER DATABASE brazo6gdl SET timezone TO 'America/La_Paz';
SET timezone TO 'America/La_Paz';
BEGIN;

-- ---------------------------------------------------------------------
-- 1. Variables del lazo 101 en la Fase III
--    El controlador entrega la frecuencia con signo (+ hacia L, - hacia R).
-- ---------------------------------------------------------------------
UPDATE variable SET rango_min = -5000 WHERE id_lazo = 101 AND nombre = 'frecuencia_pulsos';

INSERT INTO variable (id_lazo, clase, nombre, unidad, rango_min, rango_max, metodo) VALUES
  (101, 'SP',     'consigna_base',      'deg', -300, 300, 'COMANDO'),
  (101, 'DV',     'deslizamiento_base', 'deg', -360, 360, 'ESTIMADA'),
  (101, 'ESTADO', 'estado_base',        'adim',   0,   4, 'MEDIDA');

INSERT INTO instrumento_variable
  SELECT i.id_instrumento, v.id_variable, r.rol
    FROM (VALUES ('UC-100','consigna_base','INDICA'), ('UC-100','deslizamiento_base','CALCULA'),
                 ('UC-100','estado_base','INDICA'))  AS r(tag, var, rol)
    JOIN instrumento i ON i.tag = r.tag
    JOIN variable v    ON v.nombre = r.var AND v.id_lazo = 101;

INSERT INTO alarma (id_variable, tipo, severidad, umbral, banda_muerta, mensaje)
SELECT v.id_variable, c.tipo, c.sev, c.umbral, c.banda, c.msg
  FROM (VALUES
    ('frecuencia_pulsos',  'LIMITE_BAJO',     'ALTA',   -1225.0, 25.0, 'Frecuencia de paso sobre el límite (sentido R)'),
    ('deslizamiento_base', 'PERDIDA_PASOS',   'ALTA',       2.0,  0.0, 'El eje quedó atrás de lo ordenado: pasos perdidos'),
    ('deslizamiento_base', 'FUERA_DE_RANGO',  'ALTA',      NULL,  0.0, 'Deslizamiento imposible'),
    ('estado_base',        'PARO_EMERGENCIA', 'CRITICA',   NULL,  0.0, 'Paro de emergencia accionado en el tablero'),
    ('estado_base',        'COMUNICACION',    'ALTA',      NULL,  0.0, 'El middleware perdió la comunicación con el controlador'),
    ('estado_base',        'FUERA_DE_RANGO',  'MEDIA',     NULL,  0.0, 'Código de estado desconocido'),
    ('consigna_base',      'FUERA_DE_RANGO',  'MEDIA',     NULL,  0.0, 'Consigna fuera del recorrido permitido')
  ) AS c(var, tipo, sev, umbral, banda, msg)
  JOIN variable v ON v.id_lazo = 101 AND v.nombre = c.var;

-- ---------------------------------------------------------------------
-- 2. RBAC de la Fase III
-- ---------------------------------------------------------------------
INSERT INTO rol (nombre) VALUES ('PUBLICO'), ('INVESTIGADOR');

INSERT INTO permiso (codigo, descripcion) VALUES
  ('TELEMETRIA_LEER',    'Ver telemetría en vivo y tendencias'),
  ('ALARMAS_LEER',       'Ver alarmas activas e historial'),
  ('HISTORICO_EXPORTAR', 'Descargar datos históricos para análisis'),
  ('KPI_LEER',           'Ver indicadores de desempeño'),
  ('ALARMA_RECONOCER',   'Reconocer eventos de alarma'),
  ('SP_ESCRIBIR',        'Cambiar la consigna de posición'),
  ('MODO_ESCRIBIR',      'Elegir la ley de control o el modo manual'),
  ('COMANDO_ENVIAR',     'Arrancar, parar y reconocer fallas del controlador'),
  ('GANANCIAS_ESCRIBIR', 'Sintonía en vivo de D(z) y LQR'),
  ('USUARIOS_ADMIN',     'Crear usuarios, revocar tokens'),
  ('RESPALDO_EJECUTAR',  'Lanzar y consultar respaldos');

INSERT INTO rol_permiso
SELECT r.id_rol, p.id_permiso
  FROM (VALUES
    ('PUBLICO',      'TELEMETRIA_LEER'), ('PUBLICO', 'ALARMAS_LEER'), ('PUBLICO', 'KPI_LEER'),
    ('INVESTIGADOR', 'TELEMETRIA_LEER'), ('INVESTIGADOR', 'ALARMAS_LEER'),
    ('INVESTIGADOR', 'KPI_LEER'),        ('INVESTIGADOR', 'HISTORICO_EXPORTAR'),
    ('AUXILIAR',     'TELEMETRIA_LEER'), ('AUXILIAR', 'ALARMAS_LEER'), ('AUXILIAR', 'KPI_LEER'),
    ('AUXILIAR',     'HISTORICO_EXPORTAR'), ('AUXILIAR', 'ALARMA_RECONOCER'),
    ('OPERADOR',     'TELEMETRIA_LEER'), ('OPERADOR', 'ALARMAS_LEER'), ('OPERADOR', 'KPI_LEER'),
    ('OPERADOR',     'ALARMA_RECONOCER'), ('OPERADOR', 'SP_ESCRIBIR'), ('OPERADOR', 'MODO_ESCRIBIR'),
    ('OPERADOR',     'COMANDO_ENVIAR'),  ('OPERADOR', 'GANANCIAS_ESCRIBIR')
  ) AS m(rol, perm)
  JOIN rol r     ON r.nombre = m.rol
  JOIN permiso p ON p.codigo = m.perm;
-- ADMIN recibe todos los permisos
INSERT INTO rol_permiso SELECT r.id_rol, p.id_permiso FROM rol r CROSS JOIN permiso p WHERE r.nombre = 'ADMIN';

-- las contraseñas se guardan como PBKDF2-SHA256 (formato pbkdf2_sha256$iter$sal$hash)
ALTER TABLE usuario ALTER COLUMN contrasena_hash TYPE VARCHAR(160);
ALTER TABLE sesion DROP CONSTRAINT ck_sesion_cliente;
ALTER TABLE sesion ADD CONSTRAINT ck_sesion_cliente CHECK (cliente IN ('HMI','WEB','API'));

CREATE VIEW v_permisos_usuario AS
SELECT u.id_usuario, u.nombre_usuario, r.nombre AS rol, p.codigo AS permiso
  FROM usuario u JOIN rol r USING (id_rol)
  JOIN rol_permiso rp USING (id_rol) JOIN permiso p USING (id_permiso)
 WHERE u.activo;

-- ---------------------------------------------------------------------
-- 3. Tokens de la API: el JWT lleva un identificador (jti) que se guarda
--    aquí para poder revocarlo antes de que expire.
-- ---------------------------------------------------------------------
CREATE TABLE token_api (
    jti          UUID          NOT NULL,
    id_sesion    INTEGER       NOT NULL,
    ts_emision   TIMESTAMP(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ts_expira    TIMESTAMP(3)  NOT NULL,
    revocado     BOOLEAN       NOT NULL DEFAULT FALSE,
    CONSTRAINT pk_token_api PRIMARY KEY (jti),
    CONSTRAINT fk_token_sesion FOREIGN KEY (id_sesion) REFERENCES sesion (id_sesion)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_token_expira CHECK (ts_expira > ts_emision)
);

-- ---------------------------------------------------------------------
-- 4. Cola de comandos: la API nunca habla con el puerto serie. Inserta un
--    comando PENDIENTE; el middleware (único dueño del bus) lo escribe por
--    Modbus y anota el resultado. Así queda auditado quién cambió qué.
-- ---------------------------------------------------------------------
CREATE TABLE comando_planta (
    id_comando     BIGINT        GENERATED BY DEFAULT AS IDENTITY,
    id_sesion      INTEGER       NOT NULL,
    id_lazo        SMALLINT      NOT NULL,
    ts_solicitud   TIMESTAMP(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tipo           VARCHAR(10)   NOT NULL,
    registro       SMALLINT      NOT NULL,              -- índice del registro Modbus (40001 + registro)
    valores        INTEGER[]     NOT NULL,              -- palabras de 16 bits a escribir
    descripcion    VARCHAR(120)  NOT NULL,
    estado         VARCHAR(10)   NOT NULL DEFAULT 'PENDIENTE',
    ts_atencion    TIMESTAMP(3)  NULL,
    detalle        VARCHAR(120)  NULL,
    CONSTRAINT pk_comando_planta PRIMARY KEY (id_comando),
    CONSTRAINT fk_comando_sesion FOREIGN KEY (id_sesion) REFERENCES sesion (id_sesion)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_comando_lazo FOREIGN KEY (id_lazo) REFERENCES lazo (id_lazo)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_comando_tipo   CHECK (tipo IN ('CONSIGNA','MODO','ORDEN','GANANCIAS','MANUAL','WATCHDOG')),
    CONSTRAINT ck_comando_estado CHECK (estado IN ('PENDIENTE','APLICADO','RECHAZADO','CADUCADO')),
    CONSTRAINT ck_comando_reg    CHECK (registro BETWEEN 0 AND 34),
    CONSTRAINT ck_comando_vals   CHECK (cardinality(valores) BETWEEN 1 AND 10),
    CONSTRAINT ck_comando_atenc  CHECK (ts_atencion IS NULL OR ts_atencion >= ts_solicitud)
);
CREATE INDEX ix_comando_pendiente ON comando_planta (ts_solicitud) WHERE estado = 'PENDIENTE';

-- ---------------------------------------------------------------------
-- 5. Sintonía: cada juego de ganancias enviado queda registrado
-- ---------------------------------------------------------------------
CREATE TABLE sintonia (
    id_sintonia  INTEGER       GENERATED BY DEFAULT AS IDENTITY,
    id_lazo      SMALLINT      NOT NULL,
    ley          VARCHAR(4)    NOT NULL,                -- DZ o LQR
    ts           TIMESTAMP(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    id_comando   BIGINT        NULL,
    observacion  VARCHAR(120)  NULL,
    CONSTRAINT pk_sintonia PRIMARY KEY (id_sintonia),
    CONSTRAINT fk_sintonia_lazo FOREIGN KEY (id_lazo) REFERENCES lazo (id_lazo)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_sintonia_comando FOREIGN KEY (id_comando) REFERENCES comando_planta (id_comando)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_sintonia_ley CHECK (ley IN ('DZ','LQR'))
);

CREATE TABLE sintonia_parametro (
    id_sintonia  INTEGER      NOT NULL,
    nombre       VARCHAR(4)   NOT NULL,                 -- b0 b1 a1 a2 | K1 K2 K3 K4 Kr
    valor        FLOAT        NOT NULL,
    CONSTRAINT pk_sintonia_parametro PRIMARY KEY (id_sintonia, nombre),
    CONSTRAINT fk_sp_sintonia FOREIGN KEY (id_sintonia) REFERENCES sintonia (id_sintonia)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_sp_nombre CHECK (nombre IN ('b0','b1','a1','a2','K1','K2','K3','K4','Kr'))
);

-- sintonía de diseño cargada como referencia
WITH s AS (INSERT INTO sintonia (id_lazo, ley, observacion)
           VALUES (101, 'DZ', 'Diseño Fase III: ITAE con MF >= 45° y MG >= 8 dB incluyendo el relé')
           RETURNING id_sintonia)
INSERT INTO sintonia_parametro SELECT s.id_sintonia, p.n, p.v FROM s,
  (VALUES ('b0', 64.977441), ('b1', -54.649615), ('a1', -0.89845395), ('a2', 0.013595415)) AS p(n, v);
WITH s AS (INSERT INTO sintonia (id_lazo, ley, observacion)
           VALUES (101, 'LQR', 'Diseño Fase III: Q = diag(1, 1/900, 0.2, 0), R = 1/900^2')
           RETURNING id_sintonia)
INSERT INTO sintonia_parametro SELECT s.id_sintonia, p.n, p.v FROM s,
  (VALUES ('K1', -210.46564), ('K2', 10.359217), ('K3', 893.48804), ('K4', 0.65368866),
          ('Kr', 683.0224)) AS p(n, v);

-- ---------------------------------------------------------------------
-- 6. Comunicación y respaldos
-- ---------------------------------------------------------------------
CREATE TABLE estadistica_comunicacion (
    id_estadistica   BIGINT        GENERATED BY DEFAULT AS IDENTITY,
    id_lazo          SMALLINT      NOT NULL,
    ts               TIMESTAMP(3)  NOT NULL,
    peticiones       INTEGER       NOT NULL,            -- enviadas por el maestro en la ventana
    respuestas_ok    INTEGER       NOT NULL,
    errores_crc      INTEGER       NOT NULL,            -- respuestas con CRC malo vistas por el maestro
    sin_respuesta    INTEGER       NOT NULL,
    excepciones      INTEGER       NOT NULL,
    duplicadas       INTEGER       NOT NULL,            -- lecturas sin muestra nueva
    crc_esclavo      INTEGER       NULL,                -- contador acumulado del PIC (40011)
    latencia_ms_prom FLOAT         NULL,
    latencia_ms_max  FLOAT         NULL,
    CONSTRAINT pk_estadistica_comunicacion PRIMARY KEY (id_estadistica),
    CONSTRAINT fk_ec_lazo FOREIGN KEY (id_lazo) REFERENCES lazo (id_lazo)
        ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT ck_ec_conteos CHECK (respuestas_ok + errores_crc + sin_respuesta <= peticiones)
);
CREATE INDEX ix_ec_ts ON estadistica_comunicacion (ts);

CREATE TABLE respaldo (
    id_respaldo  INTEGER       GENERATED BY DEFAULT AS IDENTITY,
    ts_inicio    TIMESTAMP(3)  NOT NULL,
    ts_fin       TIMESTAMP(3)  NULL,
    archivo      VARCHAR(200)  NOT NULL,
    bytes        BIGINT        NULL,
    resultado    VARCHAR(8)    NOT NULL,
    CONSTRAINT pk_respaldo PRIMARY KEY (id_respaldo),
    CONSTRAINT ck_respaldo_res CHECK (resultado IN ('OK','FALLA'))
);

CREATE INDEX ix_historico_ts ON historico_telemetria (ts);

-- ---------------------------------------------------------------------
-- 7. Vistas y funciones para la API y el tablero
-- ---------------------------------------------------------------------
-- telemetría en formato ancho: una fila por instante
CREATE VIEW v_telemetria_base AS
SELECT h.ts,
       max(h.valor) FILTER (WHERE v.nombre = 'posicion_base')      AS pv,
       max(h.valor) FILTER (WHERE v.nombre = 'frecuencia_pulsos')  AS mv,
       max(h.valor) FILTER (WHERE v.nombre = 'deslizamiento_base') AS dv,
       max(h.valor) FILTER (WHERE v.nombre = 'consigna_base')      AS sp,
       max(h.valor) FILTER (WHERE v.nombre = 'velocidad_base')     AS omega,
       max(h.valor) FILTER (WHERE v.nombre = 'estado_base')        AS estado,
       bool_or(h.calidad = 'ALARMA')                               AS en_alarma
  FROM historico_telemetria h JOIN variable v USING (id_variable)
 WHERE v.id_lazo = 101
 GROUP BY h.ts;

CREATE VIEW v_alertas_planta AS
SELECT l.id_planta, l.id_lazo, e.id_evento, v.nombre AS variable, a.tipo, a.severidad,
       a.umbral, e.valor_disparo, e.ts_activacion, e.ts_reconocimiento, a.mensaje
  FROM evento_alarma e
  JOIN alarma a   USING (id_alarma)
  JOIN variable v USING (id_variable)
  JOIN lazo l     ON l.id_lazo = v.id_lazo
 WHERE e.ts_cierre IS NULL;

-- KPI "Eficiencia Homeostática": porcentaje del tiempo en CONTROL (estado 2)
-- durante el cual el error |SP - PV| se mantuvo dentro de la tolerancia.
-- Además entrega el error absoluto medio y el máximo en la ventana.
CREATE OR REPLACE FUNCTION kpi_eficiencia_homeostatica(p_desde TIMESTAMP, p_hasta TIMESTAMP,
                                                       p_tol_deg FLOAT DEFAULT 1.0)
RETURNS TABLE (muestras BIGINT, dentro BIGINT, eficiencia_pct NUMERIC,
               error_medio_deg NUMERIC, error_max_deg NUMERIC)
LANGUAGE sql STABLE AS $$
    SELECT count(*),
           count(*) FILTER (WHERE abs(sp - pv) <= p_tol_deg),
           round(100.0 * count(*) FILTER (WHERE abs(sp - pv) <= p_tol_deg) / NULLIF(count(*), 0), 2),
           round(avg(abs(sp - pv))::numeric, 3),
           round(max(abs(sp - pv))::numeric, 3)
      FROM v_telemetria_base
     WHERE ts >= p_desde AND ts < p_hasta AND estado = 2 AND sp IS NOT NULL AND pv IS NOT NULL;
$$;
COMMENT ON FUNCTION kpi_eficiencia_homeostatica(TIMESTAMP, TIMESTAMP, FLOAT) IS
  'Porcentaje del tiempo en control con |SP-PV| <= tolerancia (KPI de la Fase III)';

-- caducan los comandos que nadie atendió (middleware detenido)
CREATE OR REPLACE FUNCTION caducar_comandos(p_segundos INTEGER DEFAULT 30)
RETURNS INTEGER LANGUAGE sql AS $$
    WITH c AS (UPDATE comando_planta SET estado = 'CADUCADO', ts_atencion = localtimestamp,
                      detalle = 'sin atención del middleware'
                WHERE estado = 'PENDIENTE'
                  AND ts_solicitud < localtimestamp - make_interval(secs => p_segundos)
               RETURNING 1)
    SELECT count(*)::int FROM c;
$$;

COMMIT;

SELECT r.nombre AS rol, string_agg(p.codigo, ', ' ORDER BY p.codigo) AS permisos
  FROM rol r JOIN rol_permiso USING (id_rol) JOIN permiso p USING (id_permiso)
 GROUP BY r.nombre ORDER BY r.nombre;
SELECT nombre, clase, unidad, rango_min, rango_max FROM variable WHERE id_lazo = 101 ORDER BY id_variable;
