"""Conversations: answering a message (retrieval, prompt building, streaming) and the stored history."""

import logging
from collections.abc import Iterator
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.constants.conversations import MAX_HISTORY, REWRITE_HISTORY, REWRITE_LENGTH, TITLE_LENGTH
from app.constants.guardrails import BLOCKED_REPLY, HOLD, MAX_MESSAGE, NO_MATCH_REPLY
from app.constants.prompts import KB_RULES, REWRITE_PROMPT
from app.constants.roles import ADMIN
from app.core.database import paginate
from app.models import Conversation, Message, User
from app.services import guard_service
from app.services.kb_service import Section
from app.services.llm_service import LLM
from app.services.store_service import Store

logger = logging.getLogger(__name__)


def allowed_models(settings: Settings) -> list[str]:
    """The models a client may use, the default first."""
    return list(dict.fromkeys([settings.default_model, *settings.models]))


def list_conversations(db: Session, user: User, page: int, page_size: int) -> dict:
    """The caller's own conversations, newest first. Admins too see only their own."""
    query = (
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.created_at.desc(), Conversation.id)
    )
    return paginate(db, query, page, page_size, "conversations")


def get_conversation(db: Session, user: User, conversation_id: UUID) -> Conversation:
    """Someone else's conversation is reported as missing, so ids cannot be probed."""
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != user.id:
        raise HTTPException(404, "No such conversation")
    return conversation


def create_conversation(db: Session, user: User, title: str | None) -> Conversation:
    conversation = Conversation(user_id=user.id, title=title)
    db.add(conversation)
    db.commit()
    return conversation


def rename_conversation(db: Session, user: User, conversation_id: UUID, title: str) -> Conversation:
    conversation = get_conversation(db, user, conversation_id)
    conversation.title = title
    db.commit()
    return conversation


def delete_conversation(db: Session, user: User, conversation_id: UUID) -> None:
    db.delete(get_conversation(db, user, conversation_id))
    db.commit()


def build_messages(settings: Settings, sections: list[Section], history: list[dict]) -> list[dict]:
    listed = "\n\n".join(f"[{s.page} | {s.heading}]\n{s.text}" for s in sections)
    system = (
        f"{settings.system_prompt.strip()}\n\n{KB_RULES}\n\n"
        f"Knowledge base sections:\n\n{listed or '(no section matched this question)'}"
    )
    return [{"role": "system", "content": system}, *history]


def search_text(llm: LLM, model: str, history: list[dict], message: str) -> str:
    """The message as a question that stands on its own, written by the model from the messages before it.

    "And how long does that take?" finds nothing useful by itself. The result is only searched with: the model
    that answers is given the message as the user wrote it.
    """
    earlier = "\n".join(f"{m['role'].title()}: {m['content'][:REWRITE_LENGTH]}" for m in history[-REWRITE_HISTORY:])
    request = f"Conversation:\n{earlier}\n\nNew message: {message}\nReply:"
    messages = [{"role": "system", "content": REWRITE_PROMPT}, {"role": "user", "content": request}]
    return "".join(llm.stream_chat(model, messages)).strip()[:MAX_MESSAGE] or message


def search_tags(user: User, requested: list[UUID] | None) -> list[str] | None:
    """The tag ids a search is limited to; None means no limit. A user never reaches past their own tags.

    Untagged pages are open to everyone, and are searched too unless the request names tags.
    """
    if user.role == ADMIN:
        return None if requested is None else [str(tag) for tag in requested]
    own = [tag.id for tag in user.tags]
    return [str(tag) for tag in own if requested is None or tag in requested]


def stream_answer(
    settings: Settings,
    llm: LLM,
    store: Store,
    sessions: sessionmaker,
    user: User,
    conversation: Conversation,
    message: str,
    model: str | None = None,
    tags: list[UUID] | None = None,
) -> Iterator[str]:
    """Answer the next message of a conversation.

    The message and its answer are saved together once the reply has streamed, so a failed reply leaves nothing.
    A message or an answer that fails a guardrail check gets a fixed reply and is not saved either, so it is
    never given to the model as history.
    """
    refused = guard_service.refusal(settings, message)
    if refused:
        logger.warning("Refused a message from user %s", user.id)
        return iter([refused])

    conversation_id, position, untitled = conversation.id, len(conversation.messages), not conversation.title
    history = [{"role": m.role, "content": m.content} for m in conversation.messages]
    model = model or settings.default_model

    def search(text: str) -> list[Section]:
        vector = llm.embed([text])[0]
        return store.search(vector, text, settings.top_k, search_tags(user, tags), tags is None, settings.min_score)

    def save(answer: str, sources: list[str]) -> None:
        # The request's own session is gone once the reply has streamed, so this opens one.
        with sessions() as db:
            if untitled:
                db.get(Conversation, conversation_id).title = message.strip()[:TITLE_LENGTH]
            db.add(Message(conversation_id=conversation_id, position=position, role="user", content=message))
            db.add(
                Message(
                    conversation_id=conversation_id,
                    position=position + 1,
                    role="assistant",
                    content=answer,
                    sources=sources,
                )
            )
            db.commit()

    small_talk = guard_service.is_small_talk(message)
    sections = []
    if not small_talk:
        sections = search(search_text(llm, model, history, message) if history else message)
    if not sections and not small_talk:

        def no_match():
            yield NO_MATCH_REPLY
            save(NO_MATCH_REPLY, [])

        return no_match()

    history.append({"role": "user", "content": message})
    messages = build_messages(settings, sections, history[-MAX_HISTORY:])

    def generate():
        answer, shown = "", 0
        for piece in llm.stream_chat(model, messages):
            answer += piece
            if not guard_service.answer_ok(settings, answer, sections):
                logger.warning("Stopped an answer to user %s", user.id)
                yield ("\n\n" if shown else "") + BLOCKED_REPLY
                return
            if len(answer) - HOLD > shown:
                yield answer[shown : len(answer) - HOLD]
                shown = len(answer) - HOLD
        yield answer[shown:]
        save(answer, [f"{s.page} | {s.heading}" for s in sections])

    return generate()
