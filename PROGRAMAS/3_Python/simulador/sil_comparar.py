"""Compara el firmware en C (en el lazo con el gemelo) contra el diseno en Python.
Si ambos coinciden, la ecuacion de diferencias y el LQR quedaron bien programados.
"""
import os
import sys
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "control", "fase3"))
import diseno_fase3 as dis  # noqa: E402
from sim_planta import Planta  # noqa: E402

OUT = os.path.join(AQUI, "..", "control", "fase3", "resultados")
res = json.load(open(os.path.join(OUT, "fase3_resultados.json")))
c = dis.coef([res["Dz"][k] for k in ("Kc", "zc", "p1", "p2")])
lq = dis.disenar_lqr()


def correr_fw(modo, sp, T=4.0):
    pl = Planta()
    fw = pl.fw
    fw.regs[14] = 0                    # sin watchdog (no hay maestro)
    fw.regs[8] = 1                     # arrancar
    pl.paso()
    fw.regs[3] = int(round(sp * 100)) & 0xFFFF
    fw.regs[5] = modo
    t, y, u = [], [], []
    for k in range(int(T / dis.TS)):
        t.append(k * dis.TS)
        y.append(pl.cuentas() / dis.CUENTAS_GRADO)
        u.append(pl.u_ap)
        pl.paso()
    return np.array(t), np.array(y), np.array(u)


fig, ax = plt.subplots(1, 2, figsize=(7.4, 2.9))
salida = {}
for i, (modo, nom, ctl) in enumerate(((1, "D(z)", dis.CtrlDz(c)), (2, "LQR", dis.CtrlLQR(lq)))):
    tf, yf, uf = correr_fw(modo, 45.0)
    tp, rp, yp, up, _ = dis.sim_gemelo(ctl, lambda t: 45.0, T=4.0)
    n = min(len(yf), len(yp))
    err = np.max(np.abs(yf[:n] - yp[:n]))
    salida[nom] = dict(theta=float(err), u=float(np.max(np.abs(uf[:n] - up[:n]))))
    ax[i].plot(tp, yp, color=dis.GRIS, lw=3, alpha=.5, label="diseno (Python)")
    ax[i].plot(tf, yf, color=dis.AZUL if modo == 1 else dis.DOR, lw=1.2, label="firmware en C")
    ax[i].set_title(f"{nom}: diferencia maxima {err:.2f}°", fontsize=9)
    ax[i].set_xlabel("t (s)")
    ax[i].set_xlim(0, 2.5)
ax[0].set_ylabel("θ (grados)")
ax[0].legend(fontsize=7.5)
fig.savefig(os.path.join(OUT, "f3_sil.png"))
print(salida)
json.dump(salida, open(os.path.join(OUT, "sil.json"), "w"))
