/*
 * main_pic.c - capa de hardware del control de posicion de la base (eje 1)
 * Brazo XK-LS5B, tarjeta PIC16F1946. Fase III (ETN-902 / ETN-1034 / ETN-1000).
 * Compilar con XC8 (C99) junto con app.c, control.c, seguridad.c y modbus.c.
 *
 * Pines (tabla de pinaje de la tarjeta):
 *   RC2  (33)  PUL del driver DM542 (pulsos generados por DDS en Timer6, GPIO)
 *   RE0  (2)   rele KA1 -> giro L (sentido positivo, igual que en la Fase II)
 *   RE1  (1)   rele KA2 -> giro R
 *   RB0  (48)  fase A del encoder, muestreada a 10 kHz con filtro de 2 muestras
 *   RC4  (35)  START      RC5 (36) STOP      RD0 (58) SENSOR 1 (inductivo)
 *   RC3  (34)  pin de prueba: conmuta en cada muestra (medir Ts con osciloscopio)
 *   RG1/RG2    TX2/RX2 (EUSART2) Modbus RTU 115200 8N1, esclavo 1
 *   RS485_DE   opcional: habilitacion del transceptor MAX485 (definir abajo)
 *
 * Temporizacion:
 *   Timer6  10 kHz  DDS de pulsos, filtro del encoder, silencio de Modbus (t3.5)
 *   Timer4  15 ms   instante de muestreo: congela cuentas, aplica u(k-1), avisa a main
 *   Timer1  1 us    mide el tiempo de calculo de la ley de control
 *   main            calcula la ley (D(z) o LQR) y atiende Modbus
 */
#if defined(__XC8)
#include <xc.h>
#pragma config FOSC = INTOSC, WDTE = OFF, PWRTE = ON, MCLRE = ON, CP = OFF, CPD = OFF
#pragma config BOREN = ON, CLKOUTEN = OFF, IESO = OFF, FCMEN = OFF
#pragma config WRT = OFF, PLLEN = OFF, STVREN = ON, BORV = LO, LVP = OFF
#define RUTINA_INT void __interrupt() isr(void)
#else
#include <htc.h>
__CONFIG(0x0FC4);
__CONFIG(0x1EFF);
#define RUTINA_INT void interrupt isr(void)
#endif

#include "app.h"
#include "modbus.h"

/* ---------------------------- ajustes de la tarjeta ------------------------- */
#define KA1            LATEbits.LATE0          /* L */
#define KA2            LATEbits.LATE1          /* R */
#define PUL            LATCbits.LATC2
#define PIN_PRUEBA     LATCbits.LATC3
/* niveles activos: VERIFICAR en la tarjeta antes de energizar el driver */
#define STOP_ACTIVO    (PORTCbits.RC5 == 0)
#define START_ACTIVO   (PORTCbits.RC4 == 0)
#define SENSOR_ACTIVO  (PORTDbits.RD0 == 0)    /* NJK-5002C NPN NA: baja al detectar */
/* #define RS485_DE    LATCbits.LATC0 */        /* descomentar si se usa MAX485 */

#define FDDS           10000u                  /* frecuencia de Timer6 (Hz) */
#define TICKS_RELE     800u                    /* 80 ms sin pulsos tras cambiar de sentido */
#define TICKS_T35      18u                     /* 1.8 ms de silencio = fin de trama */

/* ----------------------------- variables de la ISR -------------------------- */
static volatile uint16_t f_abs;                /* frecuencia de pulsos actual (Hz)  */
static volatile int8_t   dir;                  /* +1 L, -1 R, 0 ninguno             */
static volatile uint16_t acc;                  /* acumulador de fase del DDS        */
static volatile uint16_t t_rele;               /* ticks de espera por cierre del rele */
static volatile int32_t  cuentas, pulsos;      /* contadores en tiempo real         */
static volatile int32_t  m_cuentas, m_pulsos;  /* congelados en el instante k       */
static volatile uint8_t  a_ant, a_est;         /* filtro del encoder                */
static volatile uint8_t  muestra_lista, sobrecarga;
static volatile int16_t  u_sig;                /* u calculado en k-1, se aplica en k */
static volatile uint8_t  habil;

static volatile uint8_t  rx_buf[MB_MAX_TRAMA];
static volatile uint8_t  rx_n, silencio, trama_lista;
static uint8_t           tx_buf[MB_MAX_TRAMA];
static volatile uint8_t  tx_n, tx_i, tx_fin;

/* aplica la salida en el instante de muestreo (llamada desde la ISR) */
static void aplicar_salida(void)
{
    int16_t u = u_sig;
    int8_t  d;
    if (!habil) {
        f_abs = 0; KA1 = 0; KA2 = 0; dir = 0;
        return;
    }
    d = (u > 0) ? 1 : ((u < 0) ? -1 : 0);
    if (d != 0 && d != dir) {                  /* cambio de sentido: rele nuevo */
        KA1 = 0; KA2 = 0;
        if (d > 0) KA1 = 1; else KA2 = 1;
        dir = d;
        t_rele = TICKS_RELE;
    }
    f_abs = (uint16_t)((u >= 0) ? u : -u);
}

