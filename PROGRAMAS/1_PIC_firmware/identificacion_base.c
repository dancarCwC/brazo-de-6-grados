/*
 * identificacion_base.c
 * Firmware de identificacion del eje 1 (base) del brazo XK-LS5B
 * PIC16F1946, cristal de 4 MHz, MPLAB X + compilador XC8 (v2.x)
 *
 * QUE HACE
 *   - Genera un numero EXACTO de pulsos de paso (modo P) o pulsos durante un
 *     tiempo fijo (modo E, escalon) por CCP1 (RC2, pin 33) o CCP2 (RE7, pin 59).
 *   - Activa el rele de la base: KA1 (RE0, pin 2) en un sentido y KA2 (RE1,
 *     pin 1) en el otro, igual que el firmware original.
 *   - Cuenta los flancos del canal A del encoder en RB0/INT (pin 48).
 *   - Cada Ts = 10 ms envia por la EUSART2 (TX2 = RG1 pin 4, RX2 = RG2 pin 5)
 *     una linea "cuentas_encoder,pulsos_enviados".
 *   - El boton STOP del tablero (RC5, pin 36) aborta cualquier prueba.
 *
 * COMANDOS (texto, terminados en Enter; 38400 baudios, 8N1)
 *   C1 / C2      elegir la salida de pulsos de la base: CCP1 (pin 33) o CCP2 (pin 59)
 *   Fpr,ps       frecuencia de pulsos: f = 1 000 000 / presc / (pr + 1)
 *                ps: 0 = 1:1, 1 = 1:4, 2 = 1:16, 3 = 1:64   (ej. F50,3 = 306 Hz)
 *   D1 / D-1     sentido: D1 = rele KA1 (base izquierda), D-1 = rele KA2 (derecha)
 *   Pn           mover EXACTAMENTE n pulsos (1..30000) y devolver lo medido
 *   En           escalon: pulsos continuos durante n milisegundos (1..5000)
 *   Z            poner en cero el contador del encoder
 *   S            detener todo
 *   ?            estado actual
 *
 * RESPUESTAS
 *   #INI,modo,Ts_ms,ps,pr,sentido,canal,objetivo,muestras_previas   (inicio de prueba)
 *   cuentas,pulsos                                                  (una linea cada Ts)
 *   R,pulsos_enviados,cuentas_encoder                               (fin de prueba)
 *   OK / !ERR / !STOP
 */

#include <xc.h>
#include <stdint.h>

/* ---- Bits de configuracion: los mismos del firmware original (0x3CE1 / 0x3FFF) ---- */
#pragma config FOSC = XT, WDTE = OFF, PWRTE = OFF, MCLRE = ON, CP = OFF, CPD = OFF
#pragma config BOREN = NSLEEP, CLKOUTEN = OFF, IESO = ON, FCMEN = ON
#pragma config WRT = OFF, PLLEN = ON, STVREN = ON, BORV = LO, LVP = ON

#define _XTAL_FREQ 4000000UL

/* ================== OPCIONES ================== */
#define BAUDIOS_38400     1    /* 1: 38400 bd (recomendado), 0: 9600 bd (usar TS_MS >= 20) */
#define TS_MS             10   /* periodo de muestreo, 1..60 ms */
#define ENCODER_X2        1    /* 1: cuenta flancos de subida y de bajada del canal A */
#define PULLUP_RB0        1    /* 1: pull-up interna en RB0 (salida NPN colector abierto) */
#define MUESTRAS_ANTES    20   /* muestras en reposo antes de mover (200 ms) */
#define MUESTRAS_DESPUES  60   /* muestras despues de parar, para ver el asentamiento */
#define MAX_PULSOS        30000u
#define MAX_MS_ESCALON    5000u

/* ================== PINES ================== */
#define REL_BASE_IZQ   LATEbits.LATE0   /* KA1, pin 2  */
#define REL_BASE_DER   LATEbits.LATE1   /* KA2, pin 1  */
#define BTN_STOP       PORTCbits.RC5    /* pin 36, presionado = 0 */

