/*
 * robot_completo_reconstruido.c
 * Reconstruccion en C de robot_completo.hex (y de pid_base_v3.hex) a partir del
 * desensamblado y de la ejecucion instruccion por instruccion del .hex en un emulador.
 *
 * NO es el codigo fuente original: los nombres de variables y funciones son inventados.
 * Lo que si corresponde al .hex: registros configurados, constantes, orden de las
 * operaciones de la ley de control y el comportamiento observado.
 * Compilador original: XC8 (float IEEE de 32 bits). Dispositivo: PIC16F1946.
 *
 * Diferencias de pid_base_v3.hex respecto de este archivo:
 *   - solo controla la base (no tiene los botones ni los reles de los ejes 2 a 6);
 *   - velocidad de la rampa de consigna: 30 grados/s (aqui 55 grados/s);
 *   - no tiene el limitador de variacion de +-250 Hz por muestra;
 *   - lee el nivel de la fase A desde el bit INTEDG en lugar de RB0.
 */
#include <xc.h>
#include <stdint.h>

/* CONFIG1 = 0xCFC1, CONFIG2 = 0xDFFF (leidos del .hex) */
#pragma config FOSC = XT, WDTE = OFF, PWRTE = ON, MCLRE = ON, CP = OFF, CPD = OFF
#pragma config BOREN = ON, CLKOUTEN = OFF, IESO = OFF, FCMEN = OFF
#pragma config WRT = OFF, PLLEN = ON, STVREN = ON, BORV = LO, LVP = OFF
/* Cristal de 4 MHz x PLL = 16 MHz -> Fcy = 4 MHz (coincide con la constante 62500). */

/* ------------------------------------------------------------- constantes */
#define CUENTAS_GRADO   2.625f      /* encoder: flancos de A, sentido con B (RD6)     */
#define K_PLANTA        0.0527f     /* grados/s por Hz (modelo de la Fase II)         */
#define TS              0.02f       /* periodo de control: 20 ms                      */
#define V_RAMPA         55.0f       /* grados/s de la rampa de consigna (v3: 30)      */
#define KP_C            30.4762f    /* Hz por cuenta  = 80 Hz/grado                   */
#define KI_C            7.61905f    /* Hz/(cuenta*s)  = 20 Hz/(grado*s)               */
#define E_INTEGRA       26.25f      /* solo integra si |e| <= 10 grados (26.25 ctas)  */
#define I_MAX           600.0f      /* limite del integrador (Hz)                     */
#define SP_MAX          315.0f      /* limite de consigna EN CUENTAS (= 120 grados)   */
#define F_MAX           1225.0f     /* saturacion de frecuencia                        */
#define F_MIN           245.0f      /* minimo del PWM (62500/256): por debajo, parar  */
#define DU_MAX          250.0f      /* variacion maxima por muestra (solo robot)      */
#define F_JOG           1225.0f     /* frecuencia de los ejes 2 a 6 en modo manual    */

/* ------------------------------------------------------------- variables */
static volatile int16_t  cuenta;        /* posicion del encoder (cuentas)            */
static volatile uint8_t  tic_ms;        /* contador de 1 ms                           */
static volatile uint8_t  muestra;       /* bandera de 20 ms                           */
static uint8_t  modo;                   /* 0 manual / detenido, 1 lazo cerrado        */
static float    sp_rampa;               /* consigna que avanza con la rampa (cuentas) */
static float    sp_final;               /* consigna alcanzada al soltar el boton      */
static float    integral;               /* termino integral (Hz)                      */
static float    u_ant;                  /* frecuencia de la muestra anterior (robot)  */
static int8_t   dir_jog;                /* +1 RA0, -1 RA1, 0 ninguno                  */

/* ------------------------------------------------------------- interrupcion */
void __interrupt() isr(void)
{
    uint8_t a, b;
    if (INTCONbits.INTE && INTCONbits.INTF) {          /* flanco de la fase A (RB0) */
        a = PORTBbits.RB0;
        INTCONbits.INTF = 0;
        b = PORTDbits.RD6;                             /* fase B                     */
        if (a ^ b) cuenta++; else cuenta--;
        OPTION_REGbits.INTEDG = !a;                    /* espera el flanco contrario */
    }
    if (PIE3bits.TMR6IE && PIR3bits.TMR6IF) {          /* cada 1 ms                  */
        PIR3bits.TMR6IF = 0;
        if (++tic_ms >= 20) { tic_ms = 0; muestra = 1; }   /* Ts = 20 ms              */
    }
}

/* ------------------------------------------------------------- actuador */
static void frecuencia(float f)          /* f en Hz (positiva) */
{
    uint8_t pr = (uint8_t)(62500.0f / f - 1.0f);  /* 16 MHz / 4 / 64 = 62500 Hz */
    PR2 = pr;  CCPR1L = pr >> 1;                   /* PWM1 al 50 %              */
    PR4 = pr;  CCPR2L = pr >> 1;                   /* PWM2 al 50 %              */
    T2CON = 0x07;  T4CON = 0x07;                   /* prescaler 1:64, encendido */
}

static void reles_base(int8_t s)          /* KA1 = RE0 (L), KA2 = RE1 (R) */
{
    LATEbits.LATE0 = (s > 0);
    LATEbits.LATE1 = (s < 0);
}

static void detener(void)
{
    LATE = 0; LATF = 0;                    /* abre todos los reles */
    modo = 0;
    integral = 0.0f;
}

