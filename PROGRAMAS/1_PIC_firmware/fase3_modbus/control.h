/* control.h - leyes de control del eje de la base (portable: PIC16F1946 y PC) */
#ifndef CONTROL_H
#define CONTROL_H
#include "tipos.h"

#define TS_S              0.015f   /* periodo de muestreo */
#define U_MAX_HZ          1225.0f  /* saturacion de frecuencia */
#define BANDA_MUERTA_G    0.5f     /* banda muerta de error (grados) */
#define OMEGA_REPOSO      2.0f     /* velocidad estimada para considerar reposo */
#define CUENTAS_POR_GRADO 2.625f   /* encoder: fase A contada x2 */
#define PULSOS_POR_GRADO  18.98f   /* pulsos de paso por grado de la base */

/* ---- escalado de unidades crudas a unidades de ingenieria ---- */
float   cuentas_a_grados(int32_t cuentas);
float   pulsos_a_grados(int32_t pulsos);
int16_t a_centesimas(float v);          /* grados -> 0.01 grados con saturacion */
float   saturar(float u, float lim);

/* ---- compensador D(z) en ecuacion de diferencias ----
 * u(k) = -a1 u(k-1) - a2 u(k-2) + b0 e(k) + b1 e(k-1)                 */
typedef struct {
    float b0, b1, a1, a2;
    float e1, u1, u2;       /* memoria: e(k-1), u(k-1), u(k-2) */
} dz_t;

void  dz_init(dz_t *c, float b0, float b1, float a1, float a2);
void  dz_reset(dz_t *c);
float dz_paso(dz_t *c, float r, float y);

/* ---- realimentacion de estados LQR con observador ----
 * xa = [theta, omega, theta_c, u(k-1)];  u(k) = -K xa_est + Kr r      */
typedef struct {
    float K[4];
    float Kr;
    float L[4];
    float phi[4][4];
    float xh[4];
} lqr_t;

void  lqr_init(lqr_t *c);
void  lqr_reset(lqr_t *c, float y);
float lqr_paso(lqr_t *c, float r, float y);

#endif
