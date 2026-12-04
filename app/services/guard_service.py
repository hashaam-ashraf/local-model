"""Guardrails: the checks on a message before the model sees it, and on the answer while it streams.

They are word and pattern checks, so they catch the plain attempts, not every rewording. What a user may
not see is kept from the model by the search filter, never by these.
"""

import re

from app.config import Settings
from app.constants.guardrails import BLOCKED_REPLY, INJECTION, LEAK, MAX_MESSAGE, SMALL_TALK, TOO_LONG_REPLY
from app.constants.prompts import KB_RULES
from app.services.kb_service import Section


def _plain(text: str) -> str:
    return " ".join(text.lower().split())


def _has_blocked_term(settings: Settings, plain: str) -> bool:
    terms = "|".join(re.escape(_plain(term)) for term in settings.blocked_terms)
    return bool(terms and re.search(rf"\b(?:{terms})\b", plain))


def refusal(settings: Settings, message: str) -> str | None:
    """The fixed reply to a message the model must not be given, or None for one it may."""
    if len(message) > MAX_MESSAGE:
        return TOO_LONG_REPLY
    plain = _plain(message)
    if _has_blocked_term(settings, plain) or any(pattern.search(plain) for pattern in INJECTION):
        return BLOCKED_REPLY
    return None


def is_small_talk(message: str) -> bool:
    words = re.findall(r"[a-z]+", message.lower())
    return bool(words) and SMALL_TALK.issuperset(words)


def answer_ok(settings: Settings, answer: str, sections: list[Section]) -> bool:
    """False once the answer holds a blocked term, repeats a run of the assistant's instructions or quotes the
    label a section was given under."""
    plain = _plain(answer)
    rules = _plain(f"{settings.system_prompt} {KB_RULES}")
    leaked = any(rules[start : start + LEAK] in plain for start in range(len(rules) - LEAK + 1))
    # Only the start of a label, so a long one is caught while all of it is still held back.
    labelled = any(_plain(f"[{section.page} |")[:LEAK] in plain for section in sections)
    return not leaked and not labelled and not _has_blocked_term(settings, plain)
