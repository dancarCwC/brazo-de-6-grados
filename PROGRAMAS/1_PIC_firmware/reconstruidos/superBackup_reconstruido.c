/*
 * superBackup_reconstruido.c
 * Brazo robotico de 6 GDL (XK-JS5B) - Modo manual + control desde la PC
 * PIC16F1946 - HI-TECH C 9.83 (tambien compila en XC8 en modo C90 "legacy")
 *
 * Reconstruido a partir de superBackup.hex. Hace exactamente lo mismo que el
 * programa grabado; solo cambian los nombres, que ahora dicen que es cada cosa.
 * Los pines y reles siguen el pinaje de la tarjeta (PINAJE PIC16F1946.pdf).
 *
 * Funcionamiento:
 *  - Al encender configura puertos, dos PWM (tren de pulsos de los drivers) y
 *    la UART2 a 2400 baudios, y envia "BRAZO LISTO".
 *  - Selector AUT/MAN (pin 29) en MANUAL: cada rele se activa mientras se
 *    mantiene presionado su pulsador del tablero O mientras la PC lo ordena.
 *  - La PC envia una letra: MAYUSCULA activa el movimiento, minuscula lo
 *    detiene y 'S' detiene todo.
 *  - STOP (pin 36) borra las ordenes de la PC y apaga todos los reles.
 */
#include <pic.h>

__CONFIG(0x3CE1);   // Oscilador XT (cristal), watchdog apagado, MCLR activo,
                    // sin proteccion de codigo, brown-out activo

#define _XTAL_FREQ 4000000      // cristal de 4 MHz

/* ===================================================================
 *  ENTRADAS: pulsadores del tablero (valen 0 cuando se presionan)
 * =================================================================== */
#define BTN_BASE_IZQ        RA0     // M01  - pin 24
#define BTN_BASE_DER        RA1     // M02  - pin 23
#define BTN_HOMBRO_ARRIBA   RA2     // M03  - pin 22
#define BTN_HOMBRO_ABAJO    RA3     // M04  - pin 21
#define BTN_CODO_ARRIBA     RA4     // M05  - pin 28
#define BTN_CODO_ABAJO      RA5     // M06  - pin 27
#define BTN_MUNECA_ARRIBA   RB1     // M07  - pin 47
#define BTN_MUNECA_ABAJO    RB2     // M08  - pin 46
#define BTN_GIRO_IZQ        RB3     // M09  - pin 45  (giro de muneca)
#define BTN_GIRO_DER        RB4     // M010 - pin 44
#define BTN_PINZA_CERRAR    RB5     // M011 - pin 43
#define BTN_PINZA_ABRIR     RC0     // M012 - pin 30

#define SEL_AUTOMATICO      RC1     // AUT/MAN - pin 29  (0 = manual, 1 = automatico)
#define BTN_RESET           RC3     // RESET   - pin 34  (no se usa en este programa)
#define BTN_START           RC4     // START   - pin 35  (no se usa en este programa)
#define BTN_STOP            RC5     // STOP    - pin 36  (0 = presionado)

#define PRESIONADO  0               // los pulsadores son activos en bajo

/* ===================================================================
 *  SALIDAS: reles KA que habilitan cada movimiento (1 = activado)
 * =================================================================== */
#define REL_BASE_IZQ        RE0     // KA1  - pin 2
#define REL_BASE_DER        RE1     // KA2  - pin 1
#define REL_HOMBRO_ABAJO    RE2     // KA3  - pin 64
#define REL_HOMBRO_ARRIBA   RE3     // KA4  - pin 63
#define REL_CODO_ARRIBA     RE4     // KA5  - pin 62
#define REL_CODO_ABAJO      RE5     // KA6  - pin 61
#define REL_MUNECA_ARRIBA   RE6     // KA7  - pin 60
#define REL_MUNECA_ABAJO    RF0     // KA8  - pin 18
#define REL_GIRO_IZQ        RF1     // KA9  - pin 17
#define REL_GIRO_DER        RF2     // KA10 - pin 16
#define REL_PINZA_ABRIR     RF3     // KA11 - pin 15
#define REL_PINZA_CERRAR    RF4     // KA12 - pin 14

/* ===================================================================
 *  ORDENES RECIBIDAS DE LA PC (1 = moverse, 0 = quieto)
 * =================================================================== */
