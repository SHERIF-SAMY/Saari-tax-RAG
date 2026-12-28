"""The built corpus: links, deadlines and official corrections. Needs data/chunks.jsonl, which is not in the repository."""
import copy
import json

import pytest

from saari.config import DATA
from saari.corpus import links
from saari.corpus.store import load, rows
from saari.corpus.versions import check, status

pytestmark = pytest.mark.skipif(not (DATA / 'chunks.jsonl').exists(), reason='run python -m saari.corpus.chunks first')


@pytest.fixture(scope='module')
def corpus():
    return load()


def test_deadlines(corpus):
    windows = rows('windows.csv')
    chunks = {c['id']: c for c in corpus}
    check(windows, corpus)

    def state(unit, as_of, word):
        return next((w['state'], w['closes']) for w in status(chunks[unit], as_of, windows)['windows'] if word in w['action'])

    # The time questions of the evaluation set, and the last day of each period.
    assert state('law-5-2025#6', '2026-12-26', 'المنازعة') == ('closed', '2025-08-12')      # t01
    assert state('law-5-2025#6', '2025-06-01', 'المنازعة') == ('open', '2025-08-12')        # t02
    assert state('law-5-2025#6', '2025-04-01', 'المنازعة') == ('open', '2025-05-12')        # before the extension
    assert state('law-5-2025#6', '2025-08-12', 'المنازعة')[0] == 'open'
    assert state('law-5-2025#6', '2025-08-13', 'المنازعة')[0] == 'closed'
    assert state('law-152-2026#1', '2026-12-26', '79/2016')[0] == 'open'                    # t03
    assert state('law-152-2026#1', '2027-01-15', '79/2016')[0] == 'closed'                  # t04
    assert state('guide-package-1#2', '2026-12-26', 'التسجيل') == ('closed', '2025-08-12')  # c04
    assert status(chunks['law-5-2025#6'], '2026-12-26', windows)['in_force']                # closed, but still law
    assert not status(chunks['law-151-2026#3.1'], '2026-07-28', windows)['in_force']
    assert status(chunks['law-151-2026#3.1'], '2026-07-29', windows)['in_force']
    assert status(chunks['guide-services#1'], '2026-12-26', windows)['in_force'] is None


def test_links_are_sound(corpus):
    links.check(rows('links.csv'), corpus)


@pytest.mark.parametrize('field, value', [
    ('target', 'law-5-2025#6'), ('target', 'law-5-2025#99'), ('evidence', 'المادة (٩)'), ('source', 'instructions-17-2025#9')])
def test_wrong_link_is_caught(corpus, field, value):
    changed = copy.deepcopy(rows('links.csv'))
    next(l for l in changed if l['source'] == 'instructions-17-2025#8')[field] = value
    with pytest.raises(AssertionError):
        links.check(changed, corpus)


def test_one_part_of_a_service_brings_the_others(corpus):
    """The steps of a registration are of little use without its documents, which are in another chunk."""
    found = dict((unit, kind) for kind, unit in links.Links(corpus, rows('windows.csv'), rows('links.csv')).related('guide-services#2', '2026-12-28'))
    assert found['guide-services#1'] == found['guide-services#3'] == 3 and 'guide-services#4' not in found


def test_a_missed_deadline_brings_the_way_that_is_still_open(corpus):
    graph = links.Links(corpus, rows('windows.csv'), rows('links.csv'))
    offered = lambda unit, as_of: [a['unit'] for w in status(graph.first[unit], as_of, graph.windows)['windows'] for a in graph.alternatives(w, as_of)]
    assert offered('law-5-2025#5', '2026-12-28') == ['law-152-2026#1']
    assert not offered('law-5-2025#5', '2025-06-01') and not offered('law-5-2025#5', '2027-01-15')  # still open itself; closed too
    assert not offered('law-5-2025#2', '2026-12-28'), 'registration has no alternative in the sources'
    assert ('law-152-2026#1' in dict((u, k) for k, u in graph.related('law-5-2025#5', '2026-12-28')))


def test_published_map_is_current():
    """A new link or document must also reach docs/index.html: run python -m scripts.law_map."""
    from saari.config import ROOT
    from scripts.law_map import build
    page = (ROOT / 'docs/index.html').read_text(encoding='utf-8')
    assert json.dumps(build(), ensure_ascii=False).replace('</', '<\\/') in page
