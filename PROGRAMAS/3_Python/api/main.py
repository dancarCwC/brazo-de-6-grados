"""API REST del brazo XK-LS5B (lazo 101, base) — FastAPI + PostgreSQL.

Ejecutar:   uvicorn main:app --host 0.0.0.0 --port 8000
Variables:  B6G_DSN (cadena de conexión), B6G_JWT_SECRETO, B6G_TOKEN_MIN, PGPASSWORD
Documentación interactiva: http://localhost:8000/docs
"""
import csv
import io
import math
import os
import struct
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import jwt
import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

import seguridad as seg

DSN = os.environ.get("B6G_DSN", "host=localhost port=5432 dbname=brazo6gdl user=postgres")
AQUI = os.path.dirname(os.path.abspath(__file__))

from contextlib import asynccontextmanager

pool = ConnectionPool(DSN, min_size=1, max_size=10, open=False,
                      kwargs={"autocommit": True, "row_factory": dict_row,
                              "options": "-c search_path=telemetria"})

@asynccontextmanager
async def ciclo_de_vida(_app):
    pool.open()
    yield
    pool.close()


app = FastAPI(title="API Brazo 6 GDL — lazo 101", version="3.0", lifespan=ciclo_de_vida,
              description="Telemetría, alertas, comandos y KPI de la base del brazo XK-LS5B")
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


def q(sql, args=(), uno=False):
    with pool.connection() as c:
        cur = c.execute(sql, args)
        if cur.description is None:
            return None
        return cur.fetchone() if uno else cur.fetchall()


# ------------------------------------------------------------------ seguridad
NO_AUTORIZADO = HTTPException(status.HTTP_401_UNAUTHORIZED, "Token ausente, inválido, vencido o revocado",
                              headers={"WWW-Authenticate": "Bearer"})
_fallos = defaultdict(list)          # ip -> instantes de intentos fallidos


class Usuario(BaseModel):
    id_usuario: int
    usuario: str
    rol: str
    id_sesion: int
    jti: str
    permisos: list[str]


def usuario_actual(token: Optional[str] = Depends(oauth2)) -> Usuario:
    if not token:
        raise NO_AUTORIZADO
    try:
        d = seg.leer_token(token)
    except jwt.InvalidTokenError:
        raise NO_AUTORIZADO
    t = q("SELECT revocado, ts_expira > localtimestamp AS vigente FROM token_api WHERE jti = %s",
          (d["jti"],), uno=True)
    if not t or t["revocado"] or not t["vigente"]:
        raise NO_AUTORIZADO
    perms = q("SELECT permiso FROM v_permisos_usuario WHERE id_usuario = %s", (d["uid"],))
    if not perms:                                    # usuario desactivado después de emitir el token
        raise NO_AUTORIZADO
    return Usuario(id_usuario=d["uid"], usuario=d["sub"], rol=d["rol"], id_sesion=d["sid"],
                   jti=d["jti"], permisos=[p["permiso"] for p in perms])


def requiere(permiso: str):
    def dep(u: Usuario = Depends(usuario_actual)) -> Usuario:
        if permiso not in u.permisos:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"El rol {u.rol} no tiene el permiso {permiso}")
        return u
    return dep


def auditar(u: Usuario, accion: str, detalle: str):
    q("INSERT INTO auditoria (id_sesion, accion, detalle) VALUES (%s, %s, %s)",
      (u.id_sesion, accion, detalle[:255]))


@app.post("/api/v1/auth/token", tags=["autenticación"])
def login(request: Request, form: OAuth2PasswordRequestForm = Depends()):
    ip = request.client.host if request.client else "0.0.0.0"
    ahora = time.time()
    _fallos[ip] = [t for t in _fallos[ip] if ahora - t < 60]
    if len(_fallos[ip]) >= 5:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Demasiados intentos; espere un minuto")
    u = q("SELECT u.id_usuario, u.nombre_usuario, u.contrasena_hash, u.activo, r.nombre AS rol "
          "FROM usuario u JOIN rol r USING (id_rol) WHERE u.nombre_usuario = %s", (form.username,), uno=True)
    ok = bool(u and u["activo"] and seg.verificar_contrasena(form.password, u["contrasena_hash"]))
    if u:
        ses = q("INSERT INTO sesion (id_usuario, cliente, ip_origen, exitoso, ts_fin) "
                "VALUES (%s, 'API', %s, %s, CASE WHEN %s THEN NULL ELSE localtimestamp END) "
                "RETURNING id_sesion", (u["id_usuario"], ip, ok, ok), uno=True)
    if not ok:
        _fallos[ip].append(ahora)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o contraseña incorrectos")
    token, jti, expira = seg.emitir_token(u["nombre_usuario"], u["id_usuario"], u["rol"], ses["id_sesion"])
    q("INSERT INTO token_api (jti, id_sesion, ts_expira) VALUES (%s, %s, localtimestamp + %s)",
      (jti, ses["id_sesion"], timedelta(minutes=seg.MINUTOS_TOKEN)))
    perms = q("SELECT permiso FROM v_permisos_usuario WHERE id_usuario = %s", (u["id_usuario"],))
    return {"access_token": token, "token_type": "bearer", "expira_en_s": seg.MINUTOS_TOKEN * 60,
            "rol": u["rol"], "permisos": [p["permiso"] for p in perms]}


