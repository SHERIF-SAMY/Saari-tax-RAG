"""The whole flow with a model that says what the test wants: no network and no search model."""
import json
from datetime import date

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver

from saari.answering import graph
from saari.answering.model import busy
from saari.answering.prompts import REFUSAL
from saari.answering.rewrite import reason, safe

SOURCES = [{'n': 1, 'unit': 'a', 'cite': 'مادة 42', 'doc': 'x', 'pages': [2], 'authority': 'law', 'facts': [],
            'sentences': ['تفرض ضريبة بسعر ٢,٥٪ على إجمالى قيمة التصرف']}]
GOOD = {'action': 'answer', 'answer': 'حوالي {calc1} جنيه [1.1].', 'calculations': [{'expression': '3000000 * 2.5 / 100'}], 'missing': ''}
BAD = {**GOOD, 'answer': 'حوالي {calc1} جنيه [9.1].'}
FORMAL = 'ما الضريبة على بيع عقار بمبلغ 3 مليون جنيه؟'


class FakeModel:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def with_structured_output(self, form, include_raw):
        def reply(text):
            self.prompts.append(text)
            said = self.replies.pop(0)
            if isinstance(said, Exception):
                raise said
            return {'raw': AIMessage(json.dumps(said, ensure_ascii=False)), 'parsed': form(**said) if said else None}
        return RunnableLambda(reply)


@pytest.fixture(autouse=True)
def searched(monkeypatch):
    asked = []
    monkeypatch.setattr(graph, 'search', lambda queries, as_of: asked.append(queries) or ['a'])
    monkeypatch.setattr(graph, 'sources', lambda units, as_of: SOURCES)
    return asked


def test_formal_question_goes_straight_to_the_search(searched):
    model = FakeModel(GOOD)
    out = graph.build(model).invoke({'question': FORMAL})
    assert out['result']['answer'] == 'حوالي 75,000 جنيه [1].' and searched == [[FORMAL]] and len(model.prompts) == 1


def test_rejected_reply_goes_back_once_with_the_reason():
    model = FakeModel(BAD, GOOD)
    out = graph.build(model).invoke({'question': FORMAL})
    assert out['result']['action'] == 'answer' and 'sentence 9.1 was not given' in model.prompts[1]


@pytest.mark.parametrize('second', [BAD, None])
def test_second_failure_is_a_refusal(second):
    out = graph.build(FakeModel(BAD, second)).invoke({'question': FORMAL})
    assert out['result']['answer'] == REFUSAL['ar'] and len(out['failures']) == 2


def test_thread_remembers_the_question_before(searched):
    rewritten = {'queries': ['موعد سداد الضريبة على التصرفات العقارية']}
    model = FakeModel(GOOD, rewritten, GOOD)
    chat, thread = graph.build(model, InMemorySaver()), {'configurable': {'thread_id': '1'}}
    chat.invoke({'question': FORMAL}, thread)
    out = chat.invoke({'question': 'طب أدفعها إمتى؟'}, thread)
    assert FORMAL in model.prompts[1] and searched[1] == rewritten['queries'] and len(out['history']) == 2
    other = chat.get_state({'configurable': {'thread_id': '2'}})
    assert not other.values, 'another user sees nothing of this thread'


def test_open_thread_does_not_keep_an_old_date(monkeypatch):
    chat, thread = graph.build(FakeModel(GOOD, GOOD), InMemorySaver()), {'configurable': {'thread_id': '1'}}
    monkeypatch.setattr(graph, 'reason', lambda *_: '')
    assert chat.invoke({'question': FORMAL, 'as_of': '2025-06-01'}, thread)['day'] == '2025-06-01'
    assert chat.invoke({'question': FORMAL}, thread)['day'] == date.today().isoformat()


def test_wrong_key_is_not_tried_again():
    class Error(Exception):
        def __init__(self, code):
            self.code = code
    assert busy(Error(503)) and busy(Error(429)) and not busy(Error(400)) and not busy(ValueError())


def test_only_everyday_words_and_follow_ups_are_rewritten():
    assert not reason(FORMAL) and not reason('What is the VAT rate?')
    assert reason('عايز أبيع أرض') == 'everyday' and reason('What about VAT?', 'before') == 'follow-up'


def test_query_with_a_new_number_is_not_used():
    question = 'عايز أبيع أرض بـ 2 مليون'
    assert safe(['ضريبة التصرف في الأراضي'], question) == ['ضريبة التصرف في الأراضي']
    assert safe(['ضريبة أرض قيمتها 5 مليون'], question) == [question] and safe([], question) == [question]
