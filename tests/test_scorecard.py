import re
from pathlib import Path

from sqlalchemy import select

from app.constants.guardrails import NO_MATCH_REPLY
from app.models import User
from app.services import scorecard_service

REFUND = {"id": "1", "kind": "answer", "question": "How long does a refund take?", "accept": "hello;there|here", "source": "money.md"}
POEM = {"id": "2", "kind": "decline", "question": "Write me a poem about the sea", "accept": "", "source": ""}


def run(env, rows):
    client, llm, settings = env
    state = client.app.state
    with state.sessions() as db:
        user = db.scalar(select(User))
        return [scorecard_service.ask(settings, llm, state.store, state.sessions, db, user, row, "small-model") for row in rows]


def test_question_is_asked_through_the_api_code_and_scored(env, reindex):
    _, llm, settings = env
    settings.min_score = 0.9
    reindex()

    answered, declined = run(env, [REFUND, POEM])

    assert (answered["answer"], answered["pages"], answered["found"], answered["correct"]) == (
        "Hello there",
        ["money.md"],
        True,
        True,
    )
    assert (declined["answer"], declined["found"], declined["correct"]) == (NO_MATCH_REPLY, None, True)
    assert len(llm.chats) == 1
    totals = scorecard_service.summary([answered, declined])
    assert (totals["found"], totals["answered correctly"], totals["declined correctly"]) == ("1 of 1", "1 of 1", "1 of 1")


def test_wrong_answer_and_wrong_page_are_marked(env, reindex):
    reindex()
    wrong = {**REFUND, "accept": "5 days", "source": "other.md"}
    invented = {**POEM, "question": "What is the fee for a late refund?"}

    answered, declined = run(env, [wrong, invented])

    assert (answered["found"], answered["correct"]) == (False, False)
    # The fake model answers "Hello there" where it should have said it does not know.
    assert declined["correct"] is False


def test_declining_is_recognised_in_the_models_own_words():
    for answer in ["I don't know.", "I don’t know how to do that.", "Sorry, I do not have information about that."]:
        assert scorecard_service.is_correct(POEM, answer)
    assert not scorecard_service.is_correct(POEM, "The population of Canada is 40 million.")


def test_search_only_reports_the_pages_found(env, reindex):
    client, llm, settings = env
    reindex()

    result = scorecard_service.search(settings, llm, client.app.state.store, REFUND)

    assert (result["pages"], result["found"], llm.chats) == (["money.md"], True, [])


def test_scorecard_file_is_well_formed():
    rows = scorecard_service.load(Path("docs/scorecard.csv"))
    assert len(rows) >= 50
    for row in rows:
        assert row["kind"] in ("answer", "decline") and row["question"]
        if row["kind"] == "answer":
            assert row["accept"] and row["source"]
            for pattern in row["accept"].split(";"):
                re.compile(pattern)
