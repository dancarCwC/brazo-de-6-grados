#!/usr/bin/env python3
"""
identificar_base.py
Toma datos del eje 1 (base) del brazo XK-LS5B con el firmware
identificacion_base.c y obtiene su funcion de transferencia.

Pruebas que hace
  1. Calibracion "pasos contados": manda N pulsos exactos en cada sentido y
     compara con las cuentas del encoder -> cuentas por pulso y pasos perdidos.
  2. Escalones de velocidad: pulsos continuos a varias frecuencias durante un
     tiempo fijo, muestreando el encoder cada Ts = 10 ms.

Modelos que ajusta (entrada u = pulsos/s, salida = cuentas del encoder)
  Primer orden:   Gv(s) = K / (tau s + 1)
  Segundo orden:  Gv(s) = K wn^2 / (s^2 + 2 zeta wn s + wn^2)
  Posicion:       Gp(s) = Gv(s) / s

Uso
  python identificar_base.py --puerto COM5              (Windows)
  python identificar_base.py --puerto /dev/ttyUSB0      (Linux)
  python identificar_base.py --simular                  (prueba sin el brazo)
  python identificar_base.py --solo-analizar datos_base (reanaliza datos guardados)
"""
import argparse
import csv
import json
import math
import os
import sys
import time

import numpy as np

FOSC = 4_000_000
PRESC = {0: 1, 1: 4, 2: 16, 3: 64}


# ------------------------------------------------------------------ enlace
class EnlaceSerie:
    def __init__(self, puerto, baudios):
        import serial
        self.s = serial.Serial(puerto, baudios, timeout=0.5)
        time.sleep(2.0)                       # por si la placa se reinicia al abrir
        self.s.reset_input_buffer()

    def escribir(self, cmd):
        self.s.write((cmd + "\n").encode("ascii"))

    def leer_linea(self, espera=3.0):
        fin = time.time() + espera
        while time.time() < fin:
            b = self.s.readline()
            if b:
                return b.decode("ascii", errors="ignore").strip()
        return None

    def cerrar(self):
        self.s.close()


class PICSimulado:
    """Imita el protocolo del firmware con un modelo de 2.o orden del eje,
    cuantizacion del encoder y perdida de pasos por encima de f_max."""

    def __init__(self, K=0.75, wn=28.0, zeta=0.30, f_max=650.0, ts_ms=10, semilla=1):
        self.K, self.wn, self.z, self.fmax, self.ts = K, wn, zeta, f_max, ts_ms / 1000
        self.cola = ["#ID,BASE-XKLS5B,v1,Ts=%d" % ts_ms]
        self.pr, self.ps, self.sent, self.canal = 50, 3, 1, 1
        self.pos = 0.0                         # cuentas (continuo)
        self.vel = 0.0
        self.acc = 0.0
        self.offset = 0
        self.rng = np.random.default_rng(semilla)

    def _paso_modelo(self, u, dt):
        # x'' = wn^2 (K u - v) - 2 z wn v  (velocidad de 2.o orden), integracion fina
        n = 20
        h = dt / n
        for _ in range(n):
            a_dot = self.wn ** 2 * (self.K * u - self.vel) - 2 * self.z * self.wn * self.acc
            self.acc += h * a_dot
            self.vel += h * self.acc
            self.pos += h * self.vel

    def escribir(self, cmd):
        c = cmd[0].upper()
        a = cmd[1:]
        if c == "F":
            pr, ps = a.split(",")
            self.pr, self.ps = int(pr), int(ps)
            self.cola.append("OK")
        elif c == "D":
            self.sent = int(a); self.cola.append("OK")
        elif c == "C":
            self.canal = int(a); self.cola.append("OK")
        elif c == "Z":
            self.offset = int(math.floor(self.pos)); self.cola.append("OK")
        elif c in "PE":
            self._prueba(c, int(a))
        else:
            self.cola.append("OK")

    def _prueba(self, modo, valor):
        f = FOSC / 4 / PRESC[self.ps] / (self.pr + 1)
        pre, post = 20, 60
        self.cola.append("#INI,%s,%d,%d,%d,%d,%d,%d,%d" % (modo, self.ts * 1000, self.ps, self.pr,
                                                         self.sent, self.canal, valor, pre))
        enviados = 0.0
        objetivo = valor if modo == "P" else None
        dur = None if modo == "P" else valor / 1000
        fase, k, t_mov = "pre", 0, 0.0
        while True:
            cuentas = int(math.floor(self.pos)) - self.offset
            self.cola.append("%d,%d" % (cuentas, int(enviados)))
            # entrada durante el siguiente Ts
            u = 0.0
            if fase == "mov":
                u = f
                if objetivo is not None and enviados + f * self.ts >= objetivo:
                    frac = (objetivo - enviados) / (f * self.ts)
                    u = f * frac
                if dur is not None and t_mov >= dur:
                    u = 0.0
            eff = u if u <= self.fmax else self.fmax * 0.6     # pierde pasos
            self._paso_modelo(self.sent * eff, self.ts)
            enviados += u * self.ts
            k += 1
            if fase == "pre" and k >= pre:
                fase, k = "mov", 0
            elif fase == "mov":
                t_mov += self.ts
                if (objetivo is not None and enviados >= objetivo - 1e-9) or (dur is not None and t_mov >= dur + self.ts):
                    enviados = round(enviados)
                    fase, k = "post", 0
            elif fase == "post" and k >= post:
                break
        cuentas = int(math.floor(self.pos)) - self.offset
        self.cola.append("R,%d,%d" % (int(round(enviados)), cuentas))

    def leer_linea(self, espera=3.0):
        return self.cola.pop(0) if self.cola else None

    def cerrar(self):
        pass


