# Cacique v2 - Especificación Técnica y Roadmap

## Visión General
Plataforma web de resultados de fútbol en vivo, motor probabilístico en tiempo real y chatbot RAG. Proyecto de Taller de Integración - UADER FCyT.

---

## Modelo Relacional (DER Oficial)

### Entidades Principales
- **COMPETICION** → especializaciones: **LIGA** / **COPA**
- **EQUIPO**
- **JUGADOR**
- **PARTIDO**
- **JUEGA** (relación N:M con tipo local/visitante)
- **EVENTO** (gol, penal, tarjeta, cambio, VAR)
- **HISTORIAL** (probabilidades Elo+Poisson por timestamp)
- **POSICION** (tabla de posiciones por competición/temporada/grupo)

### Núcleo de Usuarios, Contenido y Administración
- **USUARIO** (auth JWT, roles)
- **USUARIO_EQUIPO_SUB** (suscripciones + alertas Telegram)
- **REPORTE** (reportes de usuarios)
- **NOTICIA** + **NOTICIA_EQUIPO_SOBRE** (contenido editorial)
- **BACKUP** (integridad SHA-256)
- **AUDITORIA** (trazabilidad de operaciones)

### Tablas de Posición y Auditoría (detalle real de `backend/app/models/`)
- **POSICION** (`posicion`): `id_posicion` PK, `id_competicion` FK→`competicion.id_competicion`, `id_equipo` FK→`equipo.id_equipo`, `temporada`, `grupo`, `posicion`, `puntos`, `jugados`, `ganados`, `empatados`, `perdidos`, `goles_favor`, `goles_contra`, `diferencia_gol`, `forma`, `updated_at` (TIMESTAMPTZ). Única: `(id_competicion, temporada, grupo, id_equipo)`.
- **AUDITORIA** (`auditoria`): `id_auditoria` PK, `fecha` (TIMESTAMPTZ), `servicio`, `operacion`, `estado` (ok/error), `latencia_ms`, `detalle` (Text).

---

## Roadmap por Verticales

### Vertical 1 (Actual) - Backend Core & Sincronización ESPN
**Objetivo:** API REST read-only + workers de sincronización automática contra ESPN.

**Alcance:**
- Esquema relacional PostgreSQL fiel al DER (SQLAlchemy 2.0 Async + Alembic)
- Cliente aislado de ESPN (`integrations/espn/ESPNClient`, `espn_mapper.py`)
- Catálogo oficial de 12 competiciones (5 ligas europeas top + Brasileirão Serie A + Liga Argentina + 4 copas internacionales): `eng.1`, `esp.1`, `ita.1`, `ger.1`, `fra.1`, `bra.1`, `arg.1`, `arg.copa`, `conmebol.libertadores`, `conmebol.sudamericana`, `uefa.champions`, `uefa.europa`
- Sincronización de fixtures y posiciones (`sync_catalog_and_fixtures`, `sync_competition_by_slug`)
- Worker en vivo con APScheduler (`sync_live_matches` cada 45s)
- Enriquecimiento de partidos (`enrich_match_summary`): eventos, estadísticas avanzadas, formaciones
- API REST de lectura (`/health`, `/api/competitions`, `/api/competitions/{id}/standings`, `/api/matches`, `/api/matches/{id}`, `/api/matches/{id}/probabilities`, `/api/teams`, `/api/teams/{id}`, `/api/teams/{id}/players`, `/api/reports/...`)
- Endpoints POST para sincronización manual (`/api/sync/fixtures`, `/api/sync/today`, `/api/sync/live`, `/api/competitions/{id}/sync`) y enriquecimiento bajo demanda (`POST /api/matches/{id}/enrich`)
- Auth JWT (`/api/auth/register`, `/api/auth/login`, `/api/auth/me`, PATCH `/api/auth/me`), favoritos (`/api/favorites`), simulador (`/api/simulator/start`, `/api/simulator/{id}/tick`, `/api/simulator/{id}/stop`, `/api/simulator/{id}/reset`, `GET /api/simulator/status`), chat (`/api/chat`), WebSocket tiempo real (`/ws/matches/{match_id}`, `/ws/live`)
- **Regla estricta:** Ningún GET muta BD ni llama a ESPN. Escritura solo en services invocados por workers o POST.

