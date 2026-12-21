/* seguridad.h - maquina de estados de seguridad (red de Petri de la Fase III) */
#ifndef SEGURIDAD_H
#define SEGURIDAD_H
#include "tipos.h"

typedef enum {
    EST_REPOSO = 0,      /* actuador deshabilitado, reles abiertos            */
    EST_LISTO = 1,       /* habilitado, u = 0, esperando modo de control      */
    EST_CONTROL = 2,     /* lazo cerrado (D(z) o LQR) o frecuencia manual     */
    EST_FALLA = 3,       /* falla de proceso: corta pulsos, requiere reconocer */
    EST_EMERGENCIA = 4   /* paro de emergencia enclavado                      */
} estado_t;

enum { F_NINGUNA = 0, F_LIMITE = 1, F_SENSOR = 2, F_ATASCO = 3, F_WATCHDOG = 4, F_PARO = 5 };
enum { CMD_NINGUNO = 0, CMD_ARRANCAR = 1, CMD_PARAR = 2, CMD_RECONOCER = 3, CMD_REREFERENCIAR = 4 };

#define LIMITE_GRADOS     315.0f   /* limite de software del eje       */
#define ATASCO_U_MIN      200.0f   /* Hz: por encima se exige movimiento */
#define ATASCO_MUESTRAS   20u      /* 20 x 15 ms = 300 ms sin cuentas   */

typedef struct {
    uint8_t  paro;          /* boton STOP presionado (1)                    */
    uint8_t  marcha;        /* flanco del boton START                       */
    uint8_t  sensor;        /* sensor inductivo de fin de carrera activo    */
    uint8_t  cmd;           /* comando recibido por Modbus                  */
    uint8_t  modo;          /* 0 sin control, 1 D(z), 2 LQR, 3 manual       */
    float    theta;         /* posicion medida (grados)                     */
    float    u_aplicada;    /* frecuencia aplicada en el periodo anterior   */
    int32_t  d_cuentas;     /* cuentas del encoder en el ultimo periodo     */
    uint16_t ms_sin_maestro;/* tiempo desde la ultima trama valida          */
    uint16_t wd_ms;         /* tiempo limite del watchdog (0 = desactivado) */
} seg_entradas_t;

typedef struct {
    estado_t est;
    uint8_t  falla;
    uint8_t  n_atasco;
} seg_t;

void     seg_init(seg_t *s);
estado_t seg_paso(seg_t *s, const seg_entradas_t *in);

#endif
