/* Archivo generado por generar_coeficientes.py - no editar a mano */
#ifndef COEFICIENTES_H
#define COEFICIENTES_H

/* D(z) = (b0 + b1 z^-1) / (1 + a1 z^-1 + a2 z^-2), Ts = 15 ms */
#define DZ_B0 64.977441f
#define DZ_B1 -54.649615f
#define DZ_A1 -0.89845395f
#define DZ_A2 0.013595415f

/* LQR sobre xa = [theta, omega, theta_c, u(k-1)] */
#define LQR_K1 -210.46564f
#define LQR_K2 10.359217f
#define LQR_K3 893.48804f
#define LQR_K4 0.65368866f
#define LQR_KR 683.0224f
#define OBS_L1 0.40777187f
#define OBS_L2 6.3656745f
#define OBS_L3 0.22129135f
#define OBS_L4 0.0f

/* Matriz de transicion aumentada PHI_A (fila por fila); GAM_A = [0 0 0 1] */
#define PHI_A_INIT { \
    {0.92506508f, 0.013006317f, 0.074934917f, 2.0235198e-05f}, \
    {-9.4816054f, 0.72138615f, 9.4816054f, 0.0039490701f}, \
    {0.0f, 0.0f, 1.0f, 0.0007905f}, \
    {0.0f, 0.0f, 0.0f, 0.0f} \
}

#endif
