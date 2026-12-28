"""One turn of a chat: read the history, ask, save. The terminal and the API use the same functions."""
from saari.answering.graph import ask, build
from saari.answering.model import chat_model
from saari.answering.prompts import NOTICE, in_language
from saari.answering.summary import summarize
from saari.chats import Chats, mask
from saari.tracing import trace

HANDOFF = ('decline', 'unavailable')  # what Saari could not answer: the user may want a person


class Assistant:
    def __init__(self, chats=None, graph=None, model=None):
        self.chats, self.model = chats or Chats(), model or chat_model()
        self.graph = graph or build(self.model)

    def reply(self, user, session, question, as_of=None, egyptian=False):
        """The result of the graph, with the id of the saved message, the notice to show under it and whether to offer customer service."""
        question = mask(question)  # before the model sees it, and before it is stored
        result = ask(self.graph, question, self.chats.history(user, session), as_of, trace(user, session), egyptian)
        return {**result, 'message': self.chats.add(user, session, question, result), 'offer_support': result['action'] in HANDOFF,
                'notice': in_language(NOTICE, question) if result['action'] in ('answer', 'partial') else ''}

    def hand_off(self, user, message):
        """Send a message to customer service with a summary of the chat before it. The user has agreed, and sees the same summary."""
        turns = self.chats.until(user, message)
        if not turns[-1]['handoff']:
            self.chats.hand_off(user, message, summarize(self.model, turns))
            turns = self.chats.until(user, message)
        return {'ticket': turns[-1]['handoff'], 'summary': turns[-1]['summary'] or ''}
