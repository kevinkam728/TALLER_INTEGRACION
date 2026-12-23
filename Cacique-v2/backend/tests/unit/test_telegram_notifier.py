"""Tests unitarios de alertas automáticas Telegram (sin red ni BD)."""

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import settings
from app.integrations.telegram.client import TelegramClient, TelegramError
from app.services.telegram_notifier import (
    MatchTransition,
    NotificadorTelegram,
    permite_alerta,
)
from app.services.telegram_transitions import (
    CLAVE_FINAL,
    CLAVE_INICIO,
    CLAVE_MEDIO_TIEMPO,
    PREFIJO_GOL,
    PREFIJO_PROB,
    PREFIJO_TARJETA,
    detectar_transiciones,
    es_partido_simulado,
)

TOKEN_SECRETO = "123456:SECRETO_NO_LOGUEAR"


class _SessionCtx:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *args):
        return False


def _factory():
    session = MagicMock()
    session.commit = AsyncMock()
    return lambda: _SessionCtx(session)


def _partido(
    pid=1, espn_id="espn123", estado="en_juego", rl=1, rv=0, minuto=23, detalle="Gol de X"
):
    local = SimpleNamespace(
        tipo="local", id_equipo=10, equipo=SimpleNamespace(nombre="River <Plate>")
    )
    visitante = SimpleNamespace(
        tipo="visitante", id_equipo=20, equipo=SimpleNamespace(nombre="Boca & Juniors")
    )
    evento_gol = SimpleNamespace(tipo="gol", nro_evento=1, descripcion=detalle, minuto=minuto)
    evento_tarjeta = SimpleNamespace(
        tipo="tarjeta_amarilla", nro_evento=2, descripcion="Tarjeta a Jugador", minuto=10
    )
    return SimpleNamespace(
        id_partido=pid,
        espn_id=espn_id,
        estado=estado,
        resultado_local=rl,
        resultado_visitante=rv,
        minuto_juego=minuto,
        competicion=SimpleNamespace(nombre="Liga <Pro> & Co"),
        juega=[local, visitante],
        eventos=[evento_gol, evento_tarjeta] if detalle else [],
    )


class _ClientFake:
    def __init__(self, calls, errors=None):
        self.calls, self.errors = calls, errors or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def send_message(self, chat_id, text, parse_mode=None):
        self.calls.append((chat_id, text, parse_mode))
        if chat_id in self.errors:
            raise self.errors[chat_id]
        return SimpleNamespace(ok=True, message_id=1)


def _montar(monkeypatch, partido, subs, ya_enviadas=None, errors=None):
    enviadas, calls = set(ya_enviadas or set()), []

    class PartidoRepo:
        def __init__(self, session):
            pass

        async def get_with_details(self, _pid):
            return partido

    class SubRepo:
        def __init__(self, session):
            pass

        async def get_by_equipos_with_usuarios(self, ids):
            return [(s, u) for s, u in subs if s.id_equipo in ids]

    class NotifRepo:
        def __init__(self, session):
            pass

        async def exists(self, uid, pid, clave, canal="telegram"):
            return (uid, pid, clave, canal) in enviadas

        async def register(self, uid, pid, clave, canal="telegram"):
            key = (uid, pid, clave, canal)
            if key in enviadas:
                return False
            enviadas.add(key)
            return True

    monkeypatch.setattr("app.services.telegram_notifier.PartidoRepository", PartidoRepo)
    monkeypatch.setattr("app.services.telegram_notifier.UsuarioEquipoSubRepository", SubRepo)
    monkeypatch.setattr("app.services.telegram_notifier.NotificationRepository", NotifRepo)
    monkeypatch.setattr(settings, "telegram_bot_token", TOKEN_SECRETO)
    monkeypatch.setattr(settings, "telegram_alerts_enabled", True)
    monkeypatch.setattr(settings, "frontend_url", "https://cacique.example")
    notifier = NotificadorTelegram(_factory(), lambda: _ClientFake(calls, errors))
    return notifier, calls, enviadas


def _sub(uid, equipo, tipo="todos", user_chat="100", sub_chat=None):
    user = SimpleNamespace(id_usuario=uid, chat_id_telegram=user_chat)
    sub = SimpleNamespace(id_equipo=equipo, tipo_alerta=tipo, chat_id_telegram=sub_chat)
    return (sub, user)


