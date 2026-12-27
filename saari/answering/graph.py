"""The way from a question to a checked answer, as a LangGraph graph.

    begin -> (rewrite) -> search -> generate -> verify -> finish
                                       ^           |
                                       +-----------+   once, with the reason

The model proposes and verify.py decides. After a second failure the user gets a refusal instead of a guess.
With a checkpointer, a thread remembers the earlier questions, so a follow-up is understood.
"""
from datetime import date
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from saari.answering.model import chat_model, retry_policy
from saari.answering.prompts import REFUSAL, Queries, Reply, answer_prompt, is_arabic, rewrite_prompt
from saari.answering.rewrite import own_words, reason, safe
from saari.answering.verify import Rejected, check
from saari.retrieval.search import search, sources

TRIES = 2


class State(TypedDict, total=False):
    question: str
    as_of: str | None                       # input: the date that the answer is for, when it is not today
    day: str                                # the date in use. It is set again on every turn, because a thread can stay open for days
    history: Annotated[list[dict], add]     # one {question, answer} for each earlier turn
    before: str                             # the question before this one
    queries: list[str]
    sources: list[dict]
    reply: dict | None
    replies: list[str]                      # what the model wrote, word for word
    failures: list[str]
    result: dict | None


def begin(state):
    """Start the turn clean: a thread still holds the fields of the turn before."""
    history = state.get('history') or []
    before = history[-1]['question'] if history else ''
    return {'day': state.get('as_of') or date.today().isoformat(), 'as_of': None, 'before': before,
            'queries': [own_words(state['question'], before)], 'sources': [], 'reply': None, 'replies': [], 'failures': [], 'result': None}


def needs_rewrite(state):
    return 'rewrite' if reason(state['question'], state['before']) else 'search'


def retrieve(state):
    return {'sources': sources(search(state['queries'], state['day']), state['day'])}


def verify(state):
    said_by_user = f"{state['before']} {state['question']}"
    try:
        if state['reply'] is None:
            raise Rejected('the reply does not have the required form')
        return {'result': check(state['reply'], state['sources'], said_by_user)}
    except Rejected as e:
        return {'failures': state['failures'] + [f'Rejected: {e}']}


def after_verify(state):
    return 'finish' if state['result'] or len(state['failures']) >= TRIES else 'generate'


def finish(state):
    result = state['result'] or {'action': 'decline', 'answer': REFUSAL['ar' if is_arabic(state['question']) else 'en'],
                                 'missing': '', 'calculations': [], 'citations': []}
    return {'result': result, 'history': [{'question': state['question'], 'answer': result['answer']}]}


def build(model=None, checkpointer=None):
    """model: any LangChain chat model. checkpointer: where threads are kept, or None for single questions."""
    model = model or chat_model()
    writer, rewriter = (model.with_structured_output(form, include_raw=True) for form in (Reply, Queries))

    def rewrite(state):
        out = rewriter.invoke(rewrite_prompt(state['question'], state['before']))
        found = out['parsed'].queries if out['parsed'] else []
        return {'queries': safe(found, state['question'], state['before']), 'replies': [out['raw'].text]}

    def generate(state):
        text = answer_prompt(state['question'], state['sources'], state['day'], state['before'])
        if state['failures']:
            text += f"\n\n# Your last reply was rejected\n{state['failures'][-1]}\nWrite the whole reply again."
        out = writer.invoke(text)
        return {'reply': out['parsed'].model_dump() if out['parsed'] else None, 'replies': state['replies'] + [out['raw'].text]}

    graph = StateGraph(State)
    graph.add_node('begin', begin)
    graph.add_node('rewrite', rewrite, retry_policy=retry_policy())
    graph.add_node('search', retrieve)
    graph.add_node('generate', generate, retry_policy=retry_policy())
    graph.add_node('verify', verify)
    graph.add_node('finish', finish)
    graph.add_edge(START, 'begin')
    graph.add_conditional_edges('begin', needs_rewrite, ['rewrite', 'search'])
    graph.add_edge('rewrite', 'search')
    graph.add_edge('search', 'generate')
    graph.add_edge('generate', 'verify')
    graph.add_conditional_edges('verify', after_verify, ['generate', 'finish'])
    graph.add_edge('finish', END)
    return graph.compile(checkpointer=checkpointer)
