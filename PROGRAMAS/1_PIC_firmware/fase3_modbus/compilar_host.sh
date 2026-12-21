#!/bin/sh
# Compila el firmware portable para la PC: pruebas unitarias y biblioteca del gemelo
set -e
cd "$(dirname "$0")"
python3 generar_coeficientes.py > /dev/null
gcc -std=c99 -Wall -Wextra -pedantic -O2 -I. control.c seguridad.c modbus.c app.c pruebas/test_host.c -lm -o pruebas/test_host
gcc -std=c99 -Wall -Wextra -O2 -shared -fPIC -I. control.c seguridad.c modbus.c app.c -lm -o ../simulador/libfirmware.so
./pruebas/test_host
