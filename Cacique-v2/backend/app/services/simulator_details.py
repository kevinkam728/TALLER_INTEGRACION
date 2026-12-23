"""Utilidades puras para estadísticas y alineaciones de partidos demo (`sim_*`).

Este módulo no toca base de datos ni red: solo normaliza/valida estadísticas y
genera alineaciones ficticias coherentes para el simulador de eventos.
"""

from __future__ import annotations

import math
import random
from typing import Any

# Claves exactas que consume MatchDetailService desde detalles_avanzados.estadisticas
STAT_KEYS: tuple[str, ...] = (
    "posesion",
    "remates_totales",
    "remates_al_arco",
    "corners",
    "faltas",
    "offsides",
    "tarjetas_amarillas",
    "tarjetas_rojas",
    "atajadas",
    "pases",
    "pases_precisos",
)
INT_STAT_KEYS: tuple[str, ...] = tuple(key for key in STAT_KEYS if key != "posesion")
READ_ONLY_STAT_KEYS: frozenset[str] = frozenset({"precision_pases"})

ALLOWED_FORMATIONS: tuple[str, ...] = ("4-3-3", "4-4-2", "4-2-3-1")

_FORMATION_POSITIONS: dict[str, list[str]] = {
    "4-3-3": ["Portero"] + ["Defensa"] * 4 + ["Mediocampista"] * 3 + ["Delantero"] * 3,
    "4-4-2": ["Portero"] + ["Defensa"] * 4 + ["Mediocampista"] * 4 + ["Delantero"] * 2,
    "4-2-3-1": ["Portero"] + ["Defensa"] * 4 + ["Mediocampista"] * 5 + ["Delantero"] * 1,
}

_SUBSTITUTE_POSITIONS: list[str] = [
    "Portero",
    "Defensa",
    "Defensa",
    "Mediocampista",
    "Mediocampista",
    "Delantero",
    "Delantero",
]

_FIRST_NAMES: tuple[str, ...] = (
    "Lucas",
    "Mateo",
    "Santiago",
    "Julián",
    "Nicolás",
    "Tomás",
    "Franco",
    "Agustín",
    "Bruno",
    "Valentín",
    "Ezequiel",
    "Gonzalo",
    "Facundo",
    "Leandro",
    "Ramiro",
    "Emiliano",
    "Joaquín",
    "Damián",
    "Iván",
    "Máximo",
    "Lautaro",
    "Thiago",
    "Bautista",
    "Lorenzo",
    "Cristian",
    "Matías",
    "Federico",
    "Alan",
    "Enzo",
    "Nahuel",
    "Rafael",
    "Emanuel",
    "Diego",
    "Martín",
    "Sebastián",
    "Andrés",
)

_LAST_NAMES: tuple[str, ...] = (
    "Gómez",
    "Fernández",
    "López",
    "Sosa",
    "Pérez",
    "Rodríguez",
    "Martínez",
    "García",
    "Díaz",
    "Álvarez",
    "Romero",
    "Silva",
    "Torres",
    "Benítez",
    "Acosta",
    "Medina",
    "Herrera",
    "Aguirre",
    "Castro",
    "Rojas",
    "Vargas",
    "Molina",
    "Ortiz",
    "Suárez",
    "Cabrera",
    "Ríos",
    "Paredes",
    "Vega",
    "Campos",
    "Cáceres",
    "Ramírez",
    "Flores",
    "Méndez",
    "Riquelme",
    "Zeballos",
    "Barrios",
    "Cáceres",
    "Godoy",
    "Peralta",
    "Ledesma",
    "Quiroga",
    "Aranda",
    "Maldonado",
    "Villalba",
    "Cáceres",
)

_POSITION_ERROR_LABELS = {
    "remates_al_arco": "Tiros al arco no puede superar a Tiros totales",
    "pases_precisos": "Pases precisos no puede superar a Pases",
}


def empty_team_stats(posesion: float = 50.0) -> dict[str, int | float]:
    """Devuelve un bloque de estadísticas en cero con posesión inicial."""
    stats: dict[str, int | float] = {key: 0 for key in INT_STAT_KEYS}
    stats["posesion"] = float(posesion)
    stats["precision_pases"] = 0.0
    return stats