# ------------------------------------------------------------------ pruebas
def elegir_pr_ps(f_hz):
    mejor = None
    for ps, presc in PRESC.items():
        pr = round(FOSC / 4 / presc / f_hz) - 1
        if 3 <= pr <= 255:
            f_real = FOSC / 4 / presc / (pr + 1)
            err = abs(f_real - f_hz) / f_hz
            if mejor is None or err < mejor[2] - 1e-12:
                mejor = (pr, ps, err, f_real)
    if mejor is None:
        raise ValueError("Frecuencia fuera de rango: %.1f Hz" % f_hz)
    return mejor[0], mejor[1], mejor[3]


def comando(enlace, cmd):
    enlace.escribir(cmd)
    r = enlace.leer_linea()
    while r is not None and r.startswith("#ID"):
        r = enlace.leer_linea()
    if r != "OK":
        raise RuntimeError("El PIC respondio %r al comando %s" % (r, cmd))


def correr(enlace, modo, valor):
    enlace.escribir("%s%d" % (modo, valor))
    meta, filas, fin = None, [], None
    while True:
        l = enlace.leer_linea(espera=10.0)
        if l is None:
            raise RuntimeError("Sin respuesta del PIC durante la prueba")
        if l.startswith("#ID"):
            continue
        if l.startswith("#INI"):
            p = l.split(",")
            meta = dict(modo=p[1], ts_ms=int(p[2]), ps=int(p[3]), pr=int(p[4]), sentido=int(p[5]),
                        canal=int(p[6]), valor=int(p[7]), previas=int(p[8]))
        elif l.startswith("R,"):
            _, pe, ce = l.split(",")
            fin = (int(pe), int(ce))
            break
        elif l.startswith("!"):
            raise RuntimeError("Prueba abortada por el PIC: " + l)
        elif "," in l:
            n, p = l.split(",")
            filas.append((int(n), int(p)))
    meta["f_hz"] = FOSC / 4 / PRESC[meta["ps"]] / (meta["pr"] + 1)
    meta["pulsos_enviados"], meta["cuentas_final"] = fin
    return meta, np.array(filas, dtype=float)


def guardar_csv(ruta, meta, datos):
    ts = meta["ts_ms"] / 1000
    n, p = datos[:, 0], datos[:, 1]
    u = np.r_[0, np.diff(p)] / ts
    v = np.r_[0, np.diff(n)] / ts
    with open(ruta, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["# " + json.dumps(meta)])
        w.writerow(["k", "t_s", "pulsos", "cuentas", "u_pulsos_por_s", "v_cuentas_por_s"])
        for i in range(len(n)):
            w.writerow([i, "%.3f" % (i * ts), int(p[i]), int(n[i]), "%.1f" % u[i], "%.1f" % v[i]])


def leer_csv(ruta):
    with open(ruta, newline="") as f:
        filas = list(csv.reader(f))
    meta = json.loads(filas[0][0][2:])
    d = np.array([[float(r[3]), float(r[2])] for r in filas[2:] if r])
    return meta, d                             # columnas: cuentas, pulsos


# ------------------------------------------------------------------ identificacion
def preparar(meta, datos):
    """Devuelve t, u (pulsos/s) y posicion y (cuentas) con el signo del sentido."""
    ts = meta["ts_ms"] / 1000
    s = meta["sentido"]
    y = s * (datos[:, 0] - datos[0, 0])
    p = datos[:, 1]
    u = np.r_[np.diff(p), 0] / ts          # pulsos emitidos en [k, k+1) -> u[k]
    t = np.arange(len(y)) * ts
    return t, u, y