**Entregables:**
- `backend/` con modelo, migraciones, servicios, workers, API
- Tests unitarios + integración (pytest)
- Script de poblado inicial verificable

---

### Vertical 2 (Próxima) - Tiempo Real & Frontend
**Objetivo:** Experiencia en vivo real-time + UI moderna.

**Alcance (RF-03 a RF-10, RNF-02):**
- WebSockets (FastAPI + `websockets` o Socket.IO) para push de goles, tarjetas, cambios, probabilidades
- Frontend React 18 + TypeScript + Tailwind CSS
- TanStack Query (React Query) para server state
- Páginas: Home (partidos en vivo), Detalle de partido (timeline, stats, formaciones), Tabla de posiciones, Calendario por competición
- Componentes reutilizables: `MatchCard`, `EventTimeline`, `ProbabilityGauge`, `StandingsTable`
- Tema oscuro/claro, responsive, accesibilidad (WCAG AA)

---

### Vertical 3 (Próxima) - Motor Probabilístico & Simulador
**Objetivo:** Predicciones Elo + Poisson en vivo + inyección controlada de eventos.

**Alcance (RF-13, RF-14, RNF-12, RNF-13, RF-15):**
- `MotorProbabilistico`: Elo pre-partido + Poisson en vivo (actualización por minuto/evento)
- Persistencia en `HISTORIAL` (snapshot cada cambio significativo o cada 5 min)
- `GestorSimulador`: inyección programática de eventos (gol, tarjeta, cambio) para testing y demos
- API: `GET /api/matches/{id}/probabilities`, `POST /api/simulator/inject-event`
- Métricas: calibración Brier score, log-loss histórico

---

### Vertical 4 (Próxima) - Auth, Alertas, RAG & Admin
**Objetivo:** Usuario completo, notificaciones, IA y administración.

**Alcance (RF-12, RF-17, RF-18, RF-19, RF-20, RNF-11, RNF-15):**
- **Auth JWT** (`USUARIO`): registro, login, refresh, roles (admin/user)
- **Suscripciones + Alertas Telegram** (`USUARIO_EQUIPO_SUB`, `NotificadorTelegram`): tipos `gol`, `tarjeta`, `inicio`, `final`, `todos`
- **ChatbotRAG**: índice vectorial (pgvector o Chroma) sobre noticias, reportes, resúmenes de partidos; filtro de dominio deportivo; fallback graceful ante error de LLM
- **Panel Admin**: gestión de noticias, reportes, backups programados, verificación integridad SHA-256 (`BACKUP`), auditoría (`AUDITORIA`)

---

## Reglas de Arquitectura (Ver AGENTS.md)
1. Capas sin saltos: `api/routes` → `services` → `repositories` → `models` + `integrations/espn` aislado
2. GET = read-only; escritura solo en services (workers/POST)
3. Fuera de `integrations/espn` solo DTOs Pydantic tipados
4. Cambios de esquema solo via Alembic
5. CI limpio: `pytest` exit code 0

---

## Stack Tecnológico
| Capa | Tecnología |
|------|------------|
| API | FastAPI + Uvicorn |
| ORM | SQLAlchemy 2.0 (Async) + asyncpg |
| Migraciones | Alembic |
| Scheduler | APScheduler (AsyncIOScheduler) |
| HTTP Client | httpx.AsyncClient |
| Validación | Pydantic v2 + pydantic-settings |
| Testing | pytest + pytest-asyncio + httpx.AsyncClient (testclient) |
| Timezone | zoneinfo / pytz (America/Argentina/Buenos_Aires) |
| Frontend (V2) | Next.js 16.5.2 + React 19.3.1 + TypeScript 5 + Tailwind CSS 4.3.3 (App Router) |
| WebSockets (V2) | FastAPI WebSocket (`/ws/matches/{match_id}`, `/ws/live`) |
| Vector DB (V4) | pgvector / Chroma |
| LLM (V4) | OpenAI API / Azure OpenAI / Ollama local |

