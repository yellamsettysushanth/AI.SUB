"""The Postgres connection (Supabase, or any other Postgres)."""
import logging
import threading
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from ..errors import AppError

log = logging.getLogger(__name__)
SCHEMA = Path(__file__).with_name("schema.sql")

# Only these four are created. Voice IDs are never guessed: they come from the admin page or .env.
VOICES = [
    ("jarnathan", "Jarnathan", "Confident and Versatile", "Confident, expressive, versatile, natural male narration",
     ["YouTube videos", "Professional narration", "Storytelling", "Commentary"], False, 1),
    ("dan", "Dan", "Engaging Science Instructor", "Clear, engaging, informative, professional male narration",
     ["Educational content", "Explanations", "Documentaries", "Tutorials"], True, 2),
    ("mark", "Mark", "Casual, Relaxed and Light", "Friendly, casual, relaxed, natural conversational male voice",
     ["YouTube commentary", "Gaming content", "Casual narration", "Social media videos"], True, 3),
    ("narrator", "Premium Narrator", "Deep, Powerful and Cinematic", "Deep, mature, rich, authoritative male narration",
     ["Cinematic videos", "Dramatic storytelling", "Trailers", "Professional narration"], False, 4),
]

# The starting values. After the first start, plans are changed on the admin page.
PLANS = [
    {"id": "free", "name": "Free", "price_inr": 0, "monthly_characters": 2000, "max_characters": 1000, "monthly_generations": 10, "history_limit": 5,
     "downloads": False, "all_voices": False, "premium_controls": False, "priority": 0, "position": 1},
    {"id": "pro", "name": "Pro", "price_inr": 299, "monthly_characters": 20000, "max_characters": 5000, "monthly_generations": None, "history_limit": 100,
     "downloads": True, "all_voices": True, "premium_controls": False, "priority": 1, "position": 2},
    {"id": "premium", "name": "Premium", "price_inr": 499, "monthly_characters": 40000, "max_characters": 20000, "monthly_generations": None, "history_limit": None,
     "downloads": True, "all_voices": True, "premium_controls": True, "priority": 2, "position": 3},
]


class Database:
    def __init__(self, url: str):
        # Supabase's shared pooler does not support prepared statements, so they are off.
        self._pool = ConnectionPool(url, min_size=1, max_size=10, open=False, timeout=10,
                                    kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 10},
                                    check=ConnectionPool.check_connection)
        self._ready = False
        self._setup = threading.Lock()

    @contextmanager
    def transaction(self):
        """Everything inside either happens completely or not at all."""
        try:
            self._prepare()
            with self._pool.connection() as conn:
                yield conn
        except (psycopg.OperationalError, PoolTimeout) as err:
            log.error("Database problem: %s", err)
            raise AppError("database", "The database can't be reached right now. Try again in a moment.", 503)

    def _prepare(self):
        if self._ready:
            return
        with self._setup:
            if self._ready:
                return
            if self._pool.closed:
                self._pool.open()
            with self._pool.connection() as conn:
                conn.execute("select pg_advisory_xact_lock(727274)")      # two starts at once must not collide
                conn.execute(SCHEMA.read_text(encoding="utf-8"))
                for plan in PLANS:
                    conn.execute(f"insert into studio.plans ({', '.join(plan)}) values ({', '.join(['%s'] * len(plan))}) on conflict (id) do nothing", tuple(plan.values()))
                if not conn.execute("select 1 from studio.voices limit 1").fetchone():
                    for row in VOICES:
                        conn.execute("insert into studio.voices (id, name, tagline, style, suited_for, on_free_plan, position)"
                                     " values (%s, %s, %s, %s, %s, %s, %s)", row)
            self._ready = True

    def all(self, sql: str, *args) -> list[dict]:
        with self.transaction() as conn:
            return conn.execute(sql, args).fetchall()

    def one(self, sql: str, *args) -> dict | None:
        with self.transaction() as conn:
            return conn.execute(sql, args).fetchone()

    def run(self, sql: str, *args) -> int:
        with self.transaction() as conn:
            return conn.execute(sql, args).rowcount

    def setting(self, key: str) -> str:
        return self.one("select value from studio.settings where key = %s", key)["value"]

    def close(self):
        if not self._pool.closed:
            self._pool.close()
