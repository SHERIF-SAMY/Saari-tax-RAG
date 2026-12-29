"""The whole flow with a model that says what the test wants: no network and no search model."""
import json
from datetime import date

import pytest
from google.genai.errors import ServerError
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from saari.answering import graph
from saari.answering.model import busy
from saari.answering.prompts import GREETING, REFUSAL, UNAVAILABLE
from saari.answering.rewrite import maybe_small_talk, reason, safe
from saari.config import settings

SOURCES = [{'n': 1, 'unit': 'a', 'cite': 'مادة 42', 'doc': 'x', 'pages': [2], 'authority': 'law', 'facts': [],
            'sentences': ['تفرض ضريبة بسعر ٢,٥٪ على إجمالى قيمة التصرف']}]
GOOD = {'action': 'answer', 'answer': 'حوالي {calc1} جنيه [1.1].', 'calculations': [{'expression': '3000000 * 2.5 / 100'}], 'missing': '',
        'suggestions': ['متى يُسدد المبلغ؟']}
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
    monkeypatch.setattr(graph, 'corpus', lambda: None)
    monkeypatch.setattr(graph, 'search', lambda queries, as_of, laws: asked.append(queries) or ['a'])
    monkeypatch.setattr(graph, 'sources', lambda units, as_of, laws: SOURCES)
    return asked


def test_formal_question_goes_straight_to_the_search(searched):
    model = FakeModel(GOOD)
    out = graph.build(model).invoke({'question': FORMAL})
    assert out['result']['answer'] == 'حوالي 75,000 جنيه [1].' and searched == [[FORMAL]] and len(model.prompts) == 1


def test_formal_arabic_is_the_default_and_egyptian_is_a_choice():
    model = FakeModel(GOOD, GOOD)
    saari = graph.build(model)
    graph.ask(saari, 'بعت شقة بـ 3 مليون جنيه، ضريبتها؟')
    graph.ask(saari, FORMAL, egyptian=True)
    assert 'فصحى' in model.prompts[0] and 'Egyptian Arabic, and keep' in model.prompts[1] and 'فصحى' not in model.prompts[1]


def test_rejected_reply_goes_back_once_with_the_reason():
    model = FakeModel(BAD, GOOD)
    out = graph.build(model).invoke({'question': FORMAL})
    assert out['result']['action'] == 'answer' and 'sentence 9.1 was not given' in model.prompts[1]


@pytest.mark.parametrize('second', [BAD, None])
def test_second_failure_is_a_refusal(second):
    out = graph.build(FakeModel(BAD, second)).invoke({'question': FORMAL})
    assert out['result']['answer'] == REFUSAL['ar'] and len(out['failures']) == 2


def turns(*questions):
    return [{'question': q, 'answer': 'رد'} for q in questions]


def test_follow_up_uses_the_question_before(searched):
    rewritten = {'queries': ['موعد سداد الضريبة على التصرفات العقارية']}
    model = FakeModel(rewritten, GOOD)
    graph.build(model).invoke({'question': 'طب أدفعها إمتى؟', 'history': turns(FORMAL)})
    assert FORMAL in model.prompts[0] and searched == [rewritten['queries']]


def test_third_turn_still_knows_the_subject():
    model = FakeModel({'queries': ['مكان سداد الضريبة على التصرفات العقارية']}, GOOD)
    graph.build(model).invoke({'question': 'وأدفعها فين؟', 'history': turns(FORMAL, 'طب أدفعها إمتى؟')})
    assert all(FORMAL in p for p in model.prompts)


def test_the_date_is_today_when_it_is_not_given():
    assert graph.begin({'question': FORMAL})['as_of'] == date.today().isoformat()
    assert graph.begin({'question': FORMAL, 'as_of': '2025-06-01'})['as_of'] == '2025-06-01'


def talk(kind, reply=''):
    return {'kind': kind, 'reply': reply}


