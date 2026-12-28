"""The laws in the database, one complete copy for each release. Usage:

    python -m saari.corpus.releases                  list the releases
    python -m saari.corpus.releases add "what is new"    check the built files and save them as a draft
    python -m saari.corpus.releases publish ID       users get this release from their next question. An older ID goes back to it

A release is saved whole or not at all, and users never see half of one. SAARI_RELEASE=ID lets the evaluation read a draft
before anybody else does. The files in data/ are where a release is prepared; answers come only from the database.
"""
import re
import sys
from datetime import date

import numpy as np
from sqlalchemy import (JSON, Column, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint, Integer, PrimaryKeyConstraint, String, Table,
                        Text, cast, func, insert, select, update)

from saari.config import settings
from saari.corpus import links as linking
from saari.corpus import store, versions
from saari.database import Vector, main, tables
from saari.text import now


# The dates of a document are text: some documents only give a year or a month, 2025-03, and the day is not made up.
# Deadlines are real dates.


def of_release():
    return Column('release_id', ForeignKey('releases.id'), nullable=False)


def to(table, *columns):
    """A foreign key inside the same release: the database refuses a link to an article that does not exist."""
    return ForeignKeyConstraint(['release_id', *columns], [f'{table}.release_id', f'{table}.id'])


releases = Table('releases', tables, Column('id', Integer, primary_key=True), Column('note', Text, nullable=False),
                 Column('embedder', String(40), nullable=False), Column('created_at', DateTime(timezone=True), nullable=False),
                 Column('published_at', DateTime(timezone=True)))
documents = Table('documents', tables, of_release(), Column('id', String(60)), Column('file', String(120), nullable=False),
                  Column('type', String(30), nullable=False), Column('rank', Integer, nullable=False), Column('title', Text, nullable=False),
                  Column('issued', String(10)), Column('published', String(10)), Column('effective', String(10)), Column('amends', Text, nullable=False),
                  PrimaryKeyConstraint('release_id', 'id'))
units = Table('units', tables, of_release(), Column('id', String(80)), Column('document', String(60), nullable=False),
              PrimaryKeyConstraint('release_id', 'id'), to('documents', 'document'))
chunks = Table('chunks', tables, of_release(), Column('id', String(80)), Column('position', Integer, nullable=False),
               Column('unit', String(80), nullable=False), Column('law', Text, nullable=False), Column('cite', Text, nullable=False),
               Column('heading', Text, nullable=False), Column('pages', JSON, nullable=False), Column('context', Text, nullable=False),
               Column('text', Text, nullable=False), Column('effective', String(10)), Column('original', JSON(none_as_null=True)),
               Column('corrected_by', String(80)), Column('vector', Vector, nullable=False),
               PrimaryKeyConstraint('release_id', 'id'), to('units', 'unit'), to('units', 'corrected_by'))
windows = Table('windows', tables, of_release(), Column('id', Integer, autoincrement=False), Column('action', Text, nullable=False),
                Column('opens', Date, nullable=False), Column('months', Integer), Column('closes', Date, nullable=False),
                Column('known_from', Date, nullable=False), Column('note', Text, nullable=False), PrimaryKeyConstraint('release_id', 'id'))
window_units = Table('window_units', tables, of_release(), Column('window', Integer), Column('role', String(10)), Column('position', Integer),
                     Column('unit', String(80), nullable=False), PrimaryKeyConstraint('release_id', 'window', 'role', 'position'),
                     to('windows', 'window'), to('units', 'unit'))
links = Table('links', tables, of_release(), Column('id', Integer, autoincrement=False), Column('source', String(80), nullable=False),
              Column('relation', String(20), nullable=False), Column('target', String(80), nullable=False), Column('evidence', Text, nullable=False),
              PrimaryKeyConstraint('release_id', 'id'), to('units', 'source'), to('units', 'target'))
ROLES = ('units', 'sources')  # the chunks that a deadline affects, and the articles that set it


class NoRelease(Exception):
    pass


def day(text):
    """A year, a month or a day, or None."""
    assert re.fullmatch(r'(\d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?)?', text or ''), f'not a date: {text}'
    return text or None


def add(engine, note, docs, all_chunks, vectors, all_windows, all_links):
    """Check everything, save it as a draft and return its id. The arguments have the form of the files in data/."""
    linking.check(all_links, all_chunks)
    versions.check(all_windows, all_chunks)
    assert len(vectors) == len(all_chunks), 'each chunk needs its vector'
    key = {d['file']: d['key'] for d in docs}
    with engine.begin() as db:  # one transaction: an error below leaves nothing behind
        release = db.execute(insert(releases).values(note=note, embedder=settings.embedder, created_at=now())).inserted_primary_key[0]

        def save(table, rows):
            if rows:
                db.execute(insert(table), [{'release_id': release, **r} for r in rows])

        save(documents, [{**{k: d[k] for k in ('file', 'type', 'title', 'amends')}, 'id': d['key'], 'rank': int(d['rank']),
                          **{k: day(d[k]) for k in ('issued', 'published', 'effective')}} for d in docs])
        save(units, [{'id': u, 'document': d} for u, d in {c['unit']: key[c['doc']] for c in all_chunks}.items()])
        save(chunks, [{**{k: c[k] for k in ('id', 'unit', 'law', 'cite', 'heading', 'pages', 'context', 'text')}, 'position': i,
                       'effective': day(c['effective']), 'original': c.get('original'), 'corrected_by': c.get('corrected_by'),
                       'vector': v} for i, (c, v) in enumerate(zip(all_chunks, vectors))])
        save(windows, [{'id': i, 'action': w['action'], 'note': w['note'], 'months': int(w['months']) if w['months'] else None,
                        **{k: date.fromisoformat(w[k]) for k in ('opens', 'closes', 'known_from')}} for i, w in enumerate(all_windows)])
        save(window_units, [{'window': i, 'role': role, 'position': n, 'unit': u}
                            for i, w in enumerate(all_windows) for role in ROLES for n, u in enumerate(w[role].split())])
        save(links, [{'id': i, **l} for i, l in enumerate(all_links)])
        found = _read(db, release)
        assert found[0] == all_chunks and np.array_equal(found[1], vectors) and found[2:] == (all_windows, all_links), 'the database gives back something else than it was given'
    return release


