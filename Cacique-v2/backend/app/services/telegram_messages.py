"""Construcción de mensajes HTML escapados para alertas de Telegram."""

import html

from app.core.config import settings
from app.models.match import Partido
from app.services.telegram_transitions import (
    VENTAJA_GOL_MINUTO,
    MatchTransition,
)

ESTADO_LABELS = {
    "programado": "Programado",
    "en_juego": "En juego",
    "medio_tiempo": "Medio tiempo",
    "finalizado": "Finalizado",
    "postergado": "Postergado",
    "cancelado": "Cancelado",
}

TIPOS_EVENTO_GOL = frozenset({"gol", "penal", "en_contra"})
TIPOS_EVENTO_TARJETA = frozenset({"tarjeta_amarilla", "tarjeta_roja"})


def _equipo_nombre(partido: Partido, tipo: str) -> str:
    for juega in partido.juega:
        if juega.tipo == tipo and juega.equipo is not None:
            return html.escape(juega.equipo.nombre or tipo)
    return tipo.capitalize()


def _minuto(evento) -> str:
    if getattr(evento, "minuto", None) is not None:
        return f" (min {evento.minuto})"
    return ""


def _detalle_gol_nuevo(partido: Partido, minuto_actual: int | None) -> str | None:
    """Último evento de gol cuyo minuto sea coherente con el minuto actual del partido.

    Si no hay un evento nuevo confiable, retorna None para no mostrar un goleador
    desfasado de un gol anterior.
    """
    eventos = [e for e in (partido.eventos or []) if (e.tipo or "").lower() in TIPOS_EVENTO_GOL]
    if not eventos or minuto_actual is None:
        return None
    ventana = 3  # minutos de tolerancia
    candidatos = [
        e
        for e in eventos
        if e.minuto is not None and (minuto_actual - ventana) <= e.minuto <= minuto_actual
    ]
    if not candidatos:
        return None
    ultimo = max(candidatos, key=lambda evento: evento.nro_evento or 0)
    descripcion = (ultimo.descripcion or "").strip()
    return html.escape(descripcion) if descripcion else None


def _detalle_tarjeta(evento) -> str | None:
    tipo = (evento.tipo or "").lower()
    emoji = "🟨" if tipo == "tarjeta_amarilla" else "🟥"
    nombre_tarjeta = "Tarjeta amarilla" if tipo == "tarjeta_amarilla" else "Tarjeta roja"
    descripcion = (evento.descripcion or "").strip()
    minuto = _minuto(evento)
    detalle = f"{emoji} <b>{html.escape(nombre_tarjeta)}</b>{minuto}"
    if descripcion:
        detalle += f" · {html.escape(descripcion)}"
    return detalle


def construir_mensaje(partido: Partido, transicion: MatchTransition) -> str:
    """Arma el texto HTML de una alerta con todos los datos escapados."""
    nombre_competicion = (
        partido.competicion.nombre
        if partido.competicion and partido.competicion.nombre
        else "Cacique"
    )
    competicion = html.escape(nombre_competicion)
    local = _equipo_nombre(partido, "local")
    visitante = _equipo_nombre(partido, "visitante")
    goles_local = partido.resultado_local or 0
    goles_visitante = partido.resultado_visitante or 0
    estado_label = ESTADO_LABELS.get(partido.estado or "", partido.estado or "Sin estado")
    minuto = f" · Minuto {partido.minuto_juego}'" if partido.minuto_juego is not None else ""

    tipo_evento = transicion.tipo_evento
    detalle_extra: str | None = None
    clave = transicion.clave_evento

    if tipo_evento == "inicio":
        titulo = "🟢 <b>Inicio del partido</b>"
    elif tipo_evento == "gol":
        titulo = "⚽ <b>¡GOL!</b>"
        detalle_extra = _detalle_gol_nuevo(partido, partido.minuto_juego)
    elif tipo_evento == "medio_tiempo":
        titulo = "⏸️ <b>Medio tiempo</b>"
    elif tipo_evento == "tarjeta":
        evento = _evento_por_clave(partido, clave)
        if evento:
            detalle_extra = _detalle_tarjeta(evento)
        titulo = "🟨 <b>Tarjeta</b>"
    elif tipo_evento == "probabilidad":
        titulo = "📊 <b>Cambio de probabilidad</b>"
    elif tipo_evento == "final":
        titulo = "🏁 <b>Final del partido</b>"
    else:
        titulo = "🔔 <b>Actualización del partido</b>"

    lineas = [
        titulo,
        f"<b>{competicion}</b>",
        f"{local} {goles_local} - {goles_visitante} {visitante}",
        f"Estado: {html.escape(estado_label)}{minuto}",
    ]

    if detalle_extra:
        if tipo_evento == "gol":
            lineas.append(f"Goleador: {detalle_extra}")
        else:
            lineas.append(detalle_extra)

    frontend_url = (settings.frontend_url or "").strip().rstrip("/")
    if frontend_url:
        url = html.escape(f"{frontend_url}/matches/{partido.id_partido}", quote=True)
        lineas.append(f'<a href="{url}">Ver partido</a>')

    return "\n".join(lineas)


def _evento_por_clave(partido: Partido, clave: str):
    """Devuelve el evento de partido que coincide con una clave de tarjeta/gol.

    Busca por minuto + tipo embebidos en la clave (ej. tarjeta_23_tarjeta_amarilla_local).
    """
    if not clave:
        return None
    partes = clave.split("|")
    if len(partes) < VENTAJA_GOL_MINUTO:
        return None
    try:
        minuto = int(partes[1])
    except (ValueError, IndexError):
        return None
    tipo = partes[2]
    for evento in partido.eventos or []:
        if (evento.minuto or 0) == minuto and (evento.tipo or "").lower() == tipo:
            return evento
    return None
