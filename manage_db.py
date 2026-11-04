import os
import sys
import sqlite3
from config import Config
from database.db import seed_roles_and_admin, seed_agencies_and_packages, seed_reference_ranges, run_migrations

DB_PATH = Config.DATABASE
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'database', 'schema.sql')

def get_db_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    """Returns a connection configured with WAL and foreign keys."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn

def init_db(db_path: str = DB_PATH) -> None:
    """Initializes canonical schema and seed data."""
    print(f"Applying canonical database schema to: {db_path}")
    conn = get_db_connection(db_path)
    
    with open(SCHEMA_PATH, 'r', encoding='utf-8') as f:
        conn.cursor().executescript(f.read())
    
    # Run migrations & canonical seeds
    run_migrations(conn)
    seed_roles_and_admin(conn)
    seed_agencies_and_packages(conn)
    seed_reference_ranges(conn)
    conn.commit()
    conn.close()
    print("Canonical database schema and seeds applied successfully.")

def reset_db(db_path: str = DB_PATH) -> None:
    """Safely resets the database by removing the SQLite file and re-initializing."""
    for ext in ['', '-wal', '-shm']:
        target = f"{db_path}{ext}"
        if os.path.exists(target):
            os.remove(target)
            print(f"Removed: {target}")
    init_db(db_path)

def main() -> None:
    cmd = sys.argv[1].lower() if len(sys.argv) > 1 else "init"
    if cmd in ("init", "seed"):
        init_db()
    elif cmd == "reset":
        reset_db()
    else:
        print(f"Unknown command: '{cmd}'. Usage: python manage_db.py [init|seed|reset]")
        sys.exit(1)

if __name__ == "__main__":
    main()
