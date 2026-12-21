-- =====================================================================
--  06_consultas_defensa.sql : consultas analiticas que habilita el modelo
--  (se ejecutan despues de 01..05; usadas en la defensa oral)
-- =====================================================================
USE brazo6gdl;

-- C1. Historico de la PV de una articulacion en un rango de fechas
SELECT l.nombre AS articulacion, COUNT(*) AS muestras,
       MIN(m.valor) AS pv_min, MAX(m.valor) AS pv_max, v.unidad
  FROM muestra m
  JOIN variable v ON v.id_variable = m.id_variable
  JOIN lazo l     ON l.id_lazo     = v.id_lazo
 WHERE v.clase = 'PV' AND l.id_lazo = 103
   AND m.ts BETWEEN '2026-09-08 09:20:00' AND '2026-09-08 09:21:00'
 GROUP BY l.nombre, v.unidad;

-- C2. MV (frecuencia de pulsos) frente a PV (posicion) por instante, cada 2 s
SELECT pv.ts, mv.valor AS mv_hz, pv.valor AS pv_deg
  FROM muestra pv
  JOIN variable vpv ON vpv.id_variable = pv.id_variable AND vpv.clase = 'PV'
  JOIN variable vmv ON vmv.id_lazo = vpv.id_lazo AND vmv.clase = 'MV'
  JOIN muestra mv   ON mv.id_variable = vmv.id_variable AND mv.ts = pv.ts
 WHERE vpv.id_lazo = 103 AND MOD(ROUND(UNIX_TIMESTAMP(pv.ts)*10), 20) = 0
 ORDER BY pv.ts;

-- C3. Frecuencia de alarmas por tag ISA del instrumento que mide/calcula la variable
SELECT i.tag, a.tipo, a.severidad, COUNT(e.id_evento) AS eventos
  FROM evento_alarma e
  JOIN alarma a               ON a.id_alarma   = e.id_alarma
  JOIN instrumento_variable iv ON iv.id_variable = a.id_variable AND iv.rol IN ('MIDE','CALCULA')
  JOIN instrumento i          ON i.id_instrumento = iv.id_instrumento
 GROUP BY i.tag, a.tipo, a.severidad
 ORDER BY eventos DESC, i.tag;

-- C4. Auditoria cruzada: que operador ejecuto que tarea y que articulaciones movio
SELECT t.nombre AS tarea, u.nombre_usuario AS operador, r.nombre AS rol,
       GROUP_CONCAT(DISTINCT l.nombre ORDER BY l.id_lazo) AS articulaciones,
       TIMESTAMPDIFF(SECOND, t.ts_inicio, t.ts_fin) AS duracion_s
  FROM tarea t
  JOIN sesion s   ON s.id_sesion  = t.id_sesion
  JOIN usuario u  ON u.id_usuario = s.id_usuario
  JOIN rol r      ON r.id_rol     = u.id_rol
  JOIN muestra m  ON m.id_tarea   = t.id_tarea
  JOIN variable v ON v.id_variable = m.id_variable AND v.clase = 'SP'
  JOIN lazo l     ON l.id_lazo    = v.id_lazo
 GROUP BY t.id_tarea, t.nombre, u.nombre_usuario, r.nombre, t.ts_inicio, t.ts_fin;

-- C5. Sesiones abiertas en un instante dado y su operador
SELECT s.id_sesion, u.nombre_usuario, s.cliente, s.ip_origen, s.ts_inicio
  FROM sesion s
  JOIN usuario u ON u.id_usuario = s.id_usuario
 WHERE s.exitoso
   AND s.ts_inicio <= '2026-09-08 09:30:00'
   AND (s.ts_fin IS NULL OR s.ts_fin >= '2026-09-08 09:30:00');
