"""One turn of a chat: read the history, ask, save. The terminal and the API use the same functions."""
from sqlalchemy import delete, or_, select

from saari.answering.graph import ask, build
from saari.answering.model import chat_model
from saari.answering.prompts import NOTICE, in_language
from saari.answering.summary import summarize
from saari.chats import Chats, assignments, feedback, handoffs, mask, messages, sessions, take_turn
from saari.desk import Desk, desks
from saari.profiles import Profiles, facts, profiles
from saari.tracing import trace
from saari.users import tokens, users

HANDOFF = ('decline', 'unavailable')  # what Saari could not answer: the user may want a person


class Assistant:
    def __init__(self, chats=None, graph=None, model=None):
        self.chats, self.model = chats or Chats(), model or chat_model()
        self.graph = graph or build(self.model)
        self.profiles, self.desk = Profiles(self.chats.engine), Desk(self.chats.engine)

    def reply(self, user, session, question, as_of=None, egyptian=False):
        """The result of the graph, with the id of the saved message, the notice to show under it and whether to offer customer service."""
        question = mask(question)  # before the model sees it, and before it is stored
        result = ask(self.graph, question, self.chats.history(user, session), as_of, trace(user, session), egyptian,
                     facts(self.profiles.of(user)))
        return {**result, 'message': self.chats.add(user, session, question, result), 'offer_support': result['action'] in HANDOFF,
                'notice': in_language(NOTICE, question) if result['action'] in ('answer', 'partial') else ''}

    def hand_off(self, user, message):
        """Send a message to customer service with a summary of the chat before it. The user has agreed, and sees the same summary."""
        turns = self.chats.until(user, message)
        if not turns[-1]['handoff']:
            self.chats.hand_off(user, message, summarize(self.model, turns))
            self.desk.deal()
            turns = self.chats.until(user, message)
        return {'ticket': turns[-1]['handoff'], 'summary': turns[-1]['summary'] or ''}

    def forget(self, user):
        """Delete the account and everything that belongs to it, all or nothing."""
        chats = select(sessions.c.id).where(sessions.c.user_id == user)
        asked = select(messages.c.id).where(messages.c.session_id.in_(chats))
        with self.chats.engine.begin() as db:
            take_turn(db)
            # an employee's open questions go back to the queue; the answers stay with the users who asked
            db.execute(delete(assignments).where(or_(assignments.c.user_id == user, assignments.c.handoff_id.in_(
                select(handoffs.c.id).where(handoffs.c.message_id.in_(asked))))))
            for table in (handoffs, feedback):
                db.execute(delete(table).where(table.c.message_id.in_(asked)))
            db.execute(delete(messages).where(messages.c.session_id.in_(chats)))
            for table in (sessions, profiles, desks, tokens):
                db.execute(delete(table).where(table.c.user_id == user))
            db.execute(delete(users).where(users.c.id == user))
