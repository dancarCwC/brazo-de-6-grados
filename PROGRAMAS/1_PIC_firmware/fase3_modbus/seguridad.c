/* seguridad.c - maquina de estados de seguridad
 *
 *  REPOSO --arrancar/START--> LISTO --modo!=0--> CONTROL
 *  CONTROL --modo=0--> LISTO ;  LISTO/CONTROL --parar--> REPOSO
 *  LISTO/CONTROL --limite|sensor|atasco|watchdog--> FALLA
 *  cualquier estado --STOP--> EMERGENCIA
 *  FALLA/EMERGENCIA --reconocer (condicion despejada)--> REPOSO
 */
#include "seguridad.h"

void seg_init(seg_t *s) { s->est = EST_REPOSO; s->falla = F_NINGUNA; s->n_atasco = 0; }

static uint8_t evaluar_fallas(seg_t *s, const seg_entradas_t *in)
{
    if (in->theta > LIMITE_GRADOS || in->theta < -LIMITE_GRADOS) return F_LIMITE;
    if (in->sensor) return F_SENSOR;
    if ((in->u_aplicada > ATASCO_U_MIN || in->u_aplicada < -ATASCO_U_MIN) && in->d_cuentas == 0) {
        if (++s->n_atasco >= ATASCO_MUESTRAS) return F_ATASCO;
    } else {
        s->n_atasco = 0;
    }
    if (in->wd_ms != 0u && in->ms_sin_maestro > in->wd_ms) return F_WATCHDOG;
    return F_NINGUNA;
}

estado_t seg_paso(seg_t *s, const seg_entradas_t *in)
{
    uint8_t f;

    if (in->paro) {                       /* maxima prioridad */
        s->est = EST_EMERGENCIA;
        s->falla = F_PARO;
        return s->est;
    }

    switch (s->est) {
    case EST_REPOSO:
        s->n_atasco = 0;
        if (in->cmd == CMD_ARRANCAR || in->marcha) s->est = EST_LISTO;
        break;

    case EST_LISTO:
    case EST_CONTROL:
        f = evaluar_fallas(s, in);
        if (f != F_NINGUNA) {
            s->est = EST_FALLA;
            s->falla = f;
        } else if (in->cmd == CMD_PARAR) {
            s->est = EST_REPOSO;
        } else {
            s->est = (in->modo != 0u) ? EST_CONTROL : EST_LISTO;
        }
        break;

    case EST_FALLA:
    case EST_EMERGENCIA:
        /* solo sale con reconocimiento y si la causa ya no esta presente */
        if (in->cmd == CMD_RECONOCER && !in->sensor &&
            in->theta <= LIMITE_GRADOS && in->theta >= -LIMITE_GRADOS) {
            s->est = EST_REPOSO;
            s->falla = F_NINGUNA;
            s->n_atasco = 0;
        }
        break;

    default:
        s->est = EST_FALLA;
        break;
    }
    return s->est;
}