---

## Variables de Entorno (backend/.env)
```env
DATABASE_URL=postgresql+asyncpg://cacique:cacique@localhost:5432/cacique_v2
DATABASE_URL_SYNC=postgresql+psycopg2://cacique:cacique@localhost:5432/cacique_v2
TIMEZONE=America/Argentina/Buenos_Aires
ENABLE_BACKGROUND_WORKERS=true
ESPN_TIMEOUT_SECONDS=10
ENRICHMENT_CACHE_TTL_LIVE=60
```

---

## Endpoints API (Vertical 1)

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/health` | Health check + DB connectivity (`SELECT 1`) |
| GET | `/api/competitions` | Lista competiciones (liga/copa, metadatos, especialización) |
| GET | `/api/competitions/{id}/standings` | Tabla de posiciones (filtro equipos reales) |
| POST | `/api/competitions/{id}/sync` | Sincronización manual de una competición desde ESPN |
| GET | `/api/matches` | Filtros: fecha (YYYY-MM-DD en AR), competicion_id, estado, paginación |
| GET | `/api/matches/{id}` | Detalle completo (partido + equipos + eventos + stats + historial + probabilidades) |
| POST | `/api/matches/{id}/enrich` | Enriquecimiento bajo demanda (eventos, stats, formaciones) |
| GET | `/api/matches/{id}/probabilities` | Última probabilidad + serie histórica (`historial`) |
| POST | `/api/matches/{id}/probabilities/recalculate` | Fuerza recálculo de probabilidades (MotorProbabilistico) |
| GET | `/api/teams` | Lista equipos con filtros y paginación |
| GET | `/api/teams/{id}` | Detalle de equipo (últimos/próximos partidos, plantel, Elo) |
| GET | `/api/teams/{id}/players` | Plantilla de un equipo |
| GET | `/api/favorites` | Equipos favoritos del usuario autenticado |
| POST | `/api/favorites/teams/{team_id}` | Añadir equipo a favoritos |
| DELETE | `/api/favorites/teams/{team_id}` | Eliminar equipo de favoritos |
| POST | `/api/auth/register` | Registro de usuario |
| POST | `/api/auth/login` | Login (JWT) |
| GET | `/api/auth/me` | Perfil del usuario autenticado |
| PATCH | `/api/auth/me` | Actualizar perfil |
| GET | `/api/reports/overview` | Métricas globales (read-only) |
| GET | `/api/reports/elo-ranking` | Ranking Elo de equipos |
| GET | `/api/reports/probability-accuracy` | Brier score y acierto de probabilidades |
| GET | `/api/reports/admin/audit-logs` | Logs de auditoría (solo admin) |
| POST | `/api/sync/fixtures` | Sincronización catálogo + fixtures (temporada) |
| POST | `/api/sync/today` | Sincronización partidos del día (ESPN) |
| POST | `/api/sync/live` | Sincronización partidos en vivo (fecha) |
| POST | `/api/simulator/start` | Iniciar simulación de partido |
| POST | `/api/simulator/{match_id}/tick` | Avanzar simulación N minutos |
| POST | `/api/simulator/{match_id}/stop` | Detener simulación automática |
| POST | `/api/simulator/{match_id}/reset` | Reiniciar simulación |
| GET | `/api/simulator/status` | Estado de simulación(s) |
| POST | `/api/chat` | Chatbot RAG (asistente Cacique) |
| GET | `/ws/matches/{match_id}` | WebSocket detalle de partido en vivo |
| GET | `/ws/live` | WebSocket resumen global de partidos en vivo |

---

## Catálogo Oficial de Competiciones (COMPETITIONS_CATALOG)

| ESPN Slug | Nombre | País | Tipo | Parámetros |
|-----------|--------|------|------|------------|
| `eng.1` | Premier League | Inglaterra | liga | cantidad_fechas=38 |
| `esp.1` | LaLiga | España | liga | cantidad_fechas=38 |
| `ita.1` | Serie A | Italia | liga | cantidad_fechas=38 |
| `ger.1` | Bundesliga | Alemania | liga | cantidad_fechas=34 |
| `fra.1` | Ligue 1 | Francia | liga | cantidad_fechas=34 |
| `bra.1` | Brasileirão Serie A | Brasil | liga | cantidad_fechas=38 |
| `arg.1` | Liga Profesional Argentina | Argentina | liga | cantidad_fechas=27 |
| `arg.copa` | Copa Argentina | Argentina | copa | existen_vueltas=false |
| `conmebol.libertadores` | Copa Libertadores | Sudamérica | copa | existen_vueltas=true |
| `conmebol.sudamericana` | Copa Sudamericana | Sudamérica | copa | existen_vueltas=true |
| `uefa.champions` | UEFA Champions League | Europa | copa | existen_vueltas=true |
| `uefa.europa` | UEFA Europa League | Europa | copa | existen_vueltas=true |

---

## Particularidades de ESPN y Fixture

### Headers de navegador
`ESPNClient` (`integrations/espn/client.py`) envía en cada request headers de navegador para evitar rate-limiting (403) de ESPN/Akamai:
- `User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) ... Chrome/131.0.0.0 ...`
- `Accept: application/json`

### `fetch_league_metadata` y respaldo `logo_espn_cdn`
- `fetch_league_metadata(slug)` consulta `GET /apis/site/v2/sports/soccer/{slug}/scoreboard` **sin parámetro `dates`**, que siempre devuelve `leagues[0].logos[0].href` (logo de la competición).
- En `fetch_season_scoreboard`, si ESPN no devuelve metadatos al consultar por rango de fechas, se hace **fallback** a `fetch_league_metadata(slug)`.
- El logo final de la competición se resuelve como: `extract_logo(league_info)` → `catalog.logo` → `catalog.logo_espn_cdn` (COMPETITIONS_CATALOG / `ESPN_LEAGUE_LOGO_CDN` en mapper.py). Para `arg.copa` no hay CDN fijo (`logo_espn_cdn: None`), se toma directo de `fetch_league_metadata`.

### Asignación de jornadas (`sync_service.py`, `assign_missing_jornadas`)
- Caso A (doble round-robin: `bra.1`, `eng.1`, `esp.1`, `ita.1`, `ger.1`, `fra.1`): exactamente `max_fechas = (num_equipos - 1) * 2` jornadas (**38** para 20 equipos, **34** para 18 equipos), cada una con `num_equipos // 2` partidos (10 o 9). Jornadas ordenadas `Fecha 1..N`. Elimina cruces duplicados y coloca postergados sueltos en la jornada base más cercana donde quepan.
- Caso B (resto, p. ej. `arg.1` y copas): agrupado por ventana de hasta 4 días sin repetir equipo en la misma jornada; numeración `Fecha 1, 2, 3...` continua.

