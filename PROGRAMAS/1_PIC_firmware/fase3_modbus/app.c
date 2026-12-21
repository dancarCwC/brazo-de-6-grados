/* app.c - logica de la planta (portable: se compila igual en el PIC y en la PC) */
#include "app.h"
#include "modbus.h"
#include "coeficientes.h"

uint16_t regs[N_REGS];
seg_t    seg;
dz_t     ctl_dz;
lqr_t    ctl_lqr;

static uint8_t  modo_ant;
static estado_t est_ant;
static float    u_ant;
static int32_t  cuentas_ant;
static uint16_t ms_sin_maestro;
static uint16_t tramas_ant;
static int32_t  pulsos_ofs;           /* re-referencia del conteo de pulsos */
static uint16_t medio_float[N_REGS];   /* palabra alta pendiente de cada float */

typedef union { float f; uint32_t u; } f32_t;

static float *ptr_float(uint16_t dir)
{
    switch (dir) {
    case R_DZ_B0:      return &ctl_dz.b0;
    case R_DZ_B0 + 2:  return &ctl_dz.b1;
    case R_DZ_B0 + 4:  return &ctl_dz.a1;
    case R_DZ_B0 + 6:  return &ctl_dz.a2;
    case R_LQR_K1:     return &ctl_lqr.K[0];
    case R_LQR_K1 + 2: return &ctl_lqr.K[1];
    case R_LQR_K1 + 4: return &ctl_lqr.K[2];
    case R_LQR_K1 + 6: return &ctl_lqr.K[3];
    case R_LQR_K1 + 8: return &ctl_lqr.Kr;
    default:           return 0;
    }
}

static void publicar_floats(void)
{
    uint16_t d;
    f32_t x;
    for (d = R_DZ_B0; d < R_VERSION; d += 2) {
        x.f = *ptr_float(d);
        regs[d] = (uint16_t)(x.u >> 16);
        regs[d + 1] = (uint16_t)(x.u & 0xFFFFu);
    }
}

void app_init(void)
{
    uint8_t i;
    for (i = 0; i < N_REGS; i++) regs[i] = 0;
    dz_init(&ctl_dz, DZ_B0, DZ_B1, DZ_A1, DZ_A2);
    lqr_init(&ctl_lqr);
    seg_init(&seg);
    regs[R_WD_MS] = 1000u;
    regs[R_VERSION] = 0x0300u;
    publicar_floats();
    modo_ant = 0; est_ant = EST_REPOSO; u_ant = 0.0f;
    cuentas_ant = 0; ms_sin_maestro = 0; tramas_ant = 0; pulsos_ofs = 0;
}

/* ---------------------------------------------------- acceso desde Modbus */
uint8_t mb_leer_reg(uint16_t dir, uint16_t *v)
{
    if (dir >= N_REGS) return MB_EXC_DIRECCION;
    *v = regs[dir];
    return 0;
}

uint8_t mb_validar_escritura(uint16_t dir, uint16_t v)
{
    int16_t s = (int16_t)v;
    switch (dir) {
    case R_SP:   return (s > SP_MAX_CENT || s < -SP_MAX_CENT) ? MB_EXC_VALOR : 0;
    case R_MODO: return (v > 3u) ? MB_EXC_VALOR : 0;
    case R_UMAN: return (s > (int16_t)U_MAX_HZ || s < -(int16_t)U_MAX_HZ) ? MB_EXC_VALOR : 0;
    case R_CMD:  return (v > 4u) ? MB_EXC_VALOR : 0;
    case R_WD_MS:return (v > WD_MAX_MS) ? MB_EXC_VALOR : 0;
    default:
        if (dir >= R_DZ_B0 && dir < R_VERSION) return 0;
        return MB_EXC_DIRECCION;        /* registro de solo lectura o inexistente */
    }
}

