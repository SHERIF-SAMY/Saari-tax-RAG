"""Releases of the laws, with a corpus of two short articles."""
import copy

import numpy as np
import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from saari.config import settings
from saari.corpus import releases
from saari.corpus.releases import NoRelease, add, current, nearest, publish, read
from saari.retrieval import search

DOC = {'key': 'law-1', 'file': 'law.no_.1', 'type': 'law', 'rank': '1', 'title': 'قانون 1', 'issued': '2025-01-01', 'published': '2025-01-02',
       'effective': '', 'amends': ''}


def chunk(n, text):
    return {'id': f'law-1#{n}', 'unit': f'law-1#{n}', 'doc': DOC['file'], 'type': 'law', 'rank': 1, 'cite': f'قانون 1، مادة ({n})', 'law': 'قانون 1',
            'heading': f'مادة ({n})', 'pages': [n], 'issued': '2025-01-01', 'published': '2025-01-02', 'effective': None, 'context': 'قانون 1', 'text': text}


CHUNKS = [chunk(1, 'الضريبة عشرة'), {**chunk(2, 'تطبق المادة (1)'), 'corrected_by': 'law-1#1', 'original': {'text': 'تطبق المادة (3)'}}]
VECTORS = np.eye(2, dtype='float32')
WINDOWS = [{'action': 'طلب', 'opens': '2025-02-13', 'months': '3', 'closes': '2025-05-12', 'known_from': '2025-02-12',
            'units': 'law-1#2 law-1#1', 'sources': 'law-1#1', 'note': ''}]
LINKS = [{'source': 'law-1#2', 'relation': 'explains', 'target': 'law-1#1', 'evidence': 'المادة (1)'}]


def save(engine, note='x', chunks=CHUNKS, windows=WINDOWS, links=LINKS):
    return add(engine, note, [DOC], chunks, VECTORS, windows, links)


def count(engine, table):
    with engine.connect() as db:
        return len(db.execute(select(table)).all())


def test_the_same_laws_come_back(engine):
    chunks, vectors, windows, links = read(engine, save(engine))
    assert (chunks, windows, links) == (CHUNKS, WINDOWS, LINKS) and (vectors == VECTORS).all()


def test_users_see_a_release_only_after_it_is_published_and_can_go_back(engine):
    first = save(engine)
    with pytest.raises(NoRelease):
        current(engine)
    publish(engine, first)
    second = save(engine, chunks=[chunk(1, 'الضريبة عشرون'), CHUNKS[1]])
    assert current(engine) == first
    publish(engine, second)
    assert current(engine) == second and read(engine, second)[0][0]['text'] == 'الضريبة عشرون' and read(engine, first)[0] == CHUNKS
    publish(engine, first)
    assert current(engine) == first
    with pytest.raises(NoRelease):
        publish(engine, 99)


def test_a_new_release_is_used_without_a_restart(engine, monkeypatch):
    monkeypatch.setattr(search, 'main', lambda: engine)
    search.of_release.cache_clear()
    publish(engine, save(engine))
    before = search.corpus()
    publish(engine, save(engine, chunks=[chunk(1, 'نص جديد'), CHUNKS[1]]))
    assert search.corpus()[0][0]['text'] == 'نص جديد' and before[0][0]['text'] == 'الضريبة عشرة'
    search.of_release.cache_clear()


def test_nearest_units_come_first_and_only_from_the_asked_release(engine):
    parts = [chunk(1, 'أ'), {**chunk(2, 'ب'), 'id': 'law-1#2.1'}, {**chunk(2, 'المادة (1)'), 'id': 'law-1#2.2'}, chunk(3, 'ج')]
    vectors = np.array([[.6, .8], [0, 1], [.8, .6], [-1, 0]], dtype='float32')
    old = add(engine, 'x', [DOC], parts, vectors, WINDOWS, LINKS)
    add(engine, 'y', [DOC], [chunk(4, 'د'), *CHUNKS], np.array([[1, 0], [1, 0], [1, 0]], dtype='float32'), WINDOWS, LINKS)
    assert nearest(engine, old, np.array([1, 0], dtype='float32')) == ['law-1#2', 'law-1#1']  # the best part counts, the opposite is left out
    assert nearest(engine, old, np.array([1, 0], dtype='float32'), limit=1) == ['law-1#2']


def test_a_bad_release_leaves_nothing_behind(engine):
    wrong_link, wrong_date = copy.deepcopy(LINKS), copy.deepcopy(WINDOWS)
    wrong_link[0]['evidence'], wrong_date[0]['closes'] = 'المادة (9)', '2025-05-13'
    for bad in ({'links': wrong_link}, {'windows': wrong_date}):
        with pytest.raises(AssertionError):
            save(engine, **bad)
    with pytest.raises(IntegrityError):  # found by the database itself, after some rows were written
        save(engine, chunks=[CHUNKS[0], {**CHUNKS[1], 'corrected_by': 'law-1#9'}])
    assert count(engine, releases.releases) == count(engine, releases.chunks) == 0


def test_the_database_refuses_to_break_a_link(engine):
    save(engine)
    for change in (update(releases.links).values(target='law-1#9'), delete(releases.units).where(releases.units.c.id == 'law-1#1')):
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(change)


def test_vectors_of_another_model_are_refused(engine, monkeypatch):
    release = save(engine)
    monkeypatch.setattr(settings, 'embedder', 'e5-small')
    with pytest.raises(NoRelease):
        read(engine, release)
