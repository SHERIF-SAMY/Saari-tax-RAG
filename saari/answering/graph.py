"""The way from a question to a checked answer, as a LangGraph graph.

    begin -> (small talk) -> (rewrite) -> search -> generate -> verify -> finish
                                                       ^           |
                                                       +-----------+   once, with the reason

The model proposes and verify.py decides. After a second failure the user gets a refusal instead of a guess.
The caller gives the earlier turns of the session, so a follow-up is understood (saari/service.py reads them from the database).
Small talk is answered by the model without a search. When the model is down, ask() gives a fixed reply too: never pay a model to apologise.
"""
import logging
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from saari.answering.model import busy, chat_model, retry_policy
from saari.answering.prompts import (GREETING, REFUSAL, THANKS, UNAVAILABLE, Queries, Reply, SmallTalk, answer_prompt, in_language,
                                     rewrite_prompt, small_talk_prompt)
from saari.answering.rewrite import THANKS as THANK_WORDS
from saari.answering.rewrite import is_greeting, maybe_small_talk, own_words, reason, safe, words_of
from saari.answering.verify import Rejected, check
from saari.config import settings
from saari.retrieval.search import corpus, search, sources
from saari.text import written

TRIES = 2


class State(TypedDict, total=False):
    question: str
    as_of: str | None                       # the date that the answer is for: today when it is not given
    egyptian: bool                          # the user chose Egyptian Arabic; the default is simple formal Arabic
    profile: str                            # what the user saved about their business, or ''
    history: list[dict]                     # one {question, answer} for each earlier turn
    before: str                             # the user's last questions, one on each line, oldest first
    queries: list[str]
    sources: list[dict]
    reply: dict | None
    replies: list[str]                      # what the model wrote, word for word
    failures: list[str]
    result: dict | None


def begin(state):
    history = state.get('history') or []
    before = '\n'.join(' '.join(turn['question'].split()) for turn in history[-settings.remembered:])
    return {'as_of': state.get('as_of') or date.today().isoformat(), 'before': before,
            'queries': [own_words(state['question'], before)], 'sources': [], 'reply': None, 'replies': [], 'failures': [], 'result': None}


def fixed(action, text, question):
    return {'action': action, 'answer': in_language(text, question), 'missing': '', 'calculations': [], 'citations': [], 'suggestions': []}


def gate(state):
    return 'small_talk' if maybe_small_talk(state['question']) else question_road(state)


def question_road(state):
    return 'rewrite' if reason(state['question'], state['before'], state.get('profile')) else 'search'


def after_small_talk(state):
    return END if state['result'] else question_road(state)


def retrieve(state):
    laws = corpus()  # once, so a release that is published now cannot change them between the two steps
    return {'sources': sources(search(state['queries'], state['as_of'], laws), state['as_of'], laws)}


def verify(state):
    said_by_user = f"{state['before']} {state['question']} {state.get('profile') or ''}"
    try:
        if state['reply'] is None:
            raise Rejected('the reply does not have the required form')
        return {'result': check(state['reply'], state['sources'], said_by_user)}
    except Rejected as e:
        return {'failures': state['failures'] + [f'Rejected: {e}']}


def after_verify(state):
    return 'finish' if state['result'] or len(state['failures']) >= TRIES else 'generate'


def finish(state):
    return {'result': state['result'] or fixed('decline', REFUSAL, state['question'])}


def build(model=None):
    """model: any LangChain chat model."""
    model = model or chat_model()
    writer, rewriter, talker = (model.with_structured_output(form, include_raw=True) for form in (Reply, Queries, SmallTalk))

    def small_talk(state):
        """Answer like customer service, or leave the result empty when it is a question for the search."""
        question, turns = state['question'], state.get('history') or []
        spare = fixed('small_talk', THANKS if words_of(question) & THANK_WORDS else GREETING, question)
        try:
            out = talker.invoke(small_talk_prompt(question, turns[-1] if turns else None, state.get('egyptian')))['parsed']
        except Exception as error:
            if not busy(error):
                raise
            return {'result': spare if is_greeting(question) else None}
        if out is None or out.kind == 'tax':
            return {'result': spare if is_greeting(question) else None}
        # No source was read, so the reply may not say anything that needs one.
        return {'result': spare if not out.reply.strip() or written(out.reply) or len(out.reply) > 400 else {**spare, 'answer': out.reply.strip()}}

    def rewrite(state):
        out = rewriter.invoke(rewrite_prompt(state['question'], state['before'], state.get('profile')))
        found = out['parsed'].queries if out['parsed'] else []
        return {'queries': safe(found, state['question'], state['before'], state.get('profile') or ''), 'replies': [out['raw'].text]}

    def generate(state):
        text = answer_prompt(state['question'], state['sources'], state['as_of'], state['before'], state.get('egyptian'), state.get('profile'))
        if state['failures']:
            text += f"\n\n# Your last reply was rejected\n{state['failures'][-1]}\nWrite the whole reply again."
        out = writer.invoke(text)
        return {'reply': out['parsed'].model_dump() if out['parsed'] else None, 'replies': state['replies'] + [out['raw'].text]}

    graph = StateGraph(State)
    graph.add_node('begin', begin)
    graph.add_node('small_talk', small_talk)
    graph.add_node('rewrite', rewrite, retry_policy=retry_policy())
    graph.add_node('search', retrieve)
    graph.add_node('generate', generate, retry_policy=retry_policy())
    graph.add_node('verify', verify)
    graph.add_node('finish', finish)
    graph.add_edge(START, 'begin')
    graph.add_conditional_edges('begin', gate, ['small_talk', 'rewrite', 'search'])
    graph.add_conditional_edges('small_talk', after_small_talk, ['rewrite', 'search', END])
    graph.add_edge('rewrite', 'search')
    graph.add_edge('search', 'generate')
    graph.add_edge('generate', 'verify')
    graph.add_conditional_edges('verify', after_verify, ['generate', 'finish'])
    graph.add_edge('finish', END)
    return graph.compile()


def ask(graph, question, history=(), as_of=None, config=None, egyptian=False, profile=''):
    """What a user gets, also when the model is down. config: callbacks that record the run (saari/tracing.py). The evaluation calls the graph itself: a failure there must stop it."""
    try:
        return graph.invoke({'question': question, 'history': list(history), 'as_of': as_of, 'egyptian': egyptian, 'profile': profile}, config)['result']
    except Exception as error:
        if not busy(error):
            raise
        logging.getLogger(__name__).warning('model not available: %s', type(error).__name__)
        return fixed('unavailable', UNAVAILABLE, question)
