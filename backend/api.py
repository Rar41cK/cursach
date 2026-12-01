import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
import redis
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, StringConstraints

from common import QUEUE_KEY, broker, database, event, initialize, log, password_hash

TICKET_FIELDS = "id, owner, title, description, category, impact, status, queue, priority, operator, created_at"
bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=4000)]


@asynccontextmanager
async def lifespan(_app):
    initialize()
    yield


app = FastAPI(title="Helpdesk", lifespan=lifespan, docs_url=None, redoc_url=None)


class Login(BaseModel):
    username: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=256)]


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title
    description: Description
    category: Literal["network", "access", "software", "other"]
    impact: Literal["individual", "department"]


class Transition(BaseModel):
    status: Literal["in_progress", "closed"]


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(credentials: Credentials):
    if credentials is None:
        raise HTTPException(401, "Требуется вход")
    with database() as conn:
        account = conn.execute(
            """SELECT a.username, a.role FROM sessions s JOIN accounts a USING(username)
               WHERE token_hash = %s AND expires_at > now()""",
            (token_hash(credentials.credentials),),
        ).fetchone()
    if account is None:
        raise HTTPException(401, "Сеанс истёк")
    return account


Account = Annotated[dict, Depends(current_user)]


@app.get("/api/health/live")
def live():
    return {"status": "ok", "version": os.getenv("APP_VERSION", "local")}


@app.get("/api/health/ready")
def ready():
    try:
        with database() as conn:
            conn.execute("SELECT 1 FROM tickets LIMIT 1")
    except psycopg.Error as error:
        raise HTTPException(503, "База данных недоступна") from error
    return live()


@app.post("/api/login")
def login(request: Login, response: Response):
    with database() as conn:
        account = conn.execute("SELECT * FROM accounts WHERE username = %s", (request.username,)).fetchone()
        stored = account["password_hash"] if account else f"{'0' * 32}:{'0' * 64}"
        salt = stored.split(":", 1)[0]
        if not hmac.compare_digest(stored, password_hash(request.password, salt)) or account is None:
            raise HTTPException(401, "Неверный логин или пароль")
        token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM sessions WHERE expires_at <= now()")
        conn.execute("INSERT INTO sessions(token_hash, username) VALUES (%s, %s)",
                     (token_hash(token), account["username"]))
    response.headers["Cache-Control"] = "no-store"
    return {"token": token, "username": account["username"], "role": account["role"]}


@app.delete("/api/session", status_code=204)
def logout(credentials: Credentials):
    if credentials:
        with database() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash(credentials.credentials),))


@app.get("/api/me")
def me(account: Account):
    return account


@app.post("/api/tickets", status_code=201)
def create(request: Ticket, account: Account):
    if account["role"] != "requester":
        raise HTTPException(403, "Заявки создаёт пользователь")
    with database() as conn:
        ticket = conn.execute(
            f"""INSERT INTO tickets(owner, title, description, category, impact)
                VALUES (%s, %s, %s, %s, %s) RETURNING {TICKET_FIELDS}""",
            (account["username"], request.title, request.description, request.category, request.impact),
        ).fetchone()
        event(conn, ticket["id"], "created", account["username"])
    log.info("ticket=%s action=created", ticket["id"])
    try:
        broker().rpush(QUEUE_KEY, ticket["id"])
    except redis.RedisError:
        log.warning("ticket=%s action=dispatch_deferred", ticket["id"])
    return ticket


@app.get("/api/tickets")
def list_tickets(account: Account):
    with database() as conn:
        return conn.execute(
            f"""SELECT {TICKET_FIELDS} FROM tickets
                WHERE (%s = 'operator' OR owner = %s)
                ORDER BY CASE status WHEN 'closed' THEN 2 WHEN 'pending' THEN 1 ELSE 0 END,
                         (priority = 'high') DESC NULLS LAST, id DESC LIMIT 100""",
            (account["role"], account["username"]),
        ).fetchall()


@app.get("/api/tickets/{ticket_id}")
def detail(ticket_id: int, account: Account):
    with database() as conn:
        ticket = conn.execute(
            f"SELECT {TICKET_FIELDS} FROM tickets WHERE id = %s AND (%s = 'operator' OR owner = %s)",
            (ticket_id, account["role"], account["username"]),
        ).fetchone()
        if ticket is None:
            raise HTTPException(404, "Заявка не найдена")
        ticket["events"] = conn.execute(
            "SELECT action, actor, detail, occurred_at FROM events WHERE ticket_id = %s ORDER BY id",
            (ticket_id,),
        ).fetchall()
    return ticket


@app.patch("/api/tickets/{ticket_id}")
def transition(ticket_id: int, request: Transition, account: Account):
    if account["role"] != "operator":
        raise HTTPException(403, "Действие доступно оператору")
    previous = {"in_progress": "queued", "closed": "in_progress"}[request.status]
    with database() as conn:
        ticket = conn.execute(f"SELECT {TICKET_FIELDS} FROM tickets WHERE id = %s FOR UPDATE",
                              (ticket_id,)).fetchone()
        if ticket is None:
            raise HTTPException(404, "Заявка не найдена")
        if ticket["status"] != previous or ticket["operator"] not in (None, account["username"]):
            raise HTTPException(409, "Переход из текущего состояния недоступен")
        updated = conn.execute(
            f"UPDATE tickets SET status = %s, operator = %s WHERE id = %s RETURNING {TICKET_FIELDS}",
            (request.status, account["username"], ticket_id),
        ).fetchone()
        event(conn, ticket_id, request.status, account["username"])
    log.info("ticket=%s action=%s", ticket_id, request.status)
    return updated