/* ================== VARIABLES COMPARTIDAS CON LA INTERRUPCION ================== */
volatile int32_t  cuentas = 0;          /* posicion del encoder */
volatile int8_t   sentido = 1;          /* +1 o -1, lo fija el comando D */
volatile uint16_t pulsos = 0;           /* pulsos de paso enviados en la prueba */
volatile uint16_t pulsos_objetivo = 0;  /* 0 = sin limite (modo E) */
volatile uint8_t  corriendo = 0;        /* 1 mientras se cuentan pulsos */
volatile uint8_t  ultimo = 0;           /* ya se programo duty 0: el siguiente periodo no tiene pulso */
volatile uint8_t  fin_pulsos = 0;       /* el tren de pulsos termino */
volatile uint8_t  tick = 0;             /* paso un periodo de muestreo */
volatile uint8_t  canal = 1;            /* 1 = CCP1/Timer2, 2 = CCP2/Timer4 */

uint8_t pr_actual = 50;                 /* por defecto el mismo PWM del firmware original */
uint8_t ps_actual = 3;                  /* 1:64 -> 1e6/64/51 = 306 Hz */

#define T1_RECARGA ((uint16_t)(65536UL - (uint32_t)TS_MS * 1000UL + 2u))

/* ================== CONTROL DEL TREN DE PULSOS ================== */
static void duty(uint8_t valor)        /* valor de CCPRxL; DCxB = 00 */
{
    if (canal == 1) { CCPR1L = valor; }
    else            { CCPR2L = valor; }
}

static void apagar_pwm(void)
{
    CCP1CON = 0x00; CCP2CON = 0x00;     /* el pin vuelve al latch, que esta en 0 */
    LATCbits.LATC2 = 0; LATEbits.LATE7 = 0;
    T2CONbits.TMR2ON = 0; T4CONbits.TMR4ON = 0;
    PIE1bits.TMR2IE = 0; PIE3bits.TMR4IE = 0;
}

/* Cada interrupcion de periodo coincide con el flanco de subida de un pulso
   (si el duty del periodo no es 0). */
static void periodo_pwm(void)
{
    if (!corriendo) return;
    if (ultimo) {                       /* este periodo ya salio con duty 0 */
        apagar_pwm();
        corriendo = 0;
        ultimo = 0;
        fin_pulsos = 1;
        return;
    }
    pulsos++;
    if (pulsos_objetivo != 0u && pulsos >= pulsos_objetivo) {
        duty(0);                        /* se aplica en el periodo siguiente: */
        ultimo = 1;                     /* el pulso actual termina completo   */
    }
}

void __interrupt() isr(void)
{
    if (INTCONbits.INTF) {              /* flanco del canal A del encoder (pin 48) */
        INTCONbits.INTF = 0;
        cuentas += sentido;
#if ENCODER_X2
        OPTION_REGbits.INTEDG = !OPTION_REGbits.INTEDG;
#endif
    }
    if (PIE1bits.TMR2IE && PIR1bits.TMR2IF) { PIR1bits.TMR2IF = 0; periodo_pwm(); }
    if (PIE3bits.TMR4IE && PIR3bits.TMR4IF) { PIR3bits.TMR4IF = 0; periodo_pwm(); }
    if (PIR1bits.TMR1IF) {              /* base de tiempo de muestreo */
        PIR1bits.TMR1IF = 0;
        T1CONbits.TMR1ON = 0;
        TMR1 += T1_RECARGA;
        T1CONbits.TMR1ON = 1;
        tick = 1;
    }
}

