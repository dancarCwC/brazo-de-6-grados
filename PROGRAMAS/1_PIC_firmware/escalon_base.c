/*
 * escalon_base.c (v3) - Ensayos escalon y tren de pulsos de la base (eje 1)
 * ETN-902 Lab 5. PIC16F1946. Compila con HI-TECH PICC 9.83 (modo Lite) o XC8.
 *
 * Pines (Informe 2, tabla de pinaje de la tarjeta):
 *   RC2/CCP1  PWM1 -> PUL del driver DM542 (tren de pulsos, 50 %)
 *   RE0       rele KA1 -> giro L
 *   RE1       rele KA2 -> giro R
 *   RB0       fase A del encoder (B y Z no estan cableados) -> conteo x2
 *   RG1/RG2   TX2/RX2 (EUSART2) -> modulo USB-serie Prolific
 *
 * Puerto serie: 115200 baud, 8N1. Ordenes (terminar con Enter):
 *   L500                 escalon de 500 Hz a la izquierda, 1500 ms
 *   R1225 800            escalon de 1225 Hz a la derecha, 800 ms
 *   A500 3000 1000 2     2 pulsos de 3000 ms con 1000 ms de pausa, alternando L y R
 *   L500 1000 500 3      3 pulsos L de 1000 ms con 500 ms de pausa
 *       forma general:  <L|R|A><f_Hz> [t_on_ms] [t_off_ms] [n_pulsos]
 *   S                    detiene el ensayo
 *   ?                    ayuda
 * Cada ensayo: 200 ms en reposo, los pulsos, 500 ms en reposo.
 * Una linea cada TS_MS:  tiempo_ms,frecuencia_hz,cuenta
 *   frecuencia y cuenta con signo: + hacia L, - hacia R.
 * Lineas de control empiezan con '#'. Al final: "# FIN cuenta=..."
 *
 * v3: el encoder se lee por muestreo a 10 kHz con filtro de 2 muestras (antes por
 *     interrupcion en cada flanco: el ruido del motor podia saturar el PIC).
 */

/* ---- compilador: XC8 o HI-TECH PICC 9.83 ---- */
#if defined(__XC8)
#include <xc.h>
#include <stdint.h>
#pragma config FOSC = INTOSC, WDTE = OFF, PWRTE = ON, MCLRE = ON, CP = OFF, CPD = OFF
#pragma config BOREN = ON, CLKOUTEN = OFF, IESO = OFF, FCMEN = OFF
#pragma config WRT = OFF, PLLEN = OFF, STVREN = ON, BORV = LO, LVP = OFF
#define RUTINA_INT  void __interrupt() isr(void)
#else
#include <htc.h>
__CONFIG(0x0FC4);   /* INTOSC, WDT off, PWRT on, MCLR on, CP off, BOR on            */
__CONFIG(0x1EFF);   /* WRT off, PLLEN off (PLL por SW), STVREN on, BORV lo, LVP off */
#define RUTINA_INT  void interrupt isr(void)
typedef unsigned char  uint8_t;
typedef signed char    int8_t;
typedef unsigned int   uint16_t;
typedef signed int     int16_t;
typedef unsigned long  uint32_t;
#endif

/* ============================ AJUSTES ===================================== */
#define TS_MS       5u          /* periodo de muestreo en ms: 2..16 (2 = minimo a 115200) */
#define T_PRE       200u        /* ms en reposo antes del primer pulso */
#define T_POST      500u        /* ms en reposo al final */
#define T_ON_DEF    1500u
#define F_MIN       490u
#define F_MAX       2000u
#define T_MAX       5000u       /* ms maximos por pulso o pausa */
#define N_MAX       10u         /* pulsos maximos por orden */
#define PULSOS_MAX  2000UL      /* recorrido neto maximo en un sentido (~105 grados de base) */

#define KA1         LATEbits.LATE0      /* L */
#define KA2         LATEbits.LATE1      /* R */

/* ------------------------------ variables -------------------------------- */
static volatile int16_t  cuenta = 0;
static volatile int8_t   signo = 1;
static volatile uint8_t  a_ant = 0, a_est = 0;      /* filtro del encoder */
static volatile uint8_t  activo = 0, fin = 0, lista = 0, perdida = 0;
static volatile uint8_t  fase;                      /* 0 pre, 1 pulso, 2 pausa, 3 post */
static volatile uint8_t  k_pul;                     /* pulso en curso */
static volatile uint16_t t_ms, t_fase;              /* tiempo total y restante de la fase */
static volatile uint16_t m_t;
static volatile int16_t  m_u, m_c;
static uint16_t f_act, t_on, t_off;
static uint8_t  n_pul, modo;                        /* modo: 'L', 'R' o 'A' */
static char rx[24];
static uint8_t nrx = 0;

