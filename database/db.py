import os
import sqlite3
import datetime
import logging
from contextlib import contextmanager
from flask import g, current_app
from database.migrations import run_migrations
from database.seeders import (
    seed_roles_and_admin,
    seed_agencies_and_packages,
    seed_reference_ranges
)

# Register modern Python 3.12+ SQLite datetime and timestamp converters
def _adapt_date_iso(val):
    return val.isoformat()

def _adapt_datetime_iso(val):
    return val.isoformat()

def _convert_date(val):
    try:
        return datetime.date.fromisoformat(val.decode())
    except (ValueError, UnicodeDecodeError):
        return val.decode() if isinstance(val, (bytes, bytearray)) else val

def _convert_timestamp(val):
    try:
        return datetime.datetime.fromisoformat(val.decode())
    except (ValueError, UnicodeDecodeError):
        return val.decode() if isinstance(val, (bytes, bytearray)) else val

sqlite3.register_adapter(datetime.date, _adapt_date_iso)
sqlite3.register_adapter(datetime.datetime, _adapt_datetime_iso)
sqlite3.register_converter("date", _convert_date)
sqlite3.register_converter("timestamp", _convert_timestamp)

logger = logging.getLogger('clinic.db')

__all__ = [
    'DictLikeRow',
    'CursorProxy',
    'DatabaseAdapter',
    'get_connection',
    'get_db',
    'query_one',
    'query_all',
    'execute',
    'transaction',
    'close_db',
    'init_db',
    'run_migrations',
    'seed_roles_and_admin',
    'seed_agencies_and_packages',
    'seed_reference_ranges'
]


class DictLikeRow:
    """
    Lightweight SQLite row wrapper supporting key, index, and attribute access
    plus .get(), .keys(), .values(), .items(), and dict(row) conversion.
    """
    __slots__ = ('_data', '_cols', '_tuple')

    def __init__(self, data_dict, tuple_values=None, cols=None):
        self._data = data_dict
        self._tuple = tuple_values if tuple_values is not None else tuple(data_dict.values())
        self._cols = list(cols) if cols is not None else list(data_dict.keys())

    def __getitem__(self, item):
        if isinstance(item, int):
            return self._tuple[item]
        return self._data[item]

    def __getattr__(self, name):
        if name in self._data:
            return self._data[name]
        raise AttributeError(f"'DictLikeRow' object has no attribute '{name}'")

    def __contains__(self, key):
        return key in self._data

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)

    def __repr__(self):
        return f"<Row {self._data}>"

    def get(self, key, default=None):
        return self._data.get(key, default)

    def keys(self):
        return self._cols

    def values(self):
        return self._tuple

    def items(self):
        return self._data.items()


class CursorProxy:
    """Cursor proxy returning DictLikeRow instances from SQLite cursors."""
    def __init__(self, raw_cursor):
        self._cursor = raw_cursor

    def __iter__(self):
        for row in self._cursor:
            yield self._wrap_row(row)

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        return self._wrap_row(row)

    def fetchall(self):
        return [self._wrap_row(r) for r in self._cursor.fetchall()]

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def execute(self, query: str, params=None):
        if params is None:
            self._cursor.execute(query)
        else:
            self._cursor.execute(query, params)
        return self

    def executemany(self, query: str, seq_of_params):
        self._cursor.executemany(query, seq_of_params)
        return self

    def executescript(self, sql_script: str):
        return self._cursor.executescript(sql_script)

    def _wrap_row(self, raw_row):
        if raw_row is None or isinstance(raw_row, DictLikeRow):
            return raw_row
        if isinstance(raw_row, sqlite3.Row):
            return DictLikeRow(dict(raw_row), tuple_values=tuple(raw_row), cols=raw_row.keys())
        if isinstance(raw_row, dict):
            return DictLikeRow(raw_row, tuple_values=tuple(raw_row.values()), cols=raw_row.keys())
        if isinstance(raw_row, (tuple, list)):
            cols = [col[0] for col in self._cursor.description] if self._cursor.description else []
            return DictLikeRow(dict(zip(cols, raw_row)), tuple_values=tuple(raw_row), cols=cols)
        return raw_row


class DatabaseAdapter:
    """SQLite database adapter providing uniform query helpers and transaction scoping."""
    engine_type = 'sqlite'

    def __init__(self, raw_conn: sqlite3.Connection):
        self.raw_conn = raw_conn

    def execute(self, query: str, params=None):
        """Executes a SQLite query and returns a CursorProxy."""
        cursor = self.raw_conn.cursor()
        if params is None:
            cursor.execute(query)
        else:
            cursor.execute(query, params)
        return CursorProxy(cursor)

    def query_one(self, query: str, params=None):
        """Executes query and returns one DictLikeRow or None."""
        return self.execute(query, params).fetchone()

    def query_all(self, query: str, params=None):
        """Executes query and returns a list of DictLikeRow objects."""
        return self.execute(query, params).fetchall()

    def commit(self):
        """Commits the current transaction."""
        self.raw_conn.commit()

    def rollback(self):
        """Rolls back the current transaction."""
        self.raw_conn.rollback()

    def cursor(self):
        """Returns a CursorProxy for explicit cursor workflows."""
        return CursorProxy(self.raw_conn.cursor())

    def __enter__(self):
        """Context manager support: with db: (transaction scope)."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.rollback()
            return False
        self.commit()
        return True


def get_connection() -> sqlite3.Connection:
    """Creates and returns a configured SQLite connection (WAL mode + foreign keys)."""
    db_path = (
        current_app.config['DATABASE']
        if current_app
        else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'instance', 'clinic.db')
    )
    timeout = current_app.config.get('SQLITE_TIMEOUT', 30.0) if current_app else 30.0

    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(
        db_path,
        timeout=timeout,
        detect_types=sqlite3.PARSE_DECLTYPES
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)};")
    return conn


def get_db() -> DatabaseAdapter:
    """Flask request context accessor returning a DatabaseAdapter on g.db."""
    if 'db' not in g:
        raw_conn = get_connection()
        g.db = DatabaseAdapter(raw_conn)
        g._raw_db_conn = raw_conn
    return g.db


def query_one(query: str, params=None):
    """Convenience helper: query one row from the active context database."""
    return get_db().query_one(query, params)


def query_all(query: str, params=None):
    """Convenience helper: query all rows from the active context database."""
    return get_db().query_all(query, params)


def execute(query: str, params=None):
    """Convenience helper: execute query in the active context database."""
    return get_db().execute(query, params)


@contextmanager
def transaction():
    """Standalone transaction context manager."""
    db = get_db()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def close_db(e=None):
    """Closes the SQLite connection on application/request teardown."""
    db_adapter = g.pop('db', None)
    raw_conn = g.pop('_raw_db_conn', None)
    if db_adapter is not None:
        try:
            db_adapter.raw_conn.close()
        except Exception:
            pass
    elif raw_conn is not None:
        try:
            raw_conn.close()
        except Exception:
            pass


def init_db(app):
    """Initializes SQLite tables, migrations, and canonical seed data on startup."""
    db_path = app.config.get('DATABASE')
    if db_path:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    with app.app_context():
        db = get_db()
        schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
        with open(schema_path, mode='r', encoding='utf-8') as f:
            db.raw_conn.cursor().executescript(f.read())

        run_migrations(db)
        seed_roles_and_admin(db)
        seed_agencies_and_packages(db)
        seed_reference_ranges(db)
        db.commit()
        logger.info("Database schema and seeds initialized at %s", db_path)