/* Deja el PWM corriendo con duty 0 (sin pulsos) para arrancar limpio */
static void armar_pwm(void)
{
    apagar_pwm();
    corriendo = 0; ultimo = 0; fin_pulsos = 0;
    if (canal == 1) {
        PR2 = pr_actual;
        CCPR1L = 0;
        CCP1CON = 0x0C;                 /* PWM, DC1B = 00 */
        TMR2 = 0;
        T2CON = (uint8_t)(0x04 | (ps_actual & 0x03));   /* TMR2ON + prescaler */
        PIR1bits.TMR2IF = 0;
        PIE1bits.TMR2IE = 1;
    } else {
        PR4 = pr_actual;
        CCPR2L = 0;
        CCP2CON = 0x0C;
        TMR4 = 0;
        T4CON = (uint8_t)(0x04 | (ps_actual & 0x03));
        PIR3bits.TMR4IF = 0;
        PIE3bits.TMR4IE = 1;
    }
}

/* Empieza a contar pulsos justo despues de un inicio de periodo, para que no
   se pierda ni se cuente de mas el primer pulso. */
static void iniciar_pulsos(uint16_t objetivo)
{
    INTCONbits.GIE = 0;
    pulsos = 0;
    pulsos_objetivo = objetivo;
    if (canal == 1) {
        PIR1bits.TMR2IF = 0;
        while (!PIR1bits.TMR2IF) { }    /* espera un inicio de periodo */
        PIR1bits.TMR2IF = 0;
    } else {
        PIR3bits.TMR4IF = 0;
        while (!PIR3bits.TMR4IF) { }
        PIR3bits.TMR4IF = 0;
    }
    duty((uint8_t)(((uint16_t)pr_actual + 1u) >> 1));   /* 50 %, desde el periodo siguiente */
    corriendo = 1;
    INTCONbits.GIE = 1;
}

/* Termina el tren de pulsos al final del pulso en curso */
static void pedir_parada(void)
{
    INTCONbits.GIE = 0;
    if (corriendo && !ultimo) { duty(0); ultimo = 1; }
    INTCONbits.GIE = 1;
}

static void parada_inmediata(void)
{
    INTCONbits.GIE = 0;
    apagar_pwm();
    corriendo = 0; ultimo = 0; fin_pulsos = 1;
    INTCONbits.GIE = 1;
    REL_BASE_IZQ = 0; REL_BASE_DER = 0;
}

/* ================== UART (EUSART2) ================== */
static void uart_iniciar(void)
{
    TRISGbits.TRISG1 = 0;               /* TX2 */
    TRISGbits.TRISG2 = 1;               /* RX2 */
    TX2STAbits.SYNC = 0;
    TX2STAbits.TX9 = 0;
    TX2STAbits.BRGH = 1;
#if BAUDIOS_38400
    BAUD2CONbits.BRG16 = 1;             /* 4 MHz / (4 * 26) = 38 462 bd (0.2 % de error) */
    SP2BRGH = 0; SP2BRGL = 25;
#else
    BAUD2CONbits.BRG16 = 1;             /* 4 MHz / (4 * 104) = 9615 bd */
    SP2BRGH = 0; SP2BRGL = 103;
#endif
    RC2STAbits.SPEN = 1;
    RC2STAbits.CREN = 1;
    TX2STAbits.TXEN = 1;
}

static void tx(char c)
{
    while (!PIR4bits.TX2IF) { }
    TX2REG = c;
}

static void tx_texto(const char *s)
{
    while (*s) tx(*s++);
}

static void tx_num(int32_t n)
{
    char buf[11];
    uint8_t i = 0;
    uint32_t u;
    if (n < 0) { tx('-'); u = (uint32_t)(-n); } else { u = (uint32_t)n; }
    do { buf[i++] = (char)('0' + (u % 10u)); u /= 10u; } while (u != 0u);
    while (i) tx(buf[--i]);
}

static void tx_fin(void) { tx('\r'); tx('\n'); }

