"""The web API. Usage: python -m saari.api          then open http://127.0.0.1:8000/docs

It only checks who is asking, how often, and the form of the input. The work is in service.py, as in the terminal.
The endpoints are plain functions: FastAPI runs them in threads, so a slow answer does not stop the others.
"""
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, BaseModel, Field

from saari import tracing
from saari.chats import NotFound
from saari.config import settings
from saari.retrieval.search import lookup
from saari.users import STAFF, NameTaken, Users

# SQLite forgets the time zone, PostgreSQL does not. All times are saved in UTC, so say it: a browser would read them as local time.
Time = Annotated[datetime, AfterValidator(lambda t: t if t.tzinfo else t.replace(tzinfo=timezone.utc))]
Id = Annotated[int, Path(ge=1, lt=2 ** 63)]


def no_zero(text):
    if '\x00' in text:
        raise ValueError('a zero character is not text')  # PostgreSQL cannot store it
    return text


def short_enough(password):
    if len(password.encode()) > 72:
        raise ValueError('the password is longer than 72 bytes')  # bcrypt reads no more
    return password


class Account(BaseModel):
    name: str = Field(pattern=r'^[\w.-]{3,40}$')
    password: Annotated[str, Field(min_length=8), AfterValidator(no_zero), AfterValidator(short_enough)]


class Token(BaseModel):
    token: str


class Me(BaseModel):
    id: str
    name: str
    role: str


class Session(BaseModel):
    id: str
    title: str
    created_at: Time


class Question(BaseModel):
    egyptian: bool = Field(False, description='answer in Egyptian Arabic instead of simple formal Arabic')
    question: Annotated[str, Field(min_length=1, max_length=2000, pattern=r'\S'), AfterValidator(no_zero)]


class Alternative(BaseModel):
    cite: str
    action: str
    closes: str


class Deadline(BaseModel):
    action: str
    opens: str
    closes: str
    state: Literal['open', 'closed', 'not open yet']
    alternatives: list[Alternative]


class Citation(BaseModel):
    n: int
    cite: str
    pages: list[int]
    quotes: list[str]
    effective: str | None = Field(description='in force since: a day, a month or a year. null when the source does not say')
    issued: str | None
    deadlines: list[Deadline]


class Answer(BaseModel):
    message: int
    action: Literal['answer', 'partial', 'clarify', 'decline', 'small_talk', 'unavailable']
    answer: str
    missing: str
    citations: list[Citation]
    offer_support: bool
    notice: str
    suggestions: list[str]


class Message(BaseModel):
    id: int
    question: str
    action: str
    answer: str
    citations: list[Citation]
    created_at: Time
    handoff: int | None
    support_answer: str | None
    good: bool | None = Field(description='the opinion of the user about the answer')


Short = Annotated[str, Field(min_length=1, max_length=80, pattern=r'\S'), AfterValidator(no_zero)]


class Profile(BaseModel):
    """Everything is optional. saari/profiles.py says which fields the model may read."""
    use: bool = Field(True, description='let the answers use the activity, the sales and the registrations')
    kind: Literal['person', 'company'] | None = None
    activity: Short | None = None
    sales: int | None = Field(None, ge=0, le=10 ** 12, description='EGP in a year')
    simplified: bool | None = Field(None, description='has applied to join the system of law 6/2025')
    vat: bool | None = None
    office: Short | None = None
    card_until: date | None = None
    register_until: date | None = None
    papers: list[Literal['identity', 'premises', 'register', 'card', 'authorization', 'contract', 'trade_card', 'syndicate']] = Field([], max_length=8)


class Opinion(BaseModel):
    good: bool | None


class Password(BaseModel):
    password: Annotated[str, Field(max_length=72)]


class Handoff(BaseModel):
    ticket: int
    summary: str


class Ticket(BaseModel):
    id: int
    question: str
    summary: str | None
    action: str
    reply: str = Field(description='what Saari answered')
    waited: int = Field(description='minutes')
    opened: bool


class DeskView(BaseModel):
    available: bool
    limit: int
    waiting: int = Field(description='questions that no employee has yet')
    tickets: list[Ticket]


class Status(BaseModel):
    available: bool


class Answered(BaseModel):
    id: int
    question: str
    answer: str
    answered_at: Time


class Law(BaseModel):
    cite: str
    pages: list[int]
    effective: str | None
    text: str


class SupportAnswer(BaseModel):
    answer: Annotated[str, Field(min_length=1, max_length=4000, pattern=r'\S'), AfterValidator(no_zero)]


class Limit:
    """At most `count` calls of one key in `seconds`. It lives in the memory of one server; several servers would need a shared one."""

    def __init__(self, count, seconds):
        self.count, self.seconds, self.calls, self.lock = count, seconds, {}, threading.Lock()

    def __call__(self, key):
        with self.lock:
            now = time.monotonic()
            for k in [k for k, calls in self.calls.items() if calls[-1] <= now - self.seconds]:
                del self.calls[k]
            calls = self.calls.setdefault(key, deque())
            while calls and calls[0] <= now - self.seconds:
                calls.popleft()
            if len(calls) >= self.count:
                raise HTTPException(429, 'too many requests', {'Retry-After': str(int(calls[0] + self.seconds - now) + 1)})
            calls.append(now)


