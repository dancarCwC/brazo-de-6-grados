/*
 * controlador_clasico.c - Control de posicion de la base (eje 1) con un compensador D(z)
 * Brazo XK-LS5B, tarjeta PIC16F1946. Fase III - Laboratorio 6 (ETN-902 / ETN-1034).
 * Archivo unico: se compila solo con XC8 (C99) en MPLAB X.
 *
 * Ley de control (ecuacion de diferencias, Ts = 15 ms):
 *     u(k) = -a1*u(k-1) - a2*u(k-2) + b0*e(k) + b1*e(k-1)
 *     b0 = 64.977, b1 = -54.650, a1 = -0.89845, a2 = 0.013595
 *     e en grados, u en Hz (con signo: + hacia L, - hacia R)
 *
 * Pines:
 *   RC2 (33)  PUL del DM542 (pulsos por acumulador de fase en Timer6, 10 kHz)
 *   RE0 (2)   rele KA1 -> giro L (positivo)      RE1 (1)  rele KA2 -> giro R
 *   RB0 (48)  fase A del encoder (muestreo a 10 kHz, filtro de 2 muestras, x2 = 2.625 ctas/grado)
 *   RD6       fase B (opcional, ver USAR_FASE_B)
 *   RA0 / RA1 botones: consigna +10 / -10 grados (activos en bajo)
 *   RC5 (36)  STOP (activo en bajo) -> corta pulsos y abre reles
 *   RC3 (34)  pin de prueba: conmuta en cada muestra (onda de 30 ms en el osciloscopio)
 *   RG1/RG2   EUSART2, 115200 8N1 (adaptador USB-serie)
 *
 * Puerto serie (terminar con Enter):
 *   A          arrancar el lazo cerrado        P   parar (reles abiertos, u = 0)
 *   S45.5      consigna en grados (-300..300)  Z   poner a cero la posicion actual
 *   M800       frecuencia fija en lazo abierto (Hz con signo, -1225..1225)
 * Una linea por muestra: k,consigna,theta,u,estado   (grados, grados, Hz)
 */
#include <xc.h>
#include <stdint.h>

#pragma config FOSC = INTOSC, WDTE = OFF, PWRTE = ON, MCLRE = ON, CP = OFF, CPD = OFF
#pragma config BOREN = ON, CLKOUTEN = OFF, IESO = OFF, FCMEN = OFF
#pragma config WRT = OFF, PLLEN = OFF, STVREN = ON, BORV = LO, LVP = OFF
/* 8 MHz interno x PLL por software = 32 MHz -> Fcy = 8 MHz */

/* ============================== AJUSTES ==================================== */
#define DZ_B0          64.977441f
#define DZ_B1         -54.649615f
#define DZ_A1         -0.89845395f
#define DZ_A2          0.013595415f

#define CUENTAS_GRADO  2.625f       /* fase A contada en ambos flancos            */
#define U_MAX          1225.0f      /* Hz: por encima el motor pierde pasos        */
#define BANDA_MUERTA   0.5f         /* grados: evita la caza por la cuantizacion   */
#define LIMITE         315.0f       /* grados: recorrido seguro de la base         */
#define SP_MAX         300.0f       /* consigna maxima aceptada                    */
#define PASO_BOTON     10.0f        /* grados por pulsacion de RA0 / RA1           */
#define TICKS_RELE     800u         /* 80 ms sin pulsos al cambiar de sentido      */
/* #define USAR_FASE_B */           /* descomentar si la fase B esta cableada a RD6 */

#define KA1            LATEbits.LATE0
#define KA2            LATEbits.LATE1
#define PUL            LATCbits.LATC2
#define PIN_PRUEBA     LATCbits.LATC3
#define BOTON_MAS      (PORTAbits.RA0 == 0)
#define BOTON_MENOS    (PORTAbits.RA1 == 0)
#define STOP_ACTIVO    (PORTCbits.RC5 == 0)

enum { REPOSO = 0, CONTROL = 1, MANUAL = 2, FALLA = 3 };

/* ============================== VARIABLES ================================== */
static volatile int16_t  cuentas;        /* posicion del encoder                    */
static volatile int16_t  m_cuentas;      /* congelada en el instante de muestreo    */
static volatile uint8_t  a_ant, a_est;   /* filtro del encoder                      */
static volatile int8_t   dir;            /* +1 L, -1 R, 0 sin rele                  */
static volatile uint16_t f_abs;          /* frecuencia aplicada (Hz)                */
static volatile uint16_t acc;            /* acumulador de fase                      */
static volatile uint16_t t_rele;
static volatile int16_t  u_sig;          /* u(k-1): se aplica en el proximo instante */
static volatile uint8_t  muestra;

