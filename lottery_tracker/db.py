from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK(kind IN ('ticket', 'draw')),
    source_path TEXT,
    sha256 TEXT NOT NULL UNIQUE,
    imported_at TEXT NOT NULL,
    raw_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS draws (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game TEXT NOT NULL CHECK(game IN ('ssq', 'dlt')),
    issue TEXT NOT NULL,
    draw_date TEXT NOT NULL,
    zone1_json TEXT NOT NULL,
    zone2_json TEXT NOT NULL,
    sales_yuan INTEGER,
    pool_after_yuan INTEGER,
    rule_state_json TEXT NOT NULL DEFAULT '{}',
    source_url TEXT,
    verification_status TEXT NOT NULL
        CHECK(verification_status IN ('official_fetched', 'official_manual', 'unverified')),
    raw_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE(game, issue)
);

CREATE TABLE IF NOT EXISTS draw_prizes (
    draw_id INTEGER NOT NULL REFERENCES draws(id) ON DELETE CASCADE,
    tier TEXT NOT NULL,
    tier_name TEXT,
    base_amount_yuan INTEGER,
    additional_amount_yuan INTEGER,
    winner_count INTEGER,
    exact INTEGER NOT NULL DEFAULT 0 CHECK(exact IN (0, 1)),
    raw_json TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY(draw_id, tier)
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game TEXT NOT NULL CHECK(game IN ('ssq', 'dlt')),
    issue TEXT NOT NULL,
    purchase_date TEXT NOT NULL,
    ticket_ref TEXT,
    multiplier INTEGER NOT NULL CHECK(multiplier BETWEEN 1 AND 99),
    additional INTEGER NOT NULL DEFAULT 0 CHECK(additional IN (0, 1)),
    computed_cost_yuan INTEGER NOT NULL,
    source_import_id INTEGER REFERENCES imports(id),
    source_note TEXT,
    settlement_status TEXT NOT NULL DEFAULT 'pending_draw'
        CHECK(settlement_status IN (
            'pending_draw', 'pending_rule_state', 'pending_amount',
            'unverified_draw', 'complete'
        )),
    total_prize_yuan INTEGER,
    settled_at TEXT,
    created_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_ticket_ref
ON tickets(game, issue, ticket_ref)
WHERE ticket_ref IS NOT NULL AND ticket_ref <> '';

CREATE INDEX IF NOT EXISTS idx_tickets_game_issue ON tickets(game, issue);
CREATE INDEX IF NOT EXISTS idx_tickets_purchase_date ON tickets(purchase_date);

CREATE TABLE IF NOT EXISTS bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    line_no INTEGER NOT NULL,
    selection_json TEXT NOT NULL,
    atomic_count INTEGER NOT NULL CHECK(atomic_count > 0),
    UNIQUE(ticket_id, line_no)
);

CREATE TABLE IF NOT EXISTS settlements (
    bet_id INTEGER NOT NULL REFERENCES bets(id) ON DELETE CASCADE,
    draw_id INTEGER NOT NULL REFERENCES draws(id) ON DELETE CASCADE,
    tier TEXT NOT NULL,
    tier_name TEXT NOT NULL,
    atomic_wins INTEGER NOT NULL,
    multiplier INTEGER NOT NULL,
    base_amount_per_unit_yuan INTEGER,
    additional_amount_per_unit_yuan INTEGER,
    total_amount_yuan INTEGER,
    status TEXT NOT NULL CHECK(status IN (
        'exact', 'provisional', 'pending_rule_state', 'pending_amount'
    )),
    details_json TEXT NOT NULL,
    settled_at TEXT NOT NULL,
    PRIMARY KEY(bet_id, draw_id, tier)
);

CREATE INDEX IF NOT EXISTS idx_settlements_draw ON settlements(draw_id);

CREATE TABLE IF NOT EXISTS ticket_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    draw_id INTEGER REFERENCES draws(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    amount_yuan INTEGER NOT NULL,
    source_url TEXT,
    verification_status TEXT NOT NULL
        CHECK(verification_status IN ('official_confirmed', 'unverified')),
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_adjustments_ticket ON ticket_adjustments(ticket_id);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game TEXT NOT NULL CHECK(game IN ('ssq', 'dlt')),
    target_issue TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    strategy_version TEXT NOT NULL,
    seed INTEGER NOT NULL,
    rank_no INTEGER NOT NULL,
    zone1_json TEXT NOT NULL,
    zone2_json TEXT NOT NULL,
    score REAL NOT NULL,
    features_json TEXT NOT NULL,
    UNIQUE(game, target_issue, strategy_version, rank_no)
);

CREATE TABLE IF NOT EXISTS weekly_reports (
    week_start TEXT PRIMARY KEY,
    week_end TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    markdown TEXT NOT NULL,
    content_sha256 TEXT NOT NULL
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()


def integrity_check(conn: sqlite3.Connection) -> str:
    row = conn.execute("PRAGMA integrity_check").fetchone()
    return str(row[0])