def create_app(assistant=None):
    """assistant: a service.Assistant. Without one, the real one is loaded before the first request is accepted."""
    @asynccontextmanager
    async def lifespan(app):
        app.state.assistant = assistant or load()
        app.state.users = Users(app.state.assistant.chats.engine)
        yield
        tracing.stop()

    app = FastAPI(title='Saari', version='0.1.0', description='Cited answers about Egyptian tax law. Not legal or tax advice.', lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)
    entries, new_accounts = Limit(settings.logins_per_quarter, 900), Limit(settings.accounts_per_hour, 3600)
    minute, day = Limit(settings.questions_per_minute, 60), Limit(settings.questions_per_day, 86400)

    def chats(request: Request):
        return request.app.state.assistant.chats

    def desks(request: Request):
        return request.app.state.assistant.desk

    def users(request: Request):
        return request.app.state.users

    def token(sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        return sent.credentials if sent else ''

    def who(token: Annotated[str, Depends(token)], users: Annotated[Users, Depends(users)]):
        user = users.of(token)
        if not user:
            raise HTTPException(401, 'log in first', {'WWW-Authenticate': 'Bearer'})
        return user

    def staff(user: Annotated[dict, Depends(who)]):
        if user['role'] not in STAFF:
            raise HTTPException(403, 'for customer service only')
        return user

    User, Staff, Chats_, Desk_, Users_ = (Annotated[t, Depends(f)] for t, f in ((dict, who), (dict, staff), (object, chats), (object, desks), (Users, users)))

    @app.exception_handler(NotFound)
    def not_found(request, error):
        return JSONResponse({'detail': 'not found'}, 404)

    @app.get('/health')
    def health():
        return {'status': 'ok'}

    @app.post('/auth/register', status_code=201)
    def register(account: Account, request: Request, users: Users_) -> Token:
        new_accounts(request.client.host)
        try:
            users.register(account.name, account.password)
        except NameTaken:
            raise HTTPException(409, 'this name is taken') from None
        return Token(token=users.login(account.name, account.password))

    @app.post('/auth/login')
    def login(account: Account, request: Request, users: Users_) -> Token:
        entries(request.client.host)
        found = users.login(account.name, account.password)
        if not found:
            raise HTTPException(401, 'wrong name or password')
        return Token(token=found)

    @app.post('/auth/logout', status_code=204)
    def logout(user: User, token: Annotated[str, Depends(token)], users: Users_):
        users.logout(token)

    @app.get('/me')
    def me(user: User) -> Me:
        return user

    @app.post('/me/delete', status_code=204)
    def forget(body: Password, user: User, users: Users_, request: Request):
        """Delete the account with its chats and profile. The password is asked for again: this cannot be undone."""
        entries(request.client.host)
        if not users.knows(user['id'], body.password):
            raise HTTPException(403, 'wrong password')
        request.app.state.assistant.forget(user['id'])

    @app.get('/profile')
    def profile(user: User, request: Request) -> Profile:
        return request.app.state.assistant.profiles.of(user['id'])

    @app.put('/profile', status_code=204)
    def save_profile(body: Profile, user: User, request: Request):
        request.app.state.assistant.profiles.save(user['id'], body.model_dump())

    @app.post('/sessions', status_code=201)
    def start(user: User, chats: Chats_) -> dict[Literal['id'], str]:
        return {'id': chats.start(user['id'])}

    @app.get('/sessions')
    def sessions(user: User, chats: Chats_) -> list[Session]:
        return chats.sessions(user['id'])

    @app.get('/sessions/{session}')
    def messages(session: str, user: User, chats: Chats_) -> list[Message]:
        return chats.messages(user['id'], session)

    @app.delete('/sessions/{session}', status_code=204)
    def delete(session: str, user: User, chats: Chats_):
        chats.delete(user['id'], session)

    @app.post('/sessions/{session}/messages')
    def ask(session: str, body: Question, user: User, request: Request) -> Answer:
        minute(user['id'])
        day(user['id'])
        return request.app.state.assistant.reply(user['id'], session, body.question, egyptian=body.egyptian)

    @app.post('/messages/{message}/handoff')
    def hand_off(message: Id, user: User, request: Request) -> Handoff:
        """Call it only after the user agrees: a person will read the question and a summary of the chat."""
        return request.app.state.assistant.hand_off(user['id'], message)

    @app.put('/messages/{message}/feedback', status_code=204)
    def rate(message: Id, body: Opinion, user: User, chats: Chats_):
        chats.rate(user['id'], message, body.good)

    @app.get('/support/desk')
    def desk(user: Staff, desk: Desk_) -> DeskView:
        """The questions of this employee only. The screen asks again every few seconds, which also says that somebody is there."""
        return desk.view(user['id'])

    @app.put('/support/desk')
    def set_status(body: Status, user: Staff, desk: Desk_) -> DeskView:
        return desk.view(user['id'], body.available)

    @app.post('/support/tickets/{ticket}/open', status_code=204)
    def open_ticket(ticket: Id, user: Staff, desk: Desk_):
        desk.open(user['id'], ticket)

    @app.post('/support/tickets/{ticket}/pass', status_code=204)
    def pass_ticket(ticket: Id, user: Staff, desk: Desk_):
        if not desk.pass_on(user['id'], ticket):
            raise HTTPException(409, 'no colleague is free')

    @app.post('/support/tickets/{ticket}/answer', status_code=204)
    def answer_ticket(ticket: Id, body: SupportAnswer, user: Staff, desk: Desk_):
        desk.answer(user['id'], ticket, body.answer)

    @app.get('/support/answered')
    def answered(user: Staff, desk: Desk_) -> list[Answered]:
        return desk.answered(user['id'])

    @app.get('/support/laws')
    def laws(user: Staff, q: Annotated[str, Query(min_length=2, max_length=200)]) -> list[Law]:
        return lookup(q)

    return app


def load():
    """Read the corpus and both models now, so that the first user does not wait for them."""
    from datetime import date

    from saari.retrieval.search import search
    from saari.service import Assistant
    search(['ضريبة'], date.today().isoformat())
    return Assistant()


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(create_app(), host=settings.host, port=settings.port)
