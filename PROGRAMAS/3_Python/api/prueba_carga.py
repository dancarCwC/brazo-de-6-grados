"""Carga concurrente sobre la API: N clientes leen telemetría a la vez (como varios tableros).
Uso: B6G_USUARIO=... B6G_CLAVE=... python prueba_carga.py [--clientes 20] [--peticiones 50]
"""
import argparse, os, statistics, time
from concurrent.futures import ThreadPoolExecutor
import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--api", default="http://localhost:8000")
ap.add_argument("--clientes", type=int, default=20)
ap.add_argument("--peticiones", type=int, default=50)
a = ap.parse_args()
tok = httpx.post(a.api + "/api/v1/auth/token", data={"username": os.environ["B6G_USUARIO"],
                 "password": os.environ["B6G_CLAVE"]}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}

def cliente(_):
    lat, err = [], 0
    with httpx.Client(base_url=a.api, headers=H, timeout=10) as c:
        for _ in range(a.peticiones):
            t0 = time.perf_counter()
            r = c.get("/api/v1/telemetria/planta/1", params={"segundos": 60})
            lat.append((time.perf_counter() - t0) * 1000)
            err += r.status_code != 200
    return lat, err

t0 = time.perf_counter()
with ThreadPoolExecutor(a.clientes) as ex:
    res = list(ex.map(cliente, range(a.clientes)))
T = time.perf_counter() - t0
lat = sorted(x for l, _ in res for x in l)
print(f"{len(lat)} peticiones de {a.clientes} clientes en {T:.1f} s ({len(lat)/T:.0f} pet/s), "
      f"errores {sum(e for _, e in res)}; latencia media {statistics.mean(lat):.0f} ms, "
      f"p95 {lat[int(.95*len(lat))]:.0f} ms, máx {lat[-1]:.0f} ms")