/* ================== INICIALIZACION ================== */
static void puertos_iniciar(void)
{
    ANSELA = 0; ANSELE = 0; ANSELF = 0; ANSELG = 0;
    TRISA = 0xFF;                       /* pulsadores M01..M06 */
    TRISB = 0xFF;                       /* RB0 = encoder A, RB1..RB5 pulsadores */
    TRISC = 0xFF;                       /* RC5 = STOP */
    LATCbits.LATC2 = 0; TRISCbits.TRISC2 = 0;      /* CCP1, pin 33 */
    LATE = 0; TRISE = 0x00;             /* reles KA1..KA7 y CCP2 (RE7) apagados */
    LATF = 0; TRISF = 0x00;             /* reles KA8..KA12 apagados */
    CCPTMRS0 = 0x04;                    /* CCP1 -> Timer2, CCP2 -> Timer4 (como el original) */
    APFCON = 0x04;                      /* CCP2 en RE7 (como el original) */
}

static void encoder_iniciar(void)
{
#if PULLUP_RB0
    OPTION_REGbits.nWPUEN = 0;
    WPUB = 0x01;                        /* solo RB0 */
#endif
    OPTION_REGbits.INTEDG = 1;
    INTCONbits.INTF = 0;
    INTCONbits.INTE = 1;
}

static void timer1_iniciar(void)
{
    T1CON = 0x00;                       /* Fosc/4 = 1 MHz, 1:1 */
    TMR1 = T1_RECARGA;
    PIR1bits.TMR1IF = 0;
    PIE1bits.TMR1IE = 1;
    T1CONbits.TMR1ON = 1;
}

/* ================== PRUEBAS ================== */
enum { REPOSO, PREVIO, MOVIENDO, POSTERIOR };
static uint8_t  estado = REPOSO;
static uint8_t  modo = 'P';
static uint16_t k = 0;                  /* muestras dentro de la fase */
static uint16_t objetivo_pulsos = 0;
static uint16_t duracion_ms = 0;

static void enviar_muestra(void)
{
    int32_t n; uint16_t p;
    INTCONbits.GIE = 0;
    n = cuentas; p = pulsos;
    INTCONbits.GIE = 1;
    tx_num(n); tx(','); tx_num(p); tx_fin();
}

static void empezar_prueba(uint8_t m, uint16_t valor)
{
    modo = m;
    if (m == 'P') { objetivo_pulsos = valor; duracion_ms = 0; }
    else          { objetivo_pulsos = 0;     duracion_ms = valor; }
    tx_texto("#INI,"); tx((char)m); tx(',');
    tx_num(TS_MS); tx(','); tx_num(ps_actual); tx(','); tx_num(pr_actual); tx(',');
    tx_num(sentido); tx(','); tx_num(canal); tx(','); tx_num(valor); tx(',');
    tx_num(MUESTRAS_ANTES); tx_fin();
    INTCONbits.GIE = 0; pulsos = 0; INTCONbits.GIE = 1;
    k = 0;
    estado = PREVIO;
}

static void terminar_prueba(void)
{
    int32_t n; uint16_t p;
    REL_BASE_IZQ = 0; REL_BASE_DER = 0;
    INTCONbits.GIE = 0; n = cuentas; p = pulsos; INTCONbits.GIE = 1;
    tx_texto("R,"); tx_num(p); tx(','); tx_num(n); tx_fin();
    estado = REPOSO;
}

static void abortar(void)
{
    parada_inmediata();
    tx_texto("!STOP"); tx_fin();
    estado = REPOSO;
}

/* Se llama una vez por periodo de muestreo */
static void paso_prueba(void)
{
    if (estado == REPOSO) return;
    enviar_muestra();
    k++;
    switch (estado) {
    case PREVIO:
        if (k == MUESTRAS_ANTES - 5) armar_pwm();
        if (k == MUESTRAS_ANTES - 3) {          /* rele 30 ms antes de los pulsos */
            if (sentido > 0) { REL_BASE_DER = 0; REL_BASE_IZQ = 1; }
            else             { REL_BASE_IZQ = 0; REL_BASE_DER = 1; }
        }
        if (k == MUESTRAS_ANTES) {
            iniciar_pulsos(objetivo_pulsos);
            k = 0;
            estado = MOVIENDO;
        }
        break;
    case MOVIENDO:
        if (modo == 'E' && (uint32_t)k * TS_MS >= duracion_ms) pedir_parada();
        if (fin_pulsos) { k = 0; estado = POSTERIOR; }
        break;
    case POSTERIOR:
        if (k >= MUESTRAS_DESPUES) terminar_prueba();
        break;
    }
}

