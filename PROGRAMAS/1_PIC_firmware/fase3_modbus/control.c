/* control.c - leyes de control del eje de la base (portable) */
#include "control.h"
#include "coeficientes.h"

static const float PHI_A[4][4] = PHI_A_INIT;

float cuentas_a_grados(int32_t cuentas) { return (float)cuentas / CUENTAS_POR_GRADO; }
float pulsos_a_grados(int32_t pulsos)   { return (float)pulsos / PULSOS_POR_GRADO; }

int16_t a_centesimas(float v)
{
    float c = v * 100.0f;
    if (c > 32767.0f)  return 32767;
    if (c < -32768.0f) return -32768;
    return (int16_t)(c >= 0.0f ? c + 0.5f : c - 0.5f);
}

float saturar(float u, float lim)
{
    if (u > lim)  return lim;
    if (u < -lim) return -lim;
    return u;
}

/* ------------------------------------------------------------------ D(z) */
void dz_init(dz_t *c, float b0, float b1, float a1, float a2)
{
    c->b0 = b0; c->b1 = b1; c->a1 = a1; c->a2 = a2;
    dz_reset(c);
}

void dz_reset(dz_t *c) { c->e1 = 0.0f; c->u1 = 0.0f; c->u2 = 0.0f; }

float dz_paso(dz_t *c, float r, float y)
{
    float e = r - y;
    float u;
    if (e < BANDA_MUERTA_G && e > -BANDA_MUERTA_G) {   /* evita la caza */
        dz_reset(c);
        return 0.0f;
    }
    u = -c->a1 * c->u1 - c->a2 * c->u2 + c->b0 * e + c->b1 * c->e1;
    u = saturar(u, U_MAX_HZ);       /* la memoria guarda el valor saturado */
    c->e1 = e;
    c->u2 = c->u1;
    c->u1 = u;
    return u;
}

/* ------------------------------------------------------------------- LQR */
void lqr_init(lqr_t *c)
{
    uint8_t i, j;
    c->K[0] = LQR_K1; c->K[1] = LQR_K2; c->K[2] = LQR_K3; c->K[3] = LQR_K4;
    c->Kr = LQR_KR;
    c->L[0] = OBS_L1; c->L[1] = OBS_L2; c->L[2] = OBS_L3; c->L[3] = OBS_L4;
    for (i = 0; i < 4; i++)
        for (j = 0; j < 4; j++)
            c->phi[i][j] = PHI_A[i][j];
    lqr_reset(c, 0.0f);
}

void lqr_reset(lqr_t *c, float y)
{
    c->xh[0] = y; c->xh[1] = 0.0f; c->xh[2] = y; c->xh[3] = 0.0f;
}

float lqr_paso(lqr_t *c, float r, float y)
{
    float innov, u, nx[4];
    uint8_t i, j;
    float e = r - y;

    /* correccion con la medicion del encoder (estimador actual) */
    innov = y - c->xh[0];
    for (i = 0; i < 4; i++) c->xh[i] += c->L[i] * innov;

    if (e < BANDA_MUERTA_G && e > -BANDA_MUERTA_G &&
        c->xh[1] < OMEGA_REPOSO && c->xh[1] > -OMEGA_REPOSO) {
        u = 0.0f;
    } else {
        u = c->Kr * r;
        for (i = 0; i < 4; i++) u -= c->K[i] * c->xh[i];
        u = saturar(u, U_MAX_HZ);
    }

    /* prediccion con el u que realmente se aplicara (incluye saturacion) */
    for (i = 0; i < 4; i++) {
        nx[i] = 0.0f;
        for (j = 0; j < 4; j++) nx[i] += c->phi[i][j] * c->xh[j];
    }
    nx[3] += u;                        /* GAM_A = [0 0 0 1] */
    for (i = 0; i < 4; i++) c->xh[i] = nx[i];
    return u;
}
