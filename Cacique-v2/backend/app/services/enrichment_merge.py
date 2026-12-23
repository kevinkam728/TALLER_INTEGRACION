"""Helpers puros para merge no destructivo y caché de enriquecimiento."""

import copy
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

METADATA_KEY = "_enrichment"
INTENTOS_KEY = "intentos_incompletos"


def has_useful_stats(value: Any) -> bool:
    """True si el dict de estadísticas trae al menos una métrica con valor."""
    return isinstance(value, dict) and any(v is not None for v in value.values())


def has_useful_lineup(value: Any) -> bool:
    """True si la formación trae esquema o jugadores (no pisa datos reales con vacíos)."""
    if not isinstance(value, dict):
        return False
    esquema = value.get("esquema") or value.get("formation")
    titulares = value.get("titulares") or []
    suplentes = value.get("suplentes") or []
    return bool(esquema) or bool(titulares) or bool(suplentes)


def _has_stats_map(detalles: dict[str, Any]) -> bool:
    stats = detalles.get("estadisticas")
    return isinstance(stats, dict) and any(has_useful_stats(v) for v in stats.values())


def _has_formaciones_map(detalles: dict[str, Any]) -> bool:
    formaciones = detalles.get("formaciones")
    return isinstance(formaciones, dict) and any(has_useful_lineup(v) for v in formaciones.values())


def _has_h2h(detalles: dict[str, Any]) -> bool:
    h2h = detalles.get("h2h")
    return isinstance(h2h, list) and len(h2h) > 0


def detalles_completos(detalles: dict[str, Any] | None) -> bool:
    """True solo si hay estadísticas, formaciones y h2h útiles."""
    if not isinstance(detalles, dict):
        return False
    return _has_stats_map(detalles) and _has_formaciones_map(detalles) and _has_h2h(detalles)


def intentos_incompletos(detalles: dict[str, Any] | None) -> int:
    """Lee el contador de intentos incompletos desde la metadata limpia."""
    if not isinstance(detalles, dict):
        return 0
    meta = detalles.get(METADATA_KEY)
    if not isinstance(meta, dict):
        return 0
    valor = meta.get(INTENTOS_KEY)
    try:
        return max(int(valor), 0) if valor is not None else 0
    except (TypeError, ValueError):
        return 0


def _aware_utc(valor: datetime | None) -> datetime | None:
    if valor is None:
        return None
    if valor.tzinfo is None:
        return valor.replace(tzinfo=ZoneInfo("UTC"))
    return valor


def motivo_cache(  # noqa: PLR0911, PLR0913 - parámetros explícitos de caché
    *,
    estado: str,
    enriquecido_at: datetime | None,
    detalles: dict[str, Any] | None,
    live_ttl_seconds: int,
    retry_cooldown_seconds: int,
    max_attempts: int,
    ahora: datetime | None = None,
) -> str | None:
    """Devuelve un mensaje si el enrich debe resolverse por caché; None si reintenta."""
    if enriquecido_at is None:
        return None
    enriquecido = _aware_utc(enriquecido_at)
    actual = ahora or datetime.now(ZoneInfo("UTC"))
    elapsed = max((actual - enriquecido).total_seconds(), 0.0)

    if estado == "finalizado":
        if detalles_completos(detalles):
            return "Partido ya enriquecido (finalizado)"
        intentos = intentos_incompletos(detalles)
        if intentos >= max_attempts:
            return f"Caché: reintentos incompletos agotados ({intentos}/{max_attempts})"
        if elapsed < retry_cooldown_seconds:
            restante = int(retry_cooldown_seconds - elapsed)
            return f"Caché: datos incompletos, reintento en {restante}s"
        return None

    if estado in ("en_juego", "medio_tiempo"):
        intentos = intentos_incompletos(detalles)
        if intentos >= max_attempts:
            return f"Caché: reintentos incompletos agotados ({intentos}/{max_attempts})"
        if elapsed < live_ttl_seconds:
            return f"Caché válido ({int(elapsed)}s < {live_ttl_seconds}s)"
        return None

    return None


