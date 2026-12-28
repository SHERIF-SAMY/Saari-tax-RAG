"""Legal versioning: what a chunk meant on a given date. Usage: python -m saari.corpus.versions [YYYY-MM-DD]

data/errata.csv    official corrections. chunks.py applies them and keeps the published text in "original".
data/windows.csv   periods that close on a calendar date, each with the chunks it affects. A period that was
                   extended has a second row, and "known_from" says since when the new end date was known.

A closed window does not cancel the article: those who applied in time still benefit, so the two are kept apart.
Periods that start from an event of the user (60 days from a sale) are not here: they need the user's date.
"""
import sys
from datetime import date, timedelta

from saari.corpus.store import load, rows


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


def check(windows, chunks):
    known = {c['unit'] for c in chunks}
    for w in windows:
        missing = set(w['units'].split() + w['sources'].split()) - known
        assert not missing, f'unknown units {missing}'
        assert w['opens'] <= w['closes'], w
        if w['months']:
            assert last_day(date.fromisoformat(w['opens']), int(w['months'])).isoformat() == w['closes'], w


if __name__ == '__main__':
    windows, chunks = rows('windows.csv'), load()
    as_of = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()
    seen = {}
    for c in chunks:
        for w in status(c, as_of, windows)['windows']:
            seen.setdefault((w['action'], w['closes'], w['state']), set()).add(c['unit'])
    for (action, closes, s), units in seen.items():
        print(f'{s:12} until {closes}  {len(units):2} units  {action}')
    late = [c['id'] for c in chunks if status(c, as_of, windows)['in_force'] is False]
    print(f'{as_of}: {len(late)} chunks not in force yet')
