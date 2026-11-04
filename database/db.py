import os
import re
import urllib.parse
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
    Standardized, portable row wrapper ensuring identical access patterns
    across SQLite (sqlite3.Row), PostgreSQL (RealDictRow / tuple), and MySQL (DictCursor).
    Supports:
      - Key access: row['col']
      - Index access: row[0]
      - Attribute access: row.col (fallback)
      - .get('col', default)
      - .keys() and 'col' in row
      - dict(row) conversion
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
    """
    Cursor proxy wrapping raw database cursors to provide:
      - Uniform .fetchone(), .fetchall(), .lastrowid, .execute(), .executescript()
      - Iteration returning DictLikeRow instances
    """
    def __init__(self, raw_cursor, is_sqlite=True, adapter=None):
        self._cursor = raw_cursor
        self._is_sqlite = is_sqlite
        self._adapter = adapter

    def __iter__(self):
        for row in self._cursor:
            yield self._wrap_row(row)

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        return self._wrap_row(row)

    def fetchall(self):
        rows = self._cursor.fetchall()
        return [self._wrap_row(r) for r in rows]

    @property
    def lastrowid(self):
        return getattr(self._cursor, 'lastrowid', None)

    @property
    def rowcount(self):
        return getattr(self._cursor, 'rowcount', -1)

    def execute(self, query: str, params=None):
        if self._adapter:
            sql = self._adapter.adapt_query(query)
        else:
            sql = query
        if params is None:
            self._cursor.execute(sql)
        else:
            self._cursor.execute(sql, params)
        return self

    def executemany(self, query: str, seq_of_params):
        if self._adapter:
            sql = self._adapter.adapt_query(query)
        else:
            sql = query
        self._cursor.executemany(sql, seq_of_params)
        return self

    def executescript(self, sql_script: str):
        if hasattr(self._cursor, 'executescript'):
            return self._cursor.executescript(sql_script)
        else:
            for stmt in sql_script.split(';'):
                stmt = stmt.strip()
                if stmt:
                    self.execute(stmt)
            return self

    def _wrap_row(self, raw_row):
        if raw_row is None:
            return None
        if isinstance(raw_row, DictLikeRow):
            return raw_row

        # SQLite Row
        if isinstance(raw_row, sqlite3.Row):
            d = dict(raw_row)
            t = tuple(raw_row)
            return DictLikeRow(d, tuple_values=t, cols=raw_row.keys())

        # Dict (psycopg2 RealDictRow or mysql DictCursor)
        if isinstance(raw_row, dict):
            return DictLikeRow(raw_row, tuple_values=tuple(raw_row.values()), cols=raw_row.keys())

        # Plain tuple / sequence
        if isinstance(raw_row, (tuple, list)):
            cols = [col[0] for col in self._cursor.description] if self._cursor.description else []
            d = dict(zip(cols, raw_row))
            return DictLikeRow(d, tuple_values=tuple(raw_row), cols=cols)

        return raw_row


class DatabaseAdapter:
    """
    Database Abstraction Layer providing a unified interface across SQLite,
    PostgreSQL, and MySQL without altering application business logic.
    """
    def __init__(self, raw_conn, engine_type='sqlite'):
        self.raw_conn = raw_conn
        self.engine_type = engine_type

    def adapt_query(self, query: str) -> str:
        """
        Translates portable standard queries according to the target SQL dialect.
        e.g. Placeholder translation: '?' -> '%s' for PostgreSQL / MySQL.
        """
        if self.engine_type in ('postgresql', 'postgres', 'mysql'):
            # Convert non-quoted '?' placeholders to '%s'
            return re.sub(r'\?', '%s', query)
        return query

    def execute(self, query: str, params=None):
        """
        Executes a query and returns a CursorProxy with dict-like row capabilities.
        Allows immediate .fetchone(), .fetchall(), or use as cursor.
        """
        sql = self.adapt_query(query)
        cursor = self.raw_conn.cursor()
        if params is None:
            cursor.execute(sql)
        else:
            cursor.execute(sql, params)
        return CursorProxy(cursor, is_sqlite=(self.engine_type == 'sqlite'), adapter=self)

    def query_one(self, query: str, params=None):
        """Executes query and returns exactly one DictLikeRow or None."""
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
        """Returns cursor proxy for explicit cursor workflows."""
        return CursorProxy(self.raw_conn.cursor(), is_sqlite=(self.engine_type == 'sqlite'), adapter=self)

    def __enter__(self):
        """Context manager support: with db: (transaction scope)"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.rollback()
            return False
        else:
            self.commit()
            return True


def get_connection():
    """
    Creates and returns a new raw database connection based on config/DATABASE_URL.
    Defaults to SQLite if DATABASE_URL is not set or begins with sqlite://.
    """
    db_url = os.environ.get('DATABASE_URL') or (current_app.config.get('DATABASE_URL') if current_app else None)

    if not db_url or db_url.startswith('sqlite:'):
        db_path = current_app.config['DATABASE'] if current_app else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'instance', 'clinic.db')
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
        return conn, 'sqlite'

    parsed = urllib.parse.urlparse(db_url)
    scheme = parsed.scheme.lower()

    if scheme in ('postgresql', 'postgres'):
        try:
            import psycopg2
            from psycopg2.extras import RealDictCursor
            conn = psycopg2.connect(
                dbname=parsed.path.lstrip('/'),
                user=parsed.username,
                password=parsed.password,
                host=parsed.hostname,
                port=parsed.port or 5432,
                cursor_factory=RealDictCursor
            )
            return conn, 'postgresql'
        except ImportError:
            raise RuntimeError("PostgreSQL connection requires psycopg2 or psycopg2-binary. Please install it.")

    elif scheme in ('mysql', 'mysql+pymysql'):
        try:
            import pymysql
            from pymysql.cursors import DictCursor
            conn = pymysql.connect(
                database=parsed.path.lstrip('/'),
                user=parsed.username,
                password=parsed.password,
                host=parsed.hostname,
                port=parsed.port or 3306,
                cursorclass=DictCursor,
                autocommit=False
            )
            return conn, 'mysql'
        except ImportError:
            raise RuntimeError("MySQL connection requires pymysql. Please install it.")

    raise ValueError(f"Unsupported database scheme '{scheme}' in DATABASE_URL.")


def get_db() -> DatabaseAdapter:
    """
    Flask request context accessor.
    Returns a unified DatabaseAdapter instance attached to Flask's `g.db`.
    """
    if 'db' not in g:
        raw_conn, engine_type = get_connection()
        g.db = DatabaseAdapter(raw_conn, engine_type=engine_type)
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
    """
    Standalone transaction context manager:
    with transaction() as db:
        db.execute(...)
    """
    db = get_db()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def close_db(e=None):
    """Closes connection on application/request teardown."""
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
    """Initializes tables & seed data for SQLite on startup."""
    db_path = app.config.get('DATABASE')
    if db_path:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    with app.app_context():
        db = get_db()
        if db.engine_type == 'sqlite':
            schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
            with open(schema_path, mode='r', encoding='utf-8') as f:
                db.raw_conn.cursor().executescript(f.read())

            run_migrations(db)
            seed_roles_and_admin(db)
            seed_agencies_and_packages(db)
            seed_reference_ranges(db)
            db.commit()
            logger.info("Database schema and seeds initialized at %s", db_path)
