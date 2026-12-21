/* modbus.c - esclavo Modbus RTU portable */
#include "modbus.h"

mb_stats_t mb_stats;
uint8_t    mb_direccion = 1u;

uint16_t mb_crc16(const uint8_t *d, uint16_t n)
{
    uint16_t crc = 0xFFFFu;
    uint8_t b;
    while (n--) {
        crc ^= *d++;
        for (b = 0; b < 8u; b++)
            crc = (crc & 1u) ? (uint16_t)((crc >> 1) ^ 0xA001u) : (uint16_t)(crc >> 1);
    }
    return crc;
}

static uint16_t cerrar(uint8_t *r, uint16_t n)
{
    uint16_t crc = mb_crc16(r, n);
    r[n++] = (uint8_t)(crc & 0xFFu);     /* CRC: byte bajo primero */
    r[n++] = (uint8_t)(crc >> 8);
    return n;
}

static uint16_t excepcion(uint8_t *r, uint8_t fc, uint8_t cod)
{
    mb_stats.excepciones++;
    r[0] = mb_direccion;
    r[1] = (uint8_t)(fc | 0x80u);
    r[2] = cod;
    return cerrar(r, 3);
}

#define U16(p) ((uint16_t)(((uint16_t)(p)[0] << 8) | (p)[1]))

uint16_t mb_procesar(const uint8_t *q, uint16_t n, uint8_t *r)
{
    uint16_t crc, dir, cant, i, v;
    uint8_t fc, e;

    if (n < 4u) { mb_stats.errores_crc++; return 0; }
    crc = (uint16_t)(q[n - 2] | ((uint16_t)q[n - 1] << 8));
    if (mb_crc16(q, (uint16_t)(n - 2u)) != crc) { mb_stats.errores_crc++; return 0; }
    if (q[0] != mb_direccion) { mb_stats.ajenas++; return 0; }   /* 0 = difusion: sin soporte */
    mb_stats.tramas_ok++;
    fc = q[1];

    switch (fc) {
    case 0x03:                                     /* leer registros de retencion */
        if (n != 8u) return excepcion(r, fc, MB_EXC_VALOR);
        dir = U16(q + 2); cant = U16(q + 4);
        if (cant == 0u || cant > MB_MAX_REGS) return excepcion(r, fc, MB_EXC_VALOR);
        r[0] = mb_direccion; r[1] = fc; r[2] = (uint8_t)(cant * 2u);
        for (i = 0; i < cant; i++) {
            e = mb_leer_reg((uint16_t)(dir + i), &v);
            if (e) return excepcion(r, fc, e);
            r[3 + 2 * i] = (uint8_t)(v >> 8);
            r[4 + 2 * i] = (uint8_t)(v & 0xFFu);
        }
        return cerrar(r, (uint16_t)(3u + cant * 2u));

    case 0x06:                                     /* escribir un registro */
        if (n != 8u) return excepcion(r, fc, MB_EXC_VALOR);
        dir = U16(q + 2); v = U16(q + 4);
        e = mb_validar_escritura(dir, v);
        if (!e) e = mb_escribir_reg(dir, v);
        if (e) return excepcion(r, fc, e);
        for (i = 0; i < 6u; i++) r[i] = q[i];      /* eco de la peticion */
        return cerrar(r, 6);

    case 0x10:                                     /* escribir varios registros */
        if (n < 11u) return excepcion(r, fc, MB_EXC_VALOR);
        dir = U16(q + 2); cant = U16(q + 4);
        if (cant == 0u || cant > MB_MAX_REGS || q[6] != cant * 2u || n != 9u + cant * 2u)
            return excepcion(r, fc, MB_EXC_VALOR);
        /* se valida todo antes de escribir: la peticion es atomica */
        for (i = 0; i < cant; i++) {
            e = mb_validar_escritura((uint16_t)(dir + i), U16(q + 7 + 2 * i));
            if (e) return excepcion(r, fc, e);
        }
        for (i = 0; i < cant; i++) {
            e = mb_escribir_reg((uint16_t)(dir + i), U16(q + 7 + 2 * i));
            if (e) return excepcion(r, fc, e);
        }
        for (i = 0; i < 6u; i++) r[i] = q[i];
        return cerrar(r, 6);

    default:
        return excepcion(r, fc, MB_EXC_FUNCION);
    }
}
