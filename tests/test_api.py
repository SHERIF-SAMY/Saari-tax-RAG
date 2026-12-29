"""The API without models or network: the graph is a stand-in that repeats what it was given."""
import pytest
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from sqlalchemy import update

from saari import tracing
from saari.answering.prompts import NOTICE
from saari.api import create_app
from saari.chats import Chats
from saari.config import settings
from saari.service import Assistant
from saari.text import now
from saari.users import Users, tokens, users

SOURCE = {'n': 1, 'cite': 'قانون 6/2025، مادة 1', 'pages': [2], 'quotes': ['نص'], 'unit': 'law-6-2025#1',
          'effective': '2025-03-01', 'issued': '2025-02-12', 'deadlines': []}


class Graph:
    def __init__(self):
        self.seen = []

    def invoke(self, state, config=None):
        self.seen.append(state)
        action = 'decline' if 'مرتب' in state['question'] else 'answer'
        return {'result': {'action': action, 'answer': 'رد', 'missing': '', 'calculations': [{'secret': 1}], 'citations': [SOURCE],
                           'suggestions': ['متى؟'] if action == 'answer' else []}}


@pytest.fixture
def api(engine, monkeypatch):
    monkeypatch.setattr(settings, 'accounts_per_hour', 6)
    assistant = Assistant(Chats(engine), Graph(), RunnableLambda(lambda prompt: None))
    with TestClient(create_app(assistant)) as client:
        client.engine, client.graph = engine, assistant.graph
        yield client


def join(api, name, password='long enough'):
    reply = api.post('/auth/register', json={'name': name, 'password': password})
    assert reply.status_code == 201
    return {'Authorization': f"Bearer {reply.json()['token']}"}


def ask(api, me, question, session=None):
    session = session or api.post('/sessions', headers=me).json()['id']
    return session, api.post(f'/sessions/{session}/messages', json={'question': question}, headers=me)


def test_nothing_but_health_and_entry_works_without_a_login(api):
    assert api.get('/health').status_code == 200
    open_paths = {'/health', '/auth/register', '/auth/login'}
    for path, methods in api.get('/openapi.json').json()['paths'].items():
        for method in methods:
            if path not in open_paths:
                url = path.replace('{session}', 'x').replace('{message}', '1').replace('{ticket}', '1')
                for headers in ({}, {'Authorization': 'Bearer wrong'}):
                    reply = api.request(method, url, headers=headers, json={'question': 'x', 'answer': 'x'})
                    assert reply.status_code == 401, (method, path)


def test_login_logout_and_expiry(api):
    me = join(api, 'Mona')
    assert api.get('/me', headers=me).json()['name'] == 'mona'
    assert api.post('/auth/register', json={'name': 'MONA', 'password': 'another one'}).status_code == 409
    wrong = [api.post('/auth/login', json={'name': n, 'password': 'not the one'}) for n in ('mona', 'nobody')]
    assert [r.status_code for r in wrong] == [401, 401] and wrong[0].json() == wrong[1].json()
    again = {'Authorization': f"Bearer {api.post('/auth/login', json={'name': 'mona', 'password': 'long enough'}).json()['token']}"}
    assert api.post('/auth/logout', headers=me).status_code == 204
    assert api.get('/me', headers=me).status_code == 401 and api.get('/me', headers=again).status_code == 200
    with api.engine.begin() as db:
        db.execute(update(tokens).values(expires_at=now()))
    assert api.get('/me', headers=again).status_code == 401


def test_database_keeps_no_password_and_no_token(api):
    token = join(api, 'mona')['Authorization'].split()[1]
    with api.engine.connect() as db:
        kept = str([*db.execute(users.select()), *db.execute(tokens.select())])
    assert token not in kept and 'long enough' not in kept


@pytest.mark.parametrize('account', [{'name': 'ab', 'password': 'long enough'}, {'name': 'a@b.com', 'password': 'long enough'},
                                     {'name': 'mona', 'password': 'short'}, {'name': 'mona', 'password': 'كلمة' * 10}])
def test_bad_accounts_are_refused(api, account):
    assert api.post('/auth/register', json=account).status_code == 422