/* ------------------------------ ISR -------------------------------------- */
RUTINA_INT
{
    if (PIR3bits.TMR6IF) {                          /* 10 kHz: encoder */
        uint8_t a;
        PIR3bits.TMR6IF = 0;
        a = PORTBbits.RB0;
        if (a == a_ant && a != a_est) {             /* 2 lecturas iguales = flanco valido */
            a_est = a;
            cuenta += signo;                        /* x2: ambos flancos de A */
        }
        a_ant = a;
    }
    if (PIR3bits.TMR4IF) {                          /* cada TS_MS */
        uint8_t izq;
        PIR3bits.TMR4IF = 0;
        if (activo) {
            t_ms += TS_MS;
            if (t_fase > TS_MS) t_fase -= TS_MS;
            else {                                  /* cambio de fase */
                if (fase == 0 || fase == 2) { fase = 1; t_fase = t_on; }
                else if (fase == 1) {
                    k_pul++;
                    if (k_pul < n_pul && t_off) { fase = 2; t_fase = t_off; }
                    else if (k_pul < n_pul)     { fase = 1; t_fase = t_on; }
                    else                        { fase = 3; t_fase = T_POST; }
                }
                else { activo = 0; fin = 1; }
            }
            izq = (uint8_t)(modo == 'L' || (modo == 'A' && !(k_pul & 1u)));
            if (fase == 1) {
                signo = izq ? 1 : -1;               /* el encoder no da sentido: se toma el ordenado */
                KA1 = izq; KA2 = (uint8_t)!izq;
            } else { KA1 = 0; KA2 = 0; }
            if (lista) perdida = 1;                 /* main no alcanzo a enviar */
            m_t = t_ms;
            m_u = (fase == 1) ? (izq ? (int16_t)f_act : -(int16_t)f_act) : 0;
            m_c = cuenta;
            lista = 1;
        }
    }
}

/* ------------------------------ UART2 ------------------------------------ */
static void tx(char c)          { while (!PIR4bits.TX2IF) { } TX2REG = (uint8_t)c; }
static void txs(const char *s)  { while (*s) tx(*s++); }
static void txn(int16_t v)
{
    char b[6]; uint8_t i = 0; uint16_t u;
    if (v < 0) { tx('-'); u = (uint16_t)(-v); } else u = (uint16_t)v;
    do { b[i++] = (char)('0' + u % 10u); u /= 10u; } while (u);
    while (i) tx(b[--i]);
}
static uint8_t rxc(char *c)
{
    if (RC2STAbits.OERR) { RC2STAbits.CREN = 0; RC2STAbits.CREN = 1; }
    if (!PIR4bits.RC2IF) return 0;
    if (RC2STAbits.FERR) { (void)RC2REG; return 0; }   /* byte con ruido: se descarta */
    *c = (char)RC2REG;
    return 1;
}

/* ------------------------------ PWM / reles ------------------------------ */
static void parar(void)
{
    KA1 = 0; KA2 = 0;
    CCP1CON = 0x00; LATCbits.LATC2 = 0;
}

static void pwm(uint8_t pr2)
{
    uint16_t n = (uint16_t)pr2 + 1u;                /* duty 50 % = 2*(PR2+1) en 10 bits */
    PR2 = pr2;
    CCPR1L = (uint8_t)(n >> 1);
    CCP1CON = (uint8_t)(0x0C | ((n & 1u) ? 0x20 : 0x00));
    TMR2 = 0;
    T2CON = 0x07;                                   /* ON, preescala 1:64 -> 125 kHz */
}

static void ayuda(void)
{
    txs("# Ordenes: L500 | R1225 800 | A500 3000 1000 2 | S   (<L|R|A>f [t_on] [t_off] [n])\r\n");
    txs("# f = 490..2000 Hz. Formato: tiempo_ms,frecuencia_hz,cuenta (+L, -R)\r\n");
}

/* ------------------------------ orden ------------------------------------ */
static uint16_t numero(const char **p)
{
    uint16_t v = 0;
    while (**p == ' ') (*p)++;
    while (**p >= '0' && **p <= '9') { v = (uint16_t)(v * 10u + (uint16_t)(**p - '0')); (*p)++; }
    return v;
}

static void orden(void)
{
    const char *p = rx + 1;
    char c = rx[0];
    uint16_t f, ton, toff, n;
    uint32_t pul, neto;
    uint8_t pr2;
    if (c >= 'a' && c <= 'z') c = (char)(c - 32);
    if (c != 'L' && c != 'R' && c != 'A') { ayuda(); return; }
    f = numero(&p); ton = numero(&p); toff = numero(&p); n = numero(&p);
    if (ton == 0u) ton = T_ON_DEF;
    if (n == 0u) n = 1u;
    pul = (uint32_t)f * ton / 1000u;                /* pulsos por escalon */
    neto = (c == 'A') ? pul * ((n + 1u) / 2u) - pul * (n / 2u) : pul * n;
    if (f < F_MIN || f > F_MAX || ton > T_MAX || toff > T_MAX || n > N_MAX || pul > PULSOS_MAX || neto > PULSOS_MAX) {
        txs("# RECHAZADA: f 490..2000 Hz, t <= 5000 ms, n <= 10, recorrido neto <= 2000 pulsos\r\n") ;
        return;
    }
    pr2 = (uint8_t)((125000UL + f / 2u) / f - 1u);
    f = (uint16_t)((125000UL + (pr2 + 1u) / 2u) / (pr2 + 1u));   /* f real */

    txs("# ENSAYO "); tx(c); tx(' '); txn((int16_t)f); txs(" Hz on="); txn((int16_t)ton);
    txs(" off="); txn((int16_t)toff); txs(" n="); txn((int16_t)n); txs(" Ts="); txn(TS_MS); txs(" ms \r\n");

    pwm(pr2);                                       /* pulsos listos, reles abiertos */
    INTCONbits.GIE = 0;
    modo = (uint8_t)c; f_act = f; t_on = ton; t_off = toff; n_pul = (uint8_t)n;
    cuenta = 0; signo = (c == 'R') ? -1 : 1;
    t_ms = 0; fase = 0; k_pul = 0; t_fase = T_PRE;
    lista = 0; perdida = 0; fin = 0;
    TMR4 = 0; PIR3bits.TMR4IF = 0;
    activo = 1;
    INTCONbits.GIE = 1;
}

