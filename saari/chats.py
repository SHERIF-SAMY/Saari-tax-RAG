"""Chats in an SQL database: each user has sessions, each session has messages, and a message can go to customer service.

Every read and write names the user, so nobody reaches the session of someone else by guessing its id.
"""
import re
import uuid

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Table, Text, delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from saari.config import settings
from saari.database import main, tables
from saari.text import DIGITS, now

sessions = Table('sessions', tables, Column('id', String(36), primary_key=True), Column('user_id', String(100), nullable=False, index=True),
                 Column('title', String(80), nullable=False), Column('created_at', DateTime(timezone=True), nullable=False))
messages = Table('messages', tables, Column('id', Integer, primary_key=True),
                 Column('session_id', ForeignKey('sessions.id'), nullable=False, index=True), Column('question', Text, nullable=False),
                 Column('answer', Text, nullable=False), Column('action', String(20), nullable=False),
                 Column('citations', JSON, nullable=False), Column('created_at', DateTime(timezone=True), nullable=False))
handoffs = Table('handoffs', tables, Column('id', Integer, primary_key=True),
                 Column('message_id', ForeignKey('messages.id'), nullable=False, unique=True), Column('answer', Text),
                 Column('created_at', DateTime(timezone=True), nullable=False), Column('answered_at', DateTime(timezone=True)), Column('summary', Text))
# Which employee has the question: saari/desk.py fills it. A row stays after the answer and says who wrote it.
assignments = Table('assignments', tables, Column('handoff_id', ForeignKey('handoffs.id'), primary_key=True), Column('user_id', String(36), nullable=False, index=True),
                    Column('given_at', DateTime(timezone=True), nullable=False), Column('opened_at', DateTime(timezone=True)))
turns = Table('desk_lock', tables, Column('id', Integer, primary_key=True), Column('count', Integer, nullable=False))  # one row
feedback = Table('feedback', tables, Column('message_id', ForeignKey('messages.id'), primary_key=True), Column('good', Boolean, nullable=False),
                 Column('created_at', DateTime(timezone=True), nullable=False))

# A follow-up depends on real questions only, not on greetings or on a question that got no answer because the model was down.
NOT_CONTEXT = ('small_talk', 'unavailable')
PRIVATE = re.compile(r'(?<!\d)(?:[23]\d{13}|\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}|(?:\+?2)?01[0125]\d{8}|\d{3}-\d{3}-\d{3})(?!\d)|[\w.+-]+@[\w-]+\.[\w.]+')


def mask(text):
    """Hide national ids, card, mobile and tax registration numbers, and emails. Names are not found."""
    for m in reversed(list(PRIVATE.finditer(text.translate(DIGITS)))):  # translate keeps every position
        text = text[:m.start()] + '[***]' + text[m.end():]
    return text


def take_turn(db):
    """Wait until no other transaction changes who has which question. Changing the row locks it until the end, in PostgreSQL and in SQLite."""
    db.execute(update(turns).values(count=turns.c.count + 1))


class NotFound(Exception):
    """The session or message does not exist, or belongs to another user. The two are not told apart on purpose."""


