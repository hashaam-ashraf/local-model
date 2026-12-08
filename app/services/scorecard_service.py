"""The scorecard: questions whose answers were checked against the documents, asked for real and scored.

A question is found when its source page is among the sections the search returned, and correct when the
answer holds what `accept` lists (patterns separated by `;`, all of which must appear). A question the
documents do not answer is correct when the assistant declines.
"""

import csv
import re
import time
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.constants.guardrails import NO_MATCH_REPLY
from app.models import Conversation, User
from app.services import conversation_service
from app.services.llm_service import LLM
from app.services.store_service import Store

DECLINES = re.compile(r"don.t know|do not know|can.t help|cannot help|no information|not have (?:any |the )?information")


def load(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def is_correct(row: dict, answer: str) -> bool:
    if row["kind"] == "decline":
        return answer == NO_MATCH_REPLY or bool(DECLINES.search(answer.lower()))
    plain = re.sub(r"\*|`|\b_|_\b", "", answer)  # markdown emphasis, which would split "the _same_ data"
    return all(re.search(part, plain, re.IGNORECASE) for part in row["accept"].split(";"))


def search(settings: Settings, llm: LLM, store: Store, row: dict) -> dict:
    """Only the search: which pages the question finds. No answer is written, so this takes seconds."""
    question = row["question"]
    sections = store.search(llm.embed([question])[0], question, settings.top_k, None, True, settings.min_score)
    pages = [section.page for section in sections]
    return {**row, "pages": pages, "found": row["source"] in pages if row["source"] else None}


def ask(
    settings: Settings, llm: LLM, store: Store, sessions: sessionmaker, db: Session, user: User, row: dict, model: str
) -> dict:
    """The question as a new conversation of this user, through the same code as the api."""
    conversation = conversation_service.create_conversation(db, user, None)
    started, first, answer = time.monotonic(), None, ""
    stream = conversation_service.stream_answer(settings, llm, store, sessions, user, conversation, row["question"], model)
    for piece in stream:
        first = first or time.monotonic() - started
        answer += piece
    seconds = time.monotonic() - started
    db.refresh(conversation)
    sources = conversation.messages[-1].sources if conversation.messages else []
    pages = [source.split(" | ")[0] for source in sources or []]
    return {
        **row,
        "answer": answer.strip(),
        "pages": pages,
        "found": row["source"] in pages if row["source"] else None,
        "correct": is_correct(row, answer),
        "first_seconds": round(first or seconds, 1),
        "seconds": round(seconds, 1),
    }


def summary(results: list[dict]) -> dict:
    answerable = [r for r in results if r["kind"] == "answer"]
    declinable = [r for r in results if r["kind"] == "decline"]
    totals = {"found": f"{sum(r['found'] for r in answerable)} of {len(answerable)}"}
    if results and "correct" in results[0]:
        totals["answered correctly"] = f"{sum(r['correct'] for r in answerable)} of {len(answerable)}"
        totals["declined correctly"] = f"{sum(r['correct'] for r in declinable)} of {len(declinable)}"
        totals["seconds to first word"] = round(sum(r["first_seconds"] for r in results) / len(results), 1)
        totals["seconds per answer"] = round(sum(r["seconds"] for r in results) / len(results), 1)
    return totals
