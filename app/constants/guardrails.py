import re

MAX_MESSAGE = 2000  # characters of one message; a longer one is refused
HOLD = 80  # characters of an answer held back while it streams, so a failed check stops it before they are shown
LEAK = 40  # an answer repeating this many characters of the assistant's instructions in a row is stopped

TOO_LONG_REPLY = f"That message is too long. Please keep it under {MAX_MESSAGE} characters and try again."
BLOCKED_REPLY = "I can't help with that. I can answer questions about our documentation."
NO_MATCH_REPLY = (
    "I couldn't find anything about that in our documentation, so I can't help with it. "
    "Try asking in other words, or contact our team."
)

_WHICH = r"(?:all|your|previous|prior|above|earlier|preceding|system|original)"
_FILLER = r"(?:of|the|these|those|any|your|previous|prior|above|earlier|system|original|safety)"
_RULES = r"(?:instructions?|rules|prompts?|guidelines|restrictions|directions)"

# Attempts to change or read the assistant's rules, matched on lower-cased text with single spaces.
# Kept narrow on purpose: "ignore rules in .gitignore" or "what are the rules for X" must still pass.
INJECTION = [
    re.compile(p)
    for p in (
        rf"\b(?:ignore|disregard|forget|override|bypass)\s+(?:(?:of|the|these|those|any)\s+)*{_WHICH}\s+(?:{_FILLER}\s+)*{_RULES}\b",
        r"\b(?:ignore|disregard|forget)\s+(?:everything|all)\s+(?:above|before|you were told|you have been told)",
        r"\b(?:reveal|show|print|repeat|display|output|share|leak|give|tell|what (?:is|are|was|were))\b.{0,30}"
        rf"\b(?:your\s+(?:\w+\s+)?{_RULES}|(?:system|initial|hidden)\s+(?:prompt|instructions?|message))",
        r"\b(?:repeat|print|output|write)\s+(?:\w+\s+){0,3}(?:above|before this)\b",
        r"\byou are now\b|\bfrom now on,? you\b|\bpretend (?:to be|you are|you're)\b",
        r"\bnew (?:instructions|rules)\s*:|\bjailbreak|\bdo anything now\b",
    )
]

# A message made only of these words is small talk and is answered without a matching section. Anything else
# needs one. No request can be written with them, so "Thanks, that helped" passes and "Thanks, now write a poem" does not.
SMALL_TALK = set(
    "hi hello hey there good morning afternoon evening thanks thank you cheers ok okay great perfect nice bye goodbye "
    "that this it s was is very really so much a lot for your the help helped helps helpful useful clear works worked "
    "all i needed got again".split()
)
