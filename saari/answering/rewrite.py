"""Which questions need other words for the search, and which rewritten queries are safe to use.

Measured on the evaluation set: formal Arabic and English found every source with their own words. Everyday Arabic and
follow-up questions did not, so only these two are rewritten. The model answers the user's own words: a query is for the search.
"""
from saari.text import LETTERS, said, written

EVERYDAY = {w.translate(LETTERS) for w in (
    'عايز عاوز عايزة عاوزة ازاي إزاي ازيك ليه فين امتى إمتى إيه ايه كده كدا بتاع بتاعي بتاعة بتاعتي بتاعت بتوع مش مفيش معنديش '
    'ينفع اللي عشان علشان دلوقتي لسه برضو بردو طب يعني حاجة دي ده دول احنا إحنا هو أنا عندي عليا معايا بقى أوي اوي خالص '
    'هدفع هعمل هروح ببيع بشتغل كام مين جه راح يا').split()}


def reason(question, before=''):
    """Why this question must be rewritten, or '' when its own words are enough."""
    if before:
        return 'follow-up'
    words = {''.join(ch for ch in w if ch.isalnum()) for w in question.translate(LETTERS).split()}
    return 'everyday' if words & EVERYDAY else ''


def own_words(question, before=''):
    return f'{before} {question}'.strip()


def safe(queries, question, before=''):
    """The queries to use. When there is none, or one has a number that the user did not say, the user's own words."""
    own = own_words(question, before)
    found = [q.strip() for q in queries if q.strip()][:2]
    return [own] if not found or any(written(q) - said(own) for q in found) else found
