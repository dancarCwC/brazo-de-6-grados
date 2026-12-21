"""Genera coeficientes.h a partir del diseno de ../control (fase3_resultados.json).
Uso: python generar_coeficientes.py
"""
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "control", "fase3"))
from modelo import PHI_A  # noqa: E402

r = json.load(open(os.path.join(AQUI, "..", "control", "fase3", "resultados", "fase3_resultados.json")))
d, q = r["Dz"], r["LQR"]
def f(v):
    v = 0.0 if abs(v) < 1e-12 else v
    t = f"{v:.8g}"
    if "." not in t and "e" not in t:
        t += ".0"
    return t + "f"
L = ["/* Archivo generado por generar_coeficientes.py - no editar a mano */",
     "#ifndef COEFICIENTES_H", "#define COEFICIENTES_H", "",
     "/* D(z) = (b0 + b1 z^-1) / (1 + a1 z^-1 + a2 z^-2), Ts = 15 ms */",
     f"#define DZ_B0 {f(d['b0'])}", f"#define DZ_B1 {f(d['b1'])}",
     f"#define DZ_A1 {f(d['a1'])}", f"#define DZ_A2 {f(d['a2'])}", "",
     "/* LQR sobre xa = [theta, omega, theta_c, u(k-1)] */"]
L += [f"#define LQR_K{i+1} {f(v)}" for i, v in enumerate(q["K"])]
L += [f"#define LQR_KR {f(q['Kr'])}"]
L += [f"#define OBS_L{i+1} {f(v)}" for i, v in enumerate(q["L"])]
L += ["", "/* Matriz de transicion aumentada PHI_A (fila por fila); GAM_A = [0 0 0 1] */",
      "#define PHI_A_INIT { \\"]
for i, fila in enumerate(PHI_A):
    sep = "," if i < 3 else ""
    L.append("    {" + ", ".join(f(v) for v in fila) + "}" + sep + " \\")
L += ["}", "", "#endif", ""]
open(os.path.join(AQUI, "coeficientes.h"), "w").write("\n".join(L))
print("\n".join(L))