def publish(engine, release):
    with engine.begin() as db:
        if not db.execute(update(releases).where(releases.c.id == release).values(published_at=now())).rowcount:
            raise NoRelease(release)


def current(engine):
    """The id of the release that answers questions: the one that was published last."""
    if settings.release:
        return settings.release
    with engine.connect() as db:
        found = db.scalar(select(releases.c.id).where(releases.c.published_at.is_not(None)).order_by(releases.c.published_at.desc()).limit(1))
    if not found:
        raise NoRelease('no release is published: see python -m saari.corpus.releases --help')
    return found


def read(engine, release):
    """(chunks, vectors, windows, links) of one release, in the form of the files in data/."""
    with engine.connect() as db:
        embedder = db.scalar(select(releases.c.embedder).where(releases.c.id == release))
        if embedder != settings.embedder:
            raise NoRelease(f'release {release} was made for {embedder}, and the questions use {settings.embedder}')
        return _read(db, release)


def nearest(engine, release, question, limit=500):
    """Units from the closest meaning to the farthest, each by its best chunk. question: its vector, of length 1 like all others.

    pgvector compares the question with every chunk of the release, which is exact and fast for a few thousand. An HNSW index
    would be faster for many more, but it can miss a result, so it has to be measured first.
    """
    with engine.connect() as db:
        if engine.dialect.name == 'postgresql':
            score = func.max(-chunks.c.vector.op('<#>', return_type=Float)(cast(question, Vector)))  # <#> is minus the dot product
            found = select(chunks.c.unit).where(chunks.c.release_id == release).group_by(chunks.c.unit)
            return list(db.scalars(found.having(score > 0).order_by(score.desc(), func.min(chunks.c.position)).limit(limit)))
        rows = db.execute(select(chunks.c.unit, chunks.c.vector).where(chunks.c.release_id == release).order_by(chunks.c.position)).all()
    return store.best_units([{'unit': r.unit} for r in rows], [float(r.vector @ question) for r in rows])[:limit]


def _read(db, release):
    def rows(table, *order):
        for r in db.execute(select(table).where(table.c.release_id == release).order_by(*order)):
            yield {k: v.isoformat() if isinstance(v, date) else v for k, v in r._mapping.items() if k != 'release_id'}

    docs = {d['id']: d for d in rows(documents)}
    home = {u['id']: docs[u['document']] for u in rows(units)}
    all_chunks, vectors = [], []
    for c in rows(chunks, chunks.c.position):
        doc = home[c['unit']]
        vectors.append(c.pop('vector'))
        del c['position']
        for optional in ('original', 'corrected_by'):
            if c[optional] is None:
                del c[optional]
        all_chunks.append({**c, 'doc': doc['file'], **{k: doc[k] for k in ('type', 'rank', 'issued', 'published')}})
    named = {}
    for u in rows(window_units, window_units.c.position):
        named.setdefault((u['window'], u['role']), []).append(u['unit'])
    all_windows = [{**{k: v for k, v in w.items() if k != 'id'}, 'months': str(w['months'] or ''),
                    **{role: ' '.join(named.get((w['id'], role), [])) for role in ROLES}} for w in rows(windows, windows.c.id)]
    all_links = [{k: v for k, v in l.items() if k != 'id'} for l in rows(links, links.c.id)]
    return all_chunks, np.array(vectors), all_windows, all_links


if __name__ == '__main__':
    engine, command = main(), sys.argv[1:]
    tables.create_all(engine)
    if len(command) == 2 and command[0] == 'add':
        from saari.retrieval.embeddings import vectors
        built = store.load()
        release = add(engine, command[1], store.rows('documents.csv'), built, vectors(settings.embedder, [store.with_context(c) for c in built]),
                      store.rows('windows.csv'), store.rows('links.csv'))
        print(f'release {release} is a draft: measure it with SAARI_RELEASE={release}, then publish it')
    elif len(command) == 2 and command[0] == 'publish':
        publish(engine, int(command[1]))
    elif command:
        raise SystemExit(__doc__)
    with engine.connect() as db:
        found = db.execute(select(releases).order_by(releases.c.id)).all()
    live = max((r for r in found if r.published_at), key=lambda r: r.published_at, default=None)
    for r in found:
        print(f"{r.id:3}  {r.created_at:%Y-%m-%d %H:%M}  {'LIVE ' if r is live else 'draft' if not r.published_at else 'old  '}  {r.note}")
