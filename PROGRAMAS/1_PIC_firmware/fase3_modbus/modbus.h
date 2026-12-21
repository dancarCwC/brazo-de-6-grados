/* modbus.h - esclavo Modbus RTU (funciones 03, 06 y 16), portable */
#ifndef MODBUS_H
#define MODBUS_H
#include "tipos.h"

#define MB_MAX_TRAMA   128u
#define MB_MAX_REGS    40u       /* registros por peticion */

enum { MB_EXC_FUNCION = 1, MB_EXC_DIRECCION = 2, MB_EXC_VALOR = 3, MB_EXC_FALLA = 4 };

typedef struct {
    uint16_t tramas_ok;
    uint16_t errores_crc;
    uint16_t excepciones;
    uint16_t ajenas;        /* tramas para otra direccion */
} mb_stats_t;

extern mb_stats_t mb_stats;
extern uint8_t    mb_direccion;

/* funciones que debe proveer la aplicacion */
uint8_t mb_leer_reg(uint16_t dir, uint16_t *valor);      /* 0 o codigo de excepcion */
uint8_t mb_escribir_reg(uint16_t dir, uint16_t valor);
uint8_t mb_validar_escritura(uint16_t dir, uint16_t valor);

uint16_t mb_crc16(const uint8_t *d, uint16_t n);
/* procesa una trama completa; devuelve la longitud de la respuesta (0 = no responder) */
uint16_t mb_procesar(const uint8_t *req, uint16_t n, uint8_t *resp);

#endif
