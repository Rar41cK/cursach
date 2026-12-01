import signal
import time

import psycopg
import redis

from common import QUEUE_KEY, broker, database, event, log
from routing import classify


def reschedule(queue):
    with database() as conn:
        pending = conn.execute(
            """SELECT id FROM tickets WHERE status = 'pending' AND next_dispatch_at <= now()
               ORDER BY next_dispatch_at, id LIMIT 100 FOR UPDATE SKIP LOCKED"""
        ).fetchall()
        if pending:
            ids = [row["id"] for row in pending]
            queue.rpush(QUEUE_KEY, *ids)
            conn.execute(
                "UPDATE tickets SET next_dispatch_at = now() + interval '15 seconds' WHERE id = ANY(%s)",
                (ids,),
            )


def process(ticket_id):
    with database() as conn:
        ticket = conn.execute(
            "SELECT category, impact FROM tickets WHERE id = %s AND status = 'pending' FOR UPDATE",
            (ticket_id,),
        ).fetchone()
        if ticket is None:
            return
        queue, priority = classify(ticket["category"], ticket["impact"])
        conn.execute(
            "UPDATE tickets SET status = 'queued', queue = %s, priority = %s WHERE id = %s",
            (queue, priority, ticket_id),
        )
        event(conn, ticket_id, "routed", "worker", f"{queue}/{priority}")
    log.info("ticket=%s action=routed queue=%s priority=%s", ticket_id, queue, priority)


def main():
    stopping = False

    def request_shutdown(_signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)
    queue = broker()
    next_scan = 0.0
    while not stopping:
        try:
            if time.monotonic() >= next_scan:
                reschedule(queue)
                next_scan = time.monotonic() + 3
            message = queue.blpop(QUEUE_KEY, timeout=1)
            if message:
                try:
                    ticket_id = int(message[1])
                except ValueError:
                    log.warning("action=invalid_queue_message")
                    continue
                process(ticket_id)
        except (psycopg.Error, redis.RedisError) as error:
            log.warning("action=worker_retry reason=%s", type(error).__name__)
            time.sleep(2)


if __name__ == "__main__":
    main()