def simular(num, den, t, u):
    from scipy import signal
    sis = signal.lti(num, den)
    _, y, _ = signal.lsim(sis, u, t, interp=False)
    return y


def modelo_pos(param, orden):
    if orden == 1:
        K, tau = param
        return [K], [tau, 1, 0]
    K, wn, z = param
    return [K * wn ** 2], [1, 2 * z * wn, wn ** 2, 0]


def ajustar(pruebas, orden, K0):
    from scipy.optimize import least_squares

    def residuos(param):
        r = []
        for t, u, y in pruebas:
            num, den = modelo_pos(param, orden)
            yh = simular(num, den, t, u)
            esc = max(np.ptp(y), 1.0)
            r.append((yh - y) / esc)
            r.append(0.3 * (np.diff(yh) - np.diff(y)) / max(np.ptp(np.diff(y)), 1.0))
        return np.concatenate(r)

    if orden == 1:
        x0, lb, ub = [K0, 0.05], [1e-6, 1e-3], [1e3, 5.0]
    else:
        x0, lb, ub = [K0, 25.0, 0.5], [1e-6, 1.0, 0.02], [1e3, 500.0, 3.0]
    best = None
    arranques = [x0] if orden == 1 else [[K0, w, z] for w in (8, 25, 60) for z in (0.2, 0.6, 1.2)]
    for x in arranques:
        sol = least_squares(residuos, x, bounds=(lb, ub))
        if best is None or sol.cost < best.cost:
            best = sol
    return best.x


def ajuste_pct(y, yh):
    return 100 * (1 - np.linalg.norm(y - yh) / max(np.linalg.norm(y - np.mean(y)), 1e-9))


def texto_tf(num, den, var="s"):
    def pol(c):
        n = len(c) - 1
        partes = []
        for i, a in enumerate(c):
            e = n - i
            if abs(a) < 1e-12:
                continue
            if e == 0:
                partes.append("%.5g" % a)
            elif e == 1:
                partes.append("%.5g %s" % (a, var))
            else:
                partes.append("%.5g %s^%d" % (a, var, e))
        return " + ".join(partes) if partes else "0"
    return "(%s) / (%s)" % (pol(num), pol(den))


