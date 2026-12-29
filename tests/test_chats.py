"""Chats in a database that lives only in memory, and one whole turn of the service."""
import httpx
import pytest
from langchain_core.runnables import RunnableLambda

from saari import service
from saari.chats import Chats, NotFound, mask


class Writer:
    """A model that writes this summary, or fails."""
    def __init__(self, summary):
        self.summary, self.prompts = summary, []

    def with_structured_output(self, form, include_raw):
        def reply(prompt):
            self.prompts.append(prompt)
            if isinstance(self.summary, Exception):
                raise self.summary
            return {'parsed': form(summary=self.summary)}
        return RunnableLambda(reply)


def result(action='answer', answer='رد'):
    return {'action': action, 'answer': answer, 'missing': '', 'calculations': [], 'citations': []}


@pytest.fixture
def chats(engine):
    return Chats(engine)


def test_nobody_reaches_the_session_of_another_user(chats):
    session = chats.start('mona')
    message = chats.add('mona', session, 'سؤال', result('decline'))
    for reach in (lambda: chats.messages('ali', session), lambda: chats.history('ali', session), lambda: chats.delete('ali', session),
                  lambda: chats.add('ali', session, 'x', result()), lambda: chats.hand_off('ali', message)):
        with pytest.raises(NotFound):
            reach()
    assert not chats.sessions('ali') and len(chats.messages('mona', session)) == 1


def test_history_keeps_sessions_apart_and_skips_small_talk(chats):
    one, two = chats.start('mona'), chats.start('mona')
    for question, action in (('أ', 'answer'), ('سلام', 'small_talk'), ('ب', 'decline'), ('ج', 'unavailable'), ('د', 'answer'), ('هـ', 'answer')):
        chats.add('mona', one, question, result(action))
    assert [t['question'] for t in chats.history('mona', one)] == ['ب', 'د', 'هـ'] and not chats.history('mona', two)
    assert len(chats.messages('mona', one)) == 6 and {s['title'] for s in chats.sessions('mona')} == {'أ', ''}


def test_customer_service_answers_once_and_the_user_sees_it(chats):
    session = chats.start('mona')
    message = chats.add('mona', session, 'سؤال صعب', result('decline'))
    ticket = chats.hand_off('mona', message)
    assert chats.hand_off('mona', message) == ticket and [h['question'] for h in chats.open_handoffs()] == ['سؤال صعب']
    chats.answer_handoff(ticket, 'رد الموظف')
    assert chats.messages('mona', session)[0]['support_answer'] == 'رد الموظف' and not chats.open_handoffs()
    with pytest.raises(NotFound):
        chats.answer_handoff(ticket, 'رد تاني')


def talked(chats):
    session = chats.start('mona')
    chats.add('mona', session, 'سلام عليكم', result('small_talk', 'أهلًا'))
    chats.add('mona', session, 'بعت شقة بـ 3 مليون، ضريبتها كام؟', result('answer', 'حوالي 75,000 جنيه'))
    return session, chats.add('mona', session, 'طب ينفع أقسطها؟', result('decline', 'غير مذكور'))


def test_the_employee_gets_a_summary_of_the_chat_up_to_the_question(chats):
    model = Writer('باع المستخدم شقة بـ 3 مليون، ويسأل عن التقسيط.')
    saari, (session, message) = service.Assistant(chats, graph=object(), model=model), talked(chats)
    chats.add('mona', session, 'سؤال بعدها', result())
    with pytest.raises(NotFound):
        saari.hand_off('ali', message)
    assert not model.prompts, 'another user does not cost a call'
    sent = saari.hand_off('mona', message)
    assert saari.hand_off('mona', message) == sent and len(model.prompts) == 1 and 'سؤال بعدها' not in model.prompts[0]
    assert chats.open_handoffs()[0]['summary'] == sent['summary'] == model.summary


@pytest.mark.parametrize('bad', [httpx.ConnectError('down'), 'باع شقة بـ 5 مليون', ''])
def test_without_a_good_summary_the_questions_are_listed(chats, bad):
    session, message = talked(chats)
    text = service.Assistant(chats, graph=object(), model=Writer(bad)).hand_off('mona', message)['summary']
    assert text == '- بعت شقة بـ 3 مليون، ضريبتها كام؟ (أُجيب عنه)\n- طب ينفع أقسطها؟ (لم يُجب عنه)'


def test_only_an_answer_has_the_notice(chats, monkeypatch):
    replies = iter([result(), result('partial'), result('clarify'), result('decline')])
    monkeypatch.setattr(service, 'ask', lambda *a: next(replies))
    saari, session = service.Assistant(chats, graph=object(), model=object()), chats.start('mona')
    notices = [saari.reply('mona', session, q)['notice'] for q in ('ضريبة؟', 'Tax?', 'ضريبة؟', 'ضريبة؟')]
    assert 'استرشادية' in notices[0] and 'not a binding' in notices[1] and notices[2:] == ['', '']


def test_delete_removes_the_messages_and_the_ticket(chats):
    session = chats.start('mona')
    chats.hand_off('mona', chats.add('mona', session, 'سؤال', result('decline')))
    chats.delete('mona', session)
    assert not chats.sessions('mona') and not chats.open_handoffs()


@pytest.mark.parametrize('private', ['29805211234567', '٢٩٨٠٥٢١١٢٣٤٥٦٧', '01012345678', '+201012345678', '4111 1111 1111 1111', '123-456-789', 'a.b@mail.com'])
def test_private_numbers_are_hidden(private):
    assert mask(f'رقمي {private} وعايز أسأل') == 'رقمي [***] وعايز أسأل'


def test_amounts_and_law_numbers_are_not_hidden():
    for text in ('بعت بـ 3000000 جنيه', 'قانون 206/2020', '12,500,000', 'سنة 2025-2026'):
        assert mask(text) == text


def test_service_saves_the_turn_masks_it_and_offers_support(chats, monkeypatch):
    seen = []
    monkeypatch.setattr(service, 'ask', lambda graph, question, history, as_of, config, egyptian, profile: seen.append((question, history)) or result('decline'))
    saari, session = service.Assistant(chats, graph=object(), model=object()), chats.start('mona')
    first = saari.reply('mona', session, 'رقمي 01012345678 عليا ضريبة؟')
    saari.reply('mona', session, 'طب إمتى؟')
    assert first['offer_support'] and '0101' not in str(seen) and '0101' not in str(chats.messages('mona', session))
    assert seen[1][1][0]['question'] == 'رقمي [***] عليا ضريبة؟'