def test_greeting_is_answered_by_the_model_without_a_search(searched):
    out = graph.ask(graph.build(FakeModel(talk('small_talk', 'صباح الفل! أساعدك في إيه؟'))), 'صباح الفل')
    assert out['action'] == 'small_talk' and out['answer'] == 'صباح الفل! أساعدك في إيه؟' and not searched


def test_short_tax_question_goes_on_to_the_search(searched):
    out = graph.ask(graph.build(FakeModel(talk('tax'), {'queries': ['مكان السداد']}, GOOD)), 'طب وفين؟', turns(FORMAL))
    assert out['action'] == 'answer' and searched == [['مكان السداد']]


def test_small_talk_reply_with_a_number_is_not_shown():
    out = graph.ask(graph.build(FakeModel(talk('small_talk', 'أهلًا! الضريبة 14% على كل حاجة'))), 'سلام عليكم')
    assert out['answer'] == GREETING['ar']


@pytest.mark.parametrize('text, maybe', [('السلام عليكم ورحمة الله', True), ('Hello!', True), ('ألف شكر', True), ('??', True), ('انت مين؟', True),
                                         ('سلام عليكم، عندي محل وعايز أعرف عليا إيه بالظبط', False), ('ضريبة الدمغة كام؟', False),
                                         ('ببيع بـ 700 ألف', False), (FORMAL, False)])
def test_only_short_messages_without_tax_words_reach_the_gate(text, maybe):
    assert maybe_small_talk(text) == maybe


def down():
    error = RuntimeError('wrapped by LangChain')
    error.__cause__ = ServerError(503, {'error': {'message': 'busy', 'status': 'UNAVAILABLE'}})
    return error


def test_model_down_gives_a_fixed_reply(monkeypatch):
    monkeypatch.setattr(settings, 'attempts', 1)
    chat = graph.build(FakeModel(down(), GOOD, down()))
    assert graph.ask(chat, FORMAL)['answer'] == UNAVAILABLE['ar']
    assert graph.ask(chat, FORMAL)['action'] == 'answer'
    assert graph.ask(chat, 'سلام عليكم')['answer'] == GREETING['ar']


def test_a_bug_is_not_hidden_as_a_busy_model():
    with pytest.raises(ZeroDivisionError):
        graph.ask(graph.build(FakeModel(ZeroDivisionError())), FORMAL)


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


def test_a_profile_is_given_to_the_model_and_its_numbers_may_be_used():
    reply = {**GOOD, 'answer': 'حوالي {calc1} جنيه [1.1].', 'calculations': [{'expression': '800000 * 2.5 / 100'}]}
    model = FakeModel(reply)
    out = graph.ask(graph.build(model), 'ما الضريبة المستحقة على المشروع الحالي وكيف تحسب؟', profile='- Sales in a year: 800000 EGP')
    assert '20,000' in out['answer'] and '800000 EGP' in model.prompts[0]
    without = FakeModel(reply, reply)
    out = graph.ask(graph.build(without), 'ما الضريبة المستحقة على المشروع الحالي وكيف تحسب؟')
    assert out['action'] == 'decline' and 'profile' not in without.prompts[0]


def test_the_search_learns_the_size_of_the_business_from_the_profile(searched):
    sales = '- Sales in a year: 800000 EGP'
    assert reason('ما الضريبة المستحقة على نشاطي؟', '', sales) == 'own business' and not reason('ما الضريبة المستحقة على نشاطي؟')
    query = 'ما ضريبة مشروع حجم أعماله السنوي 800,000 جنيه؟'
    assert safe([query], 'هدفع كام؟', '', sales) == [query] and safe([query], 'هدفع كام؟') == ['هدفع كام؟']
    model = FakeModel({'queries': [query]}, GOOD)
    graph.build(model).invoke({'question': 'ما الضريبة المستحقة على نشاطي التجاري عن بيع بمبلغ 3 مليون جنيه؟', 'profile': sales})
    assert searched == [[query]] and '800000 EGP' in model.prompts[0]