unsigned char pc_base_izq       = 0;    // 'A' / 'a'
unsigned char pc_base_der       = 0;    // 'B' / 'b'
unsigned char pc_hombro_arriba  = 0;    // 'C' / 'c'
unsigned char pc_hombro_abajo   = 0;    // 'D' / 'd'
unsigned char pc_codo_arriba    = 0;    // 'E' / 'e'
unsigned char pc_codo_abajo     = 0;    // 'F' / 'f'
unsigned char pc_muneca_arriba  = 0;    // 'G' / 'g'
unsigned char pc_muneca_abajo   = 0;    // 'H' / 'h'
unsigned char pc_giro_izq       = 0;    // 'I' / 'i'
unsigned char pc_giro_der       = 0;    // 'J' / 'j'
unsigned char pc_pinza_cerrar   = 0;    // 'K' / 'k'
unsigned char pc_pinza_abrir    = 0;    // 'L' / 'l'

/* ===================================================================
 *  UART2 hacia la PC: TX2 = RG1, RX2 = RG2
 *  SP2BRGL = 103, BRGH = 1, cristal de 4 MHz  ->  2400 baudios
 * =================================================================== */
void uart_enviar_caracter(char dato)
{
    while(!TX2IF);              // esperar a que se libere el transmisor
    TX2REG = dato;
}

void uart_enviar_texto(const char *texto)
{
    while(*texto)
    {
        uart_enviar_caracter(*texto++);
    }
}

void uart_iniciar(void)
{
    ANSELG = 0x00;              // puerto G digital

    TRISG1 = 0;                 // RG1 = TX2 (salida)
    TRISG2 = 1;                 // RG2 = RX2 (entrada)

    TX2STAbits.SYNC = 0;        // modo asincrono
    TX2STAbits.TX9  = 0;        // 8 bits de datos
    TX2STAbits.BRGH = 1;        // alta velocidad

    BAUD2CONbits.BRG16 = 0;     // generador de baudios de 8 bits

    SP2BRGH = 0;
    SP2BRGL = 103;              // 2400 baudios (con 25 serian 9600)

    RC2STAbits.SPEN = 1;        // habilitar el puerto serie
    RC2STAbits.CREN = 1;        // recepcion continua

    TX2STAbits.TXEN = 1;        // habilitar transmision
}

/* ===================================================================
 *  PWM: tren de pulsos (senal PUL) para los drivers de los motores
 *  4 MHz/4 / 16 / (50+1) = 1.23 kHz, 50 % de servicio
 * =================================================================== */
#define PWM_PERIODO     50
#define PWM_SERVICIO    25

void pwm_iniciar(void)
{
    // PWM1: CCP1 con Timer2, sale por RC2 (pin 33)
    PR2      = PWM_PERIODO;
    CCP1CON  = 0x0F;            // modo PWM
    CCPR1L   = PWM_SERVICIO;
    CCPTMRS0 = 0x00;            // CCP1 usa Timer2
    T2CON    = 0x07;            // Timer2 encendido, preescalador 1:16
    TRISC2   = 0;

    // PWM2: CCP2 con Timer4, sale por RE7 (pin 59)
    PR4      = PWM_PERIODO;
    CCP2CON  = 0x0F;            // modo PWM
    CCPR2L   = PWM_SERVICIO;
    CCPTMRS0 = 0x04;            // CCP2 usa Timer4
    T4CON    = 0x07;            // Timer4 encendido, preescalador 1:16
    APFCON   = 0x04;            // CCP2 por el pin RE7
    TRISE7   = 0;
}

/* ===================================================================
 *  PUERTOS
 * =================================================================== */
void puertos_iniciar(void)
{
    ANSELA = 0x00;              // todos los pines como digitales
    ANSELE = 0x00;
    ANSELF = 0x00;
    ANSELG = 0x00;

    TRISA = 0xFF;               // pulsadores M01..M06
    TRISB = 0xFF;               // pulsadores M07..M011
                                // (TRISD no se configura: los sensores no se usan)
    TRISC0 = 1;                 // pulsador M012
    TRISC1 = 1;                 // selector AUT/MAN
    TRISC3 = 1;                 // RESET
    TRISC4 = 1;                 // START
    TRISC5 = 1;                 // STOP

    TRISE = 0x00;               // reles KA1..KA7
    TRISF = 0x00;               // reles KA8..KA12

    PORTE = 0x00;               // todos los reles apagados
    PORTF = 0x00;
}

/* ===================================================================
 *  CONTROL DESDE LA PC
 *  MAYUSCULA = activar, minuscula = detener, 'S' = detener todo
 * =================================================================== */
