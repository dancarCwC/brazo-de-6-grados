/* app.h - logica de la planta: mapa de registros, modos y seguridad (portable) */
#ifndef APP_H
#define APP_H
#include <stdint.h>
#include "control.h"
#include "seguridad.h"

/* Mapa de registros de retencion: direccion Modbus = 40001 + indice */
enum {
    R_PV = 0,        /* 40001 posicion medida, 0.01 grados            (L)  */
    R_MV,            /* 40002 frecuencia aplicada, Hz con signo        (L)  */
    R_DV,            /* 40003 deslizamiento ordenado-medido, 0.01 grados(L) */
    R_SP,            /* 40004 consigna, 0.01 grados                    (L/E)*/
    R_ESTADO,        /* 40005 estado de la maquina de seguridad         (L) */
    R_MODO,          /* 40006 0 sin control, 1 D(z), 2 LQR, 3 manual  (L/E) */
    R_UMAN,          /* 40007 frecuencia en modo manual, Hz           (L/E) */
    R_FALLA,         /* 40008 codigo de falla                           (L) */
    R_CMD,           /* 40009 1 arrancar, 2 parar, 3 reconocer, 4 re-referenciar (E) */
    R_TRAMAS_OK,     /* 40010 */
    R_ERR_CRC,       /* 40011 */
    R_EXCEP,         /* 40012 */
    R_OMEGA,         /* 40013 velocidad estimada, 0.1 grados/s          (L) */
    R_TCALC,         /* 40014 tiempo de calculo de la ley, us           (L) */
    R_WD_MS,         /* 40015 watchdog de comunicacion, ms (0 = off)  (L/E) */
    R_MUESTRA,       /* 40016 contador de muestras (detecta duplicados) (L) */
    R_DZ_B0 = 16,    /* 40017..40024 b0 b1 a1 a2  (float32, 2 registros) */
    R_LQR_K1 = 24,   /* 40025..40034 K1 K2 K3 K4 Kr (float32)            */
    R_VERSION = 34,  /* 40035 version de firmware 0x0300                 */
    N_REGS = 35
};

#define SP_MAX_CENT 30000          /* consigna limitada a +-300 grados */
#define WD_MAX_MS   10000u

typedef struct {
    int32_t  cuentas;     /* cuentas del encoder (con signo)  */
    int32_t  pulsos;      /* pulsos emitidos (con signo)      */
    uint8_t  paro;        /* boton STOP                        */
    uint8_t  marcha;      /* flanco de START                   */
    uint8_t  sensor;      /* sensor de fin de carrera          */
    uint16_t t_calc_us;   /* medido por el hardware            */
} app_in_t;

typedef struct {
    float   u_hz;         /* frecuencia con signo a aplicar en la proxima muestra */
    uint8_t habilitar;    /* 1: driver y reles habilitados                        */
} app_out_t;

extern uint16_t regs[N_REGS];
extern seg_t    seg;
extern dz_t     ctl_dz;
extern lqr_t    ctl_lqr;

void app_init(void);
void app_muestra(const app_in_t *in, app_out_t *out);

#endif
