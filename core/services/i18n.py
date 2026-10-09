from contextvars import ContextVar
from typing import Optional
from ..utils import translator

DEFAULT_LANG = "en"

# Language of the request currently being handled. Set by the middleware in main.py
# (from Accept-Language) and, if the header is absent, by getCurrentUserId (User.language).
current_lang: ContextVar[str] = ContextVar("current_lang", default=DEFAULT_LANG)


def parse_accept_language(header: Optional[str]) -> Optional[str]:
    """First language in an Accept-Language header that we have a locale file for."""
    if not header:
        return None
    for part in header.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in translator.translations:
            return code
    return None


def t(key: str, **params) -> str:
    """Translate `key` into the current request's language. A key with no translation
    is returned as-is, so plain English strings keep working until they get a key."""
    return translator.t(key, current_lang.get(), **params)


def translate_validation_error(err: dict) -> str:
    """Message for one Pydantic error: a custom validator message (its text is the key),
    then `validation.<error type>`, then Pydantic's own English message."""
    msg = err.get("msg", "")
    if msg.startswith("Value error, "):
        msg = msg[len("Value error, "):]
    translated = t(msg)
    if translated != msg:
        return translated
    if err.get("type") == "value_error":
        return msg  # custom validator text with no translation key yet: keep it specific
    type_key = f"validation.{err.get('type', '')}"
    translated = t(type_key, **(err.get("ctx") or {}))
    return msg if translated == type_key else translated