---
## Normalización ESPN → Dominio

### Estados de Partido
| ESPN Status | Dominio |
|-------------|---------|
| STATUS_SCHEDULED | `programado` |
| STATUS_IN_PROGRESS, STATUS_FIRST_HALF, STATUS_SECOND_HALF, STATUS_OVERTIME | `en_juego` |
| STATUS_HALFTIME | `medio_tiempo` |
| STATUS_FINAL, STATUS_FULL_TIME | `finalizado` |
| STATUS_POSTPONED | `postergado` |
| STATUS_CANCELED | `cancelado` |

### Minuto de Juego
- Segundos (ej. `2700`) → dividir por 60
- String `"45+2'"` → parsear `45`
- Siempre entero (minutos)

### Clave Determinista de Evento
```
espn_event_key = f"{minuto}_{tipo}_{origen}_{jugador_normalizado}"
```
- `nro_evento` secuencial por partido (1, 2, 3...)

---

## Caché de Enriquecimiento
| Estado Partido | TTL |
|----------------|-----|
| `finalizado` + `enriquecido_at` exists | Permanente (no re-ejecutar) |
| `en_juego` / `medio_tiempo` | 60 segundos |
| `programado` / `postergado` / `cancelado` | No aplica (no enriquecer) |

---

## Particularidades de Sincronización en Vivo (`sync_live_matches`)

