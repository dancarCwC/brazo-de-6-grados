"""Contraseñas (PBKDF2-SHA256) y tokens JWT de la API."""
import base64
import hashlib
import hmac
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt

ITERACIONES = 200_000
ALGORITMO = "HS256"

SECRETO = os.environ.get("B6G_JWT_SECRETO")
if not SECRETO:
    # sin secreto configurado los tokens dejan de valer al reiniciar la API
    SECRETO = secrets.token_urlsafe(48)
MINUTOS_TOKEN = int(os.environ.get("B6G_TOKEN_MIN", "30"))


def hash_contrasena(clave: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal, ITERACIONES)
    return "pbkdf2_sha256${}${}${}".format(
        ITERACIONES, base64.b64encode(sal).decode(), base64.b64encode(h).decode())


def verificar_contrasena(clave: str, guardado: str) -> bool:
    try:
        alg, it, sal, h = guardado.split("$")
        if alg != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", clave.encode(), base64.b64decode(sal), int(it))
        return hmac.compare_digest(calc, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


def emitir_token(usuario: str, id_usuario: int, rol: str, id_sesion: int):
    jti = uuid.uuid4()
    ahora = datetime.now(timezone.utc)
    expira = ahora + timedelta(minutes=MINUTOS_TOKEN)
    token = jwt.encode({"sub": usuario, "uid": id_usuario, "rol": rol, "sid": id_sesion,
                        "jti": str(jti), "iat": ahora, "exp": expira}, SECRETO, algorithm=ALGORITMO)
    return token, jti, expira


def leer_token(token: str) -> dict:
    """Lanza jwt.InvalidTokenError si la firma, el formato o la expiración fallan."""
    return jwt.decode(token, SECRETO, algorithms=[ALGORITMO],
                      options={"require": ["exp", "jti", "sub", "sid"]})