def test_a_question_is_answered_saved_and_remembered(api):
    me = join(api, 'mona')
    session, reply = ask(api, me, 'رقمي 01012345678 وعندي محل')
    assert reply.json() == {'message': 1, 'action': 'answer', 'answer': 'رد', 'missing': '', 'offer_support': False,
                            'suggestions': ['متى؟'], 'notice': NOTICE['ar'], 'citations': [{k: v for k, v in SOURCE.items() if k != 'unit'}]}
    ask(api, me, 'طب إمتى؟', session)
    assert api.graph.seen[1]['history'] == [{'question': 'رقمي [***] وعندي محل', 'answer': 'رد'}]
    saved = api.get(f'/sessions/{session}', headers=me).json()
    assert [m['question'] for m in saved] == ['رقمي [***] وعندي محل', 'طب إمتى؟'] and saved[0]['created_at'].endswith('Z')
    assert api.delete(f'/sessions/{session}', headers=me).status_code == 204 and api.get('/sessions', headers=me).json() == []


@pytest.mark.parametrize('question', ['', '   ', 'x' * 2001, 'ضريبة\x00'])
def test_bad_questions_never_reach_the_model(api, question):
    assert ask(api, join(api, 'mona'), question)[1].status_code == 422 and not api.graph.seen


def test_another_user_finds_nothing(api):
    mona, ali = join(api, 'mona'), join(api, 'ali')
    session, _ = ask(api, mona, 'ضريبة مرتبي؟')
    replies = [ask(api, ali, 'x', session)[1], api.get(f'/sessions/{session}', headers=ali), api.delete(f'/sessions/{session}', headers=ali),
               api.post('/messages/1/handoff', headers=ali), api.get('/sessions/unknown', headers=ali)]
    assert [r.status_code for r in replies] == [404] * 5 and len({r.text for r in replies}) == 1 and len(api.graph.seen) == 1


def test_only_customer_service_sees_tickets(api, monkeypatch):
    mona, desk = join(api, 'mona'), join(api, 'desk')
    session, reply = ask(api, mona, 'ضريبة مرتبي؟')
    assert reply.json()['offer_support']
    monkeypatch.setattr('saari.service.summarize', lambda model, turns: 'ملخص')
    sent = api.post('/messages/1/handoff', headers=mona).json()
    ticket = sent['ticket']
    answer = lambda who: api.post(f'/support/tickets/{ticket}/answer', json={'answer': 'رد الموظف'}, headers=who).status_code
    assert api.get('/support/desk', headers=desk).status_code == 403 and answer(mona) == 403
    assert Users(api.engine).set_role('Desk', 'support')  # the same token works at once
    away = api.get('/support/desk', headers=desk).json()
    assert (away['available'], away['waiting'], away['tickets']) == (False, 1, []) and answer(desk) == 404
    mine = api.put('/support/desk', json={'available': True}, headers=desk).json()
    assert mine['waiting'] == 0 and mine['tickets'] == [{'id': ticket, 'question': 'ضريبة مرتبي؟', 'summary': sent['summary'], 'action': 'decline',
                                                        'reply': 'رد', 'waited': 0, 'opened': False}]
    assert api.post(f'/support/tickets/{ticket}/open', headers=desk).status_code == 204
    assert api.post(f'/support/tickets/{ticket}/pass', headers=desk).status_code == 409, 'nobody else is there'
    assert answer(desk) == 204 and answer(desk) == 404
    assert api.get(f'/sessions/{session}', headers=mona).json()[0]['support_answer'] == 'رد الموظف'
    assert [a['answer'] for a in api.get('/support/answered', headers=desk).json()] == ['رد الموظف']


def test_an_employee_who_deletes_the_account_gives_the_questions_back(api, monkeypatch):
    monkeypatch.setattr('saari.service.summarize', lambda model, turns: 'ملخص')
    mona, desk, other = join(api, 'mona'), join(api, 'desk'), join(api, 'other')
    for name, who in (('desk', desk), ('other', other)):
        Users(api.engine).set_role(name, 'support')
    api.put('/support/desk', json={'available': True}, headers=desk)
    ask(api, mona, 'ضريبة مرتبي؟')
    ticket = api.post('/messages/1/handoff', headers=mona).json()['ticket']
    assert api.post('/me/delete', json={'password': 'long enough'}, headers=desk).status_code == 204
    assert [t['id'] for t in api.put('/support/desk', json={'available': True}, headers=other).json()['tickets']] == [ticket]


