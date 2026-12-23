# AGENTS.md - Reglas Estrictas de Ingeniería para Cacique v2

> **Este documento es ley.** Cualquier desviación requiere aprobación explícita por escrito en el PR.

---

## 1. Arquitectura Modular en Capas (Sin Saltos)

```
backend/app/
├── api/routes/          # Endpoints FastAPI (solo HTTP → DTO → Service)
├── services/            # Lógica de negocio, orquestación, workers
├── repositories/        # Acceso a datos (upserts, queries, auditoría)
├── models/              # SQLAlchemy 2.0 ORM models
├── integrations/espn/   # ÚNICO lugar que toca ESPN raw dicts
│   ├── client.py        # ESPNClient (httpx.AsyncClient)
│   └── mapper.py        # DTOs Pydantic + mappers ESPN → Dominio
├── workers/             # APScheduler jobs (lifespan integration)
├── core/                # config, database, security
└── schemas/             # DTOs Pydantic para API (request/response)
```

**Regla de oro:** Un layer solo importa del layer de abajo. Nunca al revés. Nunca saltear.

- `routes` → `services` → `repositories` → `models`
- `services` → `integrations.espn` (solo para fetch externo)
- `workers` → `services` (mismo nivel que routes)

---

## 2. GET = Read-Only Absoluto

| Método HTTP | ¿Puede mutar BD? | ¿Puede llamar ESPN? |
|-------------|------------------|---------------------|
| GET         | ❌ NO            | ❌ NO               |
| POST        | ✅ Sí (vía service) | ✅ Sí (vía service) |
| PUT/PATCH   | ✅ Sí (vía service) | ✅ Sí (vía service) |
| DELETE      | ✅ Sí (vía service) | ❌ NO               |

**Excepción cero.** Si un GET necesita "calentar caché", eso es un bug de diseño. Usa POST `/enrich` o workers.

---

## 3. Aislamiento Total de ESPN

**Fuera de `backend/app/integrations/espn/` está PROHIBIDO:**
- `response.json()` sin mapear
- Acceder a claves como `data['competitions'][0]['season']`
- `dict.get()`, `dict[]` sobre payloads ESPN
- Cualquier lógica de parsing de fechas/estados ESPN

**Dentro de `integrations/espn/` SÍ:**
- `ESPNClient` hace `httpx.AsyncClient.get()` → `response.json()` → retorna `dict` crudo
- `espn_mapper.py` define **DTOs Pydantic tipados** para cada respuesta
- Mappers `map_competition()`, `map_match()`, `map_events()`, `map_standings()`, `map_summary()` retornan **solo DTOs**

**Contrato:** `services` y `repositories` reciben y devuelven **exclusivamente DTOs Pydantic o modelos SQLAlchemy**. Nunca `dict` crudo de ESPN.

---

## 4. Migraciones Solo vía Alembic

| Acción | Permitido? |
|--------|------------|
| `alembic revision --autogenerate -m "..."` | ✅ Sí |
| `alembic upgrade head` | ✅ Sí |
| `ALTER TABLE` en `main.py` / `database.py` / scripts | ❌ NO |
| `Base.metadata.create_all()` en producción | ❌ NO |
| Migraciones manuales SQL en `backend/alembic/versions/` | ✅ Solo si autogenerate falla (raro) |

**Workflow obligatorio:**
1. Cambiar `models/*.py`
2. `alembic revision --autogenerate -m "descripción clara"`
3. Revisar el archivo generado en `versions/`
4. `alembic upgrade head`
5. Commit migración + modelos juntos

---

## 5. Calidad de Entrega (Definition of Done)

Cada commit/PR debe pasar **localmente** antes de push:

```bash
# 1. Formato y lint
ruff check backend/
ruff format backend/

# 2. Type checking
mypy backend/

# 3. Tests (exit code 0 obligatorio)
pytest backend/tests -v

# 4. Migraciones aplican limpio en BD fresca
# (verificar en CI con container postgres)
```

**No hacer push si algo falla.** El CI es espejo, no red de seguridad.

---

## 6. Convenciones de Código

### Nombrado
| Elemento | Convención | Ejemplo |
|----------|------------|---------|
| Tablas BD | `snake_case` plural | `partido`, `usuario_equipo_sub` |
| PK compuestas | `_` entre nombres | `(id_partido, nro_evento)` |
| Modelos Python | `PascalCase` singular | `Partido`, `UsuarioEquipoSub` |
| Atributos/Columnas | `snake_case` | `id_partido`, `hora_inicio` |
| DTOs Pydantic | `PascalCase` + sufijo `DTO` | `MatchDetailDTO`, `CompetitionCreateDTO` |
| Servicios | `PascalCase` + `Service` | `SyncService`, `EnrichmentService` |
| Repositorios | `PascalCase` + `Repository` | `PartidoRepository` |
| Constantes | `UPPER_SNAKE_CASE` | `COMPETITIONS_CATALOG`, `STATUS_MAP` |