@app.post("/api/v1/auth/salir", tags=["autenticación"])
def salir(u: Usuario = Depends(usuario_actual)):
    q("UPDATE token_api SET revocado = TRUE WHERE jti = %s", (u.jti,))
    q("UPDATE sesion SET ts_fin = localtimestamp WHERE id_sesion = %s AND ts_fin IS NULL", (u.id_sesion,))
    return {"mensaje": "sesión cerrada; el token quedó revocado"}


@app.get("/api/v1/yo", tags=["autenticación"])
def yo(u: Usuario = Depends(usuario_actual)):
    return u


@app.get("/api/v1/salud", tags=["sistema"])
def salud():
    r = q("SELECT max(ts) AS ultima FROM historico_telemetria", uno=True)
    edad = None
    if r and r["ultima"]:
        edad = (datetime.now() - r["ultima"]).total_seconds()
    return {"api": "ok", "base_de_datos": "ok", "ultima_muestra": r["ultima"] if r else None,
            "edad_ultima_muestra_s": edad}


# ------------------------------------------------------------------ telemetría
def _planta(id_planta: int):
    if not q("SELECT 1 FROM planta WHERE id_planta = %s", (id_planta,), uno=True):
        raise HTTPException(404, f"La planta {id_planta} no existe")


@app.get("/api/v1/telemetria/planta/{id_planta}", tags=["telemetría"])
def telemetria(id_planta: int, segundos: int = 60, limite: int = 2000,
               u: Usuario = Depends(requiere("TELEMETRIA_LEER"))):
    _planta(id_planta)
    segundos = max(1, min(segundos, 3600))
    limite = max(1, min(limite, 20000))
    filas = q("SELECT ts, pv, mv, dv, sp, omega, estado, en_alarma FROM v_telemetria_base "
              "WHERE ts > localtimestamp - %s ORDER BY ts DESC LIMIT %s",
              (timedelta(seconds=segundos), limite))
    return {"id_planta": id_planta, "lazo": 101, "n": len(filas), "muestras": filas[::-1]}


@app.get("/api/v1/telemetria/planta/{id_planta}/ultimo", tags=["telemetría"])
def ultimo(id_planta: int, u: Usuario = Depends(requiere("TELEMETRIA_LEER"))):
    _planta(id_planta)
    f = q("SELECT ts, pv, mv, dv, sp, omega, estado, en_alarma FROM v_telemetria_base "
          "WHERE ts > localtimestamp - interval '1 hour' ORDER BY ts DESC LIMIT 1", uno=True)
    return f or {}


@app.get("/api/v1/telemetria/planta/{id_planta}/exportar.csv", tags=["telemetría"])
def exportar(id_planta: int, desde: datetime, hasta: datetime,
             u: Usuario = Depends(requiere("HISTORICO_EXPORTAR"))):
    _planta(id_planta)
    if hasta <= desde or hasta - desde > timedelta(days=7):
        raise HTTPException(422, "Rango inválido (máximo 7 días)")
    filas = q("SELECT ts, pv, mv, dv, sp, omega, estado FROM v_telemetria_base "
              "WHERE ts >= %s AND ts < %s ORDER BY ts", (desde, hasta))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ts", "pv_deg", "mv_hz", "dv_deg", "sp_deg", "omega_dps", "estado"])
    for f in filas:
        w.writerow([f["ts"].isoformat(), f["pv"], f["mv"], f["dv"], f["sp"], f["omega"], f["estado"]])
    auditar(u, "EXPORTAR_CSV", f"{desde} a {hasta}, {len(filas)} filas")
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=telemetria_b6g.csv"})


# ------------------------------------------------------------------ alertas
@app.get("/api/v1/alertas/activas", tags=["alertas"])
def alertas_activas(id_planta: Optional[int] = None, u: Usuario = Depends(requiere("ALARMAS_LEER"))):
    sql = ("SELECT id_evento, id_planta, id_lazo, variable, tipo, severidad, umbral, valor_disparo, "
           "ts_activacion, ts_reconocimiento, mensaje FROM v_alertas_planta")
    filas = q(sql + (" WHERE id_planta = %s" if id_planta else "") +
              " ORDER BY CASE severidad WHEN 'CRITICA' THEN 0 WHEN 'ALTA' THEN 1 WHEN 'MEDIA' THEN 2 "
              "ELSE 3 END, ts_activacion DESC", (id_planta,) if id_planta else ())
    return {"n": len(filas), "alertas": filas}


