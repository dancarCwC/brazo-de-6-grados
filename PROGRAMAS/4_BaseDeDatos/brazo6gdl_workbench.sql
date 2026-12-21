-- =====================================================================
--  brazo6gdl_workbench.sql — Esquema físico de telemetría del Brazo 6 GDL (XK-LS5B)
--  Versión MySQL 8 del esquema PostgreSQL 'telemetria' (Fase II), para MySQL Workbench.
--  Uso en Workbench: File > Import > Reverse Engineer MySQL Create Script... (marcar
--  'Place imported objects on a diagram') o ejecutarlo en un servidor MySQL 8 y
--  Database > Reverse Engineer.
--  Equivalencias: IDENTITY -> AUTO_INCREMENT, FLOAT(8) -> DOUBLE, TIMESTAMP(3) -> DATETIME(3),
--  BOOLEAN -> TINYINT(1). Triggers, funciones y vistas PL/pgSQL no se incluyen (no son parte del diagrama).
-- =====================================================================
DROP DATABASE IF EXISTS brazo6gdl;
CREATE DATABASE brazo6gdl CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE brazo6gdl;

CREATE TABLE `planta` (
  `id_planta` SMALLINT NOT NULL AUTO_INCREMENT,
  `codigo` VARCHAR(8) NOT NULL,
  `nombre` VARCHAR(60) NOT NULL,
  `modelo` VARCHAR(20) NOT NULL,
  CONSTRAINT `uq_planta_codigo` UNIQUE (codigo),
  CONSTRAINT `pk_planta` PRIMARY KEY (id_planta)
) ENGINE=InnoDB;