def test_limits(api):
    mona, ali = join(api, 'mona'), join(api, 'ali')
    session, _ = ask(api, mona, 'x')
    codes = [ask(api, mona, 'x', session)[1].status_code for _ in range(settings.questions_per_minute)]
    assert codes == [200] * (settings.questions_per_minute - 1) + [429] and ask(api, ali, 'x')[1].status_code == 200
    tries = [api.post('/auth/login', json={'name': 'mona', 'password': 'not the one'}) for _ in range(settings.logins_per_quarter + 1)]
    assert tries[-1].status_code == 429 and int(tries[-1].headers['Retry-After']) > 0 and tries[-2].status_code == 401


def test_traces_hide_private_numbers_at_any_depth():
    assert tracing.hide(data={'a': ['رقمي 01012345678', ({'b': 'x@y.com'}, 5)]}) == {'a': ['رقمي [***]', [{'b': '[***]'}, 5]]}


PROFILE = {'use': True, 'kind': 'person', 'activity': 'بقالة', 'sales': 800000, 'simplified': True, 'vat': False, 'office': 'مأمورية طنطا',
           'card_until': '2027-03-15', 'register_until': None, 'papers': ['card']}


def test_only_the_business_part_of_a_profile_reaches_the_model_and_only_while_it_is_on(api):
    me = join(api, 'sara')
    assert api.get('/profile', headers=me).json()['sales'] is None
    assert api.put('/profile', json=PROFILE, headers=me).status_code == 204
    assert api.get('/profile', headers=me).json() == PROFILE
    ask(api, me, 'كم أدفع؟')
    seen = api.graph.seen[-1]['profile']
    assert '800000' in seen and 'بقالة' in seen and 'طنطا' not in seen and '2027' not in seen
    api.put('/profile', json={**PROFILE, 'simplified': None}, headers=me)
    ask(api, me, 'كم أدفع؟')
    assert 'did not say' in api.graph.seen[-1]['profile']
    api.put('/profile', json={**PROFILE, 'use': False}, headers=me)
    ask(api, me, 'كم أدفع؟')
    assert api.graph.seen[-1]['profile'] == ''
    assert api.get('/profile', headers=join(api, 'omar')).json()['activity'] is None


def test_a_profile_is_checked_and_private_numbers_in_it_are_hidden(api):
    me = join(api, 'sara')
    for bad in ({'sales': -1}, {'kind': 'x'}, {'papers': ['x']}, {'activity': ' '}, {'card_until': 'soon'}):
        assert api.put('/profile', json=bad, headers=me).status_code == 422, bad
    api.put('/profile', json={'activity': 'محل 01012345678'}, headers=me)
    assert api.get('/profile', headers=me).json()['activity'] == 'محل [***]'


def test_feedback_can_be_given_changed_and_taken_back_by_the_owner_only(api):
    me, other = join(api, 'sara'), join(api, 'omar')
    session, reply = ask(api, me, 'كم أدفع؟')
    url = f"/messages/{reply.json()['message']}/feedback"
    for good in (True, False, None):
        assert api.put(url, json={'good': good}, headers=me).status_code == 204
        assert api.get(f'/sessions/{session}', headers=me).json()[0]['good'] is good
    assert api.put(url, json={'good': True}, headers=other).status_code == 404
    assert api.put('/messages/999/feedback', json={'good': True}, headers=me).status_code == 404
    api.put(url, json={'good': True}, headers=me)
    assert api.delete(f'/sessions/{session}', headers=me).status_code == 204


def test_deleting_an_account_removes_everything_of_this_user_and_nothing_else(api, monkeypatch):
    monkeypatch.setattr('saari.service.summarize', lambda model, turns: 'ملخص')
    me, other = join(api, 'sara'), join(api, 'omar')
    for user in (me, other):
        _, reply = ask(api, user, 'ما ضريبة المرتب؟')
        message = reply.json()['message']
        api.put(f'/messages/{message}/feedback', json={'good': False}, headers=user)
        api.post(f'/messages/{message}/handoff', headers=user)
        api.put('/profile', json=PROFILE, headers=user)
    assert api.post('/me/delete', json={'password': 'not this one'}, headers=me).status_code == 403
    assert api.get('/me', headers=me).status_code == 200
    assert api.post('/me/delete', json={'password': 'long enough'}, headers=me).status_code == 204
    assert api.get('/me', headers=me).status_code == 401
    with api.engine.connect() as db:
        for name in ('users', 'tokens', 'sessions', 'messages', 'feedback', 'handoffs', 'profiles'):
            assert db.exec_driver_sql(f'SELECT count(*) FROM {name}').scalar() == 1, name
    assert api.get('/profile', headers=other).json()['sales'] == 800000