void control_desde_pc(void)
{
    char letra;

    if(RC2STAbits.OERR)         // se perdio un dato: reiniciar la recepcion
    {
        RC2STAbits.CREN = 0;
        RC2STAbits.CREN = 1;
    }

    if(RC2IF)                   // llego una letra
    {
        letra = RC2REG;

        switch(letra)
        {
        case 'A': pc_base_izq = 1;       break;
        case 'a': pc_base_izq = 0;       break;
        case 'B': pc_base_der = 1;       break;
        case 'b': pc_base_der = 0;       break;
        case 'C': pc_hombro_arriba = 1;  break;
        case 'c': pc_hombro_arriba = 0;  break;
        case 'D': pc_hombro_abajo = 1;   break;
        case 'd': pc_hombro_abajo = 0;   break;
        case 'E': pc_codo_arriba = 1;    break;
        case 'e': pc_codo_arriba = 0;    break;
        case 'F': pc_codo_abajo = 1;     break;
        case 'f': pc_codo_abajo = 0;     break;
        case 'G': pc_muneca_arriba = 1;  break;
        case 'g': pc_muneca_arriba = 0;  break;
        case 'H': pc_muneca_abajo = 1;   break;
        case 'h': pc_muneca_abajo = 0;   break;
        case 'I': pc_giro_izq = 1;       break;
        case 'i': pc_giro_izq = 0;       break;
        case 'J': pc_giro_der = 1;       break;
        case 'j': pc_giro_der = 0;       break;
        case 'K': pc_pinza_cerrar = 1;   break;
        case 'k': pc_pinza_cerrar = 0;   break;
        case 'L': pc_pinza_abrir = 1;    break;
        case 'l': pc_pinza_abrir = 0;    break;
        case 'S':                       // detener todo
            pc_base_izq = 0;
            pc_base_der = 0;
            pc_hombro_arriba = 0;
            pc_hombro_abajo = 0;
            pc_codo_arriba = 0;
            pc_codo_abajo = 0;
            pc_muneca_arriba = 0;
            pc_muneca_abajo = 0;
            pc_giro_izq = 0;
            pc_giro_der = 0;
            pc_pinza_cerrar = 0;
            pc_pinza_abrir = 0;
            PORTE = 0;
            PORTF = 0;
            break;
        }
    }
}

/* ===================================================================
 *  CONTROL MANUAL: el rele se activa si su pulsador esta presionado
 *  O si la PC lo ordeno
 * =================================================================== */
void control_manual(void)
{
    REL_BASE_IZQ      = ((BTN_BASE_IZQ      == PRESIONADO) || pc_base_izq);
    REL_BASE_DER      = ((BTN_BASE_DER      == PRESIONADO) || pc_base_der);

    REL_HOMBRO_ARRIBA = ((BTN_HOMBRO_ARRIBA == PRESIONADO) || pc_hombro_arriba);
    REL_HOMBRO_ABAJO  = ((BTN_HOMBRO_ABAJO  == PRESIONADO) || pc_hombro_abajo);

    REL_CODO_ARRIBA   = ((BTN_CODO_ARRIBA   == PRESIONADO) || pc_codo_arriba);
    REL_CODO_ABAJO    = ((BTN_CODO_ABAJO    == PRESIONADO) || pc_codo_abajo);

    REL_MUNECA_ARRIBA = ((BTN_MUNECA_ARRIBA == PRESIONADO) || pc_muneca_arriba);
    REL_MUNECA_ABAJO  = ((BTN_MUNECA_ABAJO  == PRESIONADO) || pc_muneca_abajo);

    REL_GIRO_IZQ      = ((BTN_GIRO_IZQ      == PRESIONADO) || pc_giro_izq);
    REL_GIRO_DER      = ((BTN_GIRO_DER      == PRESIONADO) || pc_giro_der);

    REL_PINZA_CERRAR  = ((BTN_PINZA_CERRAR  == PRESIONADO) || pc_pinza_cerrar);
    REL_PINZA_ABRIR   = ((BTN_PINZA_ABRIR   == PRESIONADO) || pc_pinza_abrir);
}

/* ===================================================================
 *  PROGRAMA PRINCIPAL
 * =================================================================== */
void main(void)
{
    puertos_iniciar();
    pwm_iniciar();
    uart_iniciar();

    uart_enviar_texto("BRAZO LISTO\r\n");

    while(1)
    {
        control_desde_pc();

        if(BTN_STOP == PRESIONADO)      // STOP: borrar ordenes y apagar reles
        {
            pc_base_izq = 0;
            pc_base_der = 0;
            pc_hombro_arriba = 0;
            pc_hombro_abajo = 0;
            pc_codo_arriba = 0;
            pc_codo_abajo = 0;
            pc_muneca_arriba = 0;
            pc_muneca_abajo = 0;
            pc_giro_izq = 0;
            pc_giro_der = 0;
            pc_pinza_cerrar = 0;
            pc_pinza_abrir = 0;

            PORTE = 0;
            PORTF = 0;
        }

        if(SEL_AUTOMATICO == 0)         // selector en MANUAL
        {
            control_manual();
        }
        // En esta version no hay modo automatico: con el selector en AUT
        // los reles se quedan como estaban.
    }
}