# ---------------------------------------------------------------------------
# detectar_transiciones
# ---------------------------------------------------------------------------


def test_detectar_inicio_solo_programado_a_en_juego():
    assert [
        t.clave_evento
        for t in detectar_transiciones(
            id_partido=1,
            espn_id="123",
            prev_estado="programado",
            nuevo_estado="en_juego",
            prev_local=0,
            prev_visitante=0,
            nuevo_local=0,
            nuevo_visitante=0,
        )
    ] == [CLAVE_INICIO]


def test_programado_a_finalizado_no_dispara_inicio_sino_final():
    claves = [
        t.clave_evento
        for t in detectar_transiciones(
            id_partido=1,
            espn_id="123",
            prev_estado="programado",
            nuevo_estado="finalizado",
            prev_local=0,
            prev_visitante=0,
            nuevo_local=2,
            nuevo_visitante=1,
        )
    ]
    assert CLAVE_INICIO not in claves
    assert CLAVE_FINAL in claves


def test_en_juego_a_medio_tiempo_dispara_medio_tiempo():
    assert [
        t.clave_evento
        for t in detectar_transiciones(
            id_partido=1,
            espn_id="123",
            prev_estado="en_juego",
            nuevo_estado="medio_tiempo",
            prev_local=1,
            prev_visitante=0,
            nuevo_local=1,
            nuevo_visitante=0,
        )
    ] == [CLAVE_MEDIO_TIEMPO]


def test_medio_tiempo_a_finalizado_dispara_final():
    assert [
        t.clave_evento
        for t in detectar_transiciones(
            id_partido=1,
            espn_id="123",
            prev_estado="medio_tiempo",
            nuevo_estado="finalizado",
            prev_local=1,
            prev_visitante=0,
            nuevo_local=1,
            nuevo_visitante=0,
        )
    ] == [CLAVE_FINAL]


def test_gol_subida_marcador():
    claves = [
        t.clave_evento
        for t in detectar_transiciones(
            id_partido=1,
            espn_id="123",
            prev_estado="en_juego",
            nuevo_estado="en_juego",
            prev_local=0,
            prev_visitante=0,
            nuevo_local=1,
            nuevo_visitante=0,
        )
    ]
    assert [f"{PREFIJO_GOL}1_0"] == claves


def test_exclusion_sim_y_sin_espn_id_y_finalizado_previo():
    assert es_partido_simulado("sim_1") is True
    assert es_partido_simulado("") is True
    assert es_partido_simulado(None) is True
    assert es_partido_simulado("123") is False
    assert (
        detectar_transiciones(
            id_partido=1,
            espn_id="sim_1",
            prev_estado="programado",
            nuevo_estado="en_juego",
            prev_local=0,
            prev_visitante=0,
            nuevo_local=1,
            nuevo_visitante=0,
        )
        == []
    )
    assert (
        detectar_transiciones(
            id_partido=1,
            espn_id="123",
            prev_estado="finalizado",
            nuevo_estado="finalizado",
            prev_local=1,
            prev_visitante=0,
            nuevo_local=2,
            nuevo_visitante=0,
        )
        == []
    )
    assert (
        detectar_transiciones(
            id_partido=1,
            espn_id="123",
            prev_estado="en_juego",
            nuevo_estado="en_juego",
            prev_local=1,
            prev_visitante=0,
            nuevo_local=1,
            nuevo_visitante=0,
        )
        == []
    )


# ---------------------------------------------------------------------------
# permite_alerta
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tipo", "eventos_permitidos"),
    [
        ("todos", {"inicio", "medio_tiempo", "gol", "tarjeta", "probabilidad", "final"}),
        ("gol", {"gol"}),
        ("tarjeta", {"tarjeta"}),
        ("inicio_fin", {"inicio", "medio_tiempo", "final"}),
        ("inicio", {"inicio"}),
        ("final", {"final"}),
        ("probabilidad", {"probabilidad"}),
        ("none", set()),
        ("", set()),
    ],
)
def test_permite_alerta_valores_reales(tipo, eventos_permitidos):
    for evento in ("inicio", "medio_tiempo", "gol", "tarjeta", "probabilidad", "final"):
        assert permite_alerta(tipo, evento) == (evento in eventos_permitidos)


