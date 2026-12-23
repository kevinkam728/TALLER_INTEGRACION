"""Token de vinculación de Telegram firmado con HMAC-SHA256.

Formato: ``<id_usuario>_<exp>_<signature>`` donde:
- ``id_usuario``: id del usuario (entero)
- ``exp``: timestamp de expiración Unix (segundos)
- ``signature``: los primeros 32 caracteres hex del HMAC-SHA256 sobre
  ``<id_usuario>_<exp>`` usando ``settings.secret_key`` (128 bits).

El separador único es el guion bajo (``_``), por lo que el token contiene
exclusivamente caracteres ``[0-9a-f_]`` y nunca ``.``, ``+``, ``/`` ni ``=``.
Esto es obligatorio porque el parámetro ``start=`` de Telegram solo acepta
``[A-Za-z0-9_-]`` (máx. 64 caracteres).

Longitud máxima: 10 (id) + 1 + 10 (exp) + 1 + 32 (sig) = 54 caracteres,
siempre dentro del límite de 64.

Se valida en tiempo constante con ``hmac.compare_digest``.
"""

import hmac
import re
import time
from hashlib import sha256

from app.core.config import settings

LINK_TOKEN_TTL_SECONDS = 15 * 60  # 15 minutos
MAX_TOKEN_LENGTH = 64
_TOKEN_PARTES_ESPERADAS = 3
_TOKEN_REGEX = re.compile(r"^[0-9]+_[0-9]+_[0-9a-f]{32}$")
_MSG_TOKEN_TOO_LONG = "Token de vinculación demasiado largo"


class LinkTokenError(Exception):
    """Error de dominio del token de vinculación."""


def generar_link_token(id_usuario: int) -> str:
    """Genera un token de vinculación firmado y con expiración.

    Returns:
        Token con solo caracteres ``[0-9a-f_]`` y <= 64 caracteres.
    """
    exp = int(time.time()) + LINK_TOKEN_TTL_SECONDS
    mensaje = f"{id_usuario}_{exp}".encode()
    firma = hmac.new(settings.secret_key.encode(), mensaje, sha256).hexdigest()[:32]
    token = f"{id_usuario}_{exp}_{firma}"
    if len(token) > MAX_TOKEN_LENGTH:
        raise LinkTokenError(_MSG_TOKEN_TOO_LONG)
    return token


def validar_link_token(token: str) -> int | None:
    """Valida un token de vinculación y devuelve el id_usuario si es válido.

    Returns:
        id_usuario si el token es válido, no expiró y su firma coincide, o
        ``None`` en caso contrario (manipulado, expirado o mal formado).
    """
    if not token or "_" not in token:
        return None

    partes = token.split("_")
    if len(partes) != _TOKEN_PARTES_ESPERADAS:
        return None

    id_usuario_str, exp_str, firma = partes

    if not _TOKEN_REGEX.match(token):
        return None

    # id_usuario y exp deben ser enteros
    try:
        id_usuario = int(id_usuario_str)
        exp = int(exp_str)
    except ValueError:
        return None

    # Verificar expiración
    if exp < int(time.time()):
        return None

    # Recalcular firma esperada y comparar en tiempo constante
    mensaje = f"{id_usuario}_{exp}".encode()
    firma_esperada = hmac.new(settings.secret_key.encode(), mensaje, sha256).hexdigest()[:32]

    return id_usuario if hmac.compare_digest(firma, firma_esperada) else None


def deep_link_telegram(bot_username: str, token: str) -> str:
    """Construye el deep link de Telegram para iniciar el bot con el token."""
    username = bot_username.lstrip("@")
    return f"https://t.me/{username}?start={token}"
