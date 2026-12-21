"""Prueba de estrés de la red híbrida: un cliente Modbus TCP (como un SCADA) envía
consignas aleatorias a través de la pasarela del middleware mientras éste sigue
sondeando por RTU. Al final resume errores y latencias.

Uso:  python prueba_estres.py [--minutos 5] [--host 127.0.0.1] [--puerto 5020]
"""
import argparse
import random
import statistics
import time

from pymodbus.client import ModbusTcpClient

ap = argparse.ArgumentParser()
ap.add_argument("--minutos", type=float, default=5)
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--puerto", type=int, default=5020)
ap.add_argument("--semilla", type=int, default=2026)
a = ap.parse_args()
random.seed(a.semilla)

cli = ModbusTcpClient(a.host, port=a.puerto, timeout=1)
assert cli.connect(), "no se pudo abrir la pasarela TCP"
fin = time.time() + 60 * a.minutos
n_esc = n_lec = err_esc = err_lec = 0
lat = []
consignas = []
t_sig = 0
while time.time() < fin:
    if time.time() >= t_sig:                       # consigna nueva cada 1.5 a 4 s
        sp = round(random.uniform(-150, 150), 1)
        t0 = time.perf_counter()
        r = cli.write_register(3, int(round(sp * 100)) & 0xFFFF, device_id=1)
        n_esc += 1
        if r.isError():
            err_esc += 1
        else:
            lat.append((time.perf_counter() - t0) * 1000)
            consignas.append(sp)
        t_sig = time.time() + random.uniform(1.5, 4.0)
    t0 = time.perf_counter()
    r = cli.read_holding_registers(0, count=8, device_id=1)
    n_lec += 1
    if r.isError():
        err_lec += 1
    else:
        lat.append((time.perf_counter() - t0) * 1000)
    time.sleep(0.05)
cli.close()
lat.sort()
print(f"escrituras: {n_esc} ({err_esc} con error)  lecturas: {n_lec} ({err_lec} con error)")
print(f"latencia TCP->RTU->TCP: media {statistics.mean(lat):.1f} ms, p95 {lat[int(.95 * len(lat))]:.1f} ms, "
      f"máx {lat[-1]:.1f} ms")
print(f"consignas aplicadas: {len(consignas)} entre {min(consignas)} y {max(consignas)} grados")