/* memoria de la ecuacion de diferencias */
static float e1, u1, u2;                 /* e(k-1), u(k-1), u(k-2)                  */

static volatile uint8_t estado = REPOSO;
static float    consigna = 0.0f;
static int16_t  u_manual = 0;
static uint16_t k = 0;

static char     rx[16];
static uint8_t  nrx = 0;

/* ============================== INTERRUPCION =============================== */
void __interrupt() isr(void)
{
    uint8_t a;

    if (PIR3bits.TMR6IF) {                          /* 10 kHz */
        PIR3bits.TMR6IF = 0;
        PUL = 0;                                    /* pulso de 100 us */
        if (t_rele) {
            t_rele--;
        } else if (f_abs) {
            acc += f_abs;
            if (acc >= 10000u) { acc -= 10000u; PUL = 1; }
        }
        a = PORTBbits.RB0;                          /* encoder: filtro de 2 muestras */
        if (a == a_ant && a != a_est) {
            a_est = a;
#ifdef USAR_FASE_B
            if (a ^ PORTDbits.RD6) cuentas++; else cuentas--;
#else
            cuentas += dir;                         /* sentido = rele cerrado */
#endif
        }
        a_ant = a;
    }

    if (PIR3bits.TMR4IF) {                          /* instante de muestreo, 15 ms */
        PIR3bits.TMR4IF = 0;
        PIN_PRUEBA = !PIN_PRUEBA;
        m_cuentas = cuentas;
        {                                           /* aplica u(k-1) */
            int16_t u = u_sig;
            int8_t d = (u > 0) ? 1 : ((u < 0) ? -1 : 0);
            if (d != 0 && d != dir) {
                KA1 = 0; KA2 = 0;
                if (d > 0) KA1 = 1; else KA2 = 1;
                dir = d;
                t_rele = TICKS_RELE;
            }
            f_abs = (uint16_t)((u >= 0) ? u : -u);
            if (estado == REPOSO || estado == FALLA) { KA1 = 0; KA2 = 0; dir = 0; f_abs = 0; }
        }
        muestra = 1;
    }
}

/* ============================== UART ======================================= */
static void tx(char c) { while (!TX2STAbits.TRMT) {} TX2REG = c; }
static void txs(const char *s) { while (*s) tx(*s++); }

