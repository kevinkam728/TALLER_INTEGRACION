"""Resolución y filtrado de destinatarios para alertas de Telegram."""

from app.models.match import Partido
from app.models.user import Usuario, UsuarioEquipoSub

_ALERTAS_POR_EVENTO: dict[str, frozenset[str]] = {
    "inicio": frozenset({"todos", "inicio_fin", "inicio"}),
    "medio_tiempo": frozenset({"todos", "inicio_fin"}),
    "gol": frozenset({"todos", "gol"}),
    "tarjeta": frozenset({"todos", "tarjeta"}),
    "probabilidad": frozenset({"todos", "probabilidad"}),
    "final": frozenset({"todos", "inicio_fin", "final"}),
}


def permite_alerta(tipo_alerta: str | None, tipo_evento: str) -> bool:
    """Indica si un tipo_alerta real del repo permite el evento dado."""
    valor = (tipo_alerta or "").strip().lower()
    return valor in _ALERTAS_POR_EVENTO.get(tipo_evento, frozenset())


def ids_equipos(partido: Partido) -> tuple[int | None, int | None]:
    """Obtiene (id_local, id_visitante) desde las filas Juega cargadas."""
    local_id = next((j.id_equipo for j in partido.juega if j.tipo == "local"), None)
    visitante_id = next((j.id_equipo for j in partido.juega if j.tipo == "visitante"), None)
    return local_id, visitante_id


def agrupar_destinatarios(
    subs: list[tuple[UsuarioEquipoSub, Usuario]], tipo_evento: str
) -> dict[int, tuple[str | None, bool]]:
    """Agrupa por usuario uniendo suscripciones (1 solo mensaje por usuario)."""
    agrupados: dict[int, tuple[str | None, bool]] = {}
    for sub, usuario in subs:
        id_usuario = usuario.id_usuario
        chat_actual, permitido_actual = agrupados.get(id_usuario, (None, False))
        if chat_actual is None:
            chat_actual = (
                (usuario.chat_id_telegram or "").strip()
                or (sub.chat_id_telegram or "").strip()
                or None
            )
        permitido = permitido_actual or permite_alerta(sub.tipo_alerta, tipo_evento)
        agrupados[id_usuario] = (chat_actual, permitido)
    return agrupados
