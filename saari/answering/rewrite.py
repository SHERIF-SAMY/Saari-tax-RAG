"""Which questions need other words for the search, and which rewritten queries are safe to use.

Measured on the evaluation set: formal Arabic and English found every source with their own words. Everyday Arabic and
follow-up questions did not, so only these two are rewritten. The model answers the user's own words: a query is for the search.
"""
from saari.text import LETTERS, said, written

EVERYDAY = {w.translate(LETTERS) for w in (
    'عايز عاوز عايزة عاوزة ازاي إزاي ازيك ليه فين امتى إمتى إيه ايه كده كدا بتاع بتاعي بتاعة بتاعتي بتاعت بتوع مش مفيش معنديش '
    'ينفع اللي عشان علشان دلوقتي لسه برضو بردو طب يعني حاجة دي ده دول احنا إحنا هو أنا عندي عليا معايا بقى أوي اوي خالص '
    'هدفع هعمل هروح ببيع بشتغل كام مين جه راح يا').split()}

GREETINGS = {w.translate(LETTERS) for w in ('السلام سلام عليكم ورحمة الله وبركاته وبركاتة اهلا أهلا وسهلا بيك مرحبا مرحبًا هاي هلو ازيك إزيك صباح مساء '
             'الخير النور ساري hi hello hey good morning evening afternoon there saari').split()}
THANKS = {w.translate(LETTERS) for w in 'شكرا شكرًا متشكر متشكرة جدا جدًا تسلم الف ألف شكر thanks thank you very much'.split()}


def words_of(question):
    return {''.join(ch for ch in w if ch.isalnum()) for w in question.lower().translate(LETTERS).split()} - {''}


# Parts of words that show a question for the search, so the gate costs it nothing.
TAX_PARTS = [w.translate(LETTERS) for w in ('ضري ضراي قانون ماده إقرار دفع سدد سداد بيع بعت شرا تاجر مبيعات أرباح رسوم سجل طلب نموذج موعد ميعاد إعفا غرام '
             'تأخير منازع مأموري شق عقار أسهم دمغ فاتور tax vat law file pay sell sold sale income profit register deadline').split()]
SHORT = 6


def is_greeting(question):
    """The message is only a greeting or thanks."""
    return bool(words_of(question)) and words_of(question) <= GREETINGS | THANKS


def maybe_small_talk(question):
    """Worth asking the model if this needs a search at all: a bare greeting, or a short message without a number or a tax word."""
    words = words_of(question)
    return is_greeting(question) or 0 < len(question.split()) <= SHORT and not any(ch.isdigit() for ch in question) \
        and not any(part in w for part in TAX_PARTS for w in words)


MINE = {w.translate(LETTERS) for w in 'نشاطي نشاطى مشروعي مشروعى محلي محلى شركتي شركتى منشأتي مبيعاتي متجري مكتبي مصنعي my our'.split()}


def reason(question, before='', profile=''):
    """Why this question must be rewritten, or '' when its own words are enough."""
    if before:
        return 'follow-up'
    if profile and words_of(question) & MINE:
        return 'own business'  # the size of the business is in the profile, and the search needs it
    return 'everyday' if words_of(question) & EVERYDAY else ''


def own_words(question, before=''):
    return f'{before} {question}'.strip()


def safe(queries, question, before='', profile=''):
    """The queries to use. When there is none, or one has a number that the user did not say, the user's own words."""
    own = own_words(question, before)
    found = [q.strip() for q in queries if q.strip()][:2]
    return [own] if not found or any(written(q) - said(f'{own} {profile}') for q in found) else found
