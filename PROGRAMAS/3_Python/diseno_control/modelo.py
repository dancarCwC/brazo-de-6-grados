"""Modelo del eje de la base (lazo 101) y gemelo digital no lineal.

Estados fisicos x = [theta (grados), omega (grados/s), theta_c (grados)]
  theta_c : angulo ordenado por el tren de pulsos (integral de K*u)
  theta   : angulo real medido en el encoder (sigue a theta_c a traves de la correa)
Entrada u : frecuencia de pulsos con signo (Hz)
"""
import numpy as np
from scipy.linalg import expm

TS = 0.015            # periodo de muestreo (s)
K = 0.0527            # ganancia de velocidad (grados/s por Hz)
WN2 = 729.0           # wn^2 = 27^2
TWO_ZWN = 15.66       # 2*zeta*wn
TD_RELE = 0.074       # retardo de cierre del rele de direccion (s)
U_MAX = 1225.0        # saturacion de frecuencia (Hz)
CUENTAS_GRADO = 2.625 # resolucion del encoder (cuentas por grado, fase A x2)
PULSOS_GRADO = 18.98  # pulsos de paso por grado en la base
BANDA_MUERTA = 0.5    # grados

A = np.array([[0.0, 1.0, 0.0],
              [-WN2, -TWO_ZWN, WN2],
              [0.0, 0.0, 0.0]])
B = np.array([[0.0], [0.0], [K]])
C = np.array([[1.0, 0.0, 0.0]])
D = np.zeros((1, 1))


def c2d(A, B, T):
    n, m = A.shape[0], B.shape[1]
    M = np.zeros((n + m, n + m))
    M[:n, :n] = A
    M[:n, n:] = B
    E = expm(M * T)
    return E[:n, :n], E[:n, n:]


PHI, GAM = c2d(A, B, TS)

# Sistema aumentado con el retardo de un periodo de calculo: xa = [x ; u(k-1)]
PHI_A = np.block([[PHI, GAM], [np.zeros((1, 3)), np.zeros((1, 1))]])
GAM_A = np.vstack([np.zeros((3, 1)), np.ones((1, 1))])
C_A = np.hstack([C, np.zeros((1, 1))])


class Gemelo:
    """Planta no lineal simulada con paso fino (1 ms)."""

    DT = 0.001

    def __init__(self, theta0=0.0, td_rele=TD_RELE):
        self.x = np.array([theta0, 0.0, theta0])
        self.Pd, self.Gd = c2d(A, B, self.DT)
        self.dir = 0           # rele cerrado: -1, 0 o +1
        self.t_rele = 0.0      # tiempo restante de cierre del rele
        self.td = td_rele
        self.pulsos = 0.0      # pulsos emitidos (cuenta con signo)
        self.acum = 0.0

    def paso(self, u, T=TS):
        """Aplica la frecuencia u (Hz) durante T segundos."""
        u = float(np.clip(np.round(u), -U_MAX, U_MAX))
        s = int(np.sign(u))
        if s != 0 and s != self.dir:
            self.dir = s
            self.t_rele = self.td
        n = int(round(T / self.DT))
        for _ in range(n):
            ue = 0.0 if self.t_rele > 1e-9 else u
            self.t_rele = max(0.0, self.t_rele - self.DT)
            self.x = self.Pd @ self.x + (self.Gd * ue).ravel()
            self.pulsos += ue * self.DT
        return self.medir()

    def medir(self):
        """Lectura del encoder cuantizada (cuentas -> grados)."""
        return np.floor(self.x[0] * CUENTAS_GRADO + 0.5) / CUENTAS_GRADO

    def theta_c_contado(self):
        return self.pulsos / PULSOS_GRADO

    def perder_pasos(self, grados):
        """El motor pierde pasos: el eje queda atras de lo ordenado."""
        self.x[2] -= grados
