"""What the one admin does with the employees of customer service: add, stop, bring back, and give a new password.

The admin never knows the password that an employee works with: a new one is shown once, and opens nothing until the employee changes it.
Each step is written in admin_log in the same transaction, so nothing happens without a trace.
"""
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import Column, DateTime, Integer, String, Table, and_, case, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from saari.chats import NotFound, assignments, handoffs
from saari.config import settings
from saari.database import tables
from saari.desk import desks, minutes_since
from saari.text import now
from saari.users import NameTaken, employees, plain, secret, tokens, users

log = Table('admin_log', tables, Column('id', Integer, primary_key=True), Column('at', DateTime(timezone=True), nullable=False),
            Column('admin', String(40), nullable=False), Column('action', String(20), nullable=False), Column('target', String(200), nullable=False))
LETTERS = 'abcdefghjkmnpqrstuvwxyz23456789'  # without the ones that look alike
SHOWN = 20  # last steps on the page


class Team:
    def __init__(self, desk):
        self.engine, self.desk = desk.engine, desk
        tables.create_all(self.engine)

    def _note(self, db, admin, action, target):
        db.execute(insert(log).values(at=now(), admin=admin, action=action, target=target))

    def _name(self, db, employee):
        name = db.scalar(select(users.c.name).where(users.c.id == employee, users.c.role == 'support'))
        if not name:
            raise NotFound(employee)
        return name

    def _state(self, db, employee, **values):
        """An employee who got the role before this table existed has no row in it yet."""
        if not db.execute(update(employees).where(employees.c.user_id == employee).values(**values)).rowcount:
            db.execute(insert(employees).values(**{'user_id': employee, 'temporary': False, 'active': True} | values))

    def add(self, admin, name):
        """A new account with a password for the first login only."""
        password, user = ''.join(secrets.choice(LETTERS) for _ in range(12)), str(uuid.uuid4())
        try:
            with self.engine.begin() as db:
                db.execute(insert(users).values(id=user, name=plain(name), password=secret(password), role='support', created_at=now()))
                self._state(db, user, temporary=True)
                self._note(db, admin, 'add', plain(name))
        except IntegrityError:
            raise NameTaken(name) from None
        return {'name': plain(name), 'password': password}

    def new_password(self, admin, employee):
        """For an employee who forgot it. The old one and every open login stop at once."""
        password = ''.join(secrets.choice(LETTERS) for _ in range(12))
        with self.engine.begin() as db:
            name = self._name(db, employee)
            db.execute(update(users).where(users.c.id == employee).values(password=secret(password)))
            db.execute(delete(tokens).where(tokens.c.user_id == employee))
            self._state(db, employee, temporary=True)
            self._note(db, admin, 'password', name)
        return {'name': name, 'password': password}

    def set_active(self, admin, employee, active):
        """A stopped employee is out at once, and the open questions go to the colleagues. The answers and the account stay."""
        with self.engine.begin() as db:
            name = self._name(db, employee)
            self._state(db, employee, active=active)
            if not active:
                db.execute(delete(tokens).where(tokens.c.user_id == employee))
            self._note(db, admin, 'start' if active else 'stop', name)
        if not active:
            self.desk.release(employee)

    def view(self):
        t = now()
        is_open = handoffs.c.answer.is_(None)
        with self.engine.connect() as db:
            work = select(assignments.c.user_id, func.count(case((is_open, 1))).label('open'), func.min(case((is_open, handoffs.c.created_at))).label('oldest'),
                          func.count(case((handoffs.c.answered_at > t - timedelta(days=1), 1))).label('answered')) \
                .join(handoffs, handoffs.c.id == assignments.c.handoff_id).group_by(assignments.c.user_id).subquery()
            found = select(users.c.id, users.c.name, employees.c.active, employees.c.temporary, desks.c.available, desks.c.seen_at, work.c.open, work.c.oldest,
                           work.c.answered).outerjoin(employees, employees.c.user_id == users.c.id).outerjoin(desks, desks.c.user_id == users.c.id) \
                .outerjoin(work, work.c.user_id == users.c.id).where(users.c.role == 'support').order_by(users.c.name)
            people = []
            for r in db.execute(found):
                here = r.seen_at and minutes_since(r.seen_at) < settings.desk_seen_minutes
                state = 'stopped' if r.active is False else 'new' if r.temporary else 'away' if not here else 'available' if r.available else 'break'
                people.append({'id': r.id, 'name': r.name, 'state': state, 'open': r.open or 0, 'answered': r.answered or 0,
                               'waited': minutes_since(r.oldest) if r.oldest else None})
            waiting = db.scalar(select(func.count()).select_from(handoffs).outerjoin(assignments, assignments.c.handoff_id == handoffs.c.id)
                                .where(and_(is_open, assignments.c.handoff_id.is_(None))))
            steps = [dict(r._mapping) for r in db.execute(select(log).order_by(log.c.id.desc()).limit(SHOWN))]
            following = self.desk.best(db, t)
        return {'limit': settings.desk_limit, 'waiting': waiting, 'next': next((p['name'] for p in people if p['id'] == following), None),
                'employees': people, 'log': steps}
