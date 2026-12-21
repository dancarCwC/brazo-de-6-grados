"""Gemelo digital de la base con el firmware real en el lazo (software-in-the-loop).

El firmware portable (app.c, control.c, seguridad.c, modbus.c) corre compilado para la
PC; la planta es el gemelo no lineal de la Fase II (saturacion, cuantizacion del encoder,
retardo del rele). El simulador atiende Modbus igual que la tarjeta:

  python sim_planta.py --pty               # puerto serie virtual (Linux), imprime /dev/pts/N
  python sim_planta.py --tcp 5020          # Modbus TCP en el puerto 5020 (Windows o Linux)

Opciones: --tiempo-real 1.0 (factor de velocidad), --ruido-crc 0.01 (fraccion de tramas
corrompidas para probar las estadisticas), --slip 30:4 (a los 30 s se pierden 4 grados).
"""
import argparse
import os
import random
import select
import socket
import sys
import threading
import time

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "control", "fase3"))
from modelo import Gemelo, TS, CUENTAS_GRADO  # noqa: E402
from firmware_py import Firmware  # noqa: E402


class Planta:
    def __init__(self, slip=None, td=0.074):
        self.fw = Firmware()
        self.g = Gemelo(td_rele=td)
        self.u_ap = 0.0
        self.hab = 0
        self.lock = threading.Lock()
        self.t = 0.0
        self.slip = slip
        self.paro = 0

    def cuentas(self):
        return int(np.floor(self.g.x[0] * CUENTAS_GRADO + 0.5))

    def paso(self):
        with self.lock:
            if self.slip and abs(self.t - self.slip[0]) < TS / 2:
                self.g.perder_pasos(self.slip[1])
            # instante k: se aplica el u calculado en k-1 y se congela la medicion
            u_apl = self.u_ap if self.hab else 0.0
            c = self.cuentas()
            p = int(round(self.g.pulsos))
            u, self.hab = self.fw.muestra(c, p, paro=self.paro)
            self.g.paso(u_apl)
            self.u_ap = u
            self.t += TS

    def trama(self, q: bytes) -> bytes:
        with self.lock:
            return self.fw.procesar(q)


def bucle_planta(pl, factor):
    t0 = time.perf_counter()
    k = 0
    while True:
        pl.paso()
        k += 1
        if factor > 0:
            dorm = t0 + k * TS / factor - time.perf_counter()
            if dorm > 0:
                time.sleep(dorm)


def servir_pty(pl, ruido):
    import tty
    maestro, esclavo = os.openpty()
    tty.setraw(maestro)
    tty.setraw(esclavo)
    ruta = os.ttyname(esclavo)
    print(f"Modbus RTU en {ruta}  (esclavo 1, 115200 8N1)", flush=True)
    with open(os.path.join(AQUI, "puerto_sim.txt"), "w") as f:
        f.write(ruta)
    buf = b""
    while True:
        r, _, _ = select.select([maestro], [], [], 0.002)
        if r:
            buf += os.read(maestro, 256)
            continue
        if buf:                                   # silencio > t3.5: trama completa
            q, buf = buf, b""
            if ruido and random.random() < ruido:          # peticion danada en la linea
                q = q[:-1] + bytes([q[-1] ^ 0x5A])
            resp = pl.trama(q)
            if resp and ruido and random.random() < ruido: # respuesta danada en la linea
                resp = resp[:-1] + bytes([resp[-1] ^ 0x5A])
            if resp:
                os.write(maestro, resp)


def servir_tcp(pl, puerto):
    """Modbus TCP: MBAP (7 bytes) + PDU. Se traduce a RTU para el firmware."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", puerto))
    srv.listen(5)
    print(f"Modbus TCP en el puerto {puerto} (unidad 1)", flush=True)

    def cliente(c):
        with c:
            while True:
                cab = c.recv(7)
                if len(cab) < 7:
                    return
                tid, pid, ln, uid = cab[:2], cab[2:4], int.from_bytes(cab[4:6], "big"), cab[6]
                pdu = c.recv(ln - 1)
                rtu = bytes([uid]) + pdu
                crc = pl.fw.crc(rtu)
                resp = pl.trama(rtu + bytes([crc & 0xFF, crc >> 8]))
                if not resp:
                    continue
                pdu_r = resp[1:-2]
                c.sendall(tid + pid + (len(pdu_r) + 1).to_bytes(2, "big") + bytes([uid]) + pdu_r)

    while True:
        c, _ = srv.accept()
        threading.Thread(target=cliente, args=(c,), daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pty", action="store_true")
    ap.add_argument("--tcp", type=int)
    ap.add_argument("--tiempo-real", type=float, default=1.0)
    ap.add_argument("--ruido-crc", type=float, default=0.0)
    ap.add_argument("--slip", default=None)
    a = ap.parse_args()
    slip = tuple(map(float, a.slip.split(":"))) if a.slip else None
    pl = Planta(slip=slip)
    threading.Thread(target=bucle_planta, args=(pl, a.tiempo_real), daemon=True).start()
    if a.tcp:
        servir_tcp(pl, a.tcp)
    else:
        servir_pty(pl, a.ruido_crc)


if __name__ == "__main__":
    main()