### Async / Concurrencia
- Todo I/O (DB, HTTP, FS) → `async def`
- `asyncio.gather()` para fan-out independiente
- `async with session.begin()` para transacciones
- **Windows:** `asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())` en `main.py` y tests

### Timezones
- **Siempre** `TIMESTAMPTZ` en BD (UTC internamente)
- **Siempre** `zoneinfo.ZoneInfo("America/Argentina/Buenos_Aires")` para display/filtros de fecha
- `hora_inicio` se guarda en UTC; filtros `fecha=YYYY-MM-DD` se interpretan en TZ Argentina

### Manejo de Errores
- Excepciones de dominio en `core/exceptions.py` (`NotFoundError`, `ConflictError`, `ExternalAPIError`)
- `routes` capturan y mapean a `HTTPException` con `status_code` apropiado
- `services`/`repositories` **nunca** levantan `HTTPException`
- Log estructurado: `logger.info("sync.started", competicion=slug, season=year)`

---

## 7. Testing Strategy

| Tipo | Ubicación | Qué prueba |
|------|-----------|------------|
| Unitario | `tests/unit/` | Mappers, validadores, lógica pura (sin DB) |
| Integración | `tests/integration/` | Repositories (DB real), Services (DB + ESPN mock), API (TestClient) |
| E2E | `tests/e2e/` | Flujos completos (opcional V1) |

**Fixtures:** `tests/conftest.py` con `async_session`, `espn_client_mock`, `sample_espn_payloads`.

**Regla:** Tests de integración usan BD real (testcontainers o local). Tests unitarios **nunca** tocan DB ni red.

---

## 8. Seguridad (Vertical 1 - Preparación)

- No hardcodear secrets. Solo `.env` (gitignored) + `.env.example`
- `DATABASE_URL` con usuario dedicado (`cacique`/`cacique`), no `postgres`/`postgres`
- `SECRET_KEY` para JWT (V4) - generar con `secrets.token_urlsafe(32)`
- Rate limiting en API (V2) - `slowapi` o middleware custom
- CORS restrictivo: solo origen frontend conocido

---

## 9. Observabilidad (Mínimo V1)

- `AUDITORIA` table: toda operación write (sync, enrich, manual POST) registra:
  - `servicio`, `operacion`, `estado` (ok/error), `latencia_ms`, `detalle` (JSON string)
- Logs: `structlog` o `logging` con JSON format
- `/health` verifica `SELECT 1` en DB

---

## 10. Git Workflow

```
main ←── develop ←── feature/* ←── (tu branch)
```

- `main`: solo releases taggeadas
- `develop`: integra features validadas
- `feature/*`: una vertical o sub-tarea por branch
- **Commit messages:** `tipo(scope): mensaje` (Conventional Commits)
  - `feat(sync): add live match enrichment with 60s cache`
  - `fix(mapper): handle overtime status mapping`
  - `refactor(models): split competition into liga/copa`

---

## 11. Dependencias - Pinning Estricto

`requirements.txt` / `pyproject.toml` con versiones **exactas** (`==`). No `>=`, no `~=`.

```toml
[project]
dependencies = [
    "fastapi==0.115.0",
    "uvicorn[standard]==0.32.0",
    "sqlalchemy==2.0.36",
    "asyncpg==0.29.0",
    "psycopg2-binary==2.9.9",
    "alembic==1.13.2",
    "httpx==0.27.2",
    "pydantic==2.9.2",
    "pydantic-settings==2.5.2",
    "apscheduler==3.10.4",
    "python-dotenv==1.0.1",
    "pytest==8.3.4",
    "pytest-asyncio==0.23.7",
    "pytest-cov==5.0.0",
    "ruff==0.6.9",
    "mypy==1.11.2",
]
```

---

## 12. Checklist Pre-Commit (Mental)

- [ ] ¿Mi cambio respeta las 4 capas?
- [ ] ¿Los GET son puros read-only?
- [ ] ¿Saqué todo `dict` crudo de ESPN fuera de `integrations/espn/`?
- [ ] ¿Generé migración Alembic si toqué modelos?
- [ ] ¿Pasé `ruff`, `mypy`, `pytest` en local?
- [ ] ¿Agregué tests para lógica nueva?
- [ ] ¿Documenté en `SPEC.md` si cambié contratos?

---

## 13. Excepciones (Proceso Formal)

Si **necesitas** romper una regla:
1. Abre issue `RFC: Excepción a regla X`
2. Argumenta por qué no hay alternativa
3. Aprobación de 2+ maintainers
4. Documenta en `AGENTS.md` sección "Excepciones Aprobadas" con link al issue

> **Hasta la fecha: 0 excepciones aprobadas.**

---

*Fin de AGENTS.md — Cumplir estrictamente.*