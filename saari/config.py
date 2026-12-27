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
    database: str = f"sqlite:///{(DATA / 'chats.db').as_posix()}"  # chats of the users. postgresql://... in production
    keep_questions: bool = False  # only the evaluation keeps vectors of questions on disk: users' questions are private


settings = Settings()