def _stats_previas(detalles: dict[str, Any]) -> dict[str, dict[str, Any]]:
    previas = detalles.get("estadisticas")
    if not isinstance(previas, dict):
        return {}
    resultado: dict[str, dict[str, Any]] = {}
    for equipo_key, equipo_stats in previas.items():
        if isinstance(equipo_stats, dict):
            resultado[str(equipo_key)] = copy.deepcopy(equipo_stats)
    return resultado


def _merge_stats(detalles: dict[str, Any], nuevas: dict[str, Any] | None) -> None:
    stats_merged = _stats_previas(detalles)
    for equipo_key, equipo_stats in (nuevas or {}).items():
        if not has_useful_stats(equipo_stats):
            continue
        clave = str(equipo_key)
        combinadas = dict(stats_merged.get(clave, {}))
        for metrica, valor in equipo_stats.items():
            if valor is not None:
                combinadas[str(metrica)] = valor
        stats_merged[clave] = combinadas
    if stats_merged:
        detalles["estadisticas"] = stats_merged


def _merge_formaciones(detalles: dict[str, Any], nuevas: dict[str, Any] | None) -> None:
    previas = detalles.get("formaciones")
    formaciones_merged: dict[str, Any] = copy.deepcopy(previas) if isinstance(previas, dict) else {}
    for equipo_key, formacion in (nuevas or {}).items():
        if not has_useful_lineup(formacion):
            continue
        clave = str(equipo_key)
        previa = formaciones_merged.get(clave)
        nueva_tiene_jugadores = bool(
            (formacion.get("titulares") or []) or (formacion.get("suplentes") or [])
        )
        previa_tiene_jugadores = isinstance(previa, dict) and bool(
            (previa.get("titulares") or []) or (previa.get("suplentes") or [])
        )
        if previa_tiene_jugadores and not nueva_tiene_jugadores:
            combinada = dict(previa)
            if formacion.get("esquema"):
                combinada["esquema"] = formacion["esquema"]
            formaciones_merged[clave] = combinada
        else:
            formaciones_merged[clave] = copy.deepcopy(formacion)
    if formaciones_merged:
        detalles["formaciones"] = formaciones_merged


def _merge_h2h(detalles: dict[str, Any], nuevos: list[dict[str, Any]] | None) -> None:
    previos = detalles.get("h2h")
    h2h_merged: list[dict[str, Any]] = copy.deepcopy(previos) if isinstance(previos, list) else []
    ids_vistos = {h.get("espn_id") for h in h2h_merged if isinstance(h, dict) and h.get("espn_id")}
    for h in nuevos or []:
        if not isinstance(h, dict):
            continue
        espn_id = h.get("espn_id")
        if espn_id and espn_id not in ids_vistos:
            h2h_merged.append(copy.deepcopy(h))
            ids_vistos.add(espn_id)
    if h2h_merged:
        detalles["h2h"] = h2h_merged


def merge_detalles(
    previos: dict[str, Any] | None,
    summary_data: dict[str, Any],
    h2h_data: list[dict[str, Any]] | None,
    *,
    contar_intento: bool,
) -> tuple[dict[str, Any], bool]:
    """Devuelve una copia nueva de detalles_avanzados con merge no destructivo."""
    detalles = copy.deepcopy(previos) if isinstance(previos, dict) else {}
    intentos_previos = intentos_incompletos(detalles)
    meta_previa = detalles.get(METADATA_KEY)
    meta_previa = copy.deepcopy(meta_previa) if isinstance(meta_previa, dict) else {}

    _merge_stats(detalles, summary_data.get("estadisticas"))
    _merge_formaciones(detalles, summary_data.get("formaciones"))
    _merge_h2h(detalles, h2h_data)

    completo = detalles_completos(detalles)
    if completo:
        detalles.pop(METADATA_KEY, None)
    else:
        intentos = intentos_previos + (1 if contar_intento else 0)
        detalles[METADATA_KEY] = {**meta_previa, INTENTOS_KEY: intentos}
    return detalles, completo