/* ------------------------------------------------------------- control de la base */
static void control_base(void)
{
    float e, u, u_ff, f;

    /* botones de la base: RA0 avanza, RA1 retrocede (activos en bajo) */
    dir_jog = 0;
    if (!PORTAbits.RA0) dir_jog = 1;
    else if (!PORTAbits.RA1) dir_jog = -1;

    if (modo != 1) {
        if (dir_jog == 0) return;
        /* primera pulsacion: toma la posicion actual como consigna y cierra el lazo */
        sp_rampa = sp_final = (float)cuenta;
        integral = 0.0f;
        modo = 1;
    }

    /* 1. generador de trayectoria: mientras el boton esta presionado la consigna
          avanza a V_RAMPA; al soltarlo queda fija */
    if (dir_jog) {
        sp_rampa += dir_jog * CUENTAS_GRADO * V_RAMPA * TS;
        if (sp_rampa >  SP_MAX) sp_rampa =  SP_MAX;     /* OJO: 315 CUENTAS = 120 grados */
        if (sp_rampa < -SP_MAX) sp_rampa = -SP_MAX;
        sp_final = sp_rampa;
        u_ff = dir_jog * (CUENTAS_GRADO * V_RAMPA / CUENTAS_GRADO) / K_PLANTA; /* = V/K Hz */
    } else {
        u_ff = 0.0f;
    }

    /* 2. error de posicion en cuentas */
    e = sp_rampa - (float)cuenta;

    /* 3. integral con integracion condicional y limite (anti-windup) */
    if (e <= E_INTEGRA && e >= -E_INTEGRA) {
        integral += KI_C * e * TS;
        if (integral >  I_MAX) integral =  I_MAX;
        if (integral < -I_MAX) integral = -I_MAX;
    }

    /* 4. ley PI + prealimentacion de velocidad */
    u = KP_C * e + integral + u_ff;

    /* 5. limitador de variacion (solo robot_completo) */
    if (u > u_ant + DU_MAX) u = u_ant + DU_MAX;
    if (u < u_ant - DU_MAX) u = u_ant - DU_MAX;
    u_ant = u;

    /* 6. saturacion y frecuencia minima del PWM */
    f = (u >= 0.0f) ? u : -u;
    if (f > F_MAX) f = F_MAX;
    if (f < F_MIN) {                       /* por debajo de 245 Hz no hay pulsos */
        reles_base(0);
        return;
    }
    frecuencia(f);
    reles_base(u > 0.0f ? 1 : -1);
}

/* ------------------------------------------------------------- ejes 2 a 6 (lazo abierto) */
static void ejes_manuales(void)
{
    /* cada par de botones cierra un rele de sentido; pulsos fijos de 1225 Hz */
    LATEbits.LATE3 = !PORTAbits.RA2;  LATEbits.LATE2 = !PORTAbits.RA3;   /* eje 2: KA4/KA3  */
    LATEbits.LATE4 = !PORTAbits.RA4;  LATEbits.LATE5 = !PORTAbits.RA5;   /* eje 3: KA5/KA6  */
    LATEbits.LATE6 = !PORTBbits.RB1;  LATFbits.LATF0 = !PORTBbits.RB2;   /* eje 4: KA7/KA8  */
    LATFbits.LATF1 = !PORTBbits.RB3;  LATFbits.LATF2 = !PORTBbits.RB4;   /* eje 5: KA9/KA10 */
    LATFbits.LATF4 = !PORTBbits.RB5;  LATFbits.LATF3 = !PORTCbits.RC0;   /* eje 6: KA12/KA11 */
    if (!PORTAbits.RA2 || !PORTAbits.RA3 || !PORTAbits.RA4 || !PORTAbits.RA5 ||
        !PORTBbits.RB1 || !PORTBbits.RB2 || !PORTBbits.RB3 || !PORTBbits.RB4 ||
        !PORTBbits.RB5 || !PORTCbits.RC0)
        frecuencia(F_JOG);
}

/* ------------------------------------------------------------- inicializacion */
static void init(void)
{
    ANSELA = 0; ANSELE = 0; ANSELF = 0; ANSELG = 0;
    TRISA = 0xFF; TRISB = 0xFF; TRISD = 0xFF;          /* botones y encoder       */
    TRISCbits.TRISC5 = 1; TRISCbits.TRISC0 = 1;        /* STOP y boton del eje 6  */
    LATE = 0; LATF = 0; TRISE = 0; TRISF = 0;          /* reles KA1..KA12         */
    TRISCbits.TRISC2 = 0; TRISEbits.TRISE7 = 0;        /* PWM1 (RC2), PWM2 (RE7)  */
    CCP1CON = 0x0F; CCP2CON = 0x0F;                    /* modo PWM                */
    CCPTMRS0 = 0x04;                                   /* CCP1<-Timer2, CCP2<-Timer4 */
    APFCON = 0x04;                                     /* valor tomado del .hex   */
    frecuencia(500.0f);                                /* arranca con 500 Hz      */
    OPTION_REGbits.INTEDG = !PORTBbits.RB0;
    INTCONbits.INTF = 0; INTCONbits.INTE = 1;          /* encoder por INT (RB0)   */
    T6CON = 0x06; PR6 = 249;                           /* 4 MHz/16/250 = 1 kHz    */
    PIR3bits.TMR6IF = 0; PIE3bits.TMR6IE = 1;
    cuenta = 0;
    INTCONbits.PEIE = 1; INTCONbits.GIE = 1;
}

void main(void)
{
    init();
    for (;;) {
        if (!PORTCbits.RC5 && modo) detener();         /* STOP (activo en bajo)   */
        if (muestra) {
            muestra = 0;
            control_base();
            ejes_manuales();
        }
    }
}