def compute_precision_pases(pases: Any, pases_precisos: Any) -> float:
    """Precisión de pases = round(precisos / pases * 100, 1); 0.0 si no hay pases."""
    try:
        total = int(pases)
        precisos = int(pases_precisos)
    except (TypeError, ValueError):
        return 0.0
    if total <= 0:
        return 0.0
    return round((precisos / total) * 100, 1)


def _coerce_number(value: Any, field: str, *, side: str, integer: bool) -> float | int:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} inválido para {side}")
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError as exc:
            raise ValueError(f"{field} inválido para {side}") from exc
    if not isinstance(value, int | float):
        raise ValueError(f"{field} inválido para {side}")
    if not math.isfinite(float(value)):
        raise ValueError(f"{field} inválido para {side}")
    if float(value) < 0:
        raise ValueError(f"{field} no puede ser negativo para {side}")
    if integer:
        if float(value) != int(value):
            raise ValueError(f"{field} debe ser un entero para {side}")
        return int(value)
    return float(value)


def normalize_team_stats(raw: Any, default_possession: float = 50.0) -> dict[str, int | float]:
    """Normaliza estadísticas persistidas (tolerante a datos viejos/incompletos)."""
    stats = empty_team_stats(default_possession)
    if not isinstance(raw, dict):
        return stats

    for key in INT_STAT_KEYS:
        value = raw.get(key, 0)
        try:
            numeric = float(value)
            if not math.isfinite(numeric):
                numeric = 0.0
            stats[key] = max(0, int(numeric))
        except (TypeError, ValueError):
            stats[key] = 0

    try:
        posesion = float(raw.get("posesion", default_possession))
        if not math.isfinite(posesion):
            posesion = default_possession
    except (TypeError, ValueError):
        posesion = default_possession
    stats["posesion"] = round(max(0.0, min(100.0, posesion)), 1)

    # La precisión siempre se recalcula a partir de pases/pases precisos.
    stats["precision_pases"] = compute_precision_pases(stats["pases"], stats["pases_precisos"])
    return stats


def _apply_side_update(
    stats: dict[str, int | float],
    update: dict[str, Any] | None,
    side: str,
) -> bool:
    """Aplica una actualización parcial sobre un bloque de stats. Retorna si trajo posesión."""
    if not update:
        return False
    if not isinstance(update, dict):
        raise ValueError(f"Estadísticas inválidas para {side}")

    has_possession = False
    for key, value in update.items():
        if value is None:
            continue
        if key == "posesion":
            posesion = _coerce_number(value, "posesión", side=side, integer=False)
            if posesion < 0 or posesion > 100:
                raise ValueError(f"posesión debe estar entre 0 y 100 para {side}")
            stats["posesion"] = round(float(posesion), 1)
            has_possession = True
        elif key in INT_STAT_KEYS:
            stats[key] = int(_coerce_number(value, key, side=side, integer=True))
        elif key in READ_ONLY_STAT_KEYS:
            # Se ignora lo que mande el cliente: la precisión siempre se calcula.
            continue
        else:
            raise ValueError(f"Estadística desconocida '{key}' para {side}")
    return has_possession