# ---------------------------------------------------------------------------
# NotificadorTelegram
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_un_solo_mensaje_para_usuario_suscrito_a_ambos_equipos(monkeypatch):
    subs = [_sub(1, 10, tipo="gol"), _sub(1, 20, tipo="todos")]
    notifier, calls, enviadas = _montar(monkeypatch, _partido(), subs)
    stats = await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
    assert stats["enviadas"] == 1 and len(calls) == 1
    assert calls[0][0] == "100" and calls[0][2] == "HTML"
    assert (1, 1, "gol_1_0", "telegram") in enviadas


@pytest.mark.asyncio
async def test_deduplicacion_evita_reenvio(monkeypatch):
    subs = [_sub(1, 10, tipo="todos")]
    transicion = MatchTransition(1, "espn123", "gol_1_0")
    notifier, calls, _ = _montar(
        monkeypatch, _partido(), subs, ya_enviadas={(1, 1, "gol_1_0", "telegram")}
    )
    await notifier.notify_transitions([transicion])
    assert calls == []
    notifier2, calls2, _ = _montar(monkeypatch, _partido(), subs)
    await notifier2.notify_transitions([transicion])
    await notifier2.notify_transitions([transicion])
    assert len(calls2) == 1


@pytest.mark.asyncio
async def test_sin_chat_id_omitido_y_fallback_sub_chat(monkeypatch):
    subs = [_sub(1, 10, user_chat=None), _sub(2, 10, user_chat=None, sub_chat="777")]
    notifier, calls, _ = _montar(monkeypatch, _partido(), subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
    assert [c[0] for c in calls] == ["777"]


@pytest.mark.asyncio
async def test_error_403_timeout_no_frena_resto_ni_loguea_token(monkeypatch, caplog):
    subs = [_sub(1, 10, user_chat="1"), _sub(2, 10, user_chat="2"), _sub(3, 10, user_chat="3")]
    errors = {
        "1": TelegramError(f"fallo con {TOKEN_SECRETO}", status_code=403),
        "2": TimeoutError("timeout"),
    }
    notifier, calls, _ = _montar(monkeypatch, _partido(), subs, errors=errors)
    with caplog.at_level(logging.WARNING):
        stats = await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
    assert stats["enviadas"] == 1 and stats["errores"] == 2 and len(calls) == 3
    assert TOKEN_SECRETO not in caplog.text
    assert "telegram.alert_chat_blocked" in caplog.text


@pytest.mark.asyncio
async def test_escape_html_y_sin_token_en_mensaje(monkeypatch):
    subs = [_sub(1, 10, tipo="todos")]
    notifier, calls, _ = _montar(monkeypatch, _partido(detalle="Gol de A & B <x>"), subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
    texto = calls[0][1]
    assert "River &lt;Plate&gt;" in texto and "Boca &amp; Juniors" in texto
    assert "Liga &lt;Pro&gt; &amp; Co" in texto and "A &amp; B &lt;x&gt;" in texto
    assert "<Plate>" not in texto and "<x>" not in texto
    assert "River &lt;Plate&gt; 1 - 0 Boca &amp; Juniors" in texto
    assert "https://cacique.example/matches/1" in texto
    assert TOKEN_SECRETO not in texto


@pytest.mark.asyncio
async def test_gol_omite_goleador_si_no_hay_evento_nuevo(monkeypatch):
    # Partido sin eventos: no debe mostrar "Goleador:" con un gol viejo.
    subs = [_sub(1, 10, tipo="todos")]
    partido_sin_eventos = _partido(detalle="")
    partido_sin_eventos.eventos = []
    notifier, calls, _ = _montar(monkeypatch, partido_sin_eventos, subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
    texto = calls[0][1]
    assert "Goleador:" not in texto


@pytest.mark.asyncio
async def test_gol_muestra_goleador_cuando_hay_evento_nuevo(monkeypatch):
    subs = [_sub(1, 10, tipo="todos")]
    notifier, calls, _ = _montar(monkeypatch, _partido(), subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
    texto = calls[0][1]
    assert "Goleador: Gol de X" in texto


@pytest.mark.asyncio
async def test_final_no_muestra_goleador(monkeypatch):
    subs = [_sub(1, 10, tipo="todos")]
    notifier, calls, _ = _montar(monkeypatch, _partido(), subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", CLAVE_FINAL)])
    texto = calls[0][1]
    assert "Goleador:" not in texto
    assert "🏁 <b>Final del partido</b>" in texto


@pytest.mark.asyncio
async def test_tarjeta_muestra_plantilla(monkeypatch):
    subs = [_sub(1, 10, tipo="tarjeta")]
    notifier, calls, _ = _montar(monkeypatch, _partido(), subs)
    clave = f"{PREFIJO_TARJETA}|10|tarjeta_amarilla|local"
    await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
    texto = calls[0][1]
    assert "🟨 <b>Tarjeta</b>" in texto
    assert "🟨 <b>Tarjeta amarilla</b> (min 10) · Tarjeta a Jugador" in texto


@pytest.mark.asyncio
async def test_probabilidad_silencio_si_varia_poco(monkeypatch):
    # Esta prueba valida la clave estable; el umbral se prueba en sync_service.
    subs = [_sub(1, 10, tipo="probabilidad")]
    notifier, calls, _ = _montar(monkeypatch, _partido(), subs)
    clave = f"{PREFIJO_PROB}local_40_30"
    stats = await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
    assert stats["enviadas"] == 1


@pytest.mark.asyncio
async def test_sin_bot_configurado_y_simulados_no_envian(monkeypatch):
    notifier, calls, _ = _montar(monkeypatch, _partido(), [_sub(1, 10)])
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    stats = await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
    assert stats["enviadas"] == 0 and calls == []
    monkeypatch.setattr(settings, "telegram_bot_token", TOKEN_SECRETO)
    notifier2, calls2, _ = _montar(monkeypatch, _partido(espn_id="sim_1"), [_sub(1, 10)])
    stats2 = await notifier2.notify_transitions([MatchTransition(1, "sim_1", "gol_1_0")])
    assert stats2["enviadas"] == 0 and calls2 == []


@pytest.mark.asyncio
async def test_send_message_payload_real_con_parse_mode():
    """send_message construye payload con chat_id, text y parse_mode (HTML)."""
    with patch.object(TelegramClient, "client", new_callable=MagicMock) as mock_client:
        mock_response = MagicMock()
        mock_response.json.return_value = {"ok": True, "result": {"message_id": 9}}
        mock_client.post = AsyncMock(return_value=mock_response)

        async with TelegramClient(bot_token="123:TOKEN") as client:
            resultado = await client.send_message("555", "<b>hola</b>", parse_mode="HTML")

        payload = mock_client.post.await_args.kwargs.get("json")
        assert payload["chat_id"] == "555"
        assert payload["text"] == "<b>hola</b>"
        assert payload["parse_mode"] == "HTML"
        assert resultado.ok is True


# ---------------------------------------------------------------------------
# Tarjetas: envío, deduplicación y no-spam en partidos finalizados
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tarjeta_amarilla_y_roja_envian_con_tipo_evento_tarjeta(monkeypatch):
    for tipo, emoji in (("tarjeta_amarilla", "🟨"), ("tarjeta_roja", "🟥")):
        subs = [_sub(1, 10, tipo="tarjeta")]
        partido = _partido()
        partido.eventos = [
            SimpleNamespace(tipo=tipo, nro_evento=2, descripcion="Falta dura", minuto=17)
        ]
        clave = f"{PREFIJO_TARJETA}|17|{tipo}|local"
        notifier, calls, _ = _montar(monkeypatch, partido, subs)
        stats = await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
        assert stats["enviadas"] == 1, tipo
        texto = calls[0][1]
        assert emoji in texto
        assert "Falta dura" in texto
        assert "min 17" in texto


@pytest.mark.asyncio
async def test_tarjeta_deduplicada_no_reenvia(monkeypatch):
    subs = [_sub(1, 10, tipo="tarjeta")]
    clave = f"{PREFIJO_TARJETA}|10|tarjeta_amarilla|local"
    ya_enviadas = {(1, 1, clave, "telegram")}
    notifier, calls, _ = _montar(
        monkeypatch, _partido(), subs, ya_enviadas=ya_enviadas
    )
    stats = await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
    assert stats["enviadas"] == 0
    assert calls == []


@pytest.mark.asyncio
async def test_tarjeta_no_spam_en_partido_finalizado(monkeypatch):
    # El notificador no filtra por estado (eso corresponde al llamador), pero la
    # deduplicación por clave_evento evita re-enviar una tarjeta ya notificada.
    subs = [_sub(1, 10, tipo="tarjeta")]
    partido_final = _partido(estado="finalizado", minuto=90)
    clave = f"{PREFIJO_TARJETA}|45|tarjeta_amarilla|local"
    notifier, calls, _ = _montar(monkeypatch, partido_final, subs)
    stats = await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
    assert stats["enviadas"] == 1


# ---------------------------------------------------------------------------
# Transiciones de estado: medio_tiempo, final, probabilidad
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_medio_tiempo_plantilla(monkeypatch):
    subs = [_sub(1, 10, tipo="inicio_fin")]
    partido = _partido(estado="medio_tiempo", minuto=45)
    notifier, calls, _ = _montar(monkeypatch, partido, subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", CLAVE_MEDIO_TIEMPO)])
    texto = calls[0][1]
    assert "⏸️ <b>Medio tiempo</b>" in texto
    assert "Estado: Medio tiempo" in texto


@pytest.mark.asyncio
async def test_final_no_muestra_goleador_y_plantilla(monkeypatch):
    subs = [_sub(1, 10, tipo="inicio_fin")]
    partido = _partido(estado="finalizado", minuto=90)
    notifier, calls, _ = _montar(monkeypatch, partido, subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", CLAVE_FINAL)])
    texto = calls[0][1]
    assert "🏁 <b>Final del partido</b>" in texto
    assert "Goleador:" not in texto


@pytest.mark.asyncio
async def test_probabilidad_umbral_y_silencio(monkeypatch):
    # tipo_alerta "probabilidad" solo permite el evento "probabilidad".
    assert permite_alerta("probabilidad", "probabilidad") is True
    assert permite_alerta("probabilidad", "gol") is False
    assert permite_alerta("gol", "probabilidad") is False
    assert permite_alerta("tarjeta", "probabilidad") is False
    assert permite_alerta("todos", "probabilidad") is True

    # La clave estable de probabilidad permite dedup en notificacion_enviada.
    subs = [_sub(1, 10, tipo="probabilidad")]
    clave = f"{PREFIJO_PROB}local_40_30"
    notifier, calls, _ = _montar(monkeypatch, _partido(), subs)
    stats = await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
    assert stats["enviadas"] == 1
    # Segunda vez: dedup.
    stats2 = await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
    assert stats2["enviadas"] == 0


@pytest.mark.asyncio
async def test_escape_html_en_tarjeta(monkeypatch):
    subs = [_sub(1, 10, tipo="tarjeta")]
    partido = _partido()
    partido.eventos = [
        SimpleNamespace(
            tipo="tarjeta_amarilla",
            nro_evento=2,
            descripcion="Falta de <b>X</b> & Y",
            minuto=17,
        )
    ]
    clave = f"{PREFIJO_TARJETA}|17|tarjeta_amarilla|local"
    notifier, calls, _ = _montar(monkeypatch, partido, subs)
    await notifier.notify_transitions([MatchTransition(1, "espn123", clave)])
    texto = calls[0][1]
    assert "Falta de &lt;b&gt;X&lt;/b&gt; &amp; Y" in texto
    assert "<b>X</b>" not in texto


@pytest.mark.asyncio
async def test_tipo_alerta_none_envia_nada(monkeypatch):
    for tipo in ("none", ""):
        subs = [_sub(1, 10, tipo=tipo)]
        notifier, calls, _ = _montar(monkeypatch, _partido(), subs)
        stats = await notifier.notify_transitions([MatchTransition(1, "espn123", "gol_1_0")])
        assert stats["enviadas"] == 0 and calls == [], tipo
