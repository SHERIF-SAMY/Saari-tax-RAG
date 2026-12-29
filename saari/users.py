"""Accounts and login. Usage: python -m saari.users admin NAME      make the one admin account, or give it a new password

A login gives a random token, and the database keeps only its hash: a stolen copy of the database opens no account.
The API reads the user at every request, so a logout or a new role works at once. No email or phone is asked for.
There is one admin, made only by the command above, on the server. The admin makes the accounts of the employees: see team.py.
"""
import getpass
import hashlib
import re
import secrets
import sys
import unicodedata
import uuid
from datetime import timedelta

import bcrypt
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String, Table, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from saari.config import settings
from saari.database import main, tables
from saari.text import now

users = Table('users', tables, Column('id', String(36), primary_key=True), Column('name', String(40), nullable=False, unique=True),
              Column('password', String(60), nullable=False), Column('role', String(10), nullable=False),
              Column('created_at', DateTime(timezone=True), nullable=False))
# The database refuses a second admin, whatever the code does.
one_admin = Index('one_admin', users.c.role, unique=True, postgresql_where=users.c.role == 'admin', sqlite_where=users.c.role == 'admin')
# temporary: the password came from the admin, and must be changed first. active: False after the admin stopped the account.
employees = Table('employees', tables, Column('user_id', ForeignKey('users.id'), primary_key=True), Column('temporary', Boolean, nullable=False),
                  Column('active', Boolean, nullable=False))
tokens = Table('tokens', tables, Column('hash', String(64), primary_key=True), Column('user_id', ForeignKey('users.id'), nullable=False, index=True),
               Column('expires_at', DateTime(timezone=True), nullable=False))
NAME = r'^[\w.-]{3,40}$'
NOBODY = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt())  # compared when the name is unknown, so both cases take the same time


def plain(name):
    return unicodedata.normalize('NFKC', name).strip().casefold()


def secret(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def hashed(token):
    return hashlib.sha256(token.encode()).hexdigest()  # fast is fine here: the token is random, unlike a password


class NameTaken(Exception):
    pass


class Users:
    def __init__(self, engine=None):
        self.engine = engine or main()
        tables.create_all(self.engine)
        one_admin.create(self.engine, checkfirst=True)  # create_all skips it when the table is older than the index

    def register(self, name, password):
        """Everybody who registers is a plain user."""
        user = str(uuid.uuid4())
        try:
            with self.engine.begin() as db:
                db.execute(insert(users).values(id=user, name=plain(name), password=secret(password), role='user', created_at=now()))
        except IntegrityError:
            raise NameTaken(name) from None
        return user

    def login(self, name, password):
        """A new token, or None. The caller does not learn whether the name or the password was wrong."""
        with self.engine.connect() as db:
            row = db.execute(select(users.c.id, users.c.password, employees.c.active).outerjoin(employees, employees.c.user_id == users.c.id)
                             .where(users.c.name == plain(name))).first()
        if not bcrypt.checkpw(password.encode(), row.password.encode() if row else NOBODY) or not row or row.active is False:
            return None
        token = secrets.token_urlsafe(32)
        with self.engine.begin() as db:
            db.execute(delete(tokens).where(tokens.c.expires_at <= now()))
            db.execute(insert(tokens).values(hash=hashed(token), user_id=row.id, expires_at=now() + timedelta(days=settings.login_days)))
        return token

    def of(self, token):
        """The user of a token that is still good, or None."""
        with self.engine.connect() as db:
            row = db.execute(select(users.c.id, users.c.name, users.c.role, func.coalesce(employees.c.temporary, False).label('temporary'))
                             .join(tokens, tokens.c.user_id == users.c.id).outerjoin(employees, employees.c.user_id == users.c.id)
                             .where(func.coalesce(employees.c.active, True), tokens.c.hash == hashed(token), tokens.c.expires_at > now())).first()
        return dict(row._mapping) if row else None

    def logout(self, token):
        with self.engine.begin() as db:
            db.execute(delete(tokens).where(tokens.c.hash == hashed(token)))

    def knows(self, user, password):
        """Ask for the password again before something that cannot be undone."""
        with self.engine.connect() as db:
            saved = db.scalar(select(users.c.password).where(users.c.id == user))
        return bool(saved) and bcrypt.checkpw(password.encode(), saved.encode())

    def change_password(self, user, password, token=None):
        """Every other login of this account ends, in case somebody else has one."""
        with self.engine.begin() as db:
            db.execute(update(users).where(users.c.id == user).values(password=secret(password)))
            db.execute(update(employees).where(employees.c.user_id == user).values(temporary=False))
            db.execute(delete(tokens).where(tokens.c.user_id == user, tokens.c.hash != hashed(token or '')))

    def set_admin(self, name, password):
        """Make the admin, or give the same admin a new password. Returns what was done, or raises NameTaken."""
        with self.engine.connect() as db:
            admin = db.execute(select(users.c.id, users.c.name).where(users.c.role == 'admin')).first()
        if admin and admin.name == plain(name):
            self.change_password(admin.id, password)
            return 'the admin has a new password'
        try:
            with self.engine.begin() as db:
                db.execute(insert(users).values(id=str(uuid.uuid4()), name=plain(name), password=secret(password), role='admin', created_at=now()))
        except IntegrityError:
            raise NameTaken(f'there is an admin already: {admin.name}' if admin else 'a user has this name') from None
        return 'the admin account is ready'


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != 'admin' or not re.fullmatch(NAME, sys.argv[2]):
        raise SystemExit(__doc__)
    first = getpass.getpass('Password, 12 characters or more (it is not shown): ')  # not an argument: the terminal would remember it
    if not 12 <= len(first) or len(first.encode()) > 72:
        raise SystemExit('use 12 characters or more, and 72 bytes at most')
    if first != getpass.getpass('The same again: '):
        raise SystemExit('the two are not the same')
    try:
        print(Users().set_admin(sys.argv[2], first))
    except NameTaken as error:
        raise SystemExit(str(error)) from None
