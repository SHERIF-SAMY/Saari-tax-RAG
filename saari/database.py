"""The one door to the database: PostgreSQL in production, SQLite for a quick try and the tests. settings.database chooses.

The tables are written where they are used: chats.py, users.py, corpus/releases.py. They are created when they are missing.
"""
import json
from functools import lru_cache

import numpy as np
from sqlalchemy import DDL, LargeBinary, MetaData, create_engine, event
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator, UserDefinedType

from saari.config import settings

tables = MetaData()
event.listen(tables, 'before_create', DDL('CREATE EXTENSION IF NOT EXISTS vector').execute_if(dialect='postgresql'))


class PgVector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **_):
        return 'vector'


class Vector(TypeDecorator):
    """A list of numbers: the vector type of pgvector in PostgreSQL, which can search it, and plain bytes in SQLite."""
    impl = LargeBinary
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(PgVector() if dialect.name == 'postgresql' else LargeBinary())

    def process_bind_param(self, value, dialect):
        value = np.asarray(value, dtype='<f4')
        return '[' + ','.join(map(str, value)) + ']' if dialect.name == 'postgresql' else value.tobytes()

    def process_result_value(self, value, dialect):
        return np.array(json.loads(value), dtype='<f4') if dialect.name == 'postgresql' else np.frombuffer(value, dtype='<f4')


def connect(url):
    if not url.startswith('sqlite'):
        return create_engine(url, pool_pre_ping=True)  # a connection that the server closed is replaced, not used
    memory = {'poolclass': StaticPool, 'connect_args': {'check_same_thread': False}} if url == 'sqlite://' else {}
    engine = create_engine(url, **memory)
    event.listen(engine, 'connect', lambda db, _: db.execute('PRAGMA foreign_keys = ON'))  # SQLite ignores them otherwise
    return engine


@lru_cache(maxsize=1)
def main():
    """The engine that the whole program shares."""
    return connect(settings.database)
