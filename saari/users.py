"""Accounts and login. Usage: python -m saari.users NAME user|support|admin      give an existing user a role

A login gives a random token, and the database keeps only its hash: a stolen copy of the database opens no account.
The API reads the user at every request, so a logout or a new role works at once. No email or phone is asked for.
"""
import hashlib
import secrets
import sys
import unicodedata
import uuid
from datetime import timedelta

import bcrypt
from sqlalchemy import Column, DateTime, ForeignKey, String, Table, delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from saari.config import settings
from saari.database import main, tables
from saari.text import now

ROLES = ('user', 'support', 'admin')
STAFF = ('support', 'admin')
users = Table('users', tables, Column('id', String(36), primary_key=True), Column('name', String(40), nullable=False, unique=True),
              Column('password', String(60), nullable=False), Column('role', String(10), nullable=False),
              Column('created_at', DateTime(timezone=True), nullable=False))
tokens = Table('tokens', tables, Column('hash', String(64), primary_key=True), Column('user_id', ForeignKey('users.id'), nullable=False, index=True),
               Column('expires_at', DateTime(timezone=True), nullable=False))
NOBODY = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt())  # compared when the name is unknown, so both cases take the same time


def plain(name):
    return unicodedata.normalize('NFKC', name).strip().casefold()


def hashed(token):
    return hashlib.sha256(token.encode()).hexdigest()  # fast is fine here: the token is random, unlike a password


class NameTaken(Exception):
    pass


class Users:
    def __init__(self, engine=None):
        self.engine = engine or main()
        tables.create_all(self.engine)

    def register(self, name, password):
        """Everybody starts as a plain user: only the command above gives another role."""
        user = str(uuid.uuid4())
        try:
            with self.engine.begin() as db:
                db.execute(insert(users).values(id=user, name=plain(name), password=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
                                                role='user', created_at=now()))
        except IntegrityError:
            raise NameTaken(name) from None
        return user

    def login(self, name, password):
        """A new token, or None. The caller does not learn whether the name or the password was wrong."""
        with self.engine.connect() as db:
            row = db.execute(select(users.c.id, users.c.password).where(users.c.name == plain(name))).first()
        if not bcrypt.checkpw(password.encode(), row.password.encode() if row else NOBODY) or not row:
            return None
        token = secrets.token_urlsafe(32)
        with self.engine.begin() as db:
            db.execute(delete(tokens).where(tokens.c.expires_at <= now()))
            db.execute(insert(tokens).values(hash=hashed(token), user_id=row.id, expires_at=now() + timedelta(days=settings.login_days)))
        return token

    def of(self, token):
        """The user of a token that is still good, or None."""
        with self.engine.connect() as db:
            row = db.execute(select(users.c.id, users.c.name, users.c.role).join(tokens, tokens.c.user_id == users.c.id)
                             .where(tokens.c.hash == hashed(token), tokens.c.expires_at > now())).first()
        return dict(row._mapping) if row else None

    def logout(self, token):
        with self.engine.begin() as db:
            db.execute(delete(tokens).where(tokens.c.hash == hashed(token)))

    def knows(self, user, password):
        """Ask for the password again before something that cannot be undone."""
        with self.engine.connect() as db:
            saved = db.scalar(select(users.c.password).where(users.c.id == user))
        return bool(saved) and bcrypt.checkpw(password.encode(), saved.encode())

    def set_role(self, name, role):
        with self.engine.begin() as db:
            return bool(db.execute(update(users).where(users.c.name == plain(name)).values(role=role)).rowcount)


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[2] not in ROLES:
        raise SystemExit(__doc__)
    raise SystemExit(None if Users().set_role(*sys.argv[1:]) else 'no user has this name')
