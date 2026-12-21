"""Fase III - ETN-902: diseno de D(z) y LQR para la posicion de la base.

Genera coeficientes, margenes, simulaciones en el gemelo y figuras en ../resultados.
Uso:  python diseno_fase3.py
"""
import json
import sys
import os
import numpy as np
from scipy.optimize import minimize
from scipy.linalg import solve_discrete_are
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from modelo import (TS, K, PHI, GAM, C, PHI_A, GAM_A, C_A, U_MAX, BANDA_MUERTA,
                    CUENTAS_GRADO, TD_RELE, Gemelo)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultados")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": .3,
                     "figure.dpi": 140, "savefig.bbox": "tight"})
AZUL, DOR, GRIS, ROJO = "#0B3C7D", "#D9A21B", "#6b7280", "#B42318"
ND = int(round(TD_RELE / TS))   # retardo del rele en muestras (5)


# ----------------------------------------------------------------------------
# Respuesta en frecuencia de la planta discreta P(z) = C (zI - PHI)^-1 GAM
# ----------------------------------------------------------------------------
def P_z(z):
    return (C @ np.linalg.solve(z * np.eye(3) - PHI, GAM)).item()


def D_z(z, c):
    b0, b1, a1, a2 = c
    zi = 1 / z
    return (b0 + b1 * zi) / (1 + a1 * zi + a2 * zi ** 2)


W = np.logspace(-1, np.log10(np.pi / TS * 0.999), 3000)
Z = np.exp(1j * W * TS)


def margenes(c, retardo_extra=0):
    L = np.array([D_z(z, c) * P_z(z) * z ** (-1 - retardo_extra) for z in Z])
    mag, fase = np.abs(L), np.unwrap(np.angle(L))
    i = np.where(np.diff(np.sign(mag - 1)))[0]
    wc = W[i[0]] if len(i) else np.nan
    pm = 180 + np.degrees(fase[i[0]]) if len(i) else np.nan
    j = np.where(np.diff(np.sign(fase + np.pi)))[0]
    gm = -20 * np.log10(mag[j[0]]) if len(j) else np.inf
    wg = W[j[0]] if len(j) else np.nan
    return dict(wc=wc, pm=pm, gm=gm, wg=wg, L=L)


def coef(p):
    Kc, zc, p1, p2 = p
    return np.array([Kc, -Kc * zc, -(p1 + p2), p1 * p2])


# simulacion lineal rapida (para el ajuste) con retardo de calculo
def sim_lineal(c, r=10.0, N=200, retardo_extra=0):
    b0, b1, a1, a2 = c
    x = np.zeros(3)
    e1 = u1 = u2 = 0.0
    cola = [0.0] * (1 + retardo_extra)
    y = np.zeros(N)
    us = np.zeros(N)
    for k in range(N):
        y[k] = x[0]
        e = r - y[k]
        u = -a1 * u1 - a2 * u2 + b0 * e + b1 * e1
        e1, u2, u1 = e, u1, u
        cola.append(u)
        x = PHI @ x + (GAM * cola.pop(0)).ravel()
        us[k] = u
    return y, us


def costo(p):
    if not (0 < p[1] < 0.99 and 0 <= p[2] < 0.97 and 0 <= p[3] < 0.97 and p[0] > 0):
        return 1e9
    c = coef(p)
    y, u = sim_lineal(c)
    t = np.arange(len(y)) * TS
    J = np.sum(t * np.abs(10 - y)) * TS
    mp = max(0, y.max() - 10) / 10 * 100
    m = margenes(c, ND)
    pen = 0
    if not np.isfinite(m["pm"]) or m["pm"] < 45:
        pen += 50 * (45 - np.nan_to_num(m["pm"], nan=0))
    if m["gm"] < 8:
        pen += 50 * (8 - m["gm"])
    if mp > 2:
        pen += 20 * (mp - 2)
    if np.max(np.abs(u)) > U_MAX:
        pen += 0.05 * (np.max(np.abs(u)) - U_MAX)
    return J + pen