def analizar(carpeta, archivos, cuentas_por_grado=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy import signal

    calib, escal = [], []
    for ruta in archivos:
        meta, datos = leer_csv(ruta)
        (calib if meta["modo"] == "P" else escal).append((os.path.basename(ruta), meta, datos))

    lineas = ["IDENTIFICACION DEL EJE 1 (BASE) - BRAZO XK-LS5B", "=" * 60, ""]

    # --- calibracion
    ratios = []
    if calib:
        lineas += ["1. Calibracion con pasos contados", "",
                   "%-28s %8s %6s %10s %10s %12s" % ("prueba", "f (Hz)", "sent.", "pulsos", "cuentas", "cuentas/pulso")]
        for nombre, meta, datos in calib:
            dc = meta["sentido"] * (datos[-1, 0] - datos[0, 0])
            r = dc / max(meta["pulsos_enviados"], 1)
            ratios.append(r)
            lineas.append("%-28s %8.1f %6d %10d %10d %12.4f" % (nombre, meta["f_hz"], meta["sentido"],
                                                                 meta["pulsos_enviados"], dc, r))
        rm = float(np.mean(ratios))
        disp = 100 * (max(ratios) - min(ratios)) / max(abs(rm), 1e-9)
        lineas += ["", "Cuentas por pulso promedio: %.4f  (dispersion %.1f %%)" % (rm, disp),
                   "Si la dispersion entre sentidos supera ~3 %, hay holgura o pasos perdidos.", ""]
    K0 = float(np.mean(ratios)) if ratios else 1.0

    # --- escalones
    pruebas = [preparar(m, d) for _, m, d in escal]
    if not pruebas:
        lineas.append("No hay pruebas de escalon para identificar.")
        open(os.path.join(carpeta, "resultados.txt"), "w").write("\n".join(lineas))
        print("\n".join(lineas))
        return

    ts = escal[0][1]["ts_ms"] / 1000
    res = {}
    for orden in (1, 2):
        par = ajustar(pruebas, orden, K0)
        num, den = modelo_pos(par, orden)
        aj_p, aj_v = [], []
        for t, u, y in pruebas:
            yh = simular(num, den, t, u)
            aj_p.append(ajuste_pct(y, yh))
            aj_v.append(ajuste_pct(np.diff(y) / ts, np.diff(yh) / ts))
        res[orden] = dict(par=par, num=num, den=den, ajuste_pos=float(np.mean(aj_p)), ajuste_vel=float(np.mean(aj_v)))

    mejor = 2 if res[2]["ajuste_vel"] > res[1]["ajuste_vel"] + 2 else 1
    lineas += ["2. Escalones de velocidad (%d pruebas, Ts = %.0f ms)" % (len(pruebas), ts * 1000), "",
               "Entrada u: frecuencia de pulsos [pulsos/s].  Salida: posicion del encoder [cuentas].", ""]
    for orden in (1, 2):
        r = res[orden]
        if orden == 1:
            K, tau = r["par"]
            lineas += ["Modelo de 1.er orden:  K = %.4f cuentas/pulso,  tau = %.4f s" % (K, tau),
                       "  Gv(s) = %s" % texto_tf([K], [tau, 1]),
                       "  Gp(s) = %s" % texto_tf(r["num"], r["den"])]
        else:
            K, wn, z = r["par"]
            Mp = math.exp(-z * math.pi / math.sqrt(1 - z * z)) * 100 if z < 1 else 0.0
            lineas += ["Modelo de 2.o orden:  K = %.4f cuentas/pulso,  wn = %.2f rad/s (%.2f Hz),  zeta = %.3f,  Mp = %.1f %%"
                       % (K, wn, wn / 2 / math.pi, z, Mp),
                       "  Gv(s) = %s" % texto_tf([K * wn ** 2], [1, 2 * z * wn, wn ** 2]),
                       "  Gp(s) = %s" % texto_tf(r["num"], r["den"])]
        lineas += ["  Ajuste: posicion %.1f %%, velocidad %.1f %%" % (r["ajuste_pos"], r["ajuste_vel"]), ""]
    lineas.append("Modelo recomendado: %s orden." % ("2.o" if mejor == 2 else "1.er"))

    r = res[mejor]
    numd, dend, _ = signal.cont2discrete((r["num"], r["den"]), ts, method="zoh")
    lineas += ["", "Gp(z) con Ts = %.3f s (ZOH, para el PIC):" % ts,
               "  %s" % texto_tf(np.round(np.ravel(numd), 8), np.round(dend, 8), "z")]
    if cuentas_por_grado:
        g = 1 / cuentas_por_grado
        lineas += ["", "En grados de la base (%.4f cuentas por grado):" % cuentas_por_grado,
                   "  Gp_grados(s) = %s" % texto_tf(np.array(r["num"]) * g, r["den"])]
    if ratios:
        lineas += ["", "Control cruzado: K del ajuste = %.4f vs calibracion = %.4f cuentas/pulso (%.1f %% de diferencia)"
                   % (r["par"][0], K0, 100 * abs(r["par"][0] - K0) / max(abs(K0), 1e-9))]

    # --- graficos
    for (nombre, meta, _), (t, u, y) in zip(escal, pruebas):
        fig, ax = plt.subplots(2, 1, figsize=(9, 6.5), sharex=True)
        ax[0].plot(t, y, "k.", ms=3, label="medido")
        ax[1].plot(t[1:], np.diff(y) / ts, "k.", ms=3, label="medido")
        for orden, col in ((1, "tab:orange"), (2, "tab:blue")):
            yh = simular(res[orden]["num"], res[orden]["den"], t, u)
            ax[0].plot(t, yh, color=col, label="modelo %d.o orden" % orden)
            ax[1].plot(t[1:], np.diff(yh) / ts, color=col, label="modelo %d.o orden" % orden)
        ax2 = ax[1].twinx()
        ax2.step(t, u, where="post", color="0.6", lw=1)
        ax2.set_ylabel("u [pulsos/s]", color="0.4")
        ax[0].set_ylabel("posicion [cuentas]")
        ax[1].set_ylabel("velocidad [cuentas/s]")
        ax[1].set_xlabel("tiempo [s]")
        ax[0].set_title("%s  (f = %.0f Hz, sentido %+d)" % (nombre, meta["f_hz"], meta["sentido"]))
        for a in ax:
            a.grid(alpha=0.3)
            a.legend(loc="upper left", fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(carpeta, nombre.replace(".csv", ".png")), dpi=120)
        plt.close(fig)

    # --- MATLAB
    try:
        from scipy.io import savemat
        savemat(os.path.join(carpeta, "datos_base.mat"),
                {"Ts": ts, "u": np.concatenate([p[1] for p in pruebas])[:, None],
                 "y": np.concatenate([p[2] for p in pruebas])[:, None]})
        with open(os.path.join(carpeta, "identificar_en_matlab.m"), "w") as f:
            f.write("%% Identificacion de la base con System Identification Toolbox\n"
                    "load datos_base.mat            % u: pulsos/s, y: cuentas del encoder\n"
                    "dat = iddata(y, u, Ts);\n"
                    "Gp2 = tfest(dat, 3, 1);        % 3 polos (uno en el origen) y 1 cero\n"
                    "Gp1 = tfest(dat, 2, 0);\n"
                    "compare(dat, Gp1, Gp2)\n")
    except Exception as e:                                  # pragma: no cover
        lineas.append("(No se pudo escribir el .mat: %s)" % e)

    texto = "\n".join(lineas)
    open(os.path.join(carpeta, "resultados.txt"), "w", encoding="utf-8").write(texto)
    print(texto)


# ------------------------------------------------------------------ programa
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--puerto", help="COM5, /dev/ttyUSB0, ...")
    ap.add_argument("--baudios", type=int, default=38400)
    ap.add_argument("--simular", action="store_true", help="usar un PIC simulado")
    ap.add_argument("--solo-analizar", metavar="CARPETA", help="reanalizar CSV guardados")
    ap.add_argument("--carpeta", default="datos_base")
    ap.add_argument("--canal", type=int, default=1, choices=(1, 2), help="1 = CCP1 pin 33, 2 = CCP2 pin 59")
    ap.add_argument("--pasos", type=int, default=300, help="pulsos de cada prueba de calibracion")
    ap.add_argument("--f-calib", type=float, default=300.0, help="frecuencia de calibracion [Hz]")
    ap.add_argument("--frecuencias", default="150,300,450", help="frecuencias de los escalones [Hz]")
    ap.add_argument("--duracion", type=int, default=1000, help="duracion de cada escalon [ms]")
    ap.add_argument("--cuentas-por-grado", type=float, help="si se conoce, convierte a grados de la base")
    a = ap.parse_args()

    if a.solo_analizar:
        arch = sorted(os.path.join(a.solo_analizar, f) for f in os.listdir(a.solo_analizar) if f.endswith(".csv"))
        analizar(a.solo_analizar, arch, a.cuentas_por_grado)
        return

    if not a.simular and not a.puerto:
        ap.error("indique --puerto o use --simular")
    enlace = PICSimulado() if a.simular else EnlaceSerie(a.puerto, a.baudios)
    os.makedirs(a.carpeta, exist_ok=True)
    archivos = []
    try:
        comando(enlace, "S")
        comando(enlace, "C%d" % a.canal)
        comando(enlace, "Z")
        n = 0

        pr, ps, f = elegir_pr_ps(a.f_calib)
        comando(enlace, "F%d,%d" % (pr, ps))
        for sent in (1, -1):
            comando(enlace, "D%d" % sent)
            print("Calibracion: %d pulsos a %.1f Hz, sentido %+d ..." % (a.pasos, f, sent))
            meta, datos = correr(enlace, "P", a.pasos)
            n += 1
            ruta = os.path.join(a.carpeta, "p%02d_calib_%dHz_%s.csv" % (n, round(f), "pos" if sent > 0 else "neg"))
            guardar_csv(ruta, meta, datos)
            archivos.append(ruta)
            print("   pulsos enviados %d, cuentas %d" % (meta["pulsos_enviados"], sent * (datos[-1, 0] - datos[0, 0])))

        for f_obj in [float(x) for x in a.frecuencias.split(",")]:
            pr, ps, f = elegir_pr_ps(f_obj)
            comando(enlace, "F%d,%d" % (pr, ps))
            for sent in (1, -1):                       # ida y vuelta: la base termina donde empezo
                comando(enlace, "D%d" % sent)
                print("Escalon: %.1f Hz durante %d ms, sentido %+d ..." % (f, a.duracion, sent))
                meta, datos = correr(enlace, "E", a.duracion)
                n += 1
                ruta = os.path.join(a.carpeta, "p%02d_escalon_%dHz_%s.csv" % (n, round(f), "pos" if sent > 0 else "neg"))
                guardar_csv(ruta, meta, datos)
                archivos.append(ruta)
                time.sleep(0.3)
    finally:
        try:
            enlace.escribir("S")
        except Exception:
            pass
        enlace.cerrar()

    print("\nDatos guardados en %s\n" % os.path.abspath(a.carpeta))
    analizar(a.carpeta, archivos, a.cuentas_por_grado)


if __name__ == "__main__":
    main()