def merge_and_validate_stats(
    current_local: dict[str, Any] | None,
    current_visitante: dict[str, Any] | None,
    update_local: dict[str, Any] | None,
    update_visitante: dict[str, Any] | None,
) -> tuple[dict[str, int | float], dict[str, int | float]]:
    """Fusiona un PATCH parcial, valida coherencia y recalcula precisión.

    Reglas:
    - Posesión local + visitante debe sumar 100 (decimales permitidos). Si solo se
      envía un lado, el otro se autocompleta con 100 - valor.
    - Tiros al arco <= Tiros totales y Pases precisos <= Pases por lado.
    - Ningún valor negativo.
    """
    local = normalize_team_stats(current_local)
    visitante = normalize_team_stats(current_visitante)

    local_sent_possession = _apply_side_update(local, update_local, "local")
    visitante_sent_possession = _apply_side_update(visitante, update_visitante, "visitante")

    if local_sent_possession and visitante_sent_possession:
        total = round(float(local["posesion"]) + float(visitante["posesion"]), 1)
        if abs(total - 100.0) > 0.05:
            raise ValueError("La posesión de local y visitante debe sumar 100")
    elif local_sent_possession:
        visitante["posesion"] = round(100.0 - float(local["posesion"]), 1)
    elif visitante_sent_possession:
        local["posesion"] = round(100.0 - float(visitante["posesion"]), 1)
    elif abs(float(local["posesion"]) + float(visitante["posesion"]) - 100.0) > 0.05:
        # Reparar datos persistidos inconsistentes sin posesión en el update.
        visitante["posesion"] = round(100.0 - float(local["posesion"]), 1)

    for side, stats in (("local", local), ("visitante", visitante)):
        if stats["remates_al_arco"] > stats["remates_totales"]:
            raise ValueError(f"{_POSITION_ERROR_LABELS['remates_al_arco']} ({side})")
        if stats["pases_precisos"] > stats["pases"]:
            raise ValueError(f"{_POSITION_ERROR_LABELS['pases_precisos']} ({side})")
        stats["precision_pases"] = compute_precision_pases(stats["pases"], stats["pases_precisos"])

    return local, visitante


def increment_stats_for_event(
    stats_by_side: dict[str, dict[str, int | float]],
    tipo: str,
    origen: str,
) -> bool:
    """Incrementa estadísticas de forma coherente ante un evento del simulador."""
    if origen not in ("local", "visitante"):
        return False
    stats = stats_by_side.get(origen)
    if not isinstance(stats, dict):
        return False

    if tipo == "gol":
        stats["remates_totales"] = int(stats.get("remates_totales", 0)) + 1
        stats["remates_al_arco"] = int(stats.get("remates_al_arco", 0)) + 1
    elif tipo == "tarjeta_amarilla":
        stats["tarjetas_amarillas"] = int(stats.get("tarjetas_amarillas", 0)) + 1
        stats["faltas"] = int(stats.get("faltas", 0)) + 1
    elif tipo == "tarjeta_roja":
        stats["tarjetas_rojas"] = int(stats.get("tarjetas_rojas", 0)) + 1
        stats["faltas"] = int(stats.get("faltas", 0)) + 1
    else:
        return False

    stats["precision_pases"] = compute_precision_pases(
        stats.get("pases", 0), stats.get("pases_precisos", 0)
    )
    return True


def _random_unique_name(used: set[str]) -> str:
    for _ in range(200):
        candidate = f"{random.choice(_FIRST_NAMES)} {random.choice(_LAST_NAMES)}"
        if candidate not in used:
            used.add(candidate)
            return candidate
    # Fallback determinista si el pool se agotara (no debería ocurrir).
    index = len(used) + 1
    candidate = f"Jugador Demo {index}"
    used.add(candidate)
    return candidate


def _build_players(
    positions: list[str],
    dorsals: list[int],
    used_names: set[str],
) -> list[dict[str, str]]:
    return [
        {
            "dorsal": str(dorsal),
            "nombre": _random_unique_name(used_names),
            "posicion": position,
        }
        for position, dorsal in zip(positions, dorsals, strict=True)
    ]


def generate_random_team_lineup() -> dict[str, Any]:
    """Genera una alineación ficticia realista: 11 titulares + 7 suplentes."""
    formation = random.choice(ALLOWED_FORMATIONS)
    starter_positions = list(_FORMATION_POSITIONS[formation])

    outfield_dorsals = list(range(2, 12))
    random.shuffle(outfield_dorsals)
    starter_dorsals = [1, *outfield_dorsals]

    substitute_dorsals = random.sample(range(12, 26), len(_SUBSTITUTE_POSITIONS))

    used_names: set[str] = set()
    titulares = _build_players(starter_positions, starter_dorsals, used_names)
    suplentes = _build_players(_SUBSTITUTE_POSITIONS, substitute_dorsals, used_names)

    return {
        "esquema": formation,
        "titulares": titulares,
        "suplentes": suplentes,
    }


def generate_random_lineups() -> dict[str, dict[str, Any]]:
    """Genera alineaciones para ambos lados (local/visitante)."""
    return {
        "local": generate_random_team_lineup(),
        "visitante": generate_random_team_lineup(),
    }
