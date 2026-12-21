/* test_host.c - pruebas unitarias del firmware portable en la PC
 * gcc -std=c99 -Wall -Wextra -I.. ../control.c ../seguridad.c ../modbus.c ../app.c test_host.c -lm
 */
#include <stdio.h>
#include <string.h>
#include <math.h>
#include "../app.h"
#include "../modbus.h"
#include "../coeficientes.h"

static int fallos = 0, total = 0;
#define CHECK(c, msg) do { total++; if (!(c)) { fallos++; printf("  FALLA: %s (linea %d)\n", msg, __LINE__); } } while (0)

static uint16_t trama(uint8_t *b, uint16_t n)          /* agrega CRC */
{
    uint16_t c = mb_crc16(b, n);
    b[n] = (uint8_t)(c & 0xFF); b[n + 1] = (uint8_t)(c >> 8);
    return (uint16_t)(n + 2);
}

static void test_crc(void)
{
    /* vector de referencia de la especificacion: 01 03 00 00 00 0A -> CRC C5CD (bajo primero CD C5) */
    uint8_t q[] = {0x01, 0x03, 0x00, 0x00, 0x00, 0x0A};
    uint16_t c = mb_crc16(q, 6);
    printf("CRC16(01 03 00 00 00 0A) = %04X\n", c);
    CHECK(c == 0xCDC5, "CRC de referencia");
}

static void test_modbus(void)
{
    uint8_t q[64], r[128];
    uint16_t n, m;
    app_init();
    memset(&mb_stats, 0, sizeof mb_stats);

    /* FC06: escribir consigna 45.00 grados */
    q[0] = 1; q[1] = 6; q[2] = 0; q[3] = R_SP; q[4] = 0x11; q[5] = 0x94;   /* 4500 */
    n = trama(q, 6);
    m = mb_procesar(q, n, r);
    CHECK(m == 8 && memcmp(q, r, 8) == 0, "FC06 responde eco");
    CHECK((int16_t)regs[R_SP] == 4500, "FC06 escribe SP");

    /* FC03: leer 40001..40006 */
    q[0] = 1; q[1] = 3; q[2] = 0; q[3] = 0; q[4] = 0; q[5] = 6;
    n = trama(q, 6);
    m = mb_procesar(q, n, r);
    CHECK(m == 3 + 12 + 2 && r[2] == 12, "FC03 longitud");
    CHECK(mb_crc16(r, m) == 0, "FC03 CRC de la respuesta");
    CHECK(((r[3 + 6] << 8) | r[4 + 6]) == 4500, "FC03 lee SP");

    /* consigna fuera de rango -> excepcion 03 */
    q[0] = 1; q[1] = 6; q[2] = 0; q[3] = R_SP; q[4] = 0x7F; q[5] = 0xFF;
    n = trama(q, 6);
    m = mb_procesar(q, n, r);
    CHECK(m == 5 && r[1] == 0x86 && r[2] == MB_EXC_VALOR, "SP fuera de rango");
    CHECK((int16_t)regs[R_SP] == 4500, "SP no cambia ante excepcion");

    /* escritura en registro de solo lectura -> excepcion 02 */
    q[0] = 1; q[1] = 6; q[2] = 0; q[3] = R_PV; q[4] = 0; q[5] = 1;
    n = trama(q, 6);
    m = mb_procesar(q, n, r);
    CHECK(r[1] == 0x86 && r[2] == MB_EXC_DIRECCION, "PV es solo lectura");

    /* funcion no soportada -> excepcion 01 */
    q[0] = 1; q[1] = 5; q[2] = 0; q[3] = 0; q[4] = 0xFF; q[5] = 0;
    n = trama(q, 6);
    m = mb_procesar(q, n, r);
    CHECK(r[1] == 0x85 && r[2] == MB_EXC_FUNCION, "FC05 no soportada");

    /* CRC corrupto -> sin respuesta y contador */
    q[0] = 1; q[1] = 3; q[2] = 0; q[3] = 0; q[4] = 0; q[5] = 2;
    n = trama(q, 6);
    q[7] ^= 0x55;
    m = mb_procesar(q, n, r);
    CHECK(m == 0 && mb_stats.errores_crc == 1, "CRC corrupto descartado");

    /* otra direccion -> silencio */
    q[0] = 2; q[1] = 3; q[2] = 0; q[3] = 0; q[4] = 0; q[5] = 2;
    n = trama(q, 6);
    CHECK(mb_procesar(q, n, r) == 0 && mb_stats.ajenas == 1, "trama ajena");

    /* FC16: escribir b0 como float 50.0 (0x42480000) y verificar */
    q[0] = 1; q[1] = 0x10; q[2] = 0; q[3] = R_DZ_B0; q[4] = 0; q[5] = 2; q[6] = 4;
    q[7] = 0x42; q[8] = 0x48; q[9] = 0x00; q[10] = 0x00;
    n = trama(q, 11);
    m = mb_procesar(q, n, r);
    CHECK(m == 8 && fabsf(ctl_dz.b0 - 50.0f) < 1e-6f, "FC16 escribe b0 float");

    /* FC16 atomica: un valor invalido en el bloque no escribe nada */
    q[0] = 1; q[1] = 0x10; q[2] = 0; q[3] = R_SP; q[4] = 0; q[5] = 3; q[6] = 6;
    q[7] = 0; q[8] = 100;  q[9] = 0; q[10] = 1;  q[11] = 0; q[12] = 9;  /* modo 9 invalido */
    n = trama(q, 13);
    m = mb_procesar(q, n, r);
    CHECK(r[1] == 0x90 && (int16_t)regs[R_SP] == 4500, "FC16 atomica");
    printf("Modbus: tramas_ok=%u errores_crc=%u excepciones=%u ajenas=%u\n",
           mb_stats.tramas_ok, mb_stats.errores_crc, mb_stats.excepciones, mb_stats.ajenas);
}

