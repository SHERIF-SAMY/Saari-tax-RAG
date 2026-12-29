"""Paths and settings in one place. A setting can be changed in .env or in the environment, for example SAARI_MODEL."""
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
DATA, EVAL = ROOT / 'data', ROOT / 'eval'


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / '.env', env_file_encoding='utf-8-sig', env_prefix='SAARI_', extra='ignore')

    gemini_api_key: SecretStr = Field(SecretStr(''), validation_alias='GEMINI_API_KEY')
    model: str = 'google_genai:gemini-3.5-flash-lite'  # provider:name, as LangChain writes it
    thinking: str = 'high'        # how much a Gemini model thinks before it writes: low, medium, high, or '' for its default
    timeout: int = 20             # seconds for one reply. Three tries must not keep a user waiting for minutes
    attempts: int = 3             # tries when the model is busy
    calls_per_minute: float = 0   # 0 is no limit. The free tier has one.

    embedder: str = 'bge-m3'
    embedder_path: str = Field('D:/saari/models/bge-m3', validation_alias='BGE_M3')
    reranker: str = 'mminilm'
    top: int = 5                  # results of the search
    linked: int = 5               # sources that links may add to them
    remembered: int = 3           # earlier questions of the chat that the model sees
    database: str = f"sqlite:///{(DATA / 'chats.db').as_posix()}"  # laws, users and chats. postgresql+psycopg://... in production

    host: str = '127.0.0.1'       # 0.0.0.0 opens the API to the network
    port: int = 8000
    login_days: int = 7           # how long a login lasts
    logins_per_quarter: int = 10  # tries of one address in 15 minutes, so nobody can guess passwords quickly
    accounts_per_hour: int = 5    # of one address
    questions_per_minute: int = 5  # of one user: the search handles one question at a time
    questions_per_day: int = 50

    desk_limit: int = 5           # open questions of one employee; the next ones wait
    desk_open_minutes: int = 10   # a question that is not opened by then goes to a free colleague
    desk_seen_minutes: int = 3    # without news from the screen for this long, the employee gets no new question
    desk_gone_minutes: int = 30   # and after this long, a colleague also gets the opened ones

    langfuse_public_key: str = Field('', validation_alias='LANGFUSE_PUBLIC_KEY')  # no keys, no traces
    langfuse_secret_key: SecretStr = Field(SecretStr(''), validation_alias='LANGFUSE_SECRET_KEY')
    langfuse_url: str = Field('https://cloud.langfuse.com', validation_alias='LANGFUSE_BASE_URL')

    release: int = 0              # 0 is the published release of the laws; the evaluation can read a draft
    keep_questions: bool = False  # only the evaluation keeps vectors of questions on disk: users' questions are private


settings = Settings()