CREATE TABLE `lazo` (
  `id_lazo` SMALLINT NOT NULL,
  `id_planta` SMALLINT NOT NULL,
  `nombre` VARCHAR(40) NOT NULL,
  `limite_inferior_deg` DOUBLE NULL,
  `limite_superior_deg` DOUBLE NULL,
  `pasos_por_grado` DOUBLE NULL,
  CONSTRAINT `uq_lazo_nombre` UNIQUE (id_planta, nombre),
  CONSTRAINT `pk_lazo` PRIMARY KEY (id_lazo),
  CONSTRAINT `ck_lazo_limites` CHECK (((limite_inferior_deg IS NULL) OR (limite_superior_deg IS NULL) OR (limite_inferior_deg < limite_superior_deg))),
  CONSTRAINT `ck_lazo_numero` CHECK (((id_lazo >= 100) AND (id_lazo <= 199))),
  CONSTRAINT `ck_lazo_pasos` CHECK (((pasos_por_grado IS NULL) OR (pasos_por_grado > (0)))),
  CONSTRAINT `fk_lazo_planta` FOREIGN KEY (id_planta) REFERENCES planta(id_planta) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `variable` (
  `id_variable` INT NOT NULL AUTO_INCREMENT,
  `id_lazo` SMALLINT NOT NULL,
  `clase` VARCHAR(6) NOT NULL,
  `nombre` VARCHAR(40) NOT NULL,
  `unidad` VARCHAR(10) NOT NULL,
  `rango_min` DOUBLE NULL,
  `rango_max` DOUBLE NULL,
  `metodo` VARCHAR(8) NOT NULL DEFAULT 'MEDIDA',
  CONSTRAINT `uq_variable` UNIQUE (id_lazo, nombre),
  CONSTRAINT `pk_variable` PRIMARY KEY (id_variable),
  CONSTRAINT `ck_variable_clase` CHECK (((clase) IN ('PV', 'MV', 'DV', 'SP', 'ESTADO'))),
  CONSTRAINT `ck_variable_metodo` CHECK (((metodo) IN ('MEDIDA', 'ESTIMADA', 'COMANDO'))),
  CONSTRAINT `ck_variable_rango` CHECK (((rango_min IS NULL) OR (rango_max IS NULL) OR (rango_min < rango_max))),
  CONSTRAINT `fk_variable_lazo` FOREIGN KEY (id_lazo) REFERENCES lazo(id_lazo) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `alarma` (
  `id_alarma` INT NOT NULL AUTO_INCREMENT,
  `id_variable` INT NOT NULL,
  `tipo` VARCHAR(16) NOT NULL,
  `severidad` VARCHAR(8) NOT NULL,
  `umbral` DOUBLE NULL,
  `banda_muerta` DOUBLE NOT NULL DEFAULT 0,
  `mensaje` VARCHAR(120) NOT NULL,
  CONSTRAINT `uq_alarma` UNIQUE (id_variable, tipo),
  CONSTRAINT `pk_alarma` PRIMARY KEY (id_alarma),
  CONSTRAINT `ck_alarma_banda` CHECK ((banda_muerta >= (0))),
  CONSTRAINT `ck_alarma_sev` CHECK (((severidad) IN ('CRITICA', 'ALTA', 'MEDIA', 'BAJA'))),
  CONSTRAINT `ck_alarma_tipo` CHECK (((tipo) IN ('LIMITE_ALTO', 'LIMITE_BAJO', 'FUERA_DE_RANGO', 'DATO_INVALIDO', 'PARO_EMERGENCIA', 'PERDIDA_PASOS', 'COMUNICACION'))),
  CONSTRAINT `fk_alarma_variable` FOREIGN KEY (id_variable) REFERENCES variable(id_variable) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `rol` (
  `id_rol` SMALLINT NOT NULL AUTO_INCREMENT,
  `nombre` VARCHAR(20) NOT NULL,
  CONSTRAINT `uq_rol_nombre` UNIQUE (nombre),
  CONSTRAINT `pk_rol` PRIMARY KEY (id_rol)
) ENGINE=InnoDB;

CREATE TABLE `usuario` (
  `id_usuario` INT NOT NULL AUTO_INCREMENT,
  `nombre_usuario` VARCHAR(40) NOT NULL,
  `nombre_completo` VARCHAR(80) NOT NULL,
  `contrasena_hash` VARCHAR(60) NOT NULL,
  `id_rol` SMALLINT NOT NULL,
  `activo` TINYINT(1) NOT NULL DEFAULT 1,
  CONSTRAINT `uq_usuario_nombre` UNIQUE (nombre_usuario),
  CONSTRAINT `pk_usuario` PRIMARY KEY (id_usuario),
  CONSTRAINT `fk_usuario_rol` FOREIGN KEY (id_rol) REFERENCES rol(id_rol) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `sesion` (
  `id_sesion` INT NOT NULL AUTO_INCREMENT,
  `id_usuario` INT NOT NULL,
  `ts_inicio` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `ts_fin` DATETIME(3) NULL,
  `cliente` VARCHAR(4) NOT NULL,
  `ip_origen` VARCHAR(45) NOT NULL,
  `exitoso` TINYINT(1) NOT NULL,
  CONSTRAINT `pk_sesion` PRIMARY KEY (id_sesion),
  CONSTRAINT `ck_sesion_cliente` CHECK (((cliente) IN ('HMI', 'WEB'))),
  CONSTRAINT `ck_sesion_fin` CHECK (((ts_fin IS NULL) OR (ts_fin >= ts_inicio))),
  CONSTRAINT `fk_sesion_usuario` FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `auditoria` (
  `id_auditoria` BIGINT NOT NULL AUTO_INCREMENT,
  `id_sesion` INT NOT NULL,
  `ts` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  `accion` VARCHAR(40) NOT NULL,
  `detalle` VARCHAR(255) NULL,
  CONSTRAINT `pk_auditoria` PRIMARY KEY (id_auditoria),
  CONSTRAINT `fk_auditoria_sesion` FOREIGN KEY (id_sesion) REFERENCES sesion(id_sesion) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `modelo_identificado` (
  `id_modelo` INT NOT NULL AUTO_INCREMENT,
  `id_lazo` SMALLINT NOT NULL,
  `metodo` VARCHAR(24) NOT NULL,
  `orden` SMALLINT NOT NULL,
  `ganancia_k` DOUBLE NOT NULL,
  `tau_s` DOUBLE NULL,
  `retardo_s` DOUBLE NOT NULL DEFAULT 0,
  `zeta` DOUBLE NULL,
  `wn_rad_s` DOUBLE NULL,
  `adoptado` TINYINT(1) NOT NULL DEFAULT 0,
  `ts_calculo` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  CONSTRAINT `uq_modelo_metodo` UNIQUE (id_lazo, metodo),
  CONSTRAINT `pk_modelo_identificado` PRIMARY KEY (id_modelo),
  CONSTRAINT `ck_modelo_metodo` CHECK (((metodo) IN ('SMITH', 'SUNDARESAN', 'PRIMER_ORDEN_MC', 'SEGUNDO_ORDEN_MC', 'SEGUNDO_ORDEN_VAL'))),
  CONSTRAINT `ck_modelo_orden` CHECK ((orden  IN (1, 2))),
  CONSTRAINT `ck_modelo_param` CHECK ((((orden = 1) AND (tau_s > (0))) OR ((orden = 2) AND (zeta > (0)) AND (wn_rad_s > (0))))),
  CONSTRAINT `ck_modelo_retardo` CHECK ((retardo_s >= (0))),
  CONSTRAINT `fk_modelo_lazo` FOREIGN KEY (id_lazo) REFERENCES lazo(id_lazo) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `modelo_discreto` (
  `id_discreto` INT NOT NULL AUTO_INCREMENT,
  `id_modelo` INT NOT NULL,
  `salida` VARCHAR(10) NOT NULL,
  `periodo_muestreo_s` DOUBLE NOT NULL,
  `metodo` VARCHAR(8) NOT NULL DEFAULT 'ZOH',
  CONSTRAINT `uq_modelo_discreto` UNIQUE (id_modelo, salida, periodo_muestreo_s, metodo),
  CONSTRAINT `pk_modelo_discreto` PRIMARY KEY (id_discreto),
  CONSTRAINT `ck_md_metodo` CHECK (((metodo) IN ('ZOH', 'TUSTIN'))),
  CONSTRAINT `ck_md_salida` CHECK (((salida) IN ('VELOCIDAD', 'POSICION'))),
  CONSTRAINT `ck_md_ts` CHECK ((periodo_muestreo_s > (0))),
  CONSTRAINT `fk_md_modelo` FOREIGN KEY (id_modelo) REFERENCES modelo_identificado(id_modelo) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `coeficiente_discreto` (
  `id_discreto` INT NOT NULL,
  `polinomio` VARCHAR(3) NOT NULL,
  `potencia_z` SMALLINT NOT NULL,
  `valor` DOUBLE NOT NULL,
  CONSTRAINT `pk_coeficiente_discreto` PRIMARY KEY (id_discreto, polinomio, potencia_z),
  CONSTRAINT `ck_cd_polinomio` CHECK (((polinomio) IN ('NUM', 'DEN'))),
  CONSTRAINT `ck_cd_potencia` CHECK ((potencia_z >= 0)),
  CONSTRAINT `fk_cd_discreto` FOREIGN KEY (id_discreto) REFERENCES modelo_discreto(id_discreto) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `funcion_isa` (
  `codigo` VARCHAR(4) NOT NULL,
  `descripcion` VARCHAR(80) NOT NULL,
  CONSTRAINT `pk_funcion_isa` PRIMARY KEY (codigo)
) ENGINE=InnoDB;

CREATE TABLE `instrumento` (
  `id_instrumento` INT NOT NULL AUTO_INCREMENT,
  `codigo_funcion` VARCHAR(4) NOT NULL,
  `id_lazo` SMALLINT NOT NULL,
  `sufijo` VARCHAR(1) NOT NULL DEFAULT '',
  `tag` VARCHAR(12) GENERATED ALWAYS AS (CONCAT(`codigo_funcion`, '-', `id_lazo`, `sufijo`)) VIRTUAL COMMENT 'Tag ISA 5.1, p. ej. ZT-101',
  `designacion_iec` VARCHAR(8) NULL,
  `modelo` VARCHAR(30) NULL,
  `tipo_senal` VARCHAR(10) NOT NULL,
  `ubicacion` VARCHAR(8) NOT NULL,
  `pin_pic` SMALLINT NULL,
  `senal_tarjeta` VARCHAR(16) NULL,
  `conectado` TINYINT(1) NOT NULL DEFAULT 1,
  CONSTRAINT `uq_instrumento_partes` UNIQUE (codigo_funcion, id_lazo, sufijo),
  CONSTRAINT `uq_instrumento_pin` UNIQUE (pin_pic),
  CONSTRAINT `uq_instrumento_tag` UNIQUE (tag),
  CONSTRAINT `pk_instrumento` PRIMARY KEY (id_instrumento),
  CONSTRAINT `ck_instrumento_pin` CHECK (((pin_pic IS NULL) OR ((pin_pic >= 1) AND (pin_pic <= 64)))),
  CONSTRAINT `ck_instrumento_senal` CHECK (((tipo_senal) IN ('DIGITAL', 'ANALOGICA', 'PULSOS', 'SERIE', 'POTENCIA'))),
  CONSTRAINT `ck_instrumento_ubic` CHECK (((ubicacion) IN ('CAMPO', 'PANEL', 'PIC', 'TABLERO'))),
  CONSTRAINT `fk_instrumento_funcion` FOREIGN KEY (codigo_funcion) REFERENCES funcion_isa(codigo) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_instrumento_lazo` FOREIGN KEY (id_lazo) REFERENCES lazo(id_lazo) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `config_driver` (
  `id_instrumento` INT NOT NULL,
  `modelo_motor` VARCHAR(30) NOT NULL,
  `micropaso` SMALLINT NULL,
  `corriente_pico_a` DOUBLE NULL,
  `angulo_paso_deg` DOUBLE NOT NULL DEFAULT 1.8,
  CONSTRAINT `pk_config_driver` PRIMARY KEY (id_instrumento),
  CONSTRAINT `ck_config_corriente` CHECK (((corriente_pico_a IS NULL) OR ((corriente_pico_a > (0)) AND (corriente_pico_a <= (4.2))))),
  CONSTRAINT `ck_config_micropaso` CHECK (((micropaso IS NULL) OR (micropaso > 0))),
  CONSTRAINT `fk_config_driver_instr` FOREIGN KEY (id_instrumento) REFERENCES instrumento(id_instrumento) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `ensayo_escalon` (
  `id_ensayo` INT NOT NULL AUTO_INCREMENT,
  `id_lazo` SMALLINT NOT NULL,
  `id_sesion` INT NOT NULL,
  `id_usuario_aprueba` INT NOT NULL,
  `fecha` DATE NOT NULL,
  `n_prueba` SMALLINT NOT NULL,
  `sentido` CHAR(1) NOT NULL,
  `frecuencia_inicial_hz` DOUBLE NOT NULL DEFAULT 0,
  `frecuencia_final_hz` DOUBLE NOT NULL,
  `t_escalon_on_s` DOUBLE NOT NULL,
  `t_escalon_off_s` DOUBLE NOT NULL,
  `periodo_muestreo_s` DOUBLE NOT NULL,
  `firmware` VARCHAR(40) NOT NULL,
  `archivo_csv` VARCHAR(120) NOT NULL,
  `limpia` TINYINT(1) NOT NULL,
  `observaciones` VARCHAR(255) NULL,
  CONSTRAINT `uq_ensayo_archivo` UNIQUE (archivo_csv),
  CONSTRAINT `uq_ensayo_prueba` UNIQUE (id_lazo, fecha, n_prueba),
  CONSTRAINT `pk_ensayo_escalon` PRIMARY KEY (id_ensayo),
  CONSTRAINT `ck_ensayo_escalon` CHECK (((frecuencia_final_hz > frecuencia_inicial_hz) AND (frecuencia_final_hz <= (1225)))),
  CONSTRAINT `ck_ensayo_sentido` CHECK ((sentido  IN ('L', 'R'))),
  CONSTRAINT `ck_ensayo_tiempos` CHECK (((t_escalon_off_s > t_escalon_on_s) AND (t_escalon_on_s >= (0)))),
  CONSTRAINT `ck_ensayo_ts` CHECK ((periodo_muestreo_s > (0))),
  CONSTRAINT `fk_ensayo_aprueba` FOREIGN KEY (id_usuario_aprueba) REFERENCES usuario(id_usuario) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_ensayo_lazo` FOREIGN KEY (id_lazo) REFERENCES lazo(id_lazo) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_ensayo_sesion` FOREIGN KEY (id_sesion) REFERENCES sesion(id_sesion) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `ensayo_muestra` (
  `id_ensayo` INT NOT NULL,
  `n` INT NOT NULL,
  `t_s` DOUBLE NOT NULL,
  `entrada_hz` DOUBLE NOT NULL,
  `cuenta_encoder` INT NOT NULL,
  `posicion_deg` DOUBLE NOT NULL,
  `velocidad_deg_s` DOUBLE NULL,
  CONSTRAINT `uq_ensayo_muestra_t` UNIQUE (id_ensayo, t_s),
  CONSTRAINT `pk_ensayo_muestra` PRIMARY KEY (id_ensayo, n),
  CONSTRAINT `ck_em_entrada` CHECK (((entrada_hz >= (0)) AND (entrada_hz <= (1225)))),
  CONSTRAINT `ck_em_n` CHECK ((n >= 0)),
  CONSTRAINT `ck_em_t` CHECK ((t_s >= (0))),
  CONSTRAINT `fk_em_ensayo` FOREIGN KEY (id_ensayo) REFERENCES ensayo_escalon(id_ensayo) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `evento_alarma` (
  `id_evento` BIGINT NOT NULL AUTO_INCREMENT,
  `id_alarma` INT NOT NULL,
  `ts_activacion` DATETIME(3) NOT NULL,
  `valor_disparo` DOUBLE NULL,
  `ts_reconocimiento` DATETIME(3) NULL,
  `id_sesion_reconoce` INT NULL,
  `ts_cierre` DATETIME(3) NULL,
  CONSTRAINT `pk_evento_alarma` PRIMARY KEY (id_evento),
  CONSTRAINT `ck_evento_cierre` CHECK (((ts_cierre IS NULL) OR (ts_cierre >= ts_activacion))),
  CONSTRAINT `ck_evento_rec` CHECK (((ts_reconocimiento IS NULL) OR (ts_reconocimiento >= ts_activacion))),
  CONSTRAINT `fk_evento_alarma` FOREIGN KEY (id_alarma) REFERENCES alarma(id_alarma) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_evento_sesion` FOREIGN KEY (id_sesion_reconoce) REFERENCES sesion(id_sesion) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `tarea` (
  `id_tarea` INT NOT NULL AUTO_INCREMENT,
  `id_sesion` INT NOT NULL,
  `nombre` VARCHAR(60) NOT NULL,
  `modo` VARCHAR(6) NOT NULL,
  `ts_inicio` DATETIME(3) NOT NULL,
  `ts_fin` DATETIME(3) NULL,
  `estado` VARCHAR(12) NOT NULL DEFAULT 'EN_PROGRESO',
  CONSTRAINT `pk_tarea` PRIMARY KEY (id_tarea),
  CONSTRAINT `ck_tarea_estado` CHECK (((estado) IN ('EN_PROGRESO', 'COMPLETADA', 'FALLIDA'))),
  CONSTRAINT `ck_tarea_fin` CHECK (((ts_fin IS NULL) OR (ts_fin >= ts_inicio))),
  CONSTRAINT `ck_tarea_modo` CHECK (((modo) IN ('MANUAL', 'AUTO'))),
  CONSTRAINT `fk_tarea_sesion` FOREIGN KEY (id_sesion) REFERENCES sesion(id_sesion) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `historico_telemetria` (
  `id_muestra` BIGINT NOT NULL AUTO_INCREMENT,
  `id_variable` INT NOT NULL,
  `ts` DATETIME(3) NOT NULL,
  `valor` DOUBLE NOT NULL,
  `id_tarea` INT NULL,
  `calidad` VARCHAR(8) NOT NULL DEFAULT 'BUENA',
  CONSTRAINT `uq_historico_var_ts` UNIQUE (id_variable, ts),
  CONSTRAINT `pk_historico_telemetria` PRIMARY KEY (id_muestra),
  CONSTRAINT `ck_historico_calidad` CHECK (((calidad) IN ('BUENA', 'ESTIMADA', 'ALARMA', 'FALLA'))),
  CONSTRAINT `fk_historico_tarea` FOREIGN KEY (id_tarea) REFERENCES tarea(id_tarea) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_historico_variable` FOREIGN KEY (id_variable) REFERENCES variable(id_variable) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `instrumento_variable` (
  `id_instrumento` INT NOT NULL,
  `id_variable` INT NOT NULL,
  `rol` VARCHAR(8) NOT NULL,
  CONSTRAINT `pk_instrumento_variable` PRIMARY KEY (id_instrumento, id_variable),
  CONSTRAINT `ck_iv_rol` CHECK (((rol) IN ('MIDE', 'ACTUA', 'INDICA', 'CALCULA'))),
  CONSTRAINT `fk_iv_instrumento` FOREIGN KEY (id_instrumento) REFERENCES instrumento(id_instrumento) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_iv_variable` FOREIGN KEY (id_variable) REFERENCES variable(id_variable) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `permiso` (
  `id_permiso` INT NOT NULL AUTO_INCREMENT,
  `codigo` VARCHAR(30) NOT NULL,
  `descripcion` VARCHAR(80) NOT NULL,
  CONSTRAINT `uq_permiso_codigo` UNIQUE (codigo),
  CONSTRAINT `pk_permiso` PRIMARY KEY (id_permiso)
) ENGINE=InnoDB;

CREATE TABLE `rol_permiso` (
  `id_rol` SMALLINT NOT NULL,
  `id_permiso` INT NOT NULL,
  CONSTRAINT `pk_rol_permiso` PRIMARY KEY (id_rol, id_permiso),
  CONSTRAINT `fk_rp_permiso` FOREIGN KEY (id_permiso) REFERENCES permiso(id_permiso) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_rp_rol` FOREIGN KEY (id_rol) REFERENCES rol(id_rol) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE `telemetria_cuarentena` (
  `id_cuarentena` BIGINT NOT NULL AUTO_INCREMENT,
  `id_variable` INT NOT NULL,
  `ts` DATETIME(3) NULL,
  `valor_recibido` VARCHAR(40) NULL,
  `motivo` VARCHAR(16) NOT NULL,
  `usuario_bd` VARCHAR(63) NOT NULL DEFAULT (CURRENT_USER()),
  `ts_registro` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  CONSTRAINT `pk_telemetria_cuarentena` PRIMARY KEY (id_cuarentena),
  CONSTRAINT `ck_cuarentena_motivo` CHECK (((motivo) IN ('VALOR_NULO', 'NO_NUMERICO', 'TS_NULO', 'TS_FUTURO', 'FUERA_DE_RANGO'))),
  CONSTRAINT `fk_cuarentena_variable` FOREIGN KEY (id_variable) REFERENCES variable(id_variable) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB COMMENT='Datos rechazados por verificar_limites_variables(); nunca entran al histórico';

CREATE TABLE `validacion_modelo` (
  `id_modelo` INT NOT NULL,
  `id_ensayo` INT NOT NULL,
  `fit_posicion_pct` DOUBLE NOT NULL,
  `fit_velocidad_pct` DOUBLE NULL,
  CONSTRAINT `pk_validacion_modelo` PRIMARY KEY (id_modelo, id_ensayo),
  CONSTRAINT `ck_vm_fit` CHECK (((fit_posicion_pct <= (100)) AND ((fit_velocidad_pct IS NULL) OR (fit_velocidad_pct <= (100))))),
  CONSTRAINT `fk_vm_ensayo` FOREIGN KEY (id_ensayo) REFERENCES ensayo_escalon(id_ensayo) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT `fk_vm_modelo` FOREIGN KEY (id_modelo) REFERENCES modelo_identificado(id_modelo) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE INDEX ix_auditoria_ts ON auditoria (ts);
CREATE INDEX ix_evento_ts ON evento_alarma (ts_activacion);
CREATE INDEX ix_sesion_usuario_ts ON sesion (id_usuario, ts_inicio);
CREATE INDEX ix_cuarentena_ts ON telemetria_cuarentena (ts_registro);
