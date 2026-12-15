"""
Database configuration and connection helper for SkillSwap.

Credentials can be overridden with environment variables:
    DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
"""

import os
import mysql.connector
from mysql.connector import Error

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "PASSWORD"), #Replace your password
    "database": os.environ.get("DB_NAME", "skillswap"),
    "charset": "utf8mb4",
    "collation": "utf8mb4_unicode_ci",
    "autocommit": False,
}


def get_connection():
    """
    Return a new MySQL connection.

    The caller is responsible for closing it. Typical usage in app.py:

        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
    """
    return mysql.connector.connect(**DB_CONFIG)


def test_connection():
    """Return (True, message) if the database is reachable, else (False, error)."""
    try:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
        finally:
            conn.close()
        return True, "Database connection successful."
    except Error as exc:
        return False, f"Database connection failed: {exc}"


if __name__ == "__main__":
    ok, msg = test_connection()
    print(msg)
    raise SystemExit(0 if ok else 1)
