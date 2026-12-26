"""Legal versioning: what a chunk meant on a given date. Usage: python scripts/versions.py [YYYY-MM-DD]

data/errata.csv    official corrections. chunks.py applies them and keeps the published text in "original".
data/windows.csv   periods that close on a calendar date, each with the chunks it affects. A period that was
                   extended has a second row, and "known_from" says since when the new end date was known.

A closed window does not cancel the article: those who applied in time still benefit, so the two are kept apart.
Periods that start from an event of the user (60 days from a sale) are not here: they need the user's date.
"""
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def rows(name):
    return list(csv.DictReader((ROOT / 'data' / name).open(encoding='utf-8')))


def last_day(start, months):
    """The last day of a period of whole months: 3 months from 13 February end on 12 May."""
    y, m = divmod(start.month - 1 + months, 12)
    return date(start.year + y, m + 1, start.day) - timedelta(days=1)


def status(chunk, as_of, windows):
    """Return in_force (True, False or None when the start date is unknown) and the windows on that date."""
    start = chunk['effective'] or chunk['published'] or chunk['issued']
    latest = {}
    for w in windows:
        if chunk['unit'] in w['units'].split() and w['known_from'] <= as_of:
            if w['action'] not in latest or w['known_from'] > latest[w['action']]['known_from']:
                latest[w['action']] = w
    found = [{'action': w['action'], 'opens': w['opens'], 'closes': w['closes'], 'sources': w['sources'].split(), 'note': w['note'],
              'state': 'not open yet' if as_of < w['opens'] else 'open' if as_of <= w['closes'] else 'closed'} for w in latest.values()]
    return {'in_force': None if start is None else start <= as_of, 'windows': found}


if __name__ == '__main__':
    windows = rows('windows.csv')
    chunks = {c['id']: c for c in map(json.loads, (ROOT / 'data/chunks.jsonl').read_text(encoding='utf-8').splitlines())}
    known = {c['unit'] for c in chunks.values()}
    for w in windows:
        missing = set(w['units'].split() + w['sources'].split()) - known
        assert not missing, f'unknown units {missing}'
        assert w['opens'] <= w['closes']
        if w['months']:
            assert last_day(date.fromisoformat(w['opens']), int(w['months'])).isoformat() == w['closes'], w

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

    as_of = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()
    seen = {}
    for c in chunks.values():
        for w in status(c, as_of, windows)['windows']:
            seen.setdefault((w['action'], w['closes'], w['state']), set()).add(c['unit'])
    for (action, closes, s), units in seen.items():
        print(f'{s:12} until {closes}  {len(units):2} units  {action}')
    late = [k for k, c in chunks.items() if status(c, as_of, windows)['in_force'] is False]
    print(f'{as_of}: checks passed, {len(late)} chunks not in force yet')
