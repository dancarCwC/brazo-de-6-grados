"""Pruebas de la API: autenticación, tokens inválidos, RBAC, validaciones y endpoints.
Ejecutar desde api/:  python -m pytest -v tests
Requiere la base brazo6gdl con los scripts de la Fase II y fase3_estructura.sql.
"""
import base64
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import seguridad as seg  # noqa: E402
from crear_usuario import crear  # noqa: E402
from main import app, q, _fallos  # noqa: E402

USUARIOS = {"t_publico": "PUBLICO", "t_investigador": "INVESTIGADOR",
            "t_operador": "OPERADOR", "t_admin": "ADMIN"}
CLAVES = {u: secrets.token_urlsafe(14) for u in USUARIOS}     # contraseñas solo de esta corrida


@pytest.fixture(scope="module")
def cli():
    for u, rol in USUARIOS.items():
        crear(u, rol, f"Usuario de prueba {rol.lower()}", CLAVES[u])
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def tok(cli):
    out = {}
    for u in USUARIOS:
        r = cli.post("/api/v1/auth/token", data={"username": u, "password": CLAVES[u]})
        assert r.status_code == 200, r.text
        out[u] = r.json()["access_token"]
    return out


def h(t):
    return {"Authorization": f"Bearer {t}"}


# ------------------------------------------------------------- autenticación
def test_login_entrega_rol_y_permisos(cli):
    r = cli.post("/api/v1/auth/token", data={"username": "t_operador", "password": CLAVES["t_operador"]})
    assert r.status_code == 200
    d = r.json()
    assert d["rol"] == "OPERADOR" and "SP_ESCRIBIR" in d["permisos"]


def test_login_clave_incorrecta(cli):
    r = cli.post("/api/v1/auth/token", data={"username": "t_operador", "password": "no-es-la-clave"})
    assert r.status_code == 401


def test_sin_token(cli):
    assert cli.get("/api/v1/telemetria/planta/1").status_code == 401


@pytest.mark.parametrize("token", ["abc", "a.b.c", "Bearer", ""])
def test_token_malformado(cli, token):
    assert cli.get("/api/v1/telemetria/planta/1", headers=h(token)).status_code == 401


def test_token_firmado_con_otro_secreto(cli, tok):
    d = jwt.decode(tok["t_publico"], options={"verify_signature": False})
    falso = jwt.encode(d, "secreto-de-un-atacante-con-32-bytes-o-mas", algorithm="HS256")
    assert cli.get("/api/v1/telemetria/planta/1", headers=h(falso)).status_code == 401


def test_token_alterado_sube_de_rol(cli, tok):
    cab, carga, firma = tok["t_publico"].split(".")
    d = json.loads(base64.urlsafe_b64decode(carga + "=="))
    d["rol"], d["uid"] = "ADMIN", 1
    carga2 = base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    r = cli.post("/api/v1/planta/1/consigna", json={"sp_deg": 10}, headers=h(f"{cab}.{carga2}.{firma}"))
    assert r.status_code == 401


def test_token_vencido(cli, tok):
    d = jwt.decode(tok["t_operador"], options={"verify_signature": False})
    d["exp"] = datetime.now(timezone.utc) - timedelta(minutes=1)
    viejo = jwt.encode(d, seg.SECRETO, algorithm="HS256")
    assert cli.get("/api/v1/yo", headers=h(viejo)).status_code == 401


def test_algoritmo_none_rechazado(cli, tok):
    d = jwt.decode(tok["t_operador"], options={"verify_signature": False})
    sin_firma = jwt.encode(d, None, algorithm="none") if hasattr(jwt, "encode") else "x"
    assert cli.get("/api/v1/yo", headers=h(sin_firma)).status_code == 401


def test_token_revocado_al_salir(cli):
    r = cli.post("/api/v1/auth/token", data={"username": "t_investigador", "password": CLAVES["t_investigador"]})
    t = r.json()["access_token"]
    assert cli.get("/api/v1/yo", headers=h(t)).status_code == 200
    assert cli.post("/api/v1/auth/salir", headers=h(t)).status_code == 200
    assert cli.get("/api/v1/yo", headers=h(t)).status_code == 401


