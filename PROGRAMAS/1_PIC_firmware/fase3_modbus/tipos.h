/* tipos.h - enteros de ancho fijo para XC8, HI-TECH PICC y gcc */
#ifndef TIPOS_H
#define TIPOS_H
#if defined(__XC8) || defined(__GNUC__) || defined(__STDC_VERSION__)
#include <stdint.h>
#else                                   /* HI-TECH PICC 9.83 */
typedef unsigned char  uint8_t;
typedef signed char    int8_t;
typedef unsigned int   uint16_t;
typedef signed int     int16_t;
typedef unsigned long  uint32_t;
typedef signed long    int32_t;
#endif
#endif
