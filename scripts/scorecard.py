"""Ask the scorecard questions for real and score the answers.

    python -m scripts.scorecard [--model NAME] [--search-only] [--questions FILE] [--out FILE]

Run it before and after a change to the prompt, the search or the model, and keep the change only if the
score goes up. `--search-only` checks which pages are found without writing answers, which takes seconds.
The questions are asked as an admin, so tags do not limit the search, and nothing is saved in the database.
"""

import argparse
import csv
import tempfile
from pathlib import Path

from openai import OpenAI
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.constants.roles import ADMIN
from app.core.database import Base
from app.models import User
from app.services import scorecard_service
from app.services.llm_service import LLM
from app.services.store_service import Store

parser = argparse.ArgumentParser()
parser.add_argument("--model")
parser.add_argument("--search-only", action="store_true")
parser.add_argument("--questions", type=Path, default=Path("docs/scorecard.csv"))
parser.add_argument("--out", type=Path)
args = parser.parse_args()

settings = Settings.from_env()
llm = LLM(OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key), settings.embedding_model)
store = Store(QdrantClient(url=settings.qdrant_url), settings.collection)
rows = scorecard_service.load(args.questions)
results = []

with tempfile.TemporaryDirectory() as folder:
    # The conversations go to a throwaway database, so a run leaves nothing in the real one.
    engine = create_engine(f"sqlite:///{folder}/scorecard.sqlite")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        user = User(email="scorecard@example.com", name="Scorecard", hashed_password="-", role=ADMIN)
        db.add(user)
        db.commit()
        for row in rows:
            if args.search_only:
                result = scorecard_service.search(settings, llm, store, row)
            else:
                model = args.model or settings.default_model
                result = scorecard_service.ask(settings, llm, store, sessions, db, user, row, model)
            results.append(result)
            marks = [name for name in ("found", "correct") if result.get(name) is False]
            print(f"{row['id']:>3} {'not ' + ', not '.join(marks) if marks else 'ok':<22} {row['question']}", flush=True)

if args.out:
    with open(args.out, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
for name, value in scorecard_service.summary(results).items():
    print(f"{name}: {value}")
