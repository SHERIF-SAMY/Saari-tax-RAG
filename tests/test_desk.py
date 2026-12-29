"""Who gets which question. The clock is moved by hand, and the last test really asks at the same moment."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import insert, select

from saari import desk as module
from saari.chats import Chats, NotFound, assignments
from saari.config import settings
from saari.database import connect, tables
from saari.desk import Desk
from saari.text import now
from saari.users import users


@pytest.fixture
def clock(monkeypatch):
    late = {'minutes': 0}
    monkeypatch.setattr(module, 'now', lambda: now() + timedelta(minutes=late['minutes']))
    return late


def people(engine, *names, role='support'):
    with engine.begin() as db:
        db.execute(insert(users), [{'id': n, 'name': n, 'password': '', 'role': role, 'created_at': now()} for n in names])


def question(chats, desk, text='سؤال'):
    message = chats.add('mona', chats.start('mona'), text, {'answer': 'لا أعرف', 'action': 'decline', 'citations': []})
    ticket = chats.hand_off('mona', message)
    desk.deal()
    return ticket


def held(engine):
    with engine.connect() as db:
        return {t: u for t, u in db.execute(select(assignments.c.handoff_id, assignments.c.user_id))}


def ids(view):
    return [t['id'] for t in view['tickets']]


def test_the_free_employee_with_the_fewest_questions_gets_the_next_one(engine, clock):
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara', 'omar', 'rest')
    people(engine, 'user', role='user')
    first = question(chats, desk)
    assert not held(engine) and desk.view('sara')['waiting'] == 1, 'nobody said that they are available'
    assert ids(desk.view('sara', True)) == [first]
    desk.view('omar', True), desk.view('rest', False), desk.view('user', True)
    second = question(chats, desk)
    assert held(engine)[second] == 'omar'
    clock['minutes'] = 1
    third = question(chats, desk)
    assert held(engine)[third] == 'sara', 'both have one, and sara has waited longer'
    assert set(held(engine).values()) == {'sara', 'omar'}


def test_nobody_goes_over_the_limit_and_an_answer_brings_the_next_question(engine, clock):
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara')
    desk.view('sara', True)
    tickets = [question(chats, desk) for _ in range(settings.desk_limit + 2)]
    view = desk.view('sara')
    assert ids(view) == tickets[:settings.desk_limit] and view['waiting'] == 2
    desk.answer('sara', tickets[0], 'رد')
    assert ids(desk.view('sara')) == tickets[1:settings.desk_limit + 1]
    assert [a['id'] for a in desk.answered('sara')] == [tickets[0]]


def test_an_unopened_question_moves_on_and_an_opened_one_stays(engine, clock):
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara', 'omar')
    desk.view('sara', True)
    opened, unopened = question(chats, desk), question(chats, desk)
    desk.open('sara', opened)
    clock['minutes'] = settings.desk_open_minutes + 1
    assert ids(desk.view('sara')) == [opened, unopened], 'no colleague is there, so it stays'
    assert ids(desk.view('omar', True)) == [unopened] and ids(desk.view('sara')) == [opened]
    with pytest.raises(NotFound):
        desk.answer('sara', unopened, 'رد')


def test_a_break_gives_back_what_was_not_opened(engine, clock):
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara', 'omar')
    desk.view('sara', True)
    opened, unopened = question(chats, desk), question(chats, desk)
    desk.open('sara', opened)
    desk.view('omar', True)
    assert ids(desk.view('sara', False)) == [opened] and ids(desk.view('omar')) == [unopened]


def test_a_closed_screen_gets_nothing_and_loses_its_questions_after_a_while(engine, clock):
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara', 'omar')
    desk.view('sara', True)
    first = question(chats, desk)
    desk.open('sara', first)
    clock['minutes'] = settings.desk_seen_minutes + 1
    second = question(chats, desk)
    assert second not in held(engine)
    assert ids(desk.view('omar', True)) == [second]
    clock['minutes'] = settings.desk_gone_minutes + 1
    assert ids(desk.view('omar')) == [first, second]


def test_a_question_can_be_passed_to_a_free_colleague_only(engine, clock):
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara', 'omar')
    desk.view('sara', True)
    ticket = question(chats, desk)
    assert not desk.pass_on('sara', ticket) and held(engine)[ticket] == 'sara'
    desk.view('omar', True)
    with pytest.raises(NotFound):
        desk.pass_on('omar', ticket)
    assert desk.pass_on('sara', ticket) and held(engine)[ticket] == 'omar'


def test_a_deleted_chat_takes_its_question_from_the_desk(engine, clock):
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara')
    desk.view('sara', True)
    question(chats, desk)
    chats.delete('mona', chats.sessions('mona')[0]['id'])
    assert not desk.view('sara')['tickets'] and not held(engine)


def test_questions_of_the_same_moment_do_not_break_the_limit(engine, tmp_path):
    if engine.dialect.name == 'sqlite':  # the database in memory has one connection, so it cannot do two things at once
        engine = connect(f"sqlite:///{(tmp_path / 'desk.db').as_posix()}")
        tables.create_all(engine)
    chats, desk = Chats(engine), Desk(engine)
    people(engine, 'sara', 'omar')
    desk.view('sara', True), desk.view('omar', True)
    with ThreadPoolExecutor(8) as pool:
        tickets = list(pool.map(lambda n: question(chats, desk, str(n)), range(16)))
    owners = list(held(engine).values())
    assert len(set(tickets)) == 16 and sorted(map(owners.count, ('sara', 'omar'))) == [settings.desk_limit] * 2
    assert desk.view('sara')['waiting'] == 16 - 2 * settings.desk_limit
    engine.dispose()
