#!/usr/bin/env python3
"""Tareas 17 y 18 (Lab 5) con el modelo confirmado en el ensayo independiente del 8/12/2026.

    G(s) = K wn^2 e^{-td s} / (s^2 + 2 zeta wn s + wn^2),   P(s) = G(s)/s
    K = 0.0536 (deg/s)/Hz, wn = 27 rad/s, zeta = 0.29, td = 74 ms,  Ts = 15 ms

Uso:  python3 discretizacion_ts15.py ../resultados
Escribe discretizacion_ts15.json y las figuras f6_seleccion_ts.pdf y f7_continuo_vs_discreto.pdf.
"""
import json, sys
from pathlib import Path
import numpy as np
from scipy import signal, linalg
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "../resultados"); OUT.mkdir(exist_ok=True)
K, WN, ZETA, TD, TS = 0.0536, 27.0, 0.29, 0.074, 0.015
SIG = ZETA * WN; WD = WN * np.sqrt(1 - ZETA**2); TAU = 1 / SIG
b0 = K * WN**2

# ---------------- tarea 17: forma cerrada ----------------
E = np.exp(-SIG * TS); c = np.cos(WD * TS); sn = np.sin(WD * TS); r = SIG / WD
a1, a2 = -2 * E * c, E**2
b1, b2 = 1 - E * (c + r * sn), E**2 + E * (r * sn - c)
num = K * np.array([b1, b2]); den = np.array([1, a1, a2])
d = int(round(TD / TS))
Gd = signal.cont2discrete(([b0], [1, 2 * SIG, WN**2]), TS, "zoh")
err = float(np.max(np.abs(np.r_[np.ravel(Gd[0])[1:] - num, Gd[1] - den])))
polos = np.roots(den); cero = -b2 / b1

# posicion en variables de fase x = [theta, omega, domega]
A = np.array([[0, 1, 0], [0, 0, 1], [0, -WN**2, -2 * SIG]]); B = np.array([[0], [0], [b0]]); C = np.array([[1, 0, 0]])
M = linalg.expm(np.block([[A, B], [np.zeros((1, 4))]]) * TS); Phi, Gam = M[:3, :3], M[:3, 3:]
denP = np.real(np.poly(Phi)); numP = np.real(np.poly(Phi - Gam @ C)) - denP; numP = numP[1:]

Mc = np.hstack([B, A @ B, A @ A @ B]); Mo = np.vstack([C, C @ A, C @ A @ A])
Mcd = np.hstack([Gam, Phi @ Gam, Phi @ Phi @ Gam]); Mod = np.vstack([C, C @ Phi, C @ Phi @ Phi])
# forma fisica del Lab 4: x = [theta, omega, theta_c]
Af = np.array([[0, 1, 0], [-WN**2, -2 * SIG, WN**2], [0, 0, 0]]); Bf = np.array([[0], [0], [K]])
Mcf = np.hstack([Bf, Af @ Bf, Af @ Af @ Bf]); Mof = np.vstack([C, C @ Af, C @ Af @ Af])
Cv = np.array([[0, 1, 0]]); Mov = np.vstack([Cv, Cv @ Af, Cv @ Af @ Af])

# ---------------- tarea 18: candidatos ----------------
cand = []
for ts in (0.005, 0.010, 0.015, 0.020, 0.030, 0.050):
    dd = int(round(TD / ts))
    cand.append(dict(Ts_ms=ts * 1000, ws_wn=2 * np.pi / ts / WN, muestras_osc=2 * np.pi / WD / ts,
                     modulo_polo=np.exp(-SIG * ts), d=dd, err_td_ms=abs(TD - dd * ts) * 1000,
                     en_rango=bool(TAU / 10 <= ts <= TAU / 4)))

res = dict(K=K, wn=WN, zeta=ZETA, td=TD, Ts=TS, sigma=SIG, wd=WD, tau=TAU, Td=2 * np.pi / WD,
           E=E, c=c, sn=sn, sig_wd=r, a1=a1, a2=a2, b1=b1, b2=b2, num=num.tolist(), den=den.tolist(),
           d=d, err_c2d=err, polos=[str(np.round(p, 4)) for p in polos], modulo=abs(polos[0]),
           angulo=float(np.angle(polos[0])), cero=cero, G1=float(num.sum() / den.sum()),
           Phi=Phi.tolist(), Gamma=Gam.ravel().tolist(), numP=numP.tolist(), denP=denP.tolist(),
           rank_Mc=int(np.linalg.matrix_rank(Mc)), rank_Mo=int(np.linalg.matrix_rank(Mo)),
           rank_Mcd=int(np.linalg.matrix_rank(Mcd)), rank_Mod=int(np.linalg.matrix_rank(Mod)),
           det_Mc=float(np.linalg.det(Mc)), det_Mo=float(np.linalg.det(Mo)), cond_Mc=float(np.linalg.cond(Mc)),
           Mc=Mc.tolist(), Mo=Mo.tolist(),
           rank_Mcf=int(np.linalg.matrix_rank(Mcf)), det_Mcf=float(np.linalg.det(Mcf)), Mcf=Mcf.tolist(),
           rank_Mof=int(np.linalg.matrix_rank(Mof)), rank_Mov=int(np.linalg.matrix_rank(Mov)),
           candidatos=cand, ts_min=TAU / 10, ts_max=TAU / 4)
json.dump(res, open(OUT / "discretizacion_ts15.json", "w"), indent=2, default=float)

# ---------------- figuras ----------------
COL = {"azul": "#257de0", "naranja": "#f47230", "gris": "#9a9a9a", "tinta": "#222222", "tinta2": "#666666"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#888888",
                     "axes.labelcolor": COL["tinta"], "xtick.color": COL["tinta2"], "ytick.color": COL["tinta2"],
                     "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
                     "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.6,
                     "legend.frameon": False, "savefig.bbox": "tight"})

tf = np.arange(0, 0.6, 0.0002)
_, y = signal.step(([WN**2], [1, 2 * SIG, WN**2]), T=tf)
fig, ax = plt.subplots(figsize=(7.2, 2.8))
ax.axvspan(TAU / 10 * 1000, TAU / 4 * 1000, color=COL["azul"], alpha=0.08)
ax.plot(tf * 1000, y, color=COL["naranja"], label="velocidad normalizada (continua, sin retardo)")
ax.plot(tf * 1000, 1 + np.exp(-SIG * tf), color=COL["gris"], lw=0.9, ls=":", label=f"envolvente e$^{{-t/τ}}$, τ = {TAU*1000:.1f} ms")
ax.plot(tf * 1000, 1 - np.exp(-SIG * tf), color=COL["gris"], lw=0.9, ls=":")
k = np.arange(0, 0.6, TS)
ax.plot(k * 1000, np.interp(k, tf, y), "o", ms=4, color=COL["azul"], mec="white", mew=0.8, label="muestras con Ts = 15 ms")
ax.text(TAU / 4 * 1000 + 4, 0.06, f"τ/10 ≤ Ts ≤ τ/4\n{TAU/10*1000:.1f} – {TAU/4*1000:.1f} ms", fontsize=7.5, color=COL["tinta2"])
ax.set(xlabel="Tiempo (ms)", ylabel="ω / ω$_{reg}$", xlim=(0, 600))
ax.legend(loc="lower right", fontsize=7.5)
fig.savefig(OUT / "f6_seleccion_ts.pdf"); plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.7))
_, yc = signal.step(([b0], [1, 2 * SIG, WN**2]), T=tf)
n = 40; kk = np.arange(n) * TS
_, yd = signal.dlsim((np.r_[0, num], den, TS), np.ones(n))
ax[0].plot(tf * 1000, yc, color=COL["naranja"], label="G$_0$(s)")
ax[0].plot(kk * 1000, np.ravel(yd), "o", ms=3.2, color=COL["azul"], label="G$_0$(z), ZOH")
ax[0].set(xlabel="Tiempo (ms)", ylabel="(°/s) por Hz", title="Velocidad, escalón unitario", xlim=(0, 600))
ax[0].legend(fontsize=7.5, loc="lower right")
# posicion: escalon de 500 Hz aplicado en t = 0.2 s, con retardo de 5 muestras
tt = np.arange(0, 2.2, 0.0005); uu = np.where((tt >= 0.21) & (tt < 1.71), 500.0, 0.0)
_, yp, _ = signal.lsim(([b0], [1, 2 * SIG, WN**2, 0]), np.interp(tt - TD, tt, uu, left=0), tt)
kk = np.arange(0, 2.2, TS); uk = np.where((kk >= 0.21 - 1e-9) & (kk < 1.71 - 1e-9), 500.0, 0.0)
ukd = np.r_[np.zeros(d), uk[:-d]]
_, ypd = signal.dlsim((np.r_[0, numP], denP, TS), ukd)
ax[1].plot(tt, yp, color=COL["naranja"], label="P(s) con e$^{-0.074s}$")
ax[1].plot(kk, np.ravel(ypd), "o", ms=2.2, color=COL["azul"], label="P(z)·z$^{-5}$, Ts = 15 ms")
ax[1].set(xlabel="Tiempo (s)", ylabel="θ (°)", title="Posición, escalón de 500 Hz")
ax[1].legend(fontsize=7.5, loc="upper left")
fig.tight_layout(); fig.savefig(OUT / "f7_continuo_vs_discreto.pdf"); plt.close(fig)

print(json.dumps({k: res[k] for k in ("E", "a1", "a2", "b1", "b2", "num", "d", "err_c2d", "polos", "modulo", "cero",
                                      "G1", "numP", "denP", "det_Mc", "det_Mcf", "rank_Mcd", "rank_Mod", "rank_Mov")},
                 indent=1, default=float))
print("Phi", np.round(Phi, 6).tolist()); print("Gamma", Gam.ravel())
for cnd in cand: print(cnd)
print("max diff discrete vs continuous at samples (pos):", float(np.max(np.abs(np.ravel(ypd) - np.interp(kk, tt, yp)))))
