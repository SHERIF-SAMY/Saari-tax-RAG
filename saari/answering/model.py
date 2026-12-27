"""The language model, through LangChain: another provider is a change of settings.model, not of the code."""
import httpx
from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter
from langgraph.types import RetryPolicy

from saari.config import settings


def chat_model(name=None):
    name = name or settings.model
    provider = name.split(':')[0] if ':' in name else 'google_genai'
    extra = {'google_api_key': settings.gemini_api_key.get_secret_value()} if provider == 'google_genai' else {}
    if settings.thinking and provider == 'google_genai':
        extra['thinking_level'] = settings.thinking
    if settings.calls_per_minute:
        extra['rate_limiter'] = InMemoryRateLimiter(requests_per_second=settings.calls_per_minute / 60)
    # The graph tries again, so the model itself does not.
    return init_chat_model(name.split(':', 1)[-1], model_provider=provider, temperature=0, timeout=settings.timeout, max_retries=1, **extra)


def busy(error):
    """Worth another try: too many requests, a server problem or a lost connection. A wrong key is not."""
    while error:
        if isinstance(error, httpx.TransportError) or (getattr(error, 'code', None) or getattr(error, 'status_code', None)) in (429, 500, 502, 503, 504):
            return True
        error = error.__cause__
    return False


def retry_policy():
    return RetryPolicy(max_attempts=settings.attempts, initial_interval=2, backoff_factor=4, max_interval=240, retry_on=busy)
