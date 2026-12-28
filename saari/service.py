"""One turn of a chat: read the history, ask, save. The terminal and the API use the same functions."""
from saari.answering.graph import ask, build
from saari.chats import Chats, mask
from saari.tracing import trace

HANDOFF = ('decline', 'unavailable')  # what Saari could not answer: the user may want a person


class Assistant:
    def __init__(self, chats=None, graph=None):
        self.chats, self.graph = chats or Chats(), graph or build()

    def reply(self, user, session, question, as_of=None):
        """The result of the graph, with the id of the saved message and whether to offer customer service."""
        question = mask(question)  # before the model sees it, and before it is stored
        result = ask(self.graph, question, self.chats.history(user, session), as_of, trace(user, session))
        return {**result, 'message': self.chats.add(user, session, question, result), 'offer_support': result['action'] in HANDOFF}
