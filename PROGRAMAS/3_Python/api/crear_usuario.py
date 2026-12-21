"""Crea o actualiza un usuario de la API. La contraseña se pide por teclado.

Uso:  python crear_usuario.py <usuario> <ROL> "<nombre completo>"
ROL:  PUBLICO | INVESTIGADOR | AUXILIAR | OPERADOR | ADMIN
"""
import getpass
import os
import sys

import psycopg

from seguridad import hash_contrasena

DSN = os.environ.get("B6G_DSN", "host=localhost port=5432 dbname=brazo6gdl user=postgres")


def crear(usuario, rol, nombre, clave):
    with psycopg.connect(DSN, autocommit=True) as c:
        c.execute("SET search_path TO telemetria")
        r = c.execute("SELECT id_rol FROM rol WHERE nombre = %s", (rol,)).fetchone()
        if not r:
            raise SystemExit(f"Rol desconocido: {rol}")
        c.execute("INSERT INTO usuario (nombre_usuario, nombre_completo, contrasena_hash, id_rol) "
                  "VALUES (%s, %s, %s, %s) ON CONFLICT (nombre_usuario) DO UPDATE SET "
                  "contrasena_hash = EXCLUDED.contrasena_hash, id_rol = EXCLUDED.id_rol, activo = TRUE",
                  (usuario, nombre, hash_contrasena(clave), r[0]))


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    clave = getpass.getpass("Contraseña: ")
    if len(clave) < 10 or clave != getpass.getpass("Repita la contraseña: "):
        raise SystemExit("La contraseña debe tener al menos 10 caracteres y coincidir")
    crear(sys.argv[1], sys.argv[2].upper(), sys.argv[3], clave)
    print("usuario listo:", sys.argv[1])
