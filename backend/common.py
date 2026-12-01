import hashlib
import logging
import os
import secrets
from pathlib import Path

import psycopg
import redis
from psycopg.rows import dict_row

QUEUE_KEY = "helpdesk:routing"

log = logging.getLogger("helpdesk")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def setting(name: str) -> str:
    path = os.getenv(f"{name}_FILE")
    return Path(path).read_text().strip() if path else os.environ[name]


def database():
    return psycopg.connect(
        host=os.getenv("PGHOST", "db"),
        port=os.getenv("PGPORT", "5432"),
        dbname=os.getenv("PGDATABASE", "helpdesk"),
        user=os.getenv("PGUSER", "helpdesk"),
        password=setting("POSTGRES_PASSWORD"),
        connect_timeout=3,
        row_factory=dict_row,
    )


def broker():
    return redis.Redis.from_url(
        os.getenv("REDIS_URL", "redis://redis:6379/0"),
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=5,
    )


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{key.hex()}"


def initialize():
    with database() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(981237)")
        conn.execute(Path(__file__).with_name("schema.sql").read_text())
        for username, role in (("user", "requester"), ("operator", "operator")):
            conn.execute(
                "INSERT INTO accounts VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (username, password_hash(setting(f"{username.upper()}_PASSWORD")), role),
            )


def event(conn, ticket_id, action, actor, detail=None):
    conn.execute(
        "INSERT INTO events(ticket_id, action, actor, detail) VALUES (%s, %s, %s, %s)",
        (ticket_id, action, actor, detail),
    )
