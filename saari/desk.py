"""Customer service: each question goes by itself to one employee, the free one with the fewest open questions.

An employee is free while the screen is open, the status is "available", and fewer than settings.desk_limit questions are open.
Nothing runs in the background. The questions are dealt when one arrives, and whenever an employee's screen asks for news:
when no screen is open, there is nobody to give a question to anyway.
Every change first takes the same lock in the database. Two questions that arrive together are dealt one after the other,
also with several API servers, so nobody can go over the limit.
"""
from datetime import timedelta, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Table, and_, delete, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError

from saari.chats import NotFound, assignments, handoffs, messages, take_turn, turns
from saari.config import settings
from saari.database import main, tables
from saari.text import now
from saari.users import employees, users

desks = Table('desks', tables, Column('user_id', ForeignKey('users.id'), primary_key=True), Column('available', Boolean, nullable=False),
              Column('seen_at', DateTime(timezone=True), nullable=False), Column('last_at', DateTime(timezone=True), nullable=False))
SHOWN = 50  # answered questions in the list of an employee


def minutes_since(moment):
    return int((now() - (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc))).total_seconds() // 60)


class Desk:
    def __init__(self, engine=None):
        self.engine = engine or main()
        tables.create_all(self.engine)
        try:
            with self.engine.begin() as db:
                db.execute(insert(turns).values(id=1, count=0))
        except IntegrityError:
            pass  # the row is there since the first start

    def deal(self):
        with self.engine.begin() as db:
            take_turn(db)
            self._deal(db)

    def _deal(self, db):
        """Give out what waits, oldest first. A question moves on when its employee has not opened it in time, took a break or is gone."""
        t = now()
        unopened = and_(assignments.c.opened_at.is_(None), or_(assignments.c.given_at <= t - timedelta(minutes=settings.desk_open_minutes),
                                                               desks.c.available.is_(False)))
        gone = or_(desks.c.user_id.is_(None), desks.c.seen_at <= t - timedelta(minutes=settings.desk_gone_minutes))
        late = select(handoffs.c.id, assignments.c.user_id).join(assignments, assignments.c.handoff_id == handoffs.c.id) \
            .outerjoin(desks, desks.c.user_id == assignments.c.user_id).where(handoffs.c.answer.is_(None), or_(unopened, gone)).order_by(handoffs.c.id)
        for ticket, holder in db.execute(late).all():
            self._give(db, ticket, holder, t)
        waiting = select(handoffs.c.id).outerjoin(assignments, assignments.c.handoff_id == handoffs.c.id) \
            .where(handoffs.c.answer.is_(None), assignments.c.handoff_id.is_(None)).order_by(handoffs.c.id)
        for ticket in db.scalars(waiting).all():
            if not self._give(db, ticket, None, t):
                break

    def _give(self, db, ticket, holder, t):
        """Give the question to the best free employee who is not holding it now. False when there is none: it stays where it is."""
        user = self.best(db, t, holder)
        if not user:
            return False
        if holder:
            db.execute(update(assignments).where(assignments.c.handoff_id == ticket).values(user_id=user, given_at=t, opened_at=None))
        else:
            db.execute(insert(assignments).values(handoff_id=ticket, user_id=user, given_at=t))
        db.execute(update(desks).where(desks.c.user_id == user).values(last_at=t))
        return True

    def best(self, db, t, but=None):
        """The free employee who gets the next question, or None."""
        load = select(assignments.c.user_id, func.count().label('n')).join(handoffs, handoffs.c.id == assignments.c.handoff_id) \
            .where(handoffs.c.answer.is_(None)).group_by(assignments.c.user_id).subquery()
        n = func.coalesce(load.c.n, 0)
        free = select(desks.c.user_id).join(users, users.c.id == desks.c.user_id).outerjoin(load, load.c.user_id == desks.c.user_id) \
            .outerjoin(employees, employees.c.user_id == desks.c.user_id) \
            .where(desks.c.available, desks.c.seen_at > t - timedelta(minutes=settings.desk_seen_minutes), users.c.role == 'support',
                   func.coalesce(employees.c.active, True), n < settings.desk_limit, desks.c.user_id != (but or '')).order_by(n, desks.c.last_at, desks.c.user_id).limit(1)
        return db.scalar(free)

    def _mine(self, db, user, ticket):
        if not db.execute(select(handoffs.c.id).join(assignments, assignments.c.handoff_id == handoffs.c.id)
                          .where(handoffs.c.id == ticket, assignments.c.user_id == user, handoffs.c.answer.is_(None))).first():
            raise NotFound(ticket)

    def view(self, user, available=None):
        """The open questions of this employee, oldest first. It also says that the screen is open; available changes the status."""
        with self.engine.begin() as db:
            take_turn(db)
            t = now()
            change = {'seen_at': t} | ({} if available is None else {'available': available})
            if not db.execute(update(desks).where(desks.c.user_id == user).values(**change)).rowcount:
                db.execute(insert(desks).values(**{'user_id': user, 'available': False, 'last_at': t} | change))
            self._deal(db)
            state = db.scalar(select(desks.c.available).where(desks.c.user_id == user))
            waiting = db.scalar(select(func.count()).select_from(handoffs).outerjoin(assignments, assignments.c.handoff_id == handoffs.c.id)
                                .where(handoffs.c.answer.is_(None), assignments.c.handoff_id.is_(None)))
            found = select(handoffs.c.id, messages.c.question, messages.c.action, messages.c.answer.label('reply'), handoffs.c.summary, handoffs.c.created_at,
                           assignments.c.opened_at).join(messages, messages.c.id == handoffs.c.message_id) \
                .join(assignments, assignments.c.handoff_id == handoffs.c.id).where(assignments.c.user_id == user, handoffs.c.answer.is_(None)).order_by(handoffs.c.id)
            mine = [{**r._mapping, 'waited': minutes_since(r.created_at), 'opened': r.opened_at is not None} for r in db.execute(found)]
        return {'available': state, 'limit': settings.desk_limit, 'waiting': waiting, 'tickets': mine}

    def open(self, user, ticket):
        """The employee reads it: it no longer moves to a colleague by itself."""
        with self.engine.begin() as db:
            take_turn(db)
            self._mine(db, user, ticket)
            db.execute(update(assignments).where(assignments.c.handoff_id == ticket, assignments.c.opened_at.is_(None)).values(opened_at=now()))

    def pass_on(self, user, ticket):
        """Give it to a free colleague. False when nobody is free."""
        with self.engine.begin() as db:
            take_turn(db)
            self._mine(db, user, ticket)
            return self._give(db, ticket, user, now())

    def answer(self, user, ticket, text):
        """Only the employee who holds the question can answer it, once. A free place may bring the next one."""
        with self.engine.begin() as db:
            take_turn(db)
            self._mine(db, user, ticket)
            db.execute(update(handoffs).where(handoffs.c.id == ticket).values(answer=text, answered_at=now()))
            self._deal(db)

    def release(self, user):
        """The employee is gone for good: the open questions go back to the queue, and out again at once."""
        with self.engine.begin() as db:
            take_turn(db)
            db.execute(delete(assignments).where(assignments.c.user_id == user,
                                                 assignments.c.handoff_id.in_(select(handoffs.c.id).where(handoffs.c.answer.is_(None)))))
            db.execute(delete(desks).where(desks.c.user_id == user))
            self._deal(db)

    def answered(self, user):
        with self.engine.connect() as db:
            found = select(handoffs.c.id, messages.c.question, handoffs.c.answer, handoffs.c.answered_at).join(messages, messages.c.id == handoffs.c.message_id) \
                .join(assignments, assignments.c.handoff_id == handoffs.c.id).where(assignments.c.user_id == user, handoffs.c.answer.is_not(None)) \
                .order_by(handoffs.c.answered_at.desc()).limit(SHOWN)
            return [dict(r._mapping) for r in db.execute(found)]