static void txn(int32_t v)                       /* entero con signo */
{
    char b[11];
    uint8_t i = 0;
    if (v < 0) { tx('-'); v = -v; }
    do { b[i++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (i) tx(b[--i]);
}

static void txf(float v)                         /* dos decimales */
{
    int32_t c = (int32_t)(v * 100.0f + (v >= 0 ? 0.5f : -0.5f));
    if (c < 0) { tx('-'); c = -c; }
    txn(c / 100); tx('.');
    tx((char)('0' + (c % 100) / 10)); tx((char)('0' + c % 10));
}

static float leer_num(const char *s)             /* "-45.5" -> -45.5 */
{
    float v = 0.0f, f = 0.1f;
    int8_t sg = 1;
    if (*s == '-') { sg = -1; s++; }
    while (*s >= '0' && *s <= '9') v = v * 10.0f + (float)(*s++ - '0');
    if (*s == '.') { s++; while (*s >= '0' && *s <= '9') { v += f * (float)(*s++ - '0'); f *= 0.1f; } }
    return sg * v;
}

static void orden(void)
{
    float v;
    switch (rx[0]) {
    case 'A': case 'a':
        if (estado != FALLA) { e1 = u1 = u2 = 0.0f; estado = CONTROL; }
        break;
    case 'P': case 'p':
        estado = REPOSO; break;
    case 'S': case 's':
        v = leer_num(&rx[1]);
        if (v <= SP_MAX && v >= -SP_MAX) consigna = v; else txs("# consigna fuera de rango\r\n");
        break;
    case 'Z': case 'z':
        INTCONbits.GIE = 0; cuentas = 0; INTCONbits.GIE = 1;
        consigna = 0.0f; if (estado == FALLA) estado = REPOSO;
        break;
    case 'M': case 'm':
        v = leer_num(&rx[1]);
        if (v > U_MAX) v = U_MAX;
        if (v < -U_MAX) v = -U_MAX;
        u_manual = (int16_t)v; estado = MANUAL;
        break;
    default:
        txs("# ordenes: A, P, S<grados>, Z, M<Hz>\r\n");
    }
}

static void leer_serie(void)
{
    char c;
    if (RC2STAbits.OERR) { RC2STAbits.CREN = 0; RC2STAbits.CREN = 1; }
    while (PIR4bits.RC2IF) {
        c = RC2REG;
        if (c == '\r' || c == '\n') {
            if (nrx) { rx[nrx] = 0; orden(); nrx = 0; }
        } else if (nrx < sizeof(rx) - 1) {
            rx[nrx++] = c;
        }
    }
}

/* ============================== CONTROLADOR ================================ */
static float dz_paso(float e)
{
    float u;
    if (e < BANDA_MUERTA && e > -BANDA_MUERTA) {    /* llego: memoria a cero */
        e1 = u1 = u2 = 0.0f;
        return 0.0f;
    }
    u = -DZ_A1 * u1 - DZ_A2 * u2 + DZ_B0 * e + DZ_B1 * e1;
    if (u > U_MAX) u = U_MAX;                       /* saturacion */
    if (u < -U_MAX) u = -U_MAX;
    e1 = e;                                         /* anti-windup: guarda u saturado */
    u2 = u1;
    u1 = u;
    return u;
}

static void init(void)
{
    OSCCON = 0xF0;                                  /* 8 MHz x PLL = 32 MHz */
    while (!OSCSTATbits.PLLR) {}
    ANSELA = 0; ANSELE = 0; ANSELF = 0; ANSELG = 0;
    TRISA = 0xFF;                                   /* botones */
    LATE = 0; TRISE = 0x00;                         /* reles KA1..KA7 abiertos */
    LATF &= 0xE0; TRISF = 0xE0;                     /* reles KA8..KA12 abiertos */
    LATCbits.LATC2 = 0; TRISCbits.TRISC2 = 0;       /* PUL */
    LATCbits.LATC3 = 0; TRISCbits.TRISC3 = 0;       /* pin de prueba */
    TRISCbits.TRISC5 = 1;                           /* STOP */
    TRISBbits.TRISB0 = 1; WPUB = 0x01; OPTION_REGbits.nWPUEN = 0;
    TRISDbits.TRISD6 = 1;
    /* Timer6: 8 MHz / 4 / 200 = 10 kHz */
    PR6 = 199; T6CON = 0x05; PIE3bits.TMR6IE = 1;
    /* Timer4: 8 MHz / 64 / 125 = 1 kHz, postscaler 1:15 -> 15 ms */
    PR4 = 124; T4CON = (uint8_t)((14u << 3) | 0x07); PIE3bits.TMR4IE = 1;
    /* EUSART2 115200 8N1 */
    TRISGbits.TRISG1 = 0; TRISGbits.TRISG2 = 1;
    BAUD2CONbits.BRG16 = 1; TX2STAbits.BRGH = 1; SP2BRGH = 0; SP2BRGL = 68;
    TX2STAbits.SYNC = 0; RC2STAbits.SPEN = 1; TX2STAbits.TXEN = 1; RC2STAbits.CREN = 1;
    INTCONbits.PEIE = 1; INTCONbits.GIE = 1;
}

void main(void)
{
    float theta, u = 0.0f;
    uint8_t mas_ant = 0, menos_ant = 0, b;
    int16_t c;

    init();
    txs("# controlador clasico D(z), Ts = 15 ms. Ordenes: A, P, S<grados>, Z, M<Hz>\r\n");
    txs("# k,consigna,theta,u,estado\r\n");

    for (;;) {
        leer_serie();
        if (!muestra) continue;

        INTCONbits.GIE = 0; c = m_cuentas; INTCONbits.GIE = 1;
        theta = (float)c / CUENTAS_GRADO;

        /* botones: +-10 grados por pulsacion (flanco) */
        b = BOTON_MAS;
        if (b && !mas_ant && consigna + PASO_BOTON <= SP_MAX) consigna += PASO_BOTON;
        mas_ant = b;
        b = BOTON_MENOS;
        if (b && !menos_ant && consigna - PASO_BOTON >= -SP_MAX) consigna -= PASO_BOTON;
        menos_ant = b;

        /* seguridad */
        if (STOP_ACTIVO) estado = REPOSO;
        if (theta > LIMITE || theta < -LIMITE) estado = FALLA;

        switch (estado) {
        case CONTROL: u = dz_paso(consigna - theta); break;
        case MANUAL:  u = (float)u_manual;          break;
        default:      u = 0.0f; e1 = u1 = u2 = 0.0f; break;
        }

        INTCONbits.GIE = 0;
        u_sig = (int16_t)u;                         /* se aplica en el proximo instante */
        muestra = 0;
        INTCONbits.GIE = 1;

        txn(k++); tx(','); txf(consigna); tx(','); txf(theta); tx(',');
        txn((int32_t)u); tx(','); txn(estado); txs("\r\n");
    }
}
