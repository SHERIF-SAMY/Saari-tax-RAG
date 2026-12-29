"""The one admin and the accounts of the employees, through the API."""
import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from saari.text import now
from saari.users import NameTaken, Users, users
from test_api import api, ask, employee, enter, join  # noqa: F401  api is a fixture

BOSS = 'a long admin password'


@pytest.fixture
def boss(api):  # noqa: F811
    Users(api.engine).set_admin('Boss', BOSS)
    return enter(api, 'boss', BOSS)


def people(api, boss):  # noqa: F811
    return {p['name']: p for p in api.get('/admin/team', headers=boss).json()['employees']}


def test_there_is_one_admin_and_only_the_command_makes_it(api, boss):  # noqa: F811
    accounts = Users(api.engine)
    with pytest.raises(NameTaken, match='boss'):
        accounts.set_admin('second', BOSS)
    with pytest.raises(IntegrityError), api.engine.begin() as db:  # the database itself says no
        db.execute(insert(users).values(id='x', name='x', password='', role='admin', created_at=now()))
    accounts.set_admin('boss', 'another long password')
    assert api.get('/admin/team', headers=boss).status_code == 401, 'the old login has ended'
    assert not enter(api, 'boss', BOSS) and enter(api, 'boss', 'another long password')
    join(api, 'mona')
    assert api.post('/auth/register', json={'name': 'eve', 'password': 'long enough', 'role': 'admin'}).status_code == 201
    assert api.get('/me', headers=enter(api, 'eve', 'long enough')).json()['role'] == 'user'


def test_a_user_cannot_become_the_admin_by_name(api):  # noqa: F811
    join(api, 'mona')
    with pytest.raises(NameTaken):
        Users(api.engine).set_admin('mona', BOSS)


def test_only_the_admin_manages_the_team(api, boss):  # noqa: F811
    for who in (join(api, 'mona'), employee(api, 'sara')):
        assert api.get('/admin/team', headers=who).status_code == 403
        assert api.post('/admin/team', json={'name': 'friend'}, headers=who).status_code == 403
        assert api.put('/admin/team/x', json={'active': False}, headers=who).status_code == 403
        assert api.post('/admin/team/x/password', headers=who).status_code == 403
    assert api.get('/support/desk', headers=boss).status_code == 403, 'the admin is not an employee'


def test_the_password_of_the_admin_opens_nothing_but_the_change(api, boss):  # noqa: F811
    first = api.post('/admin/team', json={'name': 'Sara'}, headers=boss).json()
    assert first['name'] == 'sara' and people(api, boss)['sara']['state'] == 'new'
    assert api.post('/admin/team', json={'name': 'sara'}, headers=boss).status_code == 409
    sara, elsewhere = (enter(api, 'sara', first['password']) for _ in range(2))
    assert api.get('/me', headers=sara).json()['temporary']
    assert [api.get(p, headers=sara).status_code for p in ('/support/desk', '/sessions', '/profile')] == [403] * 3
    change = lambda old, new: api.post('/me/password', json={'password': old, 'new': new}, headers=sara).status_code
    assert (change('not this one', 'my own password'), change(first['password'], first['password']), change(first['password'], 'short')) == (403, 409, 422)
    assert change(first['password'], 'my own password') == 204
    assert api.get('/support/desk', headers=sara).status_code == 200 and api.get('/me', headers=elsewhere).status_code == 401
    assert not enter(api, 'sara', first['password']) and enter(api, 'sara', 'my own password')


def test_a_stopped_employee_is_out_and_the_questions_go_to_a_colleague(api, boss, monkeypatch):  # noqa: F811
    monkeypatch.setattr('saari.service.summarize', lambda model, turns: 'ملخص')
    mona, sara, omar = join(api, 'mona'), employee(api, 'sara'), employee(api, 'omar')
    api.put('/support/desk', json={'available': True}, headers=sara)
    session, tickets = None, []
    for n in (1, 2):
        session, reply = ask(api, mona, 'ضريبة مرتبي؟', session)
        tickets.append(api.post(f"/messages/{reply.json()['message']}/handoff", headers=mona).json()['ticket'])
    for t in tickets:
        api.post(f'/support/tickets/{t}/open', headers=sara)
    api.post(f'/support/tickets/{tickets[0]}/answer', json={'answer': 'رد سارة'}, headers=sara)
    api.put('/support/desk', json={'available': True}, headers=omar)
    team = api.get('/admin/team', headers=boss).json()
    sara_now = next(p for p in team['employees'] if p['name'] == 'sara')
    assert (sara_now['state'], sara_now['open'], sara_now['answered'], sara_now['waited']) == ('available', 1, 1, 0) and team['next'] == 'omar'
    url = f"/admin/team/{sara_now['id']}"
    assert api.put(url, json={'active': False}, headers=boss).status_code == 204
    assert api.get('/support/desk', headers=sara).status_code == 401 and not enter(api, 'sara', 'my own password')
    assert [t['id'] for t in api.get('/support/desk', headers=omar).json()['tickets']] == tickets[1:]
    assert api.get(f'/sessions/{session}', headers=mona).json()[0]['support_answer'] == 'رد سارة'
    assert people(api, boss)['sara']['state'] == 'stopped' and people(api, boss)['sara']['answered'] == 1
    assert api.put(url, json={'active': True}, headers=boss).status_code == 204 and enter(api, 'sara', 'my own password')


def test_a_new_password_ends_the_old_logins_and_every_step_is_logged(api, boss):  # noqa: F811
    sara = employee(api, 'sara')
    who = people(api, boss)['sara']['id']
    first = api.post(f'/admin/team/{who}/password', headers=boss).json()['password']
    assert api.get('/me', headers=sara).status_code == 401 and not enter(api, 'sara', 'my own password')
    assert api.get('/me', headers=enter(api, 'sara', first)).json()['temporary']
    api.put(f'/admin/team/{who}', json={'active': False}, headers=boss)
    log = api.get('/admin/team', headers=boss).json()['log']
    assert [(s['action'], s['target']) for s in log] == [('stop', 'sara'), ('password', 'sara'), ('add', 'sara')]
    assert first not in str(log)


def test_the_admin_can_only_touch_employees(api, boss):  # noqa: F811
    mona = join(api, 'mona')
    for other in (api.get('/me', headers=mona).json()['id'], api.get('/me', headers=boss).json()['id'], 'nobody'):
        assert api.put(f'/admin/team/{other}', json={'active': False}, headers=boss).status_code == 404
        assert api.post(f'/admin/team/{other}/password', headers=boss).status_code == 404
    assert api.get('/me', headers=mona).status_code == 200


def test_staff_accounts_are_not_deleted_from_inside(api, boss):  # noqa: F811
    for who, password in ((boss, BOSS), (employee(api, 'sara'), 'my own password')):
        assert api.post('/me/delete', json={'password': password}, headers=who).status_code == 409
        assert api.get('/me', headers=who).status_code == 200
