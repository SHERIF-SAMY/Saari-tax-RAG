"""A trace of each question in Langfuse: the queries, the sources, every reply of the model, the checks, tokens and time.

Off until LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set. Traces are sent in the background, so an answer never waits
for them and still works when Langfuse is down. Private numbers are hidden in every text; names of people are not.
"""
from functools import lru_cache

from saari.chats import mask
from saari.config import settings


def hide(*, data, **_):
    """The same masking as the database, for each text inside data."""
    if isinstance(data, str):
        return mask(data)
    if isinstance(data, dict):
        return {k: hide(data=v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [hide(data=v) for v in data]
    return data


@lru_cache(maxsize=1)
def client():
    if not (settings.langfuse_public_key and settings.langfuse_secret_key.get_secret_value()):
        return None
    from langfuse import Langfuse
    return Langfuse(public_key=settings.langfuse_public_key, secret_key=settings.langfuse_secret_key.get_secret_value(),
                    base_url=settings.langfuse_url, mask=hide)


def trace(user, session):
    """The LangChain config that records one run of the graph. user is a random id, never a name."""
    if not client():
        return {}
    from langfuse.langchain import CallbackHandler
    return {'callbacks': [CallbackHandler(public_key=settings.langfuse_public_key)], 'run_name': 'question',
            'metadata': {'langfuse_user_id': user, 'langfuse_session_id': session, 'model': settings.model, 'thinking': settings.thinking}}


def stop():
    """Send what is still waiting, when the server closes."""
    if client():
        client().shutdown()