# ------------------------------------------------------------- RBAC
@pytest.mark.parametrize("usuario", ["t_publico", "t_investigador"])
@pytest.mark.parametrize("ruta,cuerpo", [
    ("/api/v1/planta/1/consigna", {"sp_deg": 30}),
    ("/api/v1/planta/1/modo", {"modo": "LQR"}),
    ("/api/v1/planta/1/orden", {"orden": "ARRANCAR"}),
    ("/api/v1/planta/1/ganancias/dz", {"b0": 60, "b1": -50, "a1": -0.9, "a2": 0.01}),
    ("/api/v1/planta/1/ganancias/lqr", {"K1": -200, "K2": 10, "K3": 880, "K4": 0.6, "Kr": 680}),
])
def test_lectores_no_pueden_escribir(cli, tok, usuario, ruta, cuerpo):
    assert cli.post(ruta, json=cuerpo, headers=h(tok[usuario])).status_code == 403


def test_operador_encola_consigna(cli, tok):
    r = cli.post("/api/v1/planta/1/consigna", json={"sp_deg": 45.5}, headers=h(tok["t_operador"]))
    assert r.status_code == 202
    c = q("SELECT registro, valores, estado FROM comando_planta WHERE id_comando = %s",
          (r.json()["id_comando"],), uno=True)
    assert c["registro"] == 3 and c["valores"] == [4550] and c["estado"] == "PENDIENTE"


def test_consigna_negativa_en_complemento_a_dos(cli, tok):
    r = cli.post("/api/v1/planta/1/consigna", json={"sp_deg": -30}, headers=h(tok["t_operador"]))
    c = q("SELECT valores FROM comando_planta WHERE id_comando = %s", (r.json()["id_comando"],), uno=True)
    assert c["valores"] == [65536 - 3000]


def test_consigna_fuera_de_recorrido(cli, tok):
    r = cli.post("/api/v1/planta/1/consigna", json={"sp_deg": 400}, headers=h(tok["t_operador"]))
    assert r.status_code == 422


def test_dz_inestable_rechazado(cli, tok):
    r = cli.post("/api/v1/planta/1/ganancias/dz", json={"b0": 60, "b1": -50, "a1": -2.1, "a2": 1.2},
                 headers=h(tok["t_operador"]))
    assert r.status_code == 422


def test_ganancias_lqr_se_codifican_en_float32(cli, tok):
    r = cli.post("/api/v1/planta/1/ganancias/lqr",
                 json={"K1": -210.5, "K2": 10.36, "K3": 893.5, "K4": 0.654, "Kr": 683.0},
                 headers=h(tok["t_operador"]))
    assert r.status_code == 202
    c = q("SELECT registro, valores FROM comando_planta WHERE id_comando = %s", (r.json()["id_comando"],), uno=True)
    assert c["registro"] == 24 and len(c["valores"]) == 10
    assert c["valores"][8:] == [0x442A, 0xC000]                      # 683.0 = 0x442AC000


def test_exportar_solo_investigador(cli, tok):
    hoy = datetime.now()
    p = {"desde": (hoy - timedelta(hours=1)).isoformat(), "hasta": hoy.isoformat()}
    assert cli.get("/api/v1/telemetria/planta/1/exportar.csv", params=p, headers=h(tok["t_publico"])).status_code == 403
    r = cli.get("/api/v1/telemetria/planta/1/exportar.csv", params=p, headers=h(tok["t_investigador"]))
    assert r.status_code == 200 and r.text.startswith("ts,pv_deg")


# ------------------------------------------------------------- lectura
def test_telemetria_y_planta_inexistente(cli, tok):
    r = cli.get("/api/v1/telemetria/planta/1", params={"segundos": 3600}, headers=h(tok["t_publico"]))
    assert r.status_code == 200 and "muestras" in r.json()
    assert cli.get("/api/v1/telemetria/planta/99", headers=h(tok["t_publico"])).status_code == 404


def test_alertas_activas(cli, tok):
    r = cli.get("/api/v1/alertas/activas", headers=h(tok["t_publico"]))
    assert r.status_code == 200 and isinstance(r.json()["alertas"], list)


def test_kpi(cli, tok):
    r = cli.get("/api/v1/kpi/eficiencia-homeostatica", params={"minutos": 600}, headers=h(tok["t_publico"]))
    assert r.status_code == 200 and "eficiencia_pct" in r.json()


def test_publico_no_reconoce_alarmas(cli, tok):
    assert cli.post("/api/v1/alertas/1/reconocer", headers=h(tok["t_publico"])).status_code == 403


def test_bloqueo_por_fuerza_bruta(cli):
    _fallos.clear()
    codigos = [cli.post("/api/v1/auth/token", data={"username": "t_admin", "password": f"x{i}"}).status_code
               for i in range(7)]
    assert codigos[:5] == [401] * 5 and codigos[-1] == 429
