import json
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


DB_PATH = Path("attestations.db")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'html',
            content TEXT NOT NULL,
            source_path TEXT,
            settings_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS generations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_name TEXT NOT NULL,
            source_name TEXT NOT NULL,
            people_count INTEGER NOT NULL,
            pdf_count INTEGER NOT NULL,
            zip_path TEXT,
            combined_pdf_path TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS issued_attestations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id INTEGER,
            template_name TEXT NOT NULL,
            issue_year INTEGER NOT NULL,
            sequence_number INTEGER NOT NULL,
            serial_number TEXT NOT NULL UNIQUE,
            verification_token TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'pending',
            issued_at TEXT,
            UNIQUE(issue_year, sequence_number)
        );
        """
    )
    conn.close()


def list_templates() -> list[sqlite3.Row]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM templates ORDER BY updated_at DESC").fetchall()
    conn.close()
    return rows


def get_template(template_id: int) -> sqlite3.Row | None:
    conn = get_connection()
    row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
    conn.close()
    return row


def get_template_settings(template_id: int) -> dict[str, Any]:
    template = get_template(template_id)
    if template is None:
        return {}
    try:
        return json.loads(template["settings_json"] or "{}")
    except json.JSONDecodeError:
        return {}


def get_app_setting(key: str, default: str = "") -> str:
    conn = get_connection()
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row is not None else default


def set_app_setting(key: str, value: str) -> None:
    conn = get_connection()
    conn.execute(
        """INSERT INTO app_settings (key, value) VALUES (?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
        (key, value),
    )
    conn.commit()
    conn.close()


def save_template(
    name: str,
    kind: str,
    content: str,
    settings: dict[str, Any],
    source_path: str | None = None,
    template_id: int | None = None,
) -> int:
    conn = get_connection()
    if template_id:
        conn.execute(
            """UPDATE templates
               SET name=?, kind=?, content=?, source_path=?, settings_json=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (name, kind, content, source_path, json.dumps(settings, ensure_ascii=False), template_id),
        )
        result_id = template_id
    else:
        cursor = conn.execute(
            "INSERT INTO templates (name, kind, content, source_path, settings_json) VALUES (?, ?, ?, ?, ?)",
            (name, kind, content, source_path, json.dumps(settings, ensure_ascii=False)),
        )
        result_id = int(cursor.lastrowid)
    conn.commit()
    conn.close()
    return result_id


def issue_attestation(template_id: int, template_name: str) -> dict[str, Any]:
    issue_year = datetime.now().year
    conn = get_connection()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """SELECT COALESCE(MAX(sequence_number), 0) + 1
               FROM issued_attestations WHERE issue_year = ?""",
            (issue_year,),
        ).fetchone()
        sequence_number = int(row[0])
        serial_number = f"ATT-{issue_year}-{sequence_number:06d}"
        verification_token = secrets.token_urlsafe(32)
        cursor = conn.execute(
            """INSERT INTO issued_attestations
               (template_id, template_name, issue_year, sequence_number,
                serial_number, verification_token)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                template_id,
                template_name,
                issue_year,
                sequence_number,
                serial_number,
                verification_token,
            ),
        )
        attestation_id = int(cursor.lastrowid)
    row = conn.execute(
        """SELECT id, template_id, template_name, issue_year, sequence_number,
                  serial_number, verification_token, status, issued_at
           FROM issued_attestations WHERE id = ?""",
        (attestation_id,),
    ).fetchone()
    conn.close()
    return dict(row)


def mark_attestation_issued(attestation_id: int) -> None:
    conn = get_connection()
    cursor = conn.execute(
        """UPDATE issued_attestations
           SET status = 'issued', issued_at = CURRENT_TIMESTAMP
           WHERE id = ?""",
        (attestation_id,),
    )
    conn.commit()
    conn.close()
    if cursor.rowcount != 1:
        raise ValueError(f"Attestation introuvable : {attestation_id}")


def get_verification_record(verification_token: str) -> sqlite3.Row | None:
    conn = get_connection()
    row = conn.execute(
        """SELECT serial_number, template_name, issued_at
           FROM issued_attestations
           WHERE verification_token = ? AND status = 'issued'""",
        (verification_token,),
    ).fetchone()
    conn.close()
    return row


def delete_template(template_id: int) -> None:
    conn = get_connection()
    conn.execute("DELETE FROM templates WHERE id=?", (template_id,))
    conn.commit()
    conn.close()


def record_generation(template_name: str, source_name: str, people_count: int, pdf_count: int,
                      zip_path: str | None, combined_pdf_path: str | None = None) -> int:
    conn = get_connection()
    cursor = conn.execute(
        """INSERT INTO generations
           (template_name, source_name, people_count, pdf_count, zip_path, combined_pdf_path)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (template_name, source_name, people_count, pdf_count, zip_path, combined_pdf_path),
    )
    conn.commit()
    result_id = int(cursor.lastrowid)
    conn.close()
    return result_id


def list_generations() -> list[sqlite3.Row]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM generations ORDER BY created_at DESC").fetchall()
    conn.close()
    return rows
