"""Detección pura de transiciones de partido que disparan alertas Telegram."""

from dataclasses import dataclass

ESTADOS_GOL_VALIDOS = frozenset({"en_juego", "medio_tiempo", "finalizado"})
ESTADOS_PREVIOS_VALIDOS_GOL = frozenset({"programado", "en_juego", "medio_tiempo"})

CLAVE_INICIO = "inicio"
CLAVE_MEDIO_TIEMPO = "medio_tiempo"
CLAVE_FINAL = "final"
PREFIJO_GOL = "gol_"
PREFIJO_TARJETA = "tarjeta"
PREFIJO_PROB = "prob_"
VENTAJA_GOL_MINUTO = 3


@dataclass(frozen=True)
class MatchTransition:
    """Transición real detectada al comparar el estado previo en BD con ESPN."""

    id_partido: int
    espn_id: str | None
    clave_evento: str

    @property
    def tipo_evento(self) -> str:  # noqa: PLR0911
        """Tipo de evento de la transición."""
        if self.clave_evento == CLAVE_INICIO:
            return "inicio"
        if self.clave_evento == CLAVE_MEDIO_TIEMPO:
            return "medio_tiempo"
        if self.clave_evento == CLAVE_FINAL:
            return "final"
        if self.clave_evento.startswith(PREFIJO_GOL):
            return "gol"
        if self.clave_evento.startswith(PREFIJO_TARJETA):
            return "tarjeta"
        if self.clave_evento.startswith(PREFIJO_PROB):
            return "probabilidad"
        return "desconocido"


def es_partido_simulado(espn_id: str | None) -> bool:
    """El simulador y los partidos sin espn_id quedan fuera de las alertas."""
    valor = (espn_id or "").strip()
    return not valor or valor.startswith("sim_")


def detectar_transiciones(  # noqa: PLR0913
    *,
    id_partido: int,
    espn_id: str | None,
    prev_estado: str | None,
    nuevo_estado: str | None,
    prev_local: int | None,
    prev_visitante: int | None,
    nuevo_local: int | None,
    nuevo_visitante: int | None,
) -> list[MatchTransition]:
    """Devuelve las transiciones reales entre el estado previo y el nuevo."""
    if es_partido_simulado(espn_id):
        return []
    if not prev_estado or not nuevo_estado:
        return []
    if prev_estado == "finalizado":
        return []

    transiciones: list[MatchTransition] = []

    if prev_estado == "programado" and nuevo_estado == "en_juego":
        transiciones.append(
            MatchTransition(id_partido=id_partido, espn_id=espn_id, clave_evento=CLAVE_INICIO)
        )

    if nuevo_estado == "medio_tiempo" and prev_estado == "en_juego":
        transiciones.append(
            MatchTransition(
                id_partido=id_partido,
                espn_id=espn_id,
                clave_evento=CLAVE_MEDIO_TIEMPO,
            )
        )

    local_prev = prev_local or 0
    visitante_prev = prev_visitante or 0
    local_nuevo = nuevo_local or 0
    visitante_nuevo = nuevo_visitante or 0
    hay_gol = local_nuevo > local_prev or visitante_nuevo > visitante_prev
    estado_gol_valido = (
        nuevo_estado in ESTADOS_GOL_VALIDOS and prev_estado in ESTADOS_PREVIOS_VALIDOS_GOL
    )
    if hay_gol and estado_gol_valido:
        transiciones.append(
            MatchTransition(
                id_partido=id_partido,
                espn_id=espn_id,
                clave_evento=f"{PREFIJO_GOL}{local_nuevo}_{visitante_nuevo}",
            )
        )

    if prev_estado in ("en_juego", "medio_tiempo") and nuevo_estado == "finalizado":
        transiciones.append(
            MatchTransition(id_partido=id_partido, espn_id=espn_id, clave_evento=CLAVE_FINAL)
        )
    if prev_estado == "programado" and nuevo_estado == "finalizado":
        transiciones.append(
            MatchTransition(id_partido=id_partido, espn_id=espn_id, clave_evento=CLAVE_FINAL)
        )

    return transiciones