/* ================== COMANDOS ================== */
static char linea[20];
static uint8_t largo = 0;

static uint8_t leer_numero(const char *s, int32_t *v)
{
    int32_t n = 0; uint8_t neg = 0, hay = 0;
    if (*s == '-') { neg = 1; s++; } else if (*s == '+') { s++; }
    while (*s >= '0' && *s <= '9') { n = n * 10 + (*s - '0'); s++; hay = 1; if (n > 100000) return 0; }
    *v = neg ? -n : n;
    return hay;
}

static const char *despues_coma(const char *s)
{
    while (*s && *s != ',') s++;
    return (*s == ',') ? s + 1 : 0;
}

static void ok(void)  { tx_texto("OK"); tx_fin(); }
static void err(void) { tx_texto("!ERR"); tx_fin(); }

static void ejecutar(void)
{
    int32_t a = 0, b = 0;
    const char *p2;
    char c = linea[0];
    if (c >= 'a' && c <= 'z') c = (char)(c - 32);

    if (c == 'S') { if (estado != REPOSO) abortar(); else { parada_inmediata(); ok(); } return; }
    if (estado != REPOSO) { err(); return; }        /* ocupado: solo se acepta S */

    switch (c) {
    case 'C':
        if (leer_numero(&linea[1], &a) && (a == 1 || a == 2)) { canal = (uint8_t)a; ok(); } else err();
        break;
    case 'F':
        p2 = despues_coma(&linea[1]);
        if (leer_numero(&linea[1], &a) && p2 && leer_numero(p2, &b) && a >= 3 && a <= 255 && b >= 0 && b <= 3) {
            pr_actual = (uint8_t)a; ps_actual = (uint8_t)b; ok();
        } else err();
        break;
    case 'D':
        if (leer_numero(&linea[1], &a) && (a == 1 || a == -1)) {
            INTCONbits.GIE = 0; sentido = (int8_t)a; INTCONbits.GIE = 1; ok();
        } else err();
        break;
    case 'P':
        if (leer_numero(&linea[1], &a) && a >= 1 && a <= (int32_t)MAX_PULSOS) empezar_prueba('P', (uint16_t)a); else err();
        break;
    case 'E':
        if (leer_numero(&linea[1], &a) && a >= 1 && a <= (int32_t)MAX_MS_ESCALON) empezar_prueba('E', (uint16_t)a); else err();
        break;
    case 'Z':
        INTCONbits.GIE = 0; cuentas = 0; INTCONbits.GIE = 1; ok();
        break;
    case '?':
        tx_texto("#EST,"); tx_num(canal); tx(','); tx_num(pr_actual); tx(','); tx_num(ps_actual);
        tx(','); tx_num(sentido); tx(','); enviar_muestra();
        break;
    default:
        err();
    }
}

static void leer_uart(void)
{
    char c;
    if (RC2STAbits.OERR) { RC2STAbits.CREN = 0; RC2STAbits.CREN = 1; }
    while (PIR4bits.RC2IF) {
        c = RC2REG;
        if (c == '\r' || c == '\n') {
            if (largo) { linea[largo] = 0; ejecutar(); largo = 0; }
        } else if (largo < sizeof(linea) - 1u) {
            linea[largo++] = c;
        }
    }
}

/* ================== PROGRAMA PRINCIPAL ================== */
void main(void)
{
    puertos_iniciar();
    uart_iniciar();
    encoder_iniciar();
    timer1_iniciar();
    INTCONbits.PEIE = 1;
    INTCONbits.GIE = 1;

    tx_texto("#ID,BASE-XKLS5B,v1,Ts="); tx_num(TS_MS); tx_fin();

    while (1) {
        leer_uart();
        if (estado != REPOSO && BTN_STOP == 0) abortar();   /* STOP del tablero */
        if (tick) { tick = 0; paso_prueba(); }
    }
}