uint8_t mb_escribir_reg(uint16_t dir, uint16_t v)
{
    f32_t x;
    float *p;
    if (dir >= R_DZ_B0 && dir < R_VERSION) {
        if (((dir - R_DZ_B0) & 1u) == 0u) {    /* palabra alta: queda pendiente */
            medio_float[dir] = v;
            return 0;
        }
        x.u = ((uint32_t)medio_float[dir - 1] << 16) | v;
        if (((x.u >> 23) & 0xFFu) == 0xFFu) return MB_EXC_VALOR;   /* NaN o infinito */
        p = ptr_float((uint16_t)(dir - 1));
        *p = x.f;
        regs[dir - 1] = medio_float[dir - 1];
        regs[dir] = v;
        dz_reset(&ctl_dz);                     /* sintonia en vivo sin memoria vieja */
        return 0;
    }
    regs[dir] = v;
    return 0;
}

/* ------------------------------------------------------ periodo de control */
void app_muestra(const app_in_t *in, app_out_t *out)
{
    seg_entradas_t se;
    float theta, thc, u = 0.0f, r, omega;
    uint8_t modo = (uint8_t)regs[R_MODO];
    estado_t est;

    theta = cuentas_a_grados(in->cuentas);
    if (regs[R_CMD] == CMD_REREFERENCIAR)     /* el conteo de pulsos vuelve a coincidir con el encoder */
        pulsos_ofs = in->pulsos - (int32_t)(theta * PULSOS_POR_GRADO);
    thc = pulsos_a_grados(in->pulsos - pulsos_ofs);

    if (mb_stats.tramas_ok != tramas_ant) { tramas_ant = mb_stats.tramas_ok; ms_sin_maestro = 0; }
    else if (ms_sin_maestro < 60000u) ms_sin_maestro += 15u;

    se.paro = in->paro; se.marcha = in->marcha; se.sensor = in->sensor;
    se.cmd = (uint8_t)regs[R_CMD]; se.modo = modo;
    se.theta = theta; se.u_aplicada = u_ant;
    se.d_cuentas = in->cuentas - cuentas_ant;
    se.ms_sin_maestro = ms_sin_maestro; se.wd_ms = regs[R_WD_MS];
    regs[R_CMD] = 0;                         /* el comando se consume una vez */
    cuentas_ant = in->cuentas;

    est = seg_paso(&seg, &se);

    if (est != est_ant || modo != modo_ant) {          /* cambio sin salto */
        dz_reset(&ctl_dz);
        lqr_reset(&ctl_lqr, theta);
    }
    r = (float)(int16_t)regs[R_SP] * 0.01f;

    if (est == EST_CONTROL) {
        if (modo == 1u)      u = dz_paso(&ctl_dz, r, theta);
        else if (modo == 2u) u = lqr_paso(&ctl_lqr, r, theta);
        else if (modo == 3u) u = (float)(int16_t)regs[R_UMAN];
    }
    omega = (modo == 2u) ? ctl_lqr.xh[1] : (float)se.d_cuentas / CUENTAS_POR_GRADO / TS_S;

    out->u_hz = u;
    out->habilitar = (uint8_t)(est == EST_LISTO || est == EST_CONTROL);

    regs[R_PV] = (uint16_t)a_centesimas(theta);
    regs[R_MV] = (uint16_t)(int16_t)u_ant;            /* lo que esta en el actuador */
    regs[R_DV] = (uint16_t)a_centesimas(thc - theta);
    regs[R_ESTADO] = (uint16_t)est;
    regs[R_FALLA] = seg.falla;
    regs[R_TRAMAS_OK] = mb_stats.tramas_ok;
    regs[R_ERR_CRC] = mb_stats.errores_crc;
    regs[R_EXCEP] = mb_stats.excepciones;
    regs[R_OMEGA] = (uint16_t)a_centesimas(omega * 0.1f);
    regs[R_TCALC] = in->t_calc_us;
    regs[R_MUESTRA]++;

    u_ant = u;
    est_ant = est;
    modo_ant = modo;
}