def disenar_Dz():
    mejor = None
    for Kc0 in (40, 70, 100):
        for zc0 in (0.6, 0.8):
            for p10 in (0.3, 0.6):
                r = minimize(costo, [Kc0, zc0, p10, 0.1], method="Nelder-Mead",
                             options=dict(maxiter=1500, xatol=1e-4, fatol=1e-5))
                if mejor is None or r.fun < mejor.fun:
                    mejor = r
    return mejor.x


# ----------------------------------------------------------------------------
# LQR sobre el sistema aumentado (retardo de calculo) y observador
# ----------------------------------------------------------------------------
def dlqr(A, B, Q, R):
    P = solve_discrete_are(A, B, Q, R)
    Kg = np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A)
    return Kg, P


def disenar_lqr(q_theta=1.0, q_w=1 / 30 ** 2, q_c=0.2, r_u=1 / 900 ** 2):
    Q = np.diag([q_theta, q_w, q_c, 0.0])
    R = np.array([[r_u]])
    Kg, _ = dlqr(PHI_A, GAM_A, Q, R)
    Acl = PHI_A - GAM_A @ Kg
    # Kr para seguimiento sin error: y_ss = C_A (I - Acl)^-1 GAM_A Kr r = r
    Kr = 1.0 / (C_A @ np.linalg.solve(np.eye(4) - Acl, GAM_A)).item()
    # Observador de estado estacionario (Kalman): ruido de cuantizacion del encoder
    Rv = np.array([[(1 / CUENTAS_GRADO) ** 2 / 12]])
    Qw = np.diag([1e-4, 4.0, 1e-3, 1e-6])
    Pk = solve_discrete_are(PHI_A.T, C_A.T, Qw, Rv)
    Lp = Pk @ C_A.T @ np.linalg.inv(C_A @ Pk @ C_A.T + Rv)   # ganancia (estimador actual)
    return dict(K=Kg.ravel(), Kr=Kr, L=Lp.ravel(), polos=np.linalg.eigvals(Acl),
                polos_obs=np.linalg.eigvals(PHI_A - PHI_A @ Lp @ C_A), Q=np.diag(Q), R=r_u)


# ----------------------------------------------------------------------------
# Controladores tal como se ejecutan en el PIC (misma logica que control.c)
# ----------------------------------------------------------------------------
class CtrlDz:
    def __init__(self, c):
        self.b0, self.b1, self.a1, self.a2 = c
        self.reset()

    def reset(self):
        self.e1 = self.u1 = self.u2 = 0.0

    def __call__(self, r, y):
        e = r - y
        if abs(e) < BANDA_MUERTA:
            self.reset()
            return 0.0
        u = -self.a1 * self.u1 - self.a2 * self.u2 + self.b0 * e + self.b1 * self.e1
        u = float(np.clip(u, -U_MAX, U_MAX))     # anti-windup: memoria saturada
        self.e1, self.u2, self.u1 = e, self.u1, u
        return u


class CtrlLQR:
    def __init__(self, d, y0=0.0):
        self.K, self.Kr, self.L = d["K"], d["Kr"], d["L"]
        self.xh = np.array([y0, 0, y0, 0.0])

    def __call__(self, r, y):
        self.xh = self.xh + self.L * (y - self.xh[0])        # correccion
        if abs(r - y) < BANDA_MUERTA and abs(self.xh[1]) < 2.0:
            u = 0.0
        else:
            u = float(np.clip(-self.K @ self.xh + self.Kr * r, -U_MAX, U_MAX))
        self.xh = PHI_A @ self.xh + GAM_A.ravel() * u          # prediccion
        return u


