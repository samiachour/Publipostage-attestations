import json
import sqlite3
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
