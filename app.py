import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Any

import requests
from flask import Flask, render_template

DEFAULT_API_URL = "https://dummyjson.com/quotes/random"
DEFAULT_TIMEOUT_SECONDS = 5.0
HISTORY_LIMIT = 10


def get_db_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection configured with Row access."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    """Create the SQLite history table if it does not exist."""
    db_dir = os.path.dirname(os.path.abspath(db_path))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    with closing(get_db_connection(db_path)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL UNIQUE,
                    author TEXT NOT NULL,
                    fetched_at TEXT NOT NULL
                )
                """
            )


def fetch_quote_from_api(api_url: str, timeout: float) -> tuple[str, str]:
    """Fetch a random quote from the external API using requests with a timeout."""
    response = requests.get(api_url, timeout=timeout)
    response.raise_for_status()
    payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("Unexpected response format from quotes API.")

    text = str(payload.get("quote") or "").strip()
    author = str(payload.get("author") or "Unknown").strip() or "Unknown"

    if not text:
        raise ValueError("Received an empty quote from quotes API.")

    return text, author


def save_quote(db_path: str, text: str, author: str) -> tuple[dict[str, Any], bool]:
    """
    Save a quote to the SQLite history table if not already present.

    Returns (quote_dict, is_new). Duplicate quotes are never inserted twice.
    """
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    with closing(get_db_connection(db_path)) as conn:
        existing = conn.execute(
            "SELECT id, text, author, fetched_at FROM history WHERE text = ?",
            (text,),
        ).fetchone()
        if existing is not None:
            return dict(existing), False

        try:
            with conn:
                cursor = conn.execute(
                    "INSERT INTO history (text, author, fetched_at) VALUES (?, ?, ?)",
                    (text, author, fetched_at),
                )
                row_id = cursor.lastrowid
            inserted = conn.execute(
                "SELECT id, text, author, fetched_at FROM history WHERE id = ?",
                (row_id,),
            ).fetchone()
            return dict(inserted), True
        except sqlite3.IntegrityError:
            existing = conn.execute(
                "SELECT id, text, author, fetched_at FROM history WHERE text = ?",
                (text,),
            ).fetchone()
            return dict(existing), False


def get_recent_history(db_path: str, limit: int = HISTORY_LIMIT) -> list[dict[str, Any]]:
    """Return the most recent quotes from the history table."""
    with closing(get_db_connection(db_path)) as conn:
        rows = conn.execute(
            "SELECT id, text, author, fetched_at FROM history ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def _fetch_and_store_quote(
    db_path: str, api_url: str, timeout: float
) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """
    Fetch a quote from the backend API and persist it if new.

    Returns (current_quote, info_message, error_message).
    """
    try:
        text, author = fetch_quote_from_api(api_url, timeout)
    except requests.exceptions.Timeout:
        return (
            None,
            None,
            "The quote service timed out. Please try again in a moment.",
        )
    except (requests.exceptions.RequestException, ValueError):
        return (
            None,
            None,
            "Could not reach the quotes service right now. You can still browse your saved history below.",
        )

    quote, is_new = save_quote(db_path, text, author)
    info_message = (
        None
        if is_new
        else "This quote was already in your history, so it was not saved twice."
    )
    return quote, info_message, None


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)

    default_db_path = os.environ.get(
        "QUOTES_DB_PATH", os.path.join(app.root_path, "quotes.db")
    )
    default_timeout = float(
        os.environ.get("QUOTES_API_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS))
    )

    app.config.from_mapping(
        DB_PATH=default_db_path,
        API_URL=os.environ.get("QUOTES_API_URL", DEFAULT_API_URL),
        API_TIMEOUT=default_timeout,
    )

    if test_config is not None:
        app.config.update(test_config)

    init_db(app.config["DB_PATH"])

    @app.get("/")
    def index():
        db_path = app.config["DB_PATH"]
        history = get_recent_history(db_path)
        current_quote = history[0] if history else None
        info_message = None
        error_message = None

        # On first launch with an empty database, fetch an initial quote automatically.
        if not history:
            fetched_quote, info_message, error_message = _fetch_and_store_quote(
                db_path, app.config["API_URL"], app.config["API_TIMEOUT"]
            )
            history = get_recent_history(db_path)
            current_quote = fetched_quote or (history[0] if history else None)

        return render_template(
            "index.html",
            current_quote=current_quote,
            history=history,
            info_message=info_message,
            error_message=error_message,
        )

    @app.post("/fetch")
    def fetch_new_quote():
        db_path = app.config["DB_PATH"]
        fetched_quote, info_message, error_message = _fetch_and_store_quote(
            db_path, app.config["API_URL"], app.config["API_TIMEOUT"]
        )
        history = get_recent_history(db_path)
        current_quote = fetched_quote or (history[0] if history else None)

        return render_template(
            "index.html",
            current_quote=current_quote,
            history=history,
            info_message=info_message,
            error_message=error_message,
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
