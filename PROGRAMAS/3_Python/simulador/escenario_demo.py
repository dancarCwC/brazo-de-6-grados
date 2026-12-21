"""Escenario de operación a través de la API, como lo haría un operador desde el tablero.
Requiere: simulador, middleware y API en marcha; un usuario con rol OPERADOR.

Uso:  B6G_USUARIO=operador_b6g B6G_CLAVE=... python escenario_demo.py [--api http://localhost:8000]
"""
import argparse
import os
import time

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--api", default="http://localhost:8000")
a = ap.parse_args()
api = a.api + "/api/v1"

tok = httpx.post(api + "/auth/token", data={"username": os.environ["B6G_USUARIO"],
                                            "password": os.environ["B6G_CLAVE"]}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}


def cmd(ruta, datos, esperar=0.0):
    r = httpx.post(api + ruta, json=datos, headers=H)
    print(f"{ruta:32s} {datos} -> {r.status_code} {r.json().get('id_comando', r.json())}")
    time.sleep(esperar)


pasos = [("/planta/1/orden", {"orden": "ARRANCAR"}, 0.5),
         ("/planta/1/modo", {"modo": "DZ"}, 0.3),
         ("/planta/1/consigna", {"sp_deg": 45}, 4),
         ("/planta/1/consigna", {"sp_deg": -30}, 4),
         ("/planta/1/modo", {"modo": "LQR"}, 0.3),
         ("/planta/1/consigna", {"sp_deg": 60}, 4),
         ("/planta/1/consigna", {"sp_deg": 10}, 4),
         ("/planta/1/ganancias/dz", {"b0": 50, "b1": -42, "a1": -0.9, "a2": 0.01}, 0.3),
         ("/planta/1/modo", {"modo": "DZ"}, 0.3),
         ("/planta/1/consigna", {"sp_deg": 90}, 5),
         ("/planta/1/consigna", {"sp_deg": 0}, 5)]
for ruta, datos, t in pasos:
    cmd(ruta, datos, t)

k = httpx.get(api + "/kpi/eficiencia-homeostatica?minutos=5", headers=H).json()
print("KPI:", k)
print("alertas activas:", httpx.get(api + "/alertas/activas", headers=H).json()["n"])
