"""Middleware de telemetría del lazo 101 (base del brazo XK-LS5B).

  controlador PIC16F1946 --Modbus RTU--> middleware --SQL--> PostgreSQL (brazo6gdl)
                                            |  ^
                       pasarela Modbus TCP -+  +-- cola de comandos (comando_planta)

Tareas:
  * sondea 40001..40016 cada `periodo_s`, arma un JSON por muestra y lo guarda en
    datos/telemetria_AAAAMMDD.jsonl y en historico_telemetria (INSERT parametrizado);
  * descarta lecturas repetidas (el contador de muestras 40016 no avanzó);
  * ejecuta los comandos que la API dejó en comando_planta y anota el resultado;
  * abre y cierra alarmas de paro de emergencia, pérdida de pasos y comunicación;
  * cada 10 s guarda la estadística de la red (CRC, sin respuesta, latencia);
  * expone una pasarela Modbus TCP (red híbrida TCP/RTU) para un SCADA o HMI.

Uso:  python middleware.py [config.json]
La contraseña de PostgreSQL se toma de la variable de entorno PGPASSWORD.
"""
import json
import logging
import os
import signal
import socket
import struct
import sys
import threading
import time
from collections import deque
from datetime import datetime

import psycopg

from rtu import MaestroRTU, ErrorCRC, SinRespuesta, ExcepcionModbus

AQUI = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("middleware")

# índices de registro (40001 + índice), iguales a app.h del firmware
R_PV, R_MV, R_DV, R_SP, R_ESTADO, R_MODO, R_UMAN, R_FALLA = range(8)
R_CMD, R_TRAMAS, R_CRC, R_EXC, R_OMEGA, R_TCALC, R_WD, R_MUESTRA = range(8, 16)
ESTADOS = {0: "REPOSO", 1: "LISTO", 2: "CONTROL", 3: "FALLA", 4: "EMERGENCIA"}
FALLAS = {0: "", 1: "LIMITE", 2: "SENSOR", 3: "ATASCO", 4: "WATCHDOG", 5: "PARO"}
MODOS = {0: "SIN_CONTROL", 1: "DZ", 2: "LQR", 3: "MANUAL"}


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def decodificar(r, ts):
    """Escalado de registros crudos a unidades de ingeniería."""
    return {
        "planta": "B6G", "lazo": 101, "ts": ts.isoformat(timespec="milliseconds"),
        "pv_deg": s16(r[R_PV]) / 100, "mv_hz": s16(r[R_MV]), "dv_deg": s16(r[R_DV]) / 100,
        "sp_deg": s16(r[R_SP]) / 100, "omega_dps": s16(r[R_OMEGA]) / 10,
        "estado": r[R_ESTADO], "estado_txt": ESTADOS.get(r[R_ESTADO], "?"),
        "modo": MODOS.get(r[R_MODO], "?"), "falla": FALLAS.get(r[R_FALLA], "?"),
        "t_calc_us": r[R_TCALC], "muestra": r[R_MUESTRA],
    }


