CREATE TABLE IF NOT EXISTS accounts (
    username text PRIMARY KEY,
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('requester', 'operator'))
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash text PRIMARY KEY,
    username text NOT NULL REFERENCES accounts(username),
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '8 hours')
);
CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
CREATE TABLE IF NOT EXISTS tickets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner text NOT NULL REFERENCES accounts(username),
    title text NOT NULL,
    description text NOT NULL,
    category text NOT NULL CHECK (category IN ('network', 'access', 'software', 'other')),
    impact text NOT NULL CHECK (impact IN ('individual', 'department')),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'queued', 'in_progress', 'closed')),
    queue text,
    priority text CHECK (priority IN ('normal', 'high')),
    operator text REFERENCES accounts(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    next_dispatch_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'pending') = (queue IS NULL)),
    CHECK ((queue IS NULL) = (priority IS NULL))
);
CREATE INDEX IF NOT EXISTS tickets_pending ON tickets(next_dispatch_at, id) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS tickets_owner ON tickets(owner, id DESC);
CREATE TABLE IF NOT EXISTS events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id bigint NOT NULL REFERENCES tickets(id),
    action text NOT NULL,
    actor text NOT NULL,
    detail text,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS events_ticket ON events(ticket_id, id);