static void test_dz(void)
{
    dz_t c;
    float u0, u1;
    dz_init(&c, DZ_B0, DZ_B1, DZ_A1, DZ_A2);
    u0 = dz_paso(&c, 10.0f, 0.0f);
    u1 = dz_paso(&c, 10.0f, 1.0f);
    /* u(0) = b0*10 ; u(1) = -a1*u0 + b0*9 + b1*10 */
    CHECK(fabsf(u0 - DZ_B0 * 10.0f) < 1e-3f, "D(z) primera muestra");
    CHECK(fabsf(u1 - (-DZ_A1 * u0 + DZ_B0 * 9.0f + DZ_B1 * 10.0f)) < 1e-2f, "D(z) segunda muestra");
    CHECK(dz_paso(&c, 10.0f, 9.7f) == 0.0f, "banda muerta");
    CHECK(fabsf(dz_paso(&c, 100.0f, 0.0f) - U_MAX_HZ) < 1e-3f, "saturacion");
    printf("D(z): u0=%.3f u1=%.3f\n", u0, u1);
}

static void test_seguridad(void)
{
    app_in_t in;
    app_out_t out;
    memset(&in, 0, sizeof in);
    app_init();
    regs[R_WD_MS] = 0;
    app_muestra(&in, &out);
    CHECK(seg.est == EST_REPOSO && !out.habilitar, "arranca en REPOSO");
    regs[R_CMD] = CMD_ARRANCAR; app_muestra(&in, &out);
    CHECK(seg.est == EST_LISTO && out.habilitar, "REPOSO -> LISTO");
    regs[R_MODO] = 1; regs[R_SP] = 2000; app_muestra(&in, &out);
    CHECK(seg.est == EST_CONTROL && out.u_hz > 0, "LISTO -> CONTROL");
    /* atasco: se manda frecuencia y el encoder no cambia durante 300 ms */
    { int k; for (k = 0; k < 25; k++) app_muestra(&in, &out); }
    CHECK(seg.est == EST_FALLA && seg.falla == F_ATASCO && out.u_hz == 0.0f && !out.habilitar,
          "deteccion de atasco corta pulsos");
    regs[R_CMD] = CMD_RECONOCER; app_muestra(&in, &out);
    CHECK(seg.est == EST_REPOSO, "reconocer falla");
    /* paro de emergencia */
    regs[R_CMD] = CMD_ARRANCAR; app_muestra(&in, &out);
    in.paro = 1; app_muestra(&in, &out);
    CHECK(seg.est == EST_EMERGENCIA && !out.habilitar, "STOP -> EMERGENCIA");
    regs[R_CMD] = CMD_RECONOCER; app_muestra(&in, &out);
    CHECK(seg.est == EST_EMERGENCIA, "no sale con STOP presionado");
    in.paro = 0; regs[R_CMD] = CMD_RECONOCER; app_muestra(&in, &out);
    CHECK(seg.est == EST_REPOSO, "sale al soltar STOP y reconocer");
    /* limite de recorrido */
    regs[R_CMD] = CMD_ARRANCAR; app_muestra(&in, &out);
    in.cuentas = (int32_t)(320 * CUENTAS_POR_GRADO); app_muestra(&in, &out);
    CHECK(seg.est == EST_FALLA && seg.falla == F_LIMITE, "limite +-315");
    in.cuentas = 0; regs[R_CMD] = CMD_RECONOCER; app_muestra(&in, &out);
    /* watchdog de comunicacion */
    regs[R_WD_MS] = 300; regs[R_CMD] = CMD_ARRANCAR; app_muestra(&in, &out);
    { int k; for (k = 0; k < 25; k++) app_muestra(&in, &out); }
    CHECK(seg.est == EST_FALLA && seg.falla == F_WATCHDOG, "watchdog Modbus");
    /* sensor */
    regs[R_WD_MS] = 0; regs[R_CMD] = CMD_RECONOCER; app_muestra(&in, &out);
    regs[R_CMD] = CMD_ARRANCAR; app_muestra(&in, &out);
    in.sensor = 1; app_muestra(&in, &out);
    CHECK(seg.est == EST_FALLA && seg.falla == F_SENSOR, "sensor inductivo");
    /* re-referencia del conteo de pulsos tras perder pasos */
    in.sensor = 0; in.cuentas = 105; in.pulsos = 1000;      /* 40 grados medidos, 52.7 ordenados */
    app_muestra(&in, &out);
    CHECK((int16_t)regs[R_DV] > 1200, "deslizamiento visible en 40003");
    regs[R_CMD] = CMD_REREFERENCIAR; app_muestra(&in, &out);
    CHECK((int16_t)regs[R_DV] < 10 && (int16_t)regs[R_DV] > -10, "re-referencia anula el deslizamiento");
}

int main(void)
{
    test_crc();
    test_modbus();
    test_dz();
    test_seguridad();
    printf("\n%d de %d verificaciones correctas\n", total - fallos, total);
    return fallos ? 1 : 0;
}
