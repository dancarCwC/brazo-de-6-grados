"""
analisis_fase2.py - Fase 2, ETN-902: identificacion, gemelo digital, seleccion de Ts y discretizacion ZOH
Planta: base (eje 1, lazo 101) del brazo XK-LS5B.  Entrada u = frecuencia de pulsos al DM542 (Hz).
Salida: posicion de la base theta (grados) medida con el encoder ZT-101 (x2, 2.625 cuentas/grado).

Uso:   python analisis_fase2.py  ../ensayo  ../resultados
Necesita: numpy, scipy, pandas, matplotlib
Genera en ../resultados: figuras PDF, smith_sundaresan.csv, fit_por_prueba.csv, resultados.json, valores.tex
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import signal
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ENS = Path(sys.argv[1] if len(sys.argv) > 1 else "../ensayo")
RES = Path(sys.argv[2] if len(sys.argv) > 2 else "../resultados"); RES.mkdir(parents=True, exist_ok=True)

# ---------------- modelo adoptado (Laboratorio 4, mediana de los ajustes individuales) ----------------
K, TAU, TD = 0.0527, 0.0072, 0.025        # G1(s) = K e^{-TD s}/(TAU s + 1)   [(grados/s)/Hz]
WN, ZETA = 27.0, 0.29                      # G2(s) = K WN^2/(s^2 + 2 ZETA WN s + WN^2)
TS = 0.020                                 # periodo de muestreo elegido (s)
T0 = 0.200                                 # instante del escalon en cada prueba (s)

C = {"azul": "#257de0", "naranja": "#f47230", "aqua": "#00b894", "amarillo": "#f2a600",
     "magenta": "#ee7fac", "verde": "#008a17", "violeta": "#6a4ce2", "rojo": "#ec4647",
     "gris": "#9a9a9a", "tinta": "#222222", "tinta2": "#666666"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#888888",
                     "axes.labelcolor": C["tinta"], "xtick.color": C["tinta2"], "ytick.color": C["tinta2"],
                     "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
                     "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.6,
                     "legend.frameon": False, "savefig.bbox": "tight"})

d = pd.read_csv(ENS / "todas_las_pruebas.csv")
r = pd.read_csv(ENS / "resumen_pruebas.csv")
limpias = r[r.limpia == "si"].prueba.tolist()


def prueba(p):
    x = d[d.prueba == p]
    return (x.tiempo_s.values, x.entrada_hz.values.astype(float),
            x.posicion_grados.values, x.velocidad_grados_s.values)


DT = 0.0005


def simular(num, den, td, t, u):
    """Respuesta continua a la entrada muestreada u (retenida entre muestras), con retardo td."""
    tf = np.arange(0, t[-1] + DT / 2, DT)
    idx = np.searchsorted(t, tf, side="right") - 1
    uf = np.where(idx >= 0, u[np.clip(idx, 0, None)], 0.0)
    n = int(round(td / DT))
    if n:
        uf = np.concatenate([np.zeros(n), uf[:-n]])
    _, y, _ = signal.lsim((num, den), uf, tf)
    return np.interp(t, tf, y)


def vel50(y, t):
    v = np.full_like(y, np.nan); h = 5
    v[h:-h] = (y[2 * h:] - y[:-2 * h]) / (t[2 * h:] - t[:-2 * h]); return v


def fit(y, yh):
    return 100 * (1 - np.linalg.norm(y - yh) / np.linalg.norm(y - np.mean(y)))


def cruce(t, y, nivel):
    i = np.where(y >= nivel)[0][0]
    return t[i - 1] + (nivel - y[i - 1]) * (t[i] - t[i - 1]) / (y[i] - y[i - 1])


P1 = ([K], [TAU, 1, 0], TD)                                      # posicion, 1er orden + retardo
P2 = ([K * WN**2], [1, 2 * ZETA * WN, WN**2, 0], 0.0)           # posicion, 2do orden

# ============================ 1. Smith y Sundaresan ============================
filas, curvas = [], []
for p in limpias:
    t, u, th, v = prueba(p)
    U = u.max(); m = (t > 0.9) & (t < 1.6); vss = np.nanmean(v[m])
    s = (t >= T0) & (t < 0.9); ts = t[s] - T0; yn = np.nan_to_num(v[s]) / vss
    t28, t63, t353, t853 = [cruce(ts, yn, l) for l in (0.283, 0.632, 0.353, 0.853)]
    filas.append(dict(prueba=p, f_Hz=int(U), v_reg=vss, K=vss / U, t28=t28, t63=t63,
                      tau_smith=1.5 * (t63 - t28), td_smith=t63 - 1.5 * (t63 - t28),
                      t353=t353, t853=t853, tau_sund=0.67 * (t853 - t353),
                      td_sund=1.3 * t353 - 0.29 * t853, Mp=(yn.max() - 1) * 100))
    curvas.append(np.interp(np.arange(0, 0.7, 0.005), ts, yn))
SS = pd.DataFrame(filas); SS.to_csv(RES / "smith_sundaresan.csv", index=False, float_format="%.5f")
ta = np.arange(0, 0.7, 0.005); prom = np.mean(curvas, axis=0)
pt = {k: cruce(ta, prom, l) for k, l in (("t28", .283), ("t63", .632), ("t353", .353), ("t853", .853))}
prom_smith = dict(tau=1.5 * (pt["t63"] - pt["t28"]), td=pt["t63"] - 1.5 * (pt["t63"] - pt["t28"]))
prom_sund = dict(tau=0.67 * (pt["t853"] - pt["t353"]), td=1.3 * pt["t353"] - 0.29 * pt["t853"])
Kmed = SS.K.mean()

# ============================ 2. Gemelo digital: FIT por prueba ============================
modelos = {"G1": P1, "G2": P2,
           "Smith": ([Kmed], [prom_smith["tau"], 1, 0], prom_smith["td"]),
           "Sundaresan": ([Kmed], [prom_sund["tau"], 1, 0], prom_sund["td"])}
fits = []
for p in r.prueba:
    t, u, th, v = prueba(p); fila = dict(prueba=p, f_Hz=int(u.max()), limpia=p in limpias)
    for k, (n, dd, td) in modelos.items():
        yh = simular(n, dd, td, t, u); fila["pos_" + k] = fit(th, yh)
        vh = vel50(yh, t); mm = ~np.isnan(v) & ~np.isnan(vh); fila["vel_" + k] = fit(v[mm], vh[mm])
    fits.append(fila)
F = pd.DataFrame(fits); F.to_csv(RES / "fit_por_prueba.csv", index=False, float_format="%.2f")
FL = F[F.limpia]

# Respuesta promedio de posicion por unidad de entrada (theta/U) de las pruebas limpias, contra el modelo
tt = np.round(np.arange(0.005, 2.2001, 0.005), 3)
TH = np.mean([np.interp(tt, prueba(p)[0], prueba(p)[2]) / prueba(p)[1].max() for p in limpias], axis=0)
uu = np.where((tt > T0 + 1e-9) & (tt <= 1.7 + 1e-9), 1.0, 0.0)
fit_prom = {k: fit(TH, simular(n, dd, td, tt, uu)) for k, (n, dd, td) in modelos.items()}

# ============================ 3. Discretizacion ZOH ============================
sig, wd = ZETA * WN, WN * np.sqrt(1 - ZETA**2)
E, cw, sw = np.exp(-sig * TS), np.cos(wd * TS), np.sin(wd * TS)
G2v_num = [K * (1 - E * (cw + sig / wd * sw)), K * (E**2 + E * (sig / wd * sw - cw))]
G2v_den = [1, -2 * E * cw, E**2]
P2_num, P2_den = signal.cont2discrete(([K * WN**2], [1, 2 * ZETA * WN, WN**2, 0]), TS, "zoh")[:2]
P2_num = np.trim_zeros(P2_num.ravel(), "f")
a = np.exp(-TS / TAU); mm_ = 1 - (TD - TS) / TS; bm = np.exp(-mm_ * TS / TAU); c0 = TS * mm_ - TAU
P1_num = K * np.array([c0 + TAU * bm, -c0 * (1 + a) + TS - 2 * TAU * bm, c0 * a - TS * a + TAU * bm])
P1_den = np.polymul(np.polymul([1, -1], [1, -a]), [1, 0, 0])
G1v_num = K * np.array([1 - bm, bm - a]); G1v_den = np.polymul([1, -a], [1, 0, 0])
chk = signal.cont2discrete(([K * WN**2], [1, 2 * ZETA * WN, WN**2]), TS, "zoh")
err_formula = float(np.max(np.abs(np.trim_zeros(chk[0].ravel(), "f") - G2v_num)))
polos_z = np.roots(G2v_den)

# ============================ 4. Seleccion de Ts ============================
tau_dom = 1 / sig
ts_min, ts_max = tau_dom / 10, tau_dom / 4
tr = (np.pi - np.arccos(ZETA)) / wd
fd = wd / (2 * np.pi)

# ============================ FIGURAS ============================
def guardar(fig, nombre):
    fig.savefig(RES / nombre); plt.close(fig)

# F1: telemetria cruda
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.7))
for p in r.prueba:
    t, u, th, v = prueba(p); ok = p in limpias
    col = {500: C["azul"], 1008: C["naranja"], 1225: C["aqua"]}[int(u.max())] if ok else "#d0d0d0"
    ax[0].plot(t, th, color=col, lw=1.2 if ok else 0.8, zorder=3 if ok else 1)
    if p == limpias[0]:
        ax[1].step(t, u, where="post", color=C["tinta2"], lw=1.2)
ax[0].set(xlabel="Tiempo (s)", ylabel="Posición de la base (°)", title="Respuesta medida, 29 pruebas")
for f_, col in ((500, C["azul"]), (1008, C["naranja"]), (1225, C["aqua"])):
    ax[0].plot([], [], color=col, label=f"{f_} Hz (limpia)")
ax[0].plot([], [], color="#d0d0d0", label="descartada")
ax[0].legend(loc="upper left", fontsize=7.5)
ax[1].set(xlabel="Tiempo (s)", ylabel="Entrada u (Hz)", title="Entrada escalón (prueba 9, 500 Hz)", ylim=(-30, 560))
guardar(fig, "f1_telemetria_cruda.pdf")

# F2: Smith y Sundaresan sobre la velocidad normalizada promedio
fig, ax = plt.subplots(figsize=(7.2, 3.0))
for cv in curvas:
    ax.plot(ta * 1000, cv, color="#cfcfcf", lw=0.8)
ax.plot(ta * 1000, prom, color=C["tinta"], lw=2, label="promedio de 10 pruebas limpias")
ax.plot([], [], "o", color=C["azul"], label="t$_{28}$, t$_{63}$ (Smith)")
ax.plot([], [], "o", color=C["naranja"], label="t$_{35,3}$, t$_{85,3}$ (Sundaresan)")
for k, col in (("t28", C["azul"]), ("t63", C["azul"]), ("t353", C["naranja"]), ("t853", C["naranja"])):
    lev = {"t28": .283, "t63": .632, "t353": .353, "t853": .853}[k]
    ax.plot([pt[k] * 1000], [lev], "o", ms=6, color=col, mec="white", mew=1.5, zorder=5)
    ax.axvline(pt[k] * 1000, ymax=lev / 1.85, color=col, lw=0.6, ls=":")
for nombre, pr, col in (("Smith", prom_smith, C["azul"]), ("Sundaresan", prom_sund, C["naranja"])):
    y = np.where(ta >= pr["td"], 1 - np.exp(-(ta - pr["td"]) / pr["tau"]), 0.0)
    ax.plot(ta * 1000, y, "--", color=col, lw=1.6, label=f"{nombre}: τ = {pr['tau']*1000:.1f} ms, t$_d$ = {pr['td']*1000:.1f} ms")
# tiempo muerto: tramo en que cada modelo todavia no responde
for nombre, pr, col, yy in (("Smith", prom_smith, C["azul"], 1.55), ("Sundaresan", prom_sund, C["naranja"], 1.40)):
    ax.axvspan(0, pr["td"] * 1000, ymax=1.0, color=col, alpha=0.07, lw=0)
    ax.annotate("", xy=(pr["td"] * 1000, yy), xytext=(0, yy),
                arrowprops=dict(arrowstyle="<->", color=col, lw=1.2, shrinkA=0, shrinkB=0))
    ax.text(pr["td"] * 1000 + 3, yy, f"t$_d$ {nombre} = {pr['td']*1000:.1f} ms", color=col, fontsize=7.5, va="center")
ax.text(2, 1.70, "tiempo muerto", color=C["tinta"], fontsize=8, fontweight="bold", va="center")
ax.axhline(1, color="#bbbbbb", lw=0.8)
ax.set(xlabel="Tiempo desde el escalón (ms)", ylabel="ω / ω$_{reg}$", xlim=(0, 400), ylim=(-0.05, 1.8))
ax.legend(loc="upper right", fontsize=7.5)
guardar(fig, "f2_smith_sundaresan.pdf")

# F3: modelos contra la velocidad promedio
fig, ax = plt.subplots(figsize=(7.2, 2.9))
ax.plot(ta * 1000, prom, color=C["tinta"], lw=2, label="medido (promedio)")
tf = np.arange(0, 0.7, 0.0005)
_, y1 = signal.step(([1], [TAU, 1]), T=tf); y1 = np.interp(tf - TD, tf, y1, left=0)
_, y2 = signal.step(([WN**2], [1, 2 * ZETA * WN, WN**2]), T=tf)
# el promedio medido incluye la ventana centrada de 50 ms: se aplica la misma al modelo para compararlos
def ventana(y):
    h = int(0.025 / 0.0005); return np.array([y[max(0, i - h):i + h + 1].mean() for i in range(len(y))])
ax.plot(tf * 1000, ventana(y1), color=C["azul"], label="G1 (1.er orden + retardo)")
ax.plot(tf * 1000, ventana(y2), color=C["naranja"], label="G2 (2.º orden)")
ax.plot(tf * 1000, y2, ":", color=C["naranja"], lw=1.2, label="G2 sin ventana de 50 ms")
ax.axhline(1, color="#bbbbbb", lw=0.8)
ax.set(xlabel="Tiempo desde el escalón (ms)", ylabel="ω / ω$_{reg}$", xlim=(0, 600), ylim=(-0.05, 1.5))
ax.legend(loc="lower right", fontsize=7.5)
guardar(fig, "f3_modelos_velocidad.pdf")

# F4: gemelo digital contra tres pruebas reales
sel = [19, 25, 27]
fig, ax = plt.subplots(2, 3, figsize=(7.4, 3.9), sharex=True, gridspec_kw=dict(height_ratios=[2.2, 1]))
for j, p in enumerate(sel):
    t, u, th, v = prueba(p)
    y2h = simular(*P2, t, u); y1h = simular(*P1, t, u)
    ax[0, j].plot(t, th, color=C["tinta"], lw=2, label="medido")
    ax[0, j].plot(t, y2h, color=C["naranja"], lw=1.4, label="gemelo G2")
    ax[0, j].plot(t, y1h, "--", color=C["azul"], lw=1.2, label="gemelo G1")
    ax[0, j].set_title(f"Prueba {p} · {int(u.max())} Hz", fontsize=8.5)
    ax[1, j].plot(t, th - y2h, color=C["naranja"], lw=1.2)
    ax[1, j].axhline(0, color="#bbbbbb", lw=0.8)
    ax[1, j].set_xlabel("Tiempo (s)")
    ax[0, j].text(0.04, 0.9, f"FIT G2 = {fit(th, y2h):.1f} %", transform=ax[0, j].transAxes, fontsize=7.5, color=C["tinta2"])
ax[0, 0].set_ylabel("θ (°)"); ax[1, 0].set_ylabel("error (°)")
ax[0, 0].legend(loc="lower right", fontsize=7)
guardar(fig, "f4_gemelo_vs_real.pdf")

# F5: FIT por prueba limpia
fig, ax = plt.subplots(figsize=(7.2, 2.6))
x = np.arange(len(FL)); w = 0.38
ax.bar(x - w / 2 - 0.01, FL.pos_G1, w, color=C["azul"], label="G1", zorder=3)
ax.bar(x + w / 2 + 0.01, FL.pos_G2, w, color=C["naranja"], label="G2", zorder=3)
ax.axhline(95, color=C["rojo"], lw=1, ls="--"); ax.text(len(FL) - 0.5, 95.3, "95 %", color=C["rojo"], fontsize=7.5, ha="right")
ax.set_xticks(x, [f"{p}\n{f} Hz" for p, f in zip(FL.prueba, FL.f_Hz)], fontsize=7)
ax.set(ylim=(85, 100.5), ylabel="FIT de posición (%)")
ax.legend(loc="lower left", ncol=2, fontsize=7.5)
guardar(fig, "f5_fit_por_prueba.pdf")

# F6: seleccion de Ts: respuesta al escalon de G2 con envolvente y muestras cada 20 ms
fig, ax = plt.subplots(figsize=(7.2, 2.8))
tf = np.arange(0, 0.6, 0.0005); _, y = signal.step(([WN**2], [1, 2 * ZETA * WN, WN**2]), T=tf)
ax.plot(tf * 1000, y, color=C["naranja"], lw=1.6, label="G2 normalizada (continua)")
ax.plot(tf * 1000, 1 + np.exp(-sig * tf), color=C["gris"], lw=0.9, ls=":", label=f"envolvente e$^{{-t/τ}}$, τ = {tau_dom*1000:.0f} ms")
ax.plot(tf * 1000, 1 - np.exp(-sig * tf), color=C["gris"], lw=0.9, ls=":")
k = np.arange(0, 0.6, TS); ax.plot(k * 1000, np.interp(k, tf, y), "o", ms=4.5, color=C["azul"], mec="white", mew=1, label="muestras con Ts = 20 ms")
ax.axvspan(ts_min * 1000, ts_max * 1000, color=C["azul"], alpha=0.08)
ax.text(ts_max * 1000 + 4, 0.08, f"τ/10 ≤ Ts ≤ τ/4\n{ts_min*1000:.1f} – {ts_max*1000:.1f} ms", fontsize=7.5, color=C["tinta2"])
ax.set(xlabel="Tiempo (ms)", ylabel="ω / ω$_{reg}$", xlim=(0, 600))
ax.legend(loc="lower right", fontsize=7.5)
guardar(fig, "f6_seleccion_ts.pdf")

# F7: continuo contra discreto (posicion, rampa de 1225 Hz)
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.7))
tf = np.arange(0, 0.6, 0.0005)
_, yc = signal.step(([K * WN**2], [1, 2 * ZETA * WN, WN**2]), T=tf)
kk = np.arange(30) * TS; _, yd = signal.dlsim((np.r_[0, G2v_num], G2v_den, TS), np.ones(30))
ax[0].plot(tf * 1000, yc, color=C["naranja"], label="G2(s)")
ax[0].step(kk * 1000, np.ravel(yd), where="post", color=C["azul"], label="G2(z), ZOH, Ts = 20 ms")
ax[0].set(xlabel="Tiempo (ms)", ylabel="ω por Hz ((°/s)/Hz)", title="Velocidad")
ax[0].legend(fontsize=7.5, loc="lower right")
t, u, th, v = prueba(27)
ycp = simular(*P2, t, u)
kk = np.arange(111) * TS; uk = np.interp(kk, t, u)
_, ydp = signal.dlsim((P2_num, P2_den.ravel(), TS), uk)
ax[1].plot(t, th, color=C["tinta"], lw=2, label="medido, prueba 27")
ax[1].plot(t, ycp, color=C["naranja"], lw=1.3, label="P2(s)")
ax[1].plot(kk, np.ravel(ydp), "o", ms=2.5, color=C["azul"], label="P2(z), Ts = 20 ms")
ax[1].set(xlabel="Tiempo (s)", ylabel="θ (°)", title="Posición")
ax[1].legend(fontsize=7.5, loc="upper left")
guardar(fig, "f7_continuo_vs_discreto.pdf")

# F8: linealidad: K por frecuencia
fig, ax = plt.subplots(figsize=(3.6, 2.6))
for f_, col in ((500, C["azul"]), (1008, C["naranja"]), (1225, C["aqua"])):
    q = SS[SS.f_Hz == f_]; ax.plot(q.f_Hz, q.K, "o", color=col, ms=6, mec="white", mew=1.2)
ax.axhline(K, color=C["tinta2"], lw=1, ls="--"); ax.text(520, K + 0.0006, f"K = {K}", fontsize=7.5, color=C["tinta2"])
ax.set(xlabel="Frecuencia del escalón (Hz)", ylabel="K ((°/s)/Hz)", ylim=(0.049, 0.057), xlim=(400, 1300))
guardar(fig, "f8_linealidad.pdf")

# ============================ RESULTADOS ============================
out = dict(
    modelo=dict(K=K, tau=TAU, td=TD, wn=WN, zeta=ZETA, sigma=sig, wd=wd,
                Mp_teorico=100 * np.exp(-np.pi * ZETA / np.sqrt(1 - ZETA**2))),
    smith_sundaresan=dict(promedio_curva=dict(**{k: v for k, v in pt.items()}, smith=prom_smith, sundaresan=prom_sund),
                          K_medio=Kmed, K_std=SS.K.std(), Mp_medio=SS.Mp.mean(),
                          tau_smith_med=SS.tau_smith.median(), td_smith_med=SS.td_smith.median(),
                          tau_sund_med=SS.tau_sund.median(), td_sund_med=SS.td_sund.median()),
    fit=dict(limpias_media={c: FL[c].mean() for c in F.columns if c.startswith(("pos_", "vel_"))},
             limpias_min={c: FL[c].min() for c in F.columns if c.startswith(("pos_", "vel_"))},
             respuesta_promedio=fit_prom),
    ts=dict(Ts=TS, tau_dom=tau_dom, ts_min=ts_min, ts_max=ts_max, tr=tr, fd=fd, ws_sobre_wd=2 * np.pi / TS / wd,
            muestras_por_tr=tr / TS),
    discreto=dict(G2v_num=G2v_num, G2v_den=G2v_den, P2_num=list(P2_num), P2_den=list(P2_den.ravel()),
                  P1_num=list(P1_num), P1_den=list(P1_den), G1v_num=list(G1v_num), G1v_den=list(G1v_den),
                  a=a, m=mm_, bm=bm, E=E, polos_z=[str(np.round(z_, 4)) for z_ in polos_z],
                  modulo_polos=float(abs(polos_z[0])), err_formula_vs_c2d=err_formula),
)
(RES / "resultados.json").write_text(json.dumps(out, indent=2, default=float), encoding="utf-8")
print(json.dumps(out, indent=1, default=float))
