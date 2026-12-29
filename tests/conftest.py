"""One empty database for each test: SQLite in memory, or the PostgreSQL in SAARI_TEST_DATABASE, whose tables are dropped."""
import os

import pytest

from saari import chats, desk, profiles, team, tracing, users  # noqa: F401  they add their tables
from saari.corpus import releases  # noqa: F401
from saari.database import connect, tables


@pytest.fixture
def engine():
    engine = connect(os.environ.get('SAARI_TEST_DATABASE', 'sqlite://'))
    if engine.dialect.name != 'sqlite':
        assert engine.url.database.endswith('_test'), 'the tests drop all tables: use a database whose name ends with _test'
        tables.drop_all(engine)
    tables.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def no_traces(monkeypatch):
    """The keys in .env are for real questions."""
    monkeypatch.setattr(tracing, 'client', lambda: None)
