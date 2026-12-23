"""Servicio de respaldos de base de datos (pg_dump nativo o via docker exec)."""

import asyncio
import hashlib
import os
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

from app.core.config import settings
from app.core.exceptions import ExternalAPIError

BACKUPS_DIR = Path(__file__).resolve().parents[2] / "backups"
ALLOWED_EXTENSIONS = {".sql", ".dump", ".backup"}

# Timeout para subprocess de pg_dump / docker exec (segundos)
PG_DUMP_TIMEOUT_SECONDS = 120


class AdminBackupsService:
    def __init__(self, backups_dir: Path = BACKUPS_DIR):
        self.backups_dir = backups_dir
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    # Parsing de DATABASE_URL
    # ------------------------------------------------------------------ #
    def _parse_database_url(self, database_url: str) -> dict[str, str]:
        """Parsea DATABASE_URL en componentes para pg_dump. No expone secretos."""
        # Quitar prefijos de driver (p. ej. postgresql+asyncpg://) para urlparse
        url_limpia = database_url
        if "+" in url_limpia.split("://", 1)[0]:
            esquema, resto = url_limpia.split("://", 1)
            url_limpia = esquema.split("+", 1)[0] + "://" + resto
        parsed = urlparse(url_limpia)
        return {
            "username": unquote(parsed.username) if parsed.username else "postgres",
            "password": unquote(parsed.password) if parsed.password else "",
            "hostname": parsed.hostname or "localhost",
            "port": str(parsed.port or 5432),
            "database": parsed.path.lstrip("/") if parsed.path else "postgres",
        }

    # ------------------------------------------------------------------ #
    # Validacion anti path-traversal
    # ------------------------------------------------------------------ #
    def _validar_filename(self, filename: str) -> None:
        """Valida estricto anti path-traversal."""
        if Path(filename).name != filename:
            raise ExternalAPIError("backups", "Nombre de archivo no valido")
        if not filename:
            raise ExternalAPIError("backups", "Nombre de archivo vacio")
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ExternalAPIError("backups", "Extension de archivo no permitida")

    def _resolver_ruta_segura(self, filename: str) -> Path:
        """Resuelve la ruta y valida que quede dentro del directorio de backups."""
        self._validar_filename(filename)
        archivo = (self.backups_dir / filename).resolve()
        if archivo.parent != self.backups_dir.resolve():
            raise ExternalAPIError("backups", "Ruta fuera del directorio permitido")
        return archivo

    # ------------------------------------------------------------------ #
    # Listado / descarga / borrado
    # ------------------------------------------------------------------ #
    def listar(self) -> list[dict]:
        """Lista archivos de respaldo reales en el directorio."""
        if not self.backups_dir.exists():
            return []
        archivos = []
        for p in sorted(self.backups_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS:
                stat = p.stat()
                archivos.append(
                    {
                        "nombre": p.name,
                        "fecha": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
                        "tamano_bytes": stat.st_size,
                    }
                )
        return archivos

    def descarga_path(self, filename: str) -> Path:
        """Retorna la ruta segura de un archivo para descarga."""
        return self._resolver_ruta_segura(filename)

    def borrar_path(self, filename: str) -> Path:
        """Retorna la ruta segura de un archivo para borrado."""
        return self._resolver_ruta_segura(filename)

    # ------------------------------------------------------------------ #
    # Creacion de respaldo
    # ------------------------------------------------------------------ #
    @staticmethod
    def _sanitizar_error(texto: str, password: str = "") -> str:
        """Elimina apariciones de la contraseña de un mensaje de error."""
        import re

        # Sanitizar patrones PGPASSWORD=... (por si aparece en argv/environment)
        texto = re.sub(r"PGPASSWORD=[^\s]+", "PGPASSWORD=***", texto)
        # Sanitizar cualquier aparición literal de la contraseña (si no esta vacía)
        if password:
            texto = re.sub(re.escape(password), "***", texto)
        return texto

    async def _ejecutar_nativo_con_archivo_final(
        self,
        cmd: list[str],
        env: dict[str, str],
        archivo_final: Path,
        nombre_archivo: str,
    ) -> dict:
        """Ejecuta pg_dump nativo que escribe directamente al archivo final (-f).

        Usa asyncio.to_thread + subprocess.run (lista de argumentos, sin shell)
        para funcionar sobre cualquier event loop, incluido
        WindowsSelectorEventLoopPolicy (donde create_subprocess_exec lanza
        NotImplementedError).
        """
        try:

            def _run_sincronico() -> subprocess.CompletedProcess:
                return subprocess.run(
                    cmd,
                    env=env,
                    capture_output=True,
                    check=False,
                    timeout=PG_DUMP_TIMEOUT_SECONDS,
                )

            resultado = await asyncio.to_thread(_run_sincronico)
            stderr = resultado.stderr or b""

            if resultado.returncode != 0:
                password = env.get("PGPASSWORD", "")
                detalle = self._sanitizar_error(stderr.decode("utf-8", errors="replace"), password)
                raise ExternalAPIError(
                    "backups",
                    f"pg_dump fallo (codigo {resultado.returncode}): {detalle[:500]}",
                )

            if not archivo_final.exists():
                raise ExternalAPIError("backups", "pg_dump no genero el archivo de respaldo")

            if archivo_final.stat().st_size == 0:
                raise ExternalAPIError("backups", "pg_dump genero un archivo de respaldo vacio")

            sha256 = hashlib.sha256()
            with archivo_final.open("rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    sha256.update(chunk)

            stat = archivo_final.stat()
            return {
                "mensaje": "Respaldo creado correctamente",
                "archivo": nombre_archivo,
                "tamano_bytes": stat.st_size,
                "checksum_sha256": sha256.hexdigest(),
            }
        except subprocess.TimeoutExpired:
            raise ExternalAPIError(
                "backups",
                f"pg_dump excedio el timeout de {PG_DUMP_TIMEOUT_SECONDS} segundos",
            ) from None
        except ExternalAPIError:
            raise
        except Exception as e:
            raise ExternalAPIError(
                "backups", f"Error ejecutando pg_dump: {type(e).__name__}"
            ) from e

    async def _ejecutar_docker_exec_y_guardar(
        self,
        docker_cmd: list[str],
        env: dict[str, str],
        archivo_final: Path,
        nombre_archivo: str,
    ) -> dict:
        """Ejecuta docker exec capturando stdout en bytes y guarda el respaldo de forma atomica.

        Escribe stdout (bytes) a un archivo temporal dentro del directorio de backups,
        valida que no este vacio y renombra de forma atomica al nombre final.
        Si algo falla, borra el archivo temporal.

        Usa asyncio.to_thread + subprocess.run (lista de argumentos, sin shell)
        para funcionar sobre cualquier event loop, incluido
        WindowsSelectorEventLoopPolicy (donde create_subprocess_exec lanza
        NotImplementedError).
        """
        archivo_tmp = None
        # La contraseña viaja solo en la variable de entorno PGPASSWORD (nunca en argv).
        password = env.get("PGPASSWORD", "")
        try:
            fd, ruta_tmp = tempfile.mkstemp(
                dir=str(self.backups_dir),
                prefix=f".{nombre_archivo}.tmp.",
                suffix=".partial",
            )
            os.close(fd)
            archivo_tmp = Path(ruta_tmp)

            def _run_sincronico() -> subprocess.CompletedProcess:
                return subprocess.run(
                    docker_cmd,
                    env=env,
                    capture_output=True,
                    check=False,
                    timeout=PG_DUMP_TIMEOUT_SECONDS,
                )

            resultado = await asyncio.to_thread(_run_sincronico)
            stdout = resultado.stdout or b""
            stderr = resultado.stderr or b""

            if resultado.returncode != 0:
                detalle = self._sanitizar_error(stderr.decode("utf-8", errors="replace"), password)
                raise ExternalAPIError(
                    "backups",
                    f"pg_dump en contenedor fallo (codigo {resultado.returncode}): {detalle[:500]}",
                )

            if not stdout or len(stdout) == 0:
                raise ExternalAPIError(
                    "backups", "pg_dump en contenedor no genero contenido de respaldo"
                )

            with archivo_tmp.open("wb") as f:
                f.write(stdout)

            if archivo_tmp.stat().st_size == 0:
                raise ExternalAPIError(
                    "backups", "pg_dump en contenedor genero un archivo de respaldo vacio"
                )

            archivo_tmp.replace(archivo_final)

            sha256 = hashlib.sha256(archivo_final.read_bytes())

            stat = archivo_final.stat()
            return {
                "mensaje": "Respaldo creado correctamente",
                "archivo": nombre_archivo,
                "tamano_bytes": stat.st_size,
                "checksum_sha256": sha256.hexdigest(),
            }
        except subprocess.TimeoutExpired:
            if archivo_tmp is not None and archivo_tmp.exists():
                archivo_tmp.unlink(missing_ok=True)
            raise ExternalAPIError(
                "backups",
                f"docker exec pg_dump excedio el timeout de {PG_DUMP_TIMEOUT_SECONDS} segundos",
            ) from None
        except ExternalAPIError:
            if archivo_tmp is not None and archivo_tmp.exists():
                archivo_tmp.unlink(missing_ok=True)
            raise
        except Exception as e:
            if archivo_tmp is not None and archivo_tmp.exists():
                archivo_tmp.unlink(missing_ok=True)
            raise ExternalAPIError(
                "backups", f"Error ejecutando pg_dump via docker: {type(e).__name__}"
            ) from e

    async def _estado_contenedor_docker(self, docker_path: str, container: str) -> str:
        """Retorna 'running', 'stopped', 'not_found' o 'docker_error'."""
        try:

            def _run_ps() -> subprocess.CompletedProcess:
                return subprocess.run(
                    [
                        docker_path,
                        "ps",
                        "--filter",
                        f"name=^/{container}$",
                        "--format",
                        "{{.Status}}",
                    ],
                    capture_output=True,
                    check=False,
                    timeout=10,
                )

            resultado = await asyncio.to_thread(_run_ps)
            if resultado.returncode != 0:
                return "docker_error"
            salida = (resultado.stdout or b"").decode("utf-8", errors="replace").strip()
            if not salida:
                return "not_found"
            if salida.lower().startswith("up"):
                return "running"
            return "stopped"
        except Exception:
            return "docker_error"

    async def crear_respaldo(self) -> dict:
        """Ejecuta pg_dump real (nativo o via docker exec) y retorna metadata del archivo creado."""
        database_url = settings.database_url
        db = self._parse_database_url(database_url)

        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        nombre_archivo = f"backup_{timestamp}.sql"
        archivo_final = self.backups_dir / nombre_archivo

        # ---------- Prioridad 1: pg_dump nativo ----------
        pg_dump_path = settings.pg_dump_path or shutil.which("pg_dump")
        if pg_dump_path:
            env = os.environ.copy()
            if db["password"]:
                env["PGPASSWORD"] = db["password"]
            cmd = [
                pg_dump_path,
                "-h",
                db["hostname"],
                "-p",
                db["port"],
                "-U",
                db["username"],
                "-d",
                db["database"],
                "-f",
                str(archivo_final),
            ]
            return await self._ejecutar_nativo_con_archivo_final(
                cmd, env, archivo_final, nombre_archivo
            )

        # ---------- Prioridad 2: fallback docker exec ----------
        docker_path = shutil.which("docker")
        if docker_path:
            container = settings.backup_docker_container
            # Verificar que el contenedor exista y este corriendo
            estado_contenedor = await self._estado_contenedor_docker(docker_path, container)
            if estado_contenedor != "running":
                raise ExternalAPIError(
                    "backups",
                    f"El contenedor Docker '{container}' no esta corriendo "
                    f"(estado: {estado_contenedor}). Iniciá Docker Desktop o el contenedor cacique-db.",
                )

            # pg_dump dentro del contenedor: conexion directa (localhost interno), sin -h/-p externos.
            # La contraseña se inyecta via variable de entorno PGPASSWORD (nunca en argv).
            env = os.environ.copy()
            if db["password"]:
                env["PGPASSWORD"] = db["password"]
            docker_cmd = [
                docker_path,
                "exec",
                container,
                "pg_dump",
                "-U",
                db["username"],
                "-d",
                db["database"],
            ]

            return await self._ejecutar_docker_exec_y_guardar(
                docker_cmd, env, archivo_final, nombre_archivo
            )

        # ---------- No hay ninguna herramienta ----------
        raise ExternalAPIError(
            "backups",
            "pg_dump no esta instalado en el sistema y no se encontro Docker. "
            "Instalá PostgreSQL client tools (pg_dump) o tené Docker disponible para el fallback.",
        )