class Middleware:
    def __init__(self, cfg):
        self.cfg = cfg
        self.bus = MaestroRTU(cfg["puerto"], cfg.get("baudios", 115200), cfg.get("esclavo", 1),
                              cfg.get("timeout_s", 0.05))
        self.db = None
        self.var = {}
        self.pendientes = deque(maxlen=cfg.get("buffer_max", 50000))   # filas sin guardar
        self.ultima_muestra = None
        self.duplicadas = 0
        self.fallos_seguidos = 0
        self.estado_ant = None
        self.alarma_com = False
        self.corriendo = True
        self.t_est = time.time()
        self.t_cmd = 0.0
        os.makedirs(os.path.join(AQUI, "datos"), exist_ok=True)

    # ------------------------------------------------------------ base de datos
    def conectar_db(self):
        if self.db is not None and not self.db.closed:
            return True
        try:
            self.db = psycopg.connect(self.cfg["dsn"], autocommit=True, connect_timeout=3)
            with self.db.cursor() as c:
                c.execute("SET search_path TO telemetria")
                c.execute("SELECT nombre, id_variable FROM variable WHERE id_lazo = 101")
                self.var = dict(c.fetchall())
            log.info("PostgreSQL conectado (%d variables del lazo 101)", len(self.var))
            return True
        except psycopg.Error as e:
            log.warning("PostgreSQL no disponible: %s", e)
            self.db = None
            return False

    def guardar(self, filas):
        """INSERT parametrizado; ON CONFLICT descarta duplicados (variable, ts)."""
        self.pendientes.extend(filas)
        if not self.conectar_db():
            return
        lote = list(self.pendientes)
        try:
            with self.db.cursor() as c:
                c.executemany(
                    "INSERT INTO historico_telemetria (id_variable, ts, valor, calidad) "
                    "VALUES (%s, %s, %s, %s) ON CONFLICT (id_variable, ts) DO NOTHING", lote)
            self.pendientes.clear()
        except psycopg.OperationalError as e:
            log.warning("se perdió la base de datos, %d filas en espera: %s", len(lote), e)
            self.db = None

    def sql(self, consulta, args=(), uno=False):
        if not self.conectar_db():
            return None
        try:
            with self.db.cursor() as c:
                c.execute(consulta, args)
                if c.description:
                    return c.fetchone() if uno else c.fetchall()
        except psycopg.OperationalError:
            self.db = None
        except psycopg.Error as e:                        # error de datos: se registra y se sigue
            log.error("SQL rechazado: %s", str(e).splitlines()[0])
        return None

    # ---------------------------------------------------------------- alarmas
    def alarma(self, variable, tipo, abrir, valor=None, ts=None):
        idv = self.var.get(variable)
        if idv is None:
            return
        if abrir:
            self.sql("SELECT abrir_alarma(%s, %s, %s, %s)", (idv, tipo, ts or datetime.now(), valor))
        else:
            self.sql("UPDATE evento_alarma SET ts_cierre = GREATEST(localtimestamp, ts_activacion) "
                     "WHERE ts_cierre IS NULL AND id_alarma = "
                     "(SELECT id_alarma FROM alarma WHERE id_variable = %s AND tipo = %s)", (idv, tipo))

    def revisar_alarmas(self, m, ts):
        est = m["estado"]
        if est == 4 and self.estado_ant != 4:
            self.alarma("estado_base", "PARO_EMERGENCIA", True, est, ts)
        if est != 4 and self.estado_ant == 4:
            self.alarma("estado_base", "PARO_EMERGENCIA", False)
        # el deslizamiento se juzga con el eje detenido: en movimiento la correa se estira
        quieto = m["mv_hz"] == 0 and abs(m["omega_dps"]) < 2.0
        if (quieto and abs(m["dv_deg"]) > 2.0) or m["falla"] == "ATASCO":
            self.alarma("deslizamiento_base", "PERDIDA_PASOS", True, m["dv_deg"], ts)
        elif quieto and abs(m["dv_deg"]) < 1.0:
            self.alarma("deslizamiento_base", "PERDIDA_PASOS", False)
        self.estado_ant = est

    # ---------------------------------------------------------------- sondeo
    def sondear(self):
        ts = datetime.now()
        try:
            r = self.bus.leer(0, 16)
        except (SinRespuesta, ErrorCRC, ExcepcionModbus) as e:
            self.fallos_seguidos += 1
            if self.fallos_seguidos == 5:
                log.error("sin comunicación con el controlador: %s", e)
                self.alarma("estado_base", "COMUNICACION", True, None, ts)
                self.alarma_com = True
            return None
        except Exception as e:                            # puerto desconectado
            self.fallos_seguidos += 1
            log.error("puerto serie: %s; se reintenta en 1 s", e)
            self.bus.cerrar()
            time.sleep(1.0)
            return None
        self.fallos_seguidos = 0
        if self.alarma_com:
            self.alarma("estado_base", "COMUNICACION", False)
            self.alarma_com = False
        if r[R_MUESTRA] == self.ultima_muestra:          # el controlador no tomó muestra nueva
            self.duplicadas += 1
            return None
        self.ultima_muestra = r[R_MUESTRA]
        m = decodificar(r, ts)
        with open(os.path.join(AQUI, "datos", f"telemetria_{ts:%Y%m%d}.jsonl"), "a") as f:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
        calidad = "FALLA" if m["estado"] in (3, 4) else "BUENA"
        filas = [(self.var["posicion_base"], ts, m["pv_deg"], calidad),
                 (self.var["frecuencia_pulsos"], ts, float(m["mv_hz"]), calidad),
                 (self.var["deslizamiento_base"], ts, m["dv_deg"], calidad),
                 (self.var["consigna_base"], ts, m["sp_deg"], "BUENA"),
                 (self.var["velocidad_base"], ts, m["omega_dps"], "ESTIMADA"),
                 (self.var["estado_base"], ts, float(m["estado"]), "BUENA")] if self.var else []
        self.guardar(filas)
        self.revisar_alarmas(m, ts)
        return m

    # ---------------------------------------------------------------- comandos
    def atender_comandos(self):
        filas = self.sql("SELECT id_comando, registro, valores, descripcion FROM comando_planta "
                         "WHERE estado = 'PENDIENTE' ORDER BY id_comando LIMIT 10")
        for idc, reg, vals, desc in filas or []:
            try:
                if len(vals) == 1:
                    self.bus.escribir(reg, vals[0])
                else:
                    self.bus.escribir_varios(reg, vals)
                est, det = "APLICADO", None
            except ExcepcionModbus as e:
                est, det = "RECHAZADO", str(e)
            except (SinRespuesta, ErrorCRC) as e:
                est, det = "RECHAZADO", f"sin confirmación del controlador: {e.__class__.__name__}"
            self.sql("UPDATE comando_planta SET estado = %s, ts_atencion = localtimestamp, "
                     "detalle = %s WHERE id_comando = %s", (est, det, idc))
            log.info("comando %s (%s): %s %s", idc, desc, est, det or "")
        self.sql("SELECT caducar_comandos(30)")

    def guardar_estadistica(self):
        with self.bus.lock:                                # foto consistente de los contadores
            e = self.bus.est.resumen()
            self.bus.est.reiniciar()
        try:
            crc_esclavo = self.bus.leer(R_CRC, 1)[0]
        except Exception:
            crc_esclavo = None
        self.sql("INSERT INTO estadistica_comunicacion (id_lazo, ts, peticiones, respuestas_ok, "
                 "errores_crc, sin_respuesta, excepciones, duplicadas, crc_esclavo, "
                 "latencia_ms_prom, latencia_ms_max) VALUES (101, localtimestamp, %s, %s, %s, %s, "
                 "%s, %s, %s, %s, %s)",
                 (e["peticiones"], e["respuestas_ok"], e["errores_crc"], e["sin_respuesta"],
                  e["excepciones"], self.duplicadas, crc_esclavo,
                  e["latencia_ms_prom"], e["latencia_ms_max"]))
        log.info("red: %s duplicadas=%d en espera=%d", e, self.duplicadas, len(self.pendientes))
        self.duplicadas = 0

    # ---------------------------------------------------------------- bucle
    def correr(self):
        periodo = self.cfg.get("periodo_s", 0.1)
        self.conectar_db()
        t_sig = time.perf_counter()
        while self.corriendo:
            self.sondear()
            ahora = time.time()
            if ahora - self.t_cmd >= self.cfg.get("periodo_comandos_s", 0.25):
                self.atender_comandos()
                self.t_cmd = ahora
            if ahora - self.t_est >= self.cfg.get("periodo_estadistica_s", 10):
                self.guardar_estadistica()
                self.t_est = ahora
            t_sig += periodo
            dormir = t_sig - time.perf_counter()
            if dormir > 0:
                time.sleep(dormir)
            else:
                t_sig = time.perf_counter()
        self.bus.cerrar()


# --------------------------------------------------------------------------
# Pasarela Modbus TCP -> RTU (red híbrida). Cada petición TCP se reenvía al bus
# serie compartiendo el candado con el sondeo, así nunca hay dos maestros a la vez.
# --------------------------------------------------------------------------
def pasarela_tcp(mw, puerto):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((mw.cfg.get("pasarela_ip", "127.0.0.1"), puerto))
    srv.listen(4)
    log.info("pasarela Modbus TCP en el puerto %d", puerto)

    def atender(c):
        with c:
            while True:
                cab = c.recv(7)
                if len(cab) < 7:
                    return
                tid, pid, ln, uid = struct.unpack(">HHHB", cab)
                pdu = c.recv(ln - 1)
                try:
                    resp = mw.bus.transaccion(pdu, esclavo=uid)
                except ExcepcionModbus as e:
                    resp = bytes([pdu[0] | 0x80, e.codigo])
                except (SinRespuesta, ErrorCRC):
                    resp = bytes([pdu[0] | 0x80, 0x0B])     # 0x0B: el dispositivo no respondió
                except Exception as e:                       # puerto caído: falla del dispositivo
                    log.error("pasarela: %s", e)
                    resp = bytes([pdu[0] | 0x80, 0x04])
                c.sendall(struct.pack(">HHHB", tid, pid, len(resp) + 1, uid) + resp)

    while True:
        c, _ = srv.accept()
        threading.Thread(target=atender, args=(c,), daemon=True).start()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ruta = sys.argv[1] if len(sys.argv) > 1 else os.path.join(AQUI, "config.json")
    cfg = json.load(open(ruta, encoding="utf-8"))
    if cfg.get("puerto") == "auto":                    # puerto del simulador
        cfg["puerto"] = open(os.path.join(AQUI, "..", "simulador", "puerto_sim.txt")).read().strip()
    mw = Middleware(cfg)
    if cfg.get("pasarela_tcp"):
        threading.Thread(target=pasarela_tcp, args=(mw, cfg["pasarela_tcp"]), daemon=True).start()

    def parar(*_):
        mw.corriendo = False
    signal.signal(signal.SIGINT, parar)
    signal.signal(signal.SIGTERM, parar)
    mw.correr()


if __name__ == "__main__":
    main()
