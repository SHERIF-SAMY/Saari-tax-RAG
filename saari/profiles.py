"""What a user chooses to save about their business, so that Saari does not ask for it each time. Every field is optional.

Only the kind, the activity, the sales and the two registrations can reach the model, and only while `use` is on.
The tax office, the dates and the papers are for the user alone. Registration numbers are not asked for: no answer needs them.
"""
from sqlalchemy import JSON, BigInteger, Boolean, Column, Date, ForeignKey, String, Table, delete, insert, select

from saari.chats import mask
from saari.database import main, tables

profiles = Table('profiles', tables, Column('user_id', ForeignKey('users.id'), primary_key=True), Column('use', Boolean, nullable=False),
                 Column('kind', String(10)), Column('activity', String(80)), Column('sales', BigInteger), Column('simplified', Boolean),
                 Column('vat', Boolean), Column('office', String(80)), Column('card_until', Date), Column('register_until', Date),
                 Column('papers', JSON, nullable=False))
FIELDS = [c.name for c in profiles.columns if c.name != 'user_id']
EMPTY = {**dict.fromkeys(FIELDS), 'use': True, 'papers': []}
KINDS = {'person': 'a person or a sole proprietorship', 'company': 'a company'}
YES = {True: 'yes', False: 'no'}
UNKNOWN = 'the user did not say, so state it as a condition'  # the rate for small businesses depends on it


def facts(profile):
    """The lines that the model may read, or '' when there are none or the user does not want it."""
    if not profile['use']:
        return ''
    lines = {'Kind of taxpayer': KINDS.get(profile['kind']), 'Activity': profile['activity'],
             'Sales in a year': None if profile['sales'] is None else f"{profile['sales']} EGP",
             'Has applied to join the simplified tax system for small businesses': YES.get(profile['simplified'], profile['sales'] is not None and UNKNOWN),
             'Registered for value added tax': YES.get(profile['vat'])}
    return '\n'.join(f'- {name}: {value}' for name, value in lines.items() if value)


class Profiles:
    def __init__(self, engine=None):
        self.engine = engine or main()
        tables.create_all(self.engine)

    def of(self, user):
        with self.engine.connect() as db:
            row = db.execute(select(profiles).where(profiles.c.user_id == user)).first()
        return {k: row._mapping[k] for k in FIELDS} if row else dict(EMPTY)

    def save(self, user, profile):
        """Replace the whole profile. A private number that was typed into a text field is hidden, as in a question."""
        clean = {k: mask(v) if isinstance(v, str) else v for k, v in profile.items()}
        with self.engine.begin() as db:
            db.execute(delete(profiles).where(profiles.c.user_id == user))
            db.execute(insert(profiles).values(user_id=user, **clean))