1. **Selección de partidos candidato:**
   - Todos con `estado IN ('en_juego', 'medio_tiempo')` sin límite de antigüedad
   - `programado` con `hora_inicio` entre `now - 24h` y `now + 30m`

2. **Agrupamiento por competición + fechas únicas:**
   - Calcular fechas `YYYYMMDD` únicas en **UTC** y en **America/Argentina/Buenos_Aires (UTC-3)**
   - Consultar `fetch_scoreboard_by_date` para cada fecha en ambas zonas
   - Evita perder partidos nocturnos que cruzan medianoche UTC vs local

3. **Enriquecimiento condicional:**
   - Si `en_juego` / `medio_tiempo` / recién `finalizado` SIN `enriquecido_at` (o caché >60s en vivo) → `enrich_match_summary`

---

## Métricas de Calidad (Definition of Done Vertical 1)
- [ ] `alembic upgrade head` aplica sin errores en BD limpia
- [ ] `pytest backend/tests -v` → exit code 0, todos los tests en verde
- [ ] Script de poblado inicial carga ≥12 competiciones, ≥200 equipos, ≥500 partidos (temporada 2026)
- [ ] `GET /api/matches/{id}` responde <200ms (p95) en local
- [ ] `sync_live_matches` no deja partidos huérfanos en `en_juego` >3h
- [ ] Idempotencia: re-ejecutar sync no duplica filas ni rompe `nro_evento`
- [ ] Zero raw ESPN dicts outside `integrations/espn/`

---

## Notas de Alineación con el Informe PDF (UADER)

Desajustes detectados contra `Informe_Taller_Final_Definitivo.pdf` para corregir en el archivo **editable** del informe (no es código):

1. **DER (pág. 12) y Modelo Relacional / listado de tablas (págs. 15–16):** faltan las tablas `POSICION` y `AUDITORIA`. Ambas existen en `backend/app/models/standing.py` y `backend/app/models/admin.py` y están mapeadas en el DER oficial de `SPEC.md`.
   - `POSICION` (`posicion`): `id_posicion` PK, `id_competicion` FK→`competicion.id_competicion`, `id_equipo` FK→`equipo.id_equipo`, `temporada`, `grupo`, `posicion`, `puntos`, `jugados`, `ganados`, `empatados`, `perdidos`, `goles_favor`, `goles_contra`, `diferencia_gol`, `forma`, `updated_at` (TIMESTAMPTZ). Única: `(id_competicion, temporada, grupo, id_equipo)`.
   - `AUDITORIA` (`auditoria`): `id_auditoria` PK, `fecha` (TIMESTAMPTZ), `servicio`, `operacion`, `estado` (ok/error), `latencia_ms`, `detalle` (Text).

2. **Elección de Tecnología (pág. 14):** figura «React + Tailwind CSS»; la implementación usa **Next.js 16.5.2 + React 19.3.1 + TypeScript 5 + Tailwind CSS 4.3.3** (ver `frontend/package.json` y Stack Tecnológico de este SPEC).

3. **Catálogo de competiciones:** pasó de 11 a 12 al sumar `bra.1` (Brasileirão Serie A, Brasil, liga, `cantidad_fechas=38`). Actualizar cualquier tabla/listado del informe que aún diga 11.