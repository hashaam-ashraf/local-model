"""Search index: one Qdrant collection, searched by meaning and by exact words. Each section carries the tag ids of its page."""

from dataclasses import asdict
from uuid import uuid4

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    Fusion,
    FusionQuery,
    IsEmptyCondition,
    Language,
    MatchAny,
    PayloadField,
    PayloadSchemaType,
    PointStruct,
    Prefetch,
    SnowballParams,
    TextIndexParams,
    TextQuery,
    VectorParams,
)

from app.services.kb_service import Section

CANDIDATES = 20  # sections taken from each of the two searches before they are merged
PLAIN_WORDS = TextIndexParams(type="text", tokenizer="word", lowercase=True, scoring=True)
# Word endings and common words are ignored, so "restarting" finds "restart" and "what is the" finds nothing.
WORDS = TextIndexParams(
    type="text",
    tokenizer="word",
    lowercase=True,
    scoring=True,
    stopwords=Language.ENGLISH,
    stemmer=SnowballParams(type="snowball", language="english"),
)


class Store:
    def __init__(self, client: QdrantClient, collection: str, words: TextIndexParams = WORDS):
        self.client = client
        self.collection = collection
        self.words = words  # tests pass PLAIN_WORDS, the only kind the in-memory Qdrant can search

    def exists(self) -> bool:
        return self.client.collection_exists(self.collection)

    def reset(self) -> None:
        if self.exists():
            self.client.delete_collection(self.collection)

    def add(self, sections: list[Section], vectors: list[list[float]], tags: list[str]) -> None:
        if not sections:
            return
        if not self.exists():
            self.client.create_collection(
                self.collection, vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE)
            )
            # Removing a page filters on it; without an index that scans the whole collection.
            self.client.create_payload_index(self.collection, "page", PayloadSchemaType.KEYWORD)
            self.index_tags()
            self.index_words()
        self.client.upsert(
            self.collection,
            points=[
                PointStruct(id=str(uuid4()), vector=vector, payload={**asdict(section), "tags": tags})
                for section, vector in zip(sections, vectors)
            ],
        )

    def _pages(self, pages: list[str]) -> Filter:
        return Filter(must=[FieldCondition(key="page", match=MatchAny(any=pages))])

    def remove(self, pages: list[str]) -> None:
        if pages and self.exists():
            self.client.delete(self.collection, self._pages(pages))

    def index_tags(self) -> None:
        """Every search by a user filters on tags; a collection made before tags existed needs this once."""
        if self.exists():
            self.client.create_payload_index(self.collection, "tags", PayloadSchemaType.KEYWORD)

    def index_words(self) -> None:
        """Lets the section text be searched by its words; a collection made before that needs this once.

        Nothing is embedded: Qdrant reads the text the sections already carry.
        """
        if self.exists():
            self.client.create_payload_index(self.collection, "text", self.words)

    def set_tags(self, pages: list[str], tags: list[str]) -> None:
        """Relabel the indexed sections of these pages. Nothing is embedded again."""
        if pages and self.exists():
            self.client.set_payload(self.collection, payload={"tags": tags}, points=self._pages(pages))

    def search(
        self, vector: list[float], text: str, limit: int, tags: list[str] | None, untagged: bool, min_score: float = 0
    ) -> list[Section]:
        """The sections that best fit the question, among those carrying one of the tags and, with `untagged`,
        those carrying none. None for tags searches everything; a section indexed before tags existed counts
        as untagged.

        Two searches are merged: by meaning (the vector) and by the words of the text, which finds names,
        commands and codes that mean nothing to the embedding model. Words alone match almost any message,
        so whether anything fits at all is decided by meaning: nothing is returned unless a section is at
        least `min_score` similar to the question.
        """
        if not self.exists():
            return []
        only = None
        if tags is not None:
            allowed = [FieldCondition(key="tags", match=MatchAny(any=tags))] if tags else []
            if untagged:
                allowed.append(IsEmptyCondition(is_empty=PayloadField(key="tags")))
            if not allowed:
                return []
            only = Filter(should=allowed)
        closest = self.client.query_points(
            self.collection, query=vector, limit=1, query_filter=only, score_threshold=min_score or None
        )
        if not closest.points:
            return []
        hits = self.client.query_points(
            self.collection,
            prefetch=[
                Prefetch(query=vector, filter=only, limit=CANDIDATES),
                Prefetch(query=TextQuery(text=text), using="text", filter=only, limit=CANDIDATES),
            ],
            query=FusionQuery(fusion=Fusion.RRF),
            limit=limit,
        ).points
        return [Section(hit.payload["page"], hit.payload["heading"], hit.payload["text"]) for hit in hits]