/* ------------------------------ init ------------------------------------- */
static void init(void)
{
    OSCCON = 0xF0;                                  /* 8 MHz x PLL = 32 MHz */
    while (!OSCSTATbits.PLLR) { }

    ANSELA = 0; ANSELE = 0; ANSELF = 0; ANSELG = 0;
    LATE = 0;  TRISE = 0x00;                        /* reles KA1-KA7 apagados */
    LATF &= 0xE0; TRISF = 0xE0;                     /* reles KA8-KA12 apagados */
    LATCbits.LATC2 = 0; TRISCbits.TRISC2 = 0;       /* PWM1 */
    APFCONbits.CCP2SEL = 1;                         /* CCP2 en RE7 (como la tarjeta) */
    CCPTMRS0 = 0x00;                                /* CCP1 con Timer2 */

    /* encoder: RB0 entrada con pull-up debil, leido por Timer6 */
    TRISBbits.TRISB0 = 1;
    WPUB = 0x01; OPTION_REGbits.nWPUEN = 0;
    a_ant = a_est = PORTBbits.RB0;

    /* Timer6: 8 MHz / 4 / (199+1) = 10 kHz */
    PR6 = 199; T6CON = 0x05;
    PIR3bits.TMR6IF = 0; PIE3bits.TMR6IE = 1;

    /* Timer4: 125 kHz / 125 = 1 kHz, postescala TS_MS -> 1 interrupcion cada TS_MS */
    PR4 = 124; T4CON = (uint8_t)(((TS_MS - 1u) << 3) | 0x07);
    PIR3bits.TMR4IF = 0; PIE3bits.TMR4IE = 1;

    /* EUSART2: 32e6/(4*(68+1)) = 115942 baud (+0,6 %) */
    TRISGbits.TRISG1 = 0; TRISGbits.TRISG2 = 1;
    BAUD2CONbits.BRG16 = 1; TX2STAbits.BRGH = 1;
    SP2BRGH = 0; SP2BRGL = 68;
    TX2STAbits.SYNC = 0; RC2STAbits.SPEN = 1;
    TX2STAbits.TXEN = 1; RC2STAbits.CREN = 1;

    INTCONbits.PEIE = 1; INTCONbits.GIE = 1;
}

/* ------------------------------ main ------------------------------------- */
void main(void)
{
    char c;
    uint16_t t;
    int16_t u, k;
    uint8_t hay;

    init();
    parar();
    {                                               /* causa del ultimo reinicio (PCON) */
        uint8_t p = PCON;
        txs("\r\n# escalon_base v3 listo, reinicio: ");
        if (!(p & 0x02)) txs("encendido");
        else if (!(p & 0x01)) txs("CAIDA DE TENSION (BOR)");
        else if (!(p & 0x08)) txs("pin MCLR");
        else if (p & 0xC0) txs("pila");
        else txs("otro");
        txs("\r\n");
        PCON = 0x0F;
    }
    ayuda();

    while (1) {
        if (rxc(&c)) {
            if (activo) {
                if (c == 'S' || c == 's') {         /* paro */
                    activo = 0; parar();
                    txs("# DETENIDO\r\n");
                }
            } else if (c == '\r' || c == '\n') {
                if (nrx) { rx[nrx] = 0; orden(); nrx = 0; }
            } else if (nrx < sizeof(rx) - 1u) {
                rx[nrx++] = c;
            }
        }

        INTCONbits.GIE = 0;
        hay = lista; t = m_t; u = m_u; k = m_c; lista = 0;
        INTCONbits.GIE = 1;
        if (hay) { txn((int16_t)t); tx(','); txn(u); tx(','); txn(k); txs("\r\n"); }

        if (fin && !lista) {
            fin = 0; parar();
            INTCONbits.GIE = 0; k = cuenta; INTCONbits.GIE = 1;
            txs("# FIN cuenta="); txn(k);
            if (perdida) txs(" (se perdieron muestras)");
            txs("\r\n");
        }
    }
}
