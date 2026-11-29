"""Acesso ao PostgreSQL: pool de conexões, helpers de consulta e executor de migrations."""
import logging
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from psycopg2.extras import Json, RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from .config import settings

log = logging.getLogger("parque.db")
_pool: ThreadedConnectionPool | None = None
MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def init_pool(retries: int = 30, delay: float = 2.0) -> None:
    """Abre o pool; espera o banco subir (útil no docker compose)."""
    global _pool
    if _pool:
        return
    last = None
    for attempt in range(1, retries + 1):
        try:
            _pool = ThreadedConnectionPool(1, 12, dsn=settings.DATABASE_URL, connect_timeout=5)
            log.info("Conectado ao PostgreSQL")
            return
        except psycopg2.OperationalError as exc:
            last = exc
            log.warning("Banco indisponível (tentativa %s/%s): %s", attempt, retries, str(exc).strip())
            time.sleep(delay)
    raise RuntimeError(f"Não foi possível conectar ao PostgreSQL: {last}")


def close_pool() -> None:
    global _pool
    if _pool:
        _pool.closeall()
        _pool = None


@contextmanager
def transaction():
    """Devolve um cursor (dict) dentro de uma transação: commit no fim, rollback em erro."""
    conn = _pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _pool.putconn(conn)


def fetchall(sql: str, params=()) -> list[dict]:
    with transaction() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def fetchone(sql: str, params=()) -> dict | None:
    with transaction() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql: str, params=()) -> int:
    with transaction() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def jsonb(value) -> Json:
    return Json(value)


def run_migrations() -> list[str]:
    """Aplica os arquivos migrations/*.sql ainda não aplicados. Devolve a lista aplicada agora."""
    applied_now = []
    conn = _pool.getconn()
    try:
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(727274)")   # evita duas instâncias migrando juntas
            cur.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
            conn.commit()
            cur.execute("SELECT version FROM schema_migrations")
            done = {r[0] for r in cur.fetchall()}
            for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                if path.name in done:
                    continue
                log.info("Aplicando migration %s", path.name)
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (path.name,))
                conn.commit()
                applied_now.append(path.name)
            cur.execute("SELECT pg_advisory_unlock(727274)")
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _pool.putconn(conn)
    return applied_now