def sim_gemelo(ctrl, ref, T=6.0, slip=None, td=TD_RELE):
    """ref: funcion t -> grados. El u calculado en k se aplica en k+1."""
    g = Gemelo(td_rele=td)
    N = int(T / TS)
    t = np.arange(N) * TS
    th, uu, rr, thr = np.zeros(N), np.zeros(N), np.zeros(N), np.zeros(N)
    u_ap = 0.0
    for k in range(N):
        if slip and abs(t[k] - slip[0]) < TS / 2:
            g.perder_pasos(slip[1])
        y = g.medir()
        r = ref(t[k])
        u = ctrl(r, y)
        th[k], uu[k], rr[k], thr[k] = y, u_ap, r, g.x[0]
        g.paso(u_ap)
        u_ap = u
    return t, rr, th, uu, thr


def sim_lazo_abierto(r, f=1000.0, T=6.0, slip=None, t0=0.0):
    """Estrategia de la Fase II: N pulsos a frecuencia fija y se detiene."""
    g = Gemelo()
    N = int(T / TS)
    t = np.arange(N) * TS
    th, uu, thr = np.zeros(N), np.zeros(N), np.zeros(N)
    from modelo import PULSOS_GRADO
    objetivo = r * PULSOS_GRADO
    for k in range(N):
        if slip and abs(t[k] - slip[0]) < TS / 2:
            g.perder_pasos(slip[1])
        th[k], thr[k] = g.medir(), g.x[0]
        faltan = objetivo - g.pulsos
        u = 0.0 if t[k] < t0 else float(np.sign(faltan) * min(f, abs(faltan) / TS))
        uu[k] = u
        g.paso(u)
    return t, np.full(N, r), th, uu, thr


def metricas(t, r, y, tol=0.02):
    rf = r[-1]
    e = rf - y
    mp = max(0.0, (y.max() - rf) / abs(rf) * 100) if rf > 0 else 0
    fuera = np.where(np.abs(e) > max(tol * abs(rf), 1.0))[0]
    ts = t[fuera[-1] + 1] if len(fuera) and fuera[-1] + 1 < len(t) else (0 if not len(fuera) else np.nan)
    return dict(Mp=mp, ts=ts, ess=float(e[-20:].mean()))


def eficiencia_homeostatica(r, y, tol=1.0):
    """% de muestras en control con |e| <= tol (KPI propuesto)."""
    return 100 * np.mean(np.abs(r - y) <= tol)