@app.post("/api/v1/alertas/{id_evento}/reconocer", tags=["alertas"])
def reconocer(id_evento: int, u: Usuario = Depends(requiere("ALARMA_RECONOCER"))):
    try:
        r = q("SELECT reconocer_alarma(%s, %s) AS r", (id_evento, u.id_sesion), uno=True)
    except Exception as e:
        raise HTTPException(409, str(e).split("\n")[0])
    auditar(u, "RECONOCER_ALARMA", f"evento {id_evento}")
    return {"id_evento": id_evento, "resultado": r["r"]}


# ------------------------------------------------------------------ comandos
class Consigna(BaseModel):
    sp_deg: float = Field(..., ge=-300, le=300, description="Consigna de posición de la base (grados)")


class Modo(BaseModel):
    modo: Literal["SIN_CONTROL", "DZ", "LQR", "MANUAL"]


class Manual(BaseModel):
    hz: int = Field(..., ge=-1225, le=1225)


class Orden(BaseModel):
    orden: Literal["ARRANCAR", "PARAR", "RECONOCER", "REREFERENCIAR"]


class GananciasDZ(BaseModel):
    b0: float
    b1: float
    a1: float
    a2: float


class GananciasLQR(BaseModel):
    K1: float
    K2: float
    K3: float
    K4: float
    Kr: float


def palabras_float(valores):
    out = []
    for v in valores:
        if not math.isfinite(v) or abs(v) > 1e6:
            raise HTTPException(422, f"Ganancia fuera de rango: {v}")
        alta, baja = struct.unpack(">HH", struct.pack(">f", v))
        out += [alta, baja]
    return out


def encolar(u: Usuario, tipo, registro, valores, desc):
    r = q("INSERT INTO comando_planta (id_sesion, id_lazo, tipo, registro, valores, descripcion) "
          "VALUES (%s, 101, %s, %s, %s, %s) RETURNING id_comando, estado, ts_solicitud",
          (u.id_sesion, tipo, registro, [v & 0xFFFF for v in valores], desc), uno=True)
    auditar(u, "COMANDO_" + tipo, desc)
    return r


@app.post("/api/v1/planta/{id_planta}/consigna", status_code=202, tags=["comandos"])
def consigna(id_planta: int, c: Consigna, u: Usuario = Depends(requiere("SP_ESCRIBIR"))):
    _planta(id_planta)
    return encolar(u, "CONSIGNA", 3, [int(round(c.sp_deg * 100))], f"SP = {c.sp_deg:.2f} grados")


@app.post("/api/v1/planta/{id_planta}/modo", status_code=202, tags=["comandos"])
def modo(id_planta: int, m: Modo, u: Usuario = Depends(requiere("MODO_ESCRIBIR"))):
    _planta(id_planta)
    v = ["SIN_CONTROL", "DZ", "LQR", "MANUAL"].index(m.modo)
    return encolar(u, "MODO", 5, [v], f"modo {m.modo}")


@app.post("/api/v1/planta/{id_planta}/manual", status_code=202, tags=["comandos"])
def manual(id_planta: int, m: Manual, u: Usuario = Depends(requiere("MODO_ESCRIBIR"))):
    _planta(id_planta)
    return encolar(u, "MANUAL", 6, [m.hz], f"frecuencia manual {m.hz} Hz")


@app.post("/api/v1/planta/{id_planta}/orden", status_code=202, tags=["comandos"])
def orden(id_planta: int, o: Orden, u: Usuario = Depends(requiere("COMANDO_ENVIAR"))):
    _planta(id_planta)
    v = ["ARRANCAR", "PARAR", "RECONOCER", "REREFERENCIAR"].index(o.orden) + 1
    return encolar(u, "ORDEN", 8, [v], f"orden {o.orden}")


@app.post("/api/v1/planta/{id_planta}/ganancias/dz", status_code=202, tags=["comandos"])
def ganancias_dz(id_planta: int, g: GananciasDZ, u: Usuario = Depends(requiere("GANANCIAS_ESCRIBIR"))):
    _planta(id_planta)
    polos = np.roots([1.0, g.a1, g.a2])
    if np.max(np.abs(polos)) >= 1.0:
        raise HTTPException(422, "Los polos de D(z) quedan fuera del círculo unitario: compensador inestable")
    vals = [g.b0, g.b1, g.a1, g.a2]
    r = encolar(u, "GANANCIAS", 16, palabras_float(vals), "D(z) b0={:.4g} b1={:.4g} a1={:.4g} a2={:.4g}".format(*vals))
    s = q("INSERT INTO sintonia (id_lazo, ley, id_comando, observacion) VALUES (101, 'DZ', %s, %s) "
          "RETURNING id_sintonia", (r["id_comando"], f"enviada por {u.usuario}"), uno=True)
    for n, v in zip(("b0", "b1", "a1", "a2"), vals):
        q("INSERT INTO sintonia_parametro VALUES (%s, %s, %s)", (s["id_sintonia"], n, v))
    return r