RUTINA_INT
{
    uint8_t a, b;

    /* ---------------- Timer6: 10 kHz ---------------- */
    if (PIR3bits.TMR6IF) {
        PIR3bits.TMR6IF = 0;
        PUL = 0;                                   /* pulso de 100 us */
        if (t_rele) {
            t_rele--;
        } else if (f_abs) {
            acc += f_abs;
            if (acc >= FDDS) {
                acc -= FDDS;
                PUL = 1;
                pulsos += dir;
            }
        }
        a = PORTBbits.RB0;                         /* encoder con filtro de 2 muestras */
        if (a == a_ant && a != a_est) { a_est = a; cuentas += dir; }
        a_ant = a;
        if (rx_n && !trama_lista && ++silencio >= TICKS_T35) trama_lista = 1;
    }

    /* ---------------- Timer4: instante de muestreo (15 ms) ---------------- */
    if (PIR3bits.TMR4IF) {
        PIR3bits.TMR4IF = 0;
        PIN_PRUEBA = !PIN_PRUEBA;
        m_cuentas = cuentas;
        m_pulsos = pulsos;
        aplicar_salida();
        if (muestra_lista) sobrecarga++;           /* main no termino a tiempo */
        muestra_lista = 1;
    }

    /* ---------------- EUSART2: recepcion ---------------- */
    if (PIR4bits.RC2IF) {
        if (RC2STAbits.OERR) { RC2STAbits.CREN = 0; RC2STAbits.CREN = 1; }
        b = RC2REG;
        if (!trama_lista && rx_n < MB_MAX_TRAMA) rx_buf[rx_n++] = b;
        silencio = 0;
    }

    /* ---------------- EUSART2: transmision ---------------- */
    if (PIE4bits.TX2IE && PIR4bits.TX2IF) {
        if (tx_i < tx_n) TX2REG = tx_buf[tx_i++];
        else { PIE4bits.TX2IE = 0; tx_fin = 1; }
    }
}

static void init(void)
{
    OSCCON = 0xF0;                                 /* 8 MHz x PLL = 32 MHz */
    while (!OSCSTATbits.PLLR) {}
    ANSELA = 0; ANSELE = 0; ANSELF = 0; ANSELG = 0;
    LATE = 0; TRISE = 0x00;                        /* reles KA1..KA7 */
    LATF &= 0xE0; TRISF = 0xE0;                    /* reles KA8..KA12 */
    LATCbits.LATC2 = 0; TRISCbits.TRISC2 = 0;      /* PUL */
    LATCbits.LATC3 = 0; TRISCbits.TRISC3 = 0;      /* pin de prueba */
    TRISCbits.TRISC4 = 1; TRISCbits.TRISC5 = 1;    /* START, STOP */
    TRISDbits.TRISD0 = 1;                          /* sensor */
    TRISBbits.TRISB0 = 1; WPUB = 0x01; OPTION_REGbits.nWPUEN = 0;
#ifdef RS485_DE
    RS485_DE = 0; TRISCbits.TRISC0 = 0;
#endif
    /* Timer6: 8 MHz / 4 (pre) / 200 = 10 kHz */
    PR6 = 199; T6CON = 0x05; PIE3bits.TMR6IE = 1;
    /* Timer4: 8 MHz / 64 / 125 = 1 kHz, postscaler 1:15 -> 15 ms */
    PR4 = 124; T4CON = (uint8_t)(((15u - 1u) << 3) | 0x07); PIE3bits.TMR4IE = 1;
    /* Timer1: Fosc/4 con prescaler 1:8 -> 1 us por cuenta */
    T1CON = 0x31;
    /* EUSART2 115200 8N1: 32 MHz / (4 * (68 + 1)) = 115942 baud (+0.6 %) */
    TRISGbits.TRISG1 = 0; TRISGbits.TRISG2 = 1;
    BAUD2CONbits.BRG16 = 1; TX2STAbits.BRGH = 1; SP2BRGH = 0; SP2BRGL = 68;
    TX2STAbits.SYNC = 0; RC2STAbits.SPEN = 1; TX2STAbits.TXEN = 1; RC2STAbits.CREN = 1;
    PIE4bits.RC2IE = 1;
    INTCONbits.PEIE = 1; INTCONbits.GIE = 1;
}

static void iniciar_tx(uint8_t n)
{
#ifdef RS485_DE
    RS485_DE = 1;
#endif
    tx_n = n; tx_i = 0; tx_fin = 0;
    PIE4bits.TX2IE = 1;
}

void main(void)
{
    app_in_t  in;
    app_out_t out;
    uint8_t   start_ant = 0, s, n, i;
    uint8_t   copia[MB_MAX_TRAMA];
    uint16_t  t0, t_calc = 0;

    app_init();
    init();

    for (;;) {
        if (muestra_lista) {
            t0 = TMR1;
            INTCONbits.GIE = 0;                    /* copia atomica de 32 bits */
            in.cuentas = m_cuentas;
            in.pulsos = m_pulsos;
            INTCONbits.GIE = 1;
            in.paro = STOP_ACTIVO;
            s = START_ACTIVO;
            in.marcha = (uint8_t)(s && !start_ant);
            start_ant = s;
            in.sensor = SENSOR_ACTIVO;
            in.t_calc_us = t_calc;
            app_muestra(&in, &out);
            INTCONbits.GIE = 0;
            u_sig = (int16_t)out.u_hz;             /* se aplica en el proximo instante */
            habil = out.habilitar;
            muestra_lista = 0;
            INTCONbits.GIE = 1;
            t_calc = (uint16_t)(TMR1 - t0);
        }
        if (trama_lista) {
            n = rx_n;
            for (i = 0; i < n; i++) copia[i] = rx_buf[i];
            rx_n = 0; silencio = 0;
            trama_lista = 0;
            if (!PIE4bits.TX2IE) {
                n = (uint8_t)mb_procesar(copia, n, tx_buf);
                if (n) iniciar_tx(n);
            }
        }
#ifdef RS485_DE
        if (tx_fin && TX2STAbits.TRMT) { RS485_DE = 0; tx_fin = 0; }
#endif
    }
}
