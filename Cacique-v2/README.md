# Cacique

Plataforma web full-stack de resultados de fútbol en vivo, estadísticas, analítica probabilística y noticias en tiempo real. Backend en FastAPI con PostgreSQL, frontend en Next.js, sincronización con ESPN y panel de administración.

## Badges

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115.0-009688?logo=fastapi)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15+-blue?logo=postgresql)
![Alembic](https://img.shields.io/badge/Alembic-1.13.2-black)
![Next.js](https://img.shields.io/badge/Next.js-16.5.2-black?logo=nextdotjs)
![React](https://img.shields.io/badge/React-19.3.1-61DAFB?logo=react)
![TypeScript](https://img.shields.io/badge/TypeScript-5.x-blue?logo=typescript)
![Tailwind CSS](https://img.shields.io/badge/Tailwind-4.3.3-38BDF8?logo=tailwindcss)

---

## Características principales

Describidas según la implementación real de la rama actual (`feat/admin-panel`).

### En Vivo & Partidos

Dashboard en tiempo real con tira de 7 días, selector de calendario y actualizaciones por WebSocket. Endpoints:

- `GET /api/matches` — listado de partidos con filtros por fecha, competición y estado.
- `GET /api/matches/{id}` — detalle completo de un partido.
- `POST /api/matches/{id}/refresh` / `POST /api/matches/{id}/enrich` — actualización bajo demanda desde ESPN.
- `GET /api/matches/{id}/probabilities` — probabilidad más reciente y serie histórica.
- `POST /api/matches/{id}/probabilities/recalculate` — recálculo del motor probabilístico.
- WebSocket `/ws/matches/{match_id}` y `/ws/live` — snapshot inicial y actualizaciones en tiempo real (marcador, estado, minuto, eventos, probabilidades, estadísticas y alineaciones).

### Competiciones

Catálogo de torneos con tablas de posiciones, fixture y resumen por torneo. Torneos definidos en `COMPETITIONS_CATALOG`:

- Premier League (`eng.1`), LaLiga (`esp.1`), Serie A (`ita.1`), Bundesliga (`ger.1`), Ligue 1 (`fra.1`), Brasileirão Serie A (`bra.1`).
- Liga Profesional Argentina (`arg.1`) y Copa Argentina (`arg.copa`).
- Copa Libertadores (`conmebol.libertadores`) y Copa Sudamericana (`conmebol.sudamericana`).
- UEFA Champions League (`uefa.champions`), UEFA Europa League (`uefa.europa`), UEFA Conference League (`uefa.europa.conf`).

Endpoints:

- `GET /api/competitions` — listado de competiciones.
- `GET /api/competitions/{id}/standings` — tabla de posiciones por temporada.
- `POST /api/competitions/{id}/sync` — sincronización de un torneo desde ESPN.

### Equipos y Mis Equipos

Consulta de clubes con detalle, plantel, últimos y próximos partidos, y aproximación de Elo. Seguimiento de equipos favoritos del usuario autenticado.

Endpoints:

- `GET /api/teams` — listado de equipos con filtros.
- `GET /api/teams/{id}` — detalle de equipo.
- `GET /api/teams/{id}/overview` — vista de lectura para "Mis Equipos" (100 % read-only).
- `GET /api/teams/{id}/players` — plantilla de un equipo.
- `GET /api/favorites` — equipos favoritos del usuario.
- `POST /api/favorites/teams/{id}` — agregar favorito.
- `DELETE /api/favorites/teams/{id}` — quitar favorito.
- `PATCH /api/favorites/teams/{id}/alert` — tipo de alerta.
- `PATCH /api/favorites/teams/{id}/telegram` — chat_id de Telegram por suscripción.

### Noticias (`/noticias`)

Feed público consumido desde ESPN (`lang=es&region=AR`) vía `GET /api/news`, sin autenticación. Incluye:

- Caché TTL en memoria.
- Deduplicación por URL canónica, titular normalizado, imagen e historia en ventana de 24 h.
- Filtros por liga y búsqueda simple (`q`).
- Paginación (`limit`, `offset`).

Ligas principales por defecto (`NEWS_MAIN_LIGAS`): Liga Profesional Argentina, Copa Argentina, Copa Libertadores, Copa Sudamericana, Premier League, LaLiga, Serie A, Bundesliga, Ligue 1, Brasileirão Serie A, UEFA Champions League, UEFA Europa League, UEFA Conference League.

Endpoint: `GET /api/news` (parámetros opcionales `liga`, `q`, `limit`, `offset`).

### Notificaciones en tiempo real

Campanita en el header con alertas de partidos y noticias filtradas por los equipos favoritos del usuario autenticado. Endpoint: `GET /api/notifications` (100 % read-only, combina partidos y noticias cacheadas filtradas por favoritos).

### Perfil y cuenta (`/profile`)

Gestión de datos personales, cambio de contraseña, equipos favoritos y vinculación con Telegram Bot.

Endpoints:

- `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`.
- `GET /api/auth/me`, `PATCH /api/auth/me`, `POST /api/auth/change-password`, `DELETE /api/auth/me`.
- `GET /api/favorites/telegram/status`, `POST /api/favorites/telegram/link`, `POST /api/favorites/telegram/verify`, `POST /api/favorites/telegram/test`, `DELETE /api/favorites/telegram/link`.

**Integración opcional:** el bot de Telegram requiere `TELEGRAM_BOT_TOKEN` y `TELEGRAM_BOT_USERNAME` configurados. No está activo por defecto si no se proveen.

### Reportes y sugerencias (`/reportes`)

Envío y seguimiento de problemas o mejoras por parte de usuarios autenticados.

Endpoints:

- `POST /api/reports` — crear reporte (usuario autenticado y activo).
- `GET /api/reports/me` — listar reportes propios.
- `GET /api/reports/overview`, `GET /api/reports/elo-ranking`, `GET /api/reports/probability-accuracy` — métricas globales read-only.

### Reportes & Elo / Asistente Cacique (chatbot RAG)

Chat con el asistente Cacique vía `POST /api/chat`. Funciona sin autenticación (usuario opcional). El LLM es **opcional y configurable**: se activa solo si se define `LLM_API_KEY`; de lo contrario el asistente responde con lógica basada en datos locales sin llamada a proveedor externo.

Endpoint: `POST /api/chat` (cuerpo: `message`, `id_partido` opcional, `history` opcional).

### Panel de Administración (`/admin`)

Todas las rutas bajo `/api/admin/*` requieren rol de administrador. Secciones implementadas:

- **Resumen:** `GET /api/admin/summary` (KPIs de BD y disco), `GET /api/admin/system/status` (estado de subsistemas).
- **Simulador Eventos:** `GET /api/admin/simulator` (simulaciones activas).
- **Moderación:** `GET /api/admin/reports` (listado con filtros y paginación), `PATCH /api/admin/reports/{id}` (cambiar estado y nota de admin).
- **Backups:** `GET /api/admin/backups`, `POST /api/admin/backups` (pg_dump real), `GET /api/admin/backups/{filename}/download`, `DELETE /api/admin/backups/{filename}`.
- **Usuarios:** `GET /api/admin/users`, `PATCH /api/admin/users/{id}`, `DELETE /api/admin/users/{id}`.
- **Sistema:** `POST /api/admin/system/sync-pending-enrichments`, `POST /api/admin/system/sync-daily`.

Frontend del panel: `frontend/src/app/admin/page.tsx` y componentes en `frontend/src/components/admin/`.

### Integraciones opcionales / no configuradas por defecto

- **Telegram Bot:** requiere `TELEGRAM_BOT_TOKEN` y `TELEGRAM_BOT_USERNAME`. Desactivado si no se configuran.
- **LLM del chatbot RAG:** requiere `LLM_API_KEY`. Sin clave, el asistente usa datos locales sin llamada a proveedor externo.
- **APScheduler / workers en background:** controlado por `ENABLE_BACKGROUND_WORKERS` (habilitado por defecto). Jobs: sincronización en vivo cada 45 s, enriquecimiento pendiente cada ~3 min, catálogo y fixtures cada 6 h.

---

## Stack tecnológico

| Área | Tecnología | Versión |
|------|-----------|---------|
| **Frontend** | Next.js | 16.5.2 |
| | React | 19.3.1 |
| | TypeScript | 5.x |
| | Tailwind CSS | 4.3.3 |
| | Zod | 4.6.7 |
| | React Hook Form | 7.93.0 |
| | Recharts | 3.11.3 |
| **Backend** | FastAPI | 0.115.0 |
| | Python | >=3.11 |
| | Uvicorn | 0.32.0 |
| | SQLAlchemy | 2.0.36 |
| | Pydantic | 2.9.2 |
| | python-jose | 3.3.0 |
| | passlib[bcrypt] | 1.7.4 |
| **Base de datos / Migraciones** | PostgreSQL | (via asyncpg / psycopg2) |
| | asyncpg | 0.29.0 |
| | psycopg2-binary | 2.9.9 |
| | Alembic | 1.13.2 |
| **Tiempo real** | WebSockets (FastAPI) | nativo |
| **Integraciones / Workers** | httpx (ESPN) | 0.27.2 |
| | APScheduler | 3.10.4 |
| | python-dotenv | 1.0.1 |
| **Calidad / Testing** | pytest | 8.3.4 |
| | pytest-asyncio | 0.23.7 |
| | pytest-cov | 5.0.0 |
| | ruff | 0.6.9 |
| | mypy | 1.11.2 |
| | ESLint | 10.x |

---

## Estructura del proyecto

```
.
├── README.md
├── AGENTS.md
├── SPEC.md
├── .gitignore
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── alembic/
│   │   └── versions/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── admin.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── chat.py
│   │   │   │   ├── competitions.py
│   │   │   │   ├── content.py
│   │   │   │   ├── favorites.py
│   │   │   │   ├── health.py
│   │   │   │   ├── matches.py
│   │   │   │   ├── news.py
│   │   │   │   ├── notifications.py
│   │   │   │   ├── probabilities.py
│   │   │   │   ├── reports.py
│   │   │   │   ├── simulator.py
│   │   │   │   ├── sync.py
│   │   │   │   └── teams.py
│   │   │   └── __init__.py
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   └── ws/
│   │   │       └── matches_ws.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── database.py
│   │   │   ├── security.py
│   │   │   ├── exceptions/
│   │   │   └── ws_manager.py
│   │   ├── integrations/
│   │   │   ├── espn/
│   │   │   │   ├── client.py
│   │   │   │   └── mapper.py
│   │   │   ├── llm/
│   │   │   └── telegram/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── workers/
│   │       └── scheduler.py
│   └── tests/
│       ├── unit/
│       └── integration/
└── frontend/
    ├── package.json
    ├── next.config.ts
    ├── tsconfig.json
    └── src/
        ├── app/
        │   ├── admin/
        │   ├── chat/
        │   ├── competitions/
        │   ├── login/
        │   ├── matches/[id]/
        │   ├── my-teams/
        │   ├── noticias/
        │   ├── profile/
        │   ├── reportes/
        │   ├── reports/
        │   ├── teams/
        │   ├── layout.tsx
        │   ├── page.tsx
        │   └── globals.css
        ├── lib/
        │   ├── api.ts
        │   ├── types.ts
        │   ├── auth-context.tsx
        │   ├── favorites-context.tsx
        │   ├── ws-context.tsx
        │   ├── match-stats.ts
        │   └── utils.ts
        └── components/
            ├── layout/
            ├── matches/
            ├── profile/
            ├── admin/
            └── ui/
```

Excluidos del árbol: `node_modules`, `.next`, `.venv`, `__pycache__`, `.env` y dumps `.sql`.

---

## Requisitos previos e instalación local

### Prerrequisitos

- Python >= 3.11
- Node.js >= 20 (recomendado LTS)
- PostgreSQL >= 15 (local o remoto)
- Git

### Base de datos / Migraciones

1. Crear la base de datos y el usuario dedicado (ejemplo en `psql`):

```sql
CREATE DATABASE cacique_v2;
CREATE USER cacique WITH PASSWORD 'cacique';
GRANT ALL PRIVILEGES ON DATABASE cacique_v2 TO cacique;
```

2. Copiar el ejemplo de variables de entorno (never commit `.env`):

```bash
cp backend/.env.example backend/.env
```

```powershell
Copy-Item backend/.env.example backend/.env
```

3. Aplicar migraciones Alembic:

```bash
cd backend
alembic upgrade head
```

### Backend (FastAPI)

1. Crear y activar el entorno virtual:

```bash
cd backend
python -m venv .venv
```

Bash (Linux/macOS):

```bash
source .venv/bin/activate
```

PowerShell (Windows):

```powershell
.venv\Scripts\Activate.ps1
```

2. Instalar dependencias:

```bash
pip install -e .
```

3. Levantar el servidor:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

La API queda disponible en `http://localhost:8000` con documentación en `/docs` y `/redoc`.

### Frontend (Next.js)

1. Instalar dependencias:

```bash
cd frontend
npm install
```

2. (Opcional) Definir la URL del backend en `.env.local` si no es `localhost`:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

3. Levantar en modo desarrollo:

```bash
npm run dev
```

La aplicación queda disponible en `http://localhost:3000`.

### Docker Compose

No hay `docker-compose.yml` en el repositorio. El despliegue se hace de forma manual siguiendo los pasos anteriores.

---

## Variables de entorno

| Variable | Componente | Obligatoria | Descripción | Ejemplo |
|----------|-----------|-------------|-------------|---------|
| `DATABASE_URL` | Backend | Sí | URL de conexión async a PostgreSQL | `postgresql+asyncpg://cacique:cacique@localhost:5432/cacique_v2` |
| `DATABASE_URL_SYNC` | Backend | Sí | URL síncrona para migraciones/backups | `postgresql+psycopg2://cacique:cacique@localhost:5432/cacique_v2` |
| `TIMEZONE` | Backend | No | Zona horaria para display y filtros | `America/Argentina/Buenos_Aires` |
| `CORS_ORIGINS` | Backend | No | Orígenes CORS permitidos | `http://localhost:3000` |
| `ENABLE_BACKGROUND_WORKERS` | Backend | No | Activa APScheduler | `true` |
| `ESPN_TIMEOUT_SECONDS` | Backend | No | Timeout de requests a ESPN | `10` |
| `ENRICHMENT_CACHE_TTL_LIVE` | Backend | No | TTL de caché de enriquecimiento (seg) | `60` |
| `SECRET_KEY` | Backend | Sí | Clave para firmar JWT | `change-me-in-production-use-secrets-token-urlsafe-32` |
| `JWT_ALGORITHM` | Backend | No | Algoritmo JWT | `HS256` |
| `JWT_EXPIRE_MINUTES` | Backend | No | Expiración del token (minutos) | `10080` |
| `LLM_API_KEY` | Backend | No | Clave del LLM para el chatbot RAG (opcional) | `sk-...` |
| `LLM_MODEL` | Backend | No | Modelo de lenguaje | `gpt-3.5-turbo` |
| `LLM_BASE_URL` | Backend | No | URL base del proveedor LLM | `https://api.openai.com/v1` |
| `LLM_TIMEOUT_SECONDS` | Backend | No | Timeout del LLM (seg) | `30` |
| `TELEGRAM_BOT_TOKEN` | Backend | No | Token del bot de Telegram (opcional) | `123456:ABC-DEF1234` |
| `TELEGRAM_BOT_USERNAME` | Backend | No | Username del bot (opcional) | `cacique_bot` |
| `FRONTEND_URL` | Backend | No | URL del frontend para enlaces | `http://localhost:3000` |
| `PG_DUMP_PATH` | Backend | No | Ruta del binario `pg_dump` para backups | `/usr/bin/pg_dump` |
| `BACKUP_DOCKER_CONTAINER` | Backend | No | Contenedor Docker de la BD para backups | `cacique-db` |
| `BACKUP_DOCKER_TIMEOUT_SECONDS` | Backend | No | Timeout del backup (seg) | `120` |
| `NEXT_PUBLIC_API_URL` | Frontend | No | URL de la API backend | `http://localhost:8000` |
| `NEXT_PUBLIC_WS_URL` | Frontend | No | URL de WebSocket backend | `ws://localhost:8000` |

Los ejemplos son placeholders ficticios. Nunca se incluyen claves, tokens ni contraseñas reales. El archivo `.env` está en `.gitignore`.

---

## API y documentación interactiva

La API expone Swagger UI en `/docs` y ReDoc en `/redoc` (habilitados por defecto en FastAPI).

Principales endpoints, agrupados por área:

| Área | Endpoint | Método | Autenticación |
|------|----------|--------|---------------|
| Salud | `/health` | GET | No |
| Auth | `/api/auth/register` | POST | No |
| Auth | `/api/auth/login` | POST | No |
| Auth | `/api/auth/logout` | POST | No |
| Auth | `/api/auth/me` | GET / PATCH / DELETE | Sí (Bearer) |
| Partidos | `/api/matches` | GET | No |
| Partidos | `/api/matches/{id}` | GET | No |
| Partidos | `/api/matches/{id}/refresh` | POST | No |
| Partidos | `/api/matches/{id}/enrich` | POST | No |
| Partidos | `/api/matches/{id}/probabilities` | GET | No |
| Partidos | `/api/matches/{id}/probabilities/recalculate` | POST | No |
| Competiciones | `/api/competitions` | GET | No |
| Competiciones | `/api/competitions/{id}/standings` | GET | No |
| Competiciones | `/api/competitions/{id}/sync` | POST | No |
| Equipos | `/api/teams` | GET | No |
| Equipos | `/api/teams/{id}` | GET | No |
| Equipos | `/api/teams/{id}/overview` | GET | No |
| Equipos | `/api/teams/{id}/players` | GET | No |
| Favoritos | `/api/favorites` | GET | Sí |
| Favoritos | `/api/favorites/teams/{id}` | POST / DELETE | Sí |
| Favoritos | `/api/favorites/teams/{id}/alert` | PATCH | Sí |
| Favoritos | `/api/favorites/teams/{id}/telegram` | PATCH | Sí |
| Favoritos | `/api/favorites/telegram/*` | POST / DELETE | Sí |
| Noticias | `/api/news` | GET | No |
| Notificaciones | `/api/notifications` | GET | Sí |
| Reportes | `/api/reports` | POST | Sí (activo) |
| Reportes | `/api/reports/me` | GET | Sí |
| Reportes | `/api/reports/overview`, `/elo-ranking`, `/probability-accuracy` | GET | No |
| Chatbot | `/api/chat` | POST | Opcional |
| Sync | `/api/sync/fixtures` | POST | No |
| Sync | `/api/sync/today` | POST | No |
| Sync | `/api/sync/live` | POST | No |
| Admin | `/api/admin/*` | Varios | Sí (rol admin) |
| WebSocket | `/ws/matches/{match_id}` | WS | No |
| WebSocket | `/ws/live` | WS | No |

WebSockets: `/ws/matches/{match_id}` (partido específico) y `/ws/live` (resumen global de partidos en vivo).

---

## Tests y verificación de calidad

Ejecutar desde la carpeta correspondiente, cada comando en una línea separada (sin encadenar con `&&`).

Backend:

```bash
cd backend
pytest
```

```bash
cd backend
ruff check
```

```bash
cd backend
ruff format --check
```

```bash
cd backend
mypy
```

Frontend:

```bash
cd frontend
npx tsc --noEmit
```

```bash
cd frontend
npx eslint
```

Tests de unidad (`tests/unit/`) no tocan BD ni red. Tests de integración (`tests/integration/`) usan BD real.

---

## Capturas de pantalla

Esta sección está preparada para recibir capturas reales. Guardar imágenes en `docs/screenshots/` y descomentar los bloques HTML cuando estén disponibles.

```html
<!--
<img src="docs/screenshots/dashboard-en-vivo.png" alt="Dashboard en vivo" width="600">
<img src="docs/screenshots/noticias.png" alt="Feed de noticias" width="600">
<img src="docs/screenshots/panel-admin.png" alt="Panel de administración" width="600">
-->
```

Hasta que se suban las capturas, los enlaces de imagen permanecerán comentados para evitar imágenes rotas en GitHub.

---

## Notas técnicas y uso de datos externos

Los datos deportivos y las noticias se obtienen de endpoints públicos no oficiales de ESPN, con fines educativos y de portafolio. Están sujetos a cambios, limitaciones de velocidad o retiradas por parte del proveedor sin previo aviso. El proyecto no tiene afiliación oficial con ESPN.

- La caché de noticias tiene TTL en memoria y deduplicación en ventana de 24 h.
- La sincronización en vivo depende de la disponibilidad del proveedor externo.
- El WebSocket requiere que el backend esté accesible desde el frontend (mismo host o CORS configurado).

---