class Chats:
    def __init__(self, engine=None):
        self.engine = engine or main()
        tables.create_all(self.engine)

    def _own(self, db, user, session):
        if not db.execute(select(sessions.c.id).where(sessions.c.id == session, sessions.c.user_id == user)).first():
            raise NotFound(session)

    def start(self, user, title=''):
        session = str(uuid.uuid4())
        with self.engine.begin() as db:
            db.execute(insert(sessions).values(id=session, user_id=user, title=title, created_at=now()))
        return session

    def sessions(self, user):
        with self.engine.connect() as db:
            return [dict(r._mapping) for r in db.execute(select(sessions).where(sessions.c.user_id == user).order_by(sessions.c.created_at.desc()))]

    def messages(self, user, session):
        """The whole session, oldest first, with the reply of customer service when there is one."""
        with self.engine.connect() as db:
            self._own(db, user, session)
            found = select(messages, handoffs.c.id.label('handoff'), handoffs.c.answer.label('support_answer'), handoffs.c.summary, feedback.c.good) \
                .outerjoin(handoffs).outerjoin(feedback, feedback.c.message_id == messages.c.id).where(messages.c.session_id == session).order_by(messages.c.id)
            return [dict(r._mapping) for r in db.execute(found)]

    def history(self, user, session):
        """The turns that a follow-up can depend on, oldest first."""
        with self.engine.connect() as db:
            self._own(db, user, session)
            last = select(messages.c.question, messages.c.answer).where(messages.c.session_id == session, messages.c.action.not_in(NOT_CONTEXT)) \
                .order_by(messages.c.id.desc()).limit(settings.remembered)
            return [dict(r._mapping) for r in reversed(db.execute(last).all())]

    def add(self, user, session, question, result):
        with self.engine.begin() as db:
            self._own(db, user, session)
            db.execute(update(sessions).where(sessions.c.id == session, sessions.c.title == '').values(title=question[:80]))
            return db.execute(insert(messages).values(session_id=session, question=question, answer=result['answer'], action=result['action'],
                                                      citations=result['citations'], created_at=now())).inserted_primary_key[0]

    def delete(self, user, session):
        with self.engine.begin() as db:
            self._own(db, user, session)
            take_turn(db)
            inside = select(messages.c.id).where(messages.c.session_id == session)
            db.execute(delete(assignments).where(assignments.c.handoff_id.in_(select(handoffs.c.id).where(handoffs.c.message_id.in_(inside)))))
            for table in (handoffs, feedback):
                db.execute(delete(table).where(table.c.message_id.in_(inside)))
            db.execute(delete(messages).where(messages.c.session_id == session))
            db.execute(delete(sessions).where(sessions.c.id == session))

    def rate(self, user, message, good):
        """good: True, False, or None to take the opinion back."""
        with self.engine.begin() as db:
            session = db.scalar(select(messages.c.session_id).where(messages.c.id == message))
            self._own(db, user, session)
            db.execute(delete(feedback).where(feedback.c.message_id == message))
            if good is not None:
                db.execute(insert(feedback).values(message_id=message, good=good, created_at=now()))

    def until(self, user, message):
        """The session up to this message, as messages() gives it."""
        with self.engine.connect() as db:
            session = db.scalar(select(messages.c.session_id).where(messages.c.id == message))
        if not session:
            raise NotFound(message)
        return [m for m in self.messages(user, session) if m['id'] <= message]

    def hand_off(self, user, message, summary=None):
        """Send one message to customer service. Asking twice gives the same ticket."""
        with self.engine.begin() as db:
            row = db.execute(select(messages.c.session_id).where(messages.c.id == message)).first()
            if not row:
                raise NotFound(message)
            self._own(db, user, row[0])
            try:
                with db.begin_nested():
                    return db.execute(insert(handoffs).values(message_id=message, summary=summary, created_at=now())).inserted_primary_key[0]
            except IntegrityError:  # already sent, maybe a moment ago by a double click
                return db.scalar(select(handoffs.c.id).where(handoffs.c.message_id == message))

    # For the terminal of the server only: these two see the questions of all users. Employees use desk.py, which shows them their own.
    def open_handoffs(self):
        with self.engine.connect() as db:
            found = select(handoffs.c.id, messages.c.question, messages.c.action, messages.c.session_id, handoffs.c.summary, handoffs.c.created_at) \
                .join(messages, handoffs.c.message_id == messages.c.id).where(handoffs.c.answer.is_(None)).order_by(handoffs.c.id)
            return [dict(r._mapping) for r in db.execute(found)]

    def answer_handoff(self, handoff, answer):
        with self.engine.begin() as db:
            if not db.execute(update(handoffs).where(handoffs.c.id == handoff, handoffs.c.answer.is_(None))
                              .values(answer=answer, answered_at=now())).rowcount:
                raise NotFound(handoff)