@app.post("/api/v1/planta/{id_planta}/ganancias/lqr", status_code=202, tags=["comandos"])
def ganancias_lqr(id_planta: int, g: GananciasLQR, u: Usuario = Depends(requiere("GANANCIAS_ESCRIBIR"))):
    _planta(id_planta)
    vals = [g.K1, g.K2, g.K3, g.K4, g.Kr]
    r = encolar(u, "GANANCIAS", 24, palabras_float(vals), "LQR K=[{:.4g} {:.4g} {:.4g} {:.4g}] Kr={:.4g}".format(*vals))
    s = q("INSERT INTO sintonia (id_lazo, ley, id_comando, observacion) VALUES (101, 'LQR', %s, %s) "
          "RETURNING id_sintonia", (r["id_comando"], f"enviada por {u.usuario}"), uno=True)
    for n, v in zip(("K1", "K2", "K3", "K4", "Kr"), vals):
        q("INSERT INTO sintonia_parametro VALUES (%s, %s, %s)", (s["id_sintonia"], n, v))
    return r


@app.get("/api/v1/comandos", tags=["comandos"])
def comandos(limite: int = 15, u: Usuario = Depends(requiere("TELEMETRIA_LEER"))):
    return q("SELECT c.id_comando, c.tipo, c.descripcion, c.estado, c.detalle, c.ts_solicitud, "
             "c.ts_atencion, us.nombre_usuario AS usuario FROM comando_planta c "
             "JOIN sesion s USING (id_sesion) JOIN usuario us USING (id_usuario) "
             "ORDER BY c.id_comando DESC LIMIT %s", (max(1, min(limite, 200)),))


@app.get("/api/v1/comandos/{id_comando}", tags=["comandos"])
def comando(id_comando: int, u: Usuario = Depends(requiere("TELEMETRIA_LEER"))):
    r = q("SELECT id_comando, tipo, descripcion, estado, detalle, ts_solicitud, ts_atencion "
          "FROM comando_planta WHERE id_comando = %s", (id_comando,), uno=True)
    if not r:
        raise HTTPException(404, "No existe el comando")
    return r


@app.get("/api/v1/sintonia/vigente", tags=["comandos"])
def sintonia_vigente(u: Usuario = Depends(requiere("TELEMETRIA_LEER"))):
    out = {}
    for ley in ("DZ", "LQR"):
        s = q("SELECT s.id_sintonia, s.ts, s.observacion FROM sintonia s "
              "LEFT JOIN comando_planta c USING (id_comando) "
              "WHERE s.ley = %s AND (s.id_comando IS NULL OR c.estado = 'APLICADO') "
              "ORDER BY s.id_sintonia DESC LIMIT 1", (ley,), uno=True)
        if s:
            p = q("SELECT nombre, valor FROM sintonia_parametro WHERE id_sintonia = %s", (s["id_sintonia"],))
            s["parametros"] = {x["nombre"]: x["valor"] for x in p}
        out[ley] = s
    return out


# ------------------------------------------------------------------ KPI y red
@app.get("/api/v1/kpi/eficiencia-homeostatica", tags=["indicadores"])
def kpi(minutos: int = 10, tol_deg: float = 1.0, u: Usuario = Depends(requiere("KPI_LEER"))):
    minutos = max(1, min(minutos, 7 * 24 * 60))
    r = q("SELECT * FROM kpi_eficiencia_homeostatica(localtimestamp - %s, localtimestamp, %s)",
          (timedelta(minutes=minutos), tol_deg), uno=True)
    return {"ventana_min": minutos, "tolerancia_deg": tol_deg, **r}


@app.get("/api/v1/red/estadistica", tags=["indicadores"])
def red(limite: int = 30, u: Usuario = Depends(requiere("TELEMETRIA_LEER"))):
    return q("SELECT ts, peticiones, respuestas_ok, errores_crc, sin_respuesta, excepciones, duplicadas, "
             "crc_esclavo, round(latencia_ms_prom::numeric, 2) AS latencia_ms_prom, "
             "round(latencia_ms_max::numeric, 2) AS latencia_ms_max FROM estadistica_comunicacion "
             "ORDER BY ts DESC LIMIT %s", (max(1, min(limite, 500)),))


# ------------------------------------------------------------------ tablero
_tablero = os.path.join(AQUI, "..", "dashboard")
if os.path.isdir(_tablero):
    app.mount("/", StaticFiles(directory=_tablero, html=True), name="tablero")