# ----------------------------------------------------------------------------
def main():
    res = {}
    cache = f"{OUT}/fase3_resultados.json"
    if os.path.exists(cache) and "--redisenar" not in sys.argv:
        d = json.load(open(cache))["Dz"]
        p = np.array([d["Kc"], d["zc"], d["p1"], d["p2"]])
    else:
        p = disenar_Dz()
    c = coef(p)
    m0, m5 = margenes(c, 0), margenes(c, ND)
    res["Dz"] = dict(Kc=p[0], zc=p[1], p1=p[2], p2=p[3], b0=c[0], b1=c[1], a1=c[2], a2=c[3],
                     wc=m0["wc"], PM=m0["pm"], GM=m0["gm"],
                     wc_ret=m5["wc"], PM_ret=m5["pm"], GM_ret=m5["gm"])
    lq = disenar_lqr()
    res["LQR"] = dict(K=lq["K"].tolist(), Kr=lq["Kr"], L=lq["L"].tolist(),
                      polos_abs=np.abs(lq["polos"]).tolist(),
                      polos=[[float(z.real), float(z.imag)] for z in lq["polos"]],
                      polos_obs=[[float(z.real), float(z.imag)] for z in lq["polos_obs"]],
                      Q=lq["Q"].tolist(), R=lq["R"])

    # ---- Figura 1: Bode del lazo con y sin retardo del rele
    fig, ax = plt.subplots(2, 1, figsize=(6.4, 4.6), sharex=True)
    for m, lab, col in ((m0, "retardo de calculo (1 muestra)", AZUL),
                        (m5, f"+ retardo de rele ({ND} muestras)", DOR)):
        ax[0].semilogx(W, 20 * np.log10(np.abs(m["L"])), color=col, lw=1.4, label=lab)
        ax[1].semilogx(W, np.degrees(np.unwrap(np.angle(m["L"]))), color=col, lw=1.4)
    ax[0].axhline(0, color=GRIS, lw=.8)
    ax[1].axhline(-180, color=GRIS, lw=.8)
    ax[0].set_ylabel("|L| (dB)")
    ax[1].set_ylabel("fase (grados)")
    ax[1].set_xlabel("frecuencia (rad/s)")
    ax[1].set_ylim(-540, -60)
    ax[0].legend(fontsize=8)
    fig.savefig(f"{OUT}/f3_bode_Dz.png")
    plt.close(fig)

    # ---- Simulaciones en el gemelo
    esc = lambda a: (lambda t: 0.0 if t < 0.3 else a)
    casos = {}
    for amp in (10, 45, 90):
        casos[f"Dz_{amp}"] = sim_gemelo(CtrlDz(c), esc(amp))
        casos[f"LQR_{amp}"] = sim_gemelo(CtrlLQR(lq), esc(amp))
    casos["LA_45_slip"] = sim_lazo_abierto(45, slip=(1.0, 4.0), t0=0.3)
    casos["Dz_45_slip"] = sim_gemelo(CtrlDz(c), esc(45), slip=(1.0, 4.0))
    casos["LQR_45_slip"] = sim_gemelo(CtrlLQR(lq), esc(45), slip=(1.0, 4.0))
    casos["LA_45"] = sim_lazo_abierto(45, t0=0.3)
    res["metricas"] = {k: metricas(*v[:3]) for k, v in casos.items()}

    # ---- Figura 2: lazo abierto vs cerrado ante perdida de pasos
    fig, ax = plt.subplots(2, 1, figsize=(6.4, 4.8), sharex=True)
    for k, lab, col in (("LA_45_slip", "lazo abierto (conteo de pulsos)", GRIS),
                        ("Dz_45_slip", "lazo cerrado D(z)", AZUL),
                        ("LQR_45_slip", "lazo cerrado LQR", DOR)):
        t, r, y, u, _ = casos[k]
        ax[0].plot(t, y, color=col, lw=1.4, label=lab)
        ax[1].plot(t, u, color=col, lw=1.1)
    ax[0].plot(t, casos["Dz_45_slip"][1], "k--", lw=.8, label="referencia")
    ax[0].annotate("se pierden 4° de pasos", xy=(1.02, 36), xytext=(1.35, 26),
                   arrowprops=dict(arrowstyle="->", color=ROJO), color=ROJO, fontsize=8)
    ax[0].set_ylabel("θ (grados)")
    ax[1].set_ylabel("u (Hz)")
    ax[1].set_xlabel("tiempo (s)")
    ax[0].legend(fontsize=7.5, loc="lower right")
    ax[0].set_xlim(0, 4)
    fig.savefig(f"{OUT}/f3_abierto_vs_cerrado.png")
    plt.close(fig)

    # ---- Figura 3: D(z) vs LQR para tres amplitudes
    fig, ax = plt.subplots(1, 3, figsize=(7.6, 2.8), sharey=False)
    for i, amp in enumerate((10, 45, 90)):
        for k, col, lab in ((f"Dz_{amp}", AZUL, "D(z)"), (f"LQR_{amp}", DOR, "LQR")):
            t, r, y, u, _ = casos[k]
            ax[i].plot(t, y, color=col, lw=1.3, label=lab)
        ax[i].plot(t, r, "k--", lw=.7)
        ax[i].set_title(f"escalon de {amp}°", fontsize=9)
        ax[i].set_xlim(0, 3.5)
        ax[i].set_xlabel("t (s)")
    ax[0].set_ylabel("θ (grados)")
    ax[0].legend(fontsize=7.5)
    fig.savefig(f"{OUT}/f3_Dz_vs_LQR.png")
    plt.close(fig)

    # ---- Figura 4: detalle del sobreimpulso (10 grados) y esfuerzo de control
    fig, ax = plt.subplots(2, 1, figsize=(6.4, 4.4), sharex=True)
    for k, col, lab in (("Dz_10", AZUL, "D(z)"), ("LQR_10", DOR, "LQR")):
        t, r, y, u, thr = casos[k]
        ax[0].plot(t, thr, color=col, lw=1.3, label=lab + " (θ real)")
        ax[0].step(t, y, color=col, lw=.7, alpha=.6, where="post")
        ax[1].step(t, u, color=col, lw=1.1, where="post")
    ax[0].axhspan(10 - BANDA_MUERTA, 10 + BANDA_MUERTA, color=GRIS, alpha=.15, label="banda muerta")
    ax[0].set_ylabel("θ (grados)")
    ax[1].set_ylabel("u (Hz)")
    ax[1].set_xlabel("tiempo (s)")
    ax[0].set_xlim(0, 2.0)
    ax[0].legend(fontsize=7.5)
    fig.savefig(f"{OUT}/f3_detalle_10.png")
    plt.close(fig)

    # ---- Figura 5: mapa de polos
    fig, ax = plt.subplots(figsize=(4.2, 4.2))
    th = np.linspace(0, 2 * np.pi, 300)
    ax.plot(np.cos(th), np.sin(th), color=GRIS, lw=.8)
    pl = np.linalg.eigvals(PHI)
    ax.plot(pl.real, pl.imag, "x", color=GRIS, ms=8, label="planta")
    pq = lq["polos"]
    ax.plot(pq.real, pq.imag, "o", mfc="none", color=DOR, ms=7, label="LQR (lazo cerrado)")
    po = lq["polos_obs"]
    ax.plot(po.real, po.imag, "s", mfc="none", color=AZUL, ms=6, label="observador")
    ax.set_aspect("equal")
    ax.set_xlim(-1.1, 1.1)
    ax.set_ylim(-1.1, 1.1)
    ax.legend(fontsize=7.5, loc="lower left")
    ax.set_xlabel("Re")
    ax.set_ylabel("Im")
    fig.savefig(f"{OUT}/f3_polos.png")
    plt.close(fig)

    # ---- KPI de Eficiencia Homeostatica en una secuencia de consignas aleatorias
    rng = np.random.default_rng(7)
    sps = np.concatenate([[0], rng.uniform(-90, 90, 10)])
    ref = lambda t: sps[min(int(t // 5), len(sps) - 1)]
    for nom, ctl in (("Dz", CtrlDz(c)), ("LQR", CtrlLQR(lq))):
        t, r, y, u, _ = sim_gemelo(ctl, ref, T=5 * len(sps))
        res[f"EH_{nom}"] = eficiencia_homeostatica(r, y)
        casos[f"seq_{nom}"] = (t, r, y, u)
    fig, ax = plt.subplots(figsize=(7, 2.8))
    t, r, y, _ = casos["seq_Dz"]
    ax.plot(t, r, "k--", lw=.8, label="consigna")
    ax.plot(t, y, color=AZUL, lw=1.2, label="D(z)")
    ax.plot(casos["seq_LQR"][0], casos["seq_LQR"][2], color=DOR, lw=1.2, label="LQR")
    ax.set_xlabel("tiempo (s)")
    ax.set_ylabel("θ (grados)")
    ax.legend(fontsize=7.5, ncol=3)
    fig.savefig(f"{OUT}/f3_secuencia.png")
    plt.close(fig)

    # sensibilidad al retardo del rele (robustez)
    res["robustez"] = {}
    for td in (0.0, 0.074, 0.120):
        for nom, mk in (("Dz", lambda: CtrlDz(c)), ("LQR", lambda: CtrlLQR(lq))):
            t, r, y, u, _ = sim_gemelo(mk(), esc(45), td=td)
            res["robustez"][f"{nom}_td{int(td*1000)}"] = metricas(t, r, y)

    json.dump(res, open(f"{OUT}/fase3_resultados.json", "w"), indent=2, default=float)
    print(json.dumps(res, indent=1, default=lambda o: round(float(o), 5)))


if __name__ == "__main__":
    main()
