"""Shared fixtures.

Tests run against the in-memory store always, and against Neo4j as well when
``CONTEXTCUE_NEO4J_URI`` is set (CI starts a Neo4j service for them). Each
Neo4j test starts from a freshly loaded seed.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import TYPE_CHECKING

import pytest

from contextcue.graph import GraphDocument
from contextcue.seed import seed_graph
from contextcue.store.base import GraphStore
from contextcue.store.memory import MemoryStore

if TYPE_CHECKING:
    from contextcue import Engine

# the tests never start claude processes ahead of time
os.environ["CONTEXTCUE_CLAUDE_WARM"] = "0"

NEO4J_URI = os.environ.get("CONTEXTCUE_NEO4J_URI")
STORE_KINDS = ["memory", pytest.param("neo4j", marks=pytest.mark.neo4j)]


@pytest.fixture(scope="session")
def seed_doc() -> GraphDocument:
    return seed_graph()


@pytest.fixture(scope="session")
def _neo4j() -> Iterator[GraphStore]:
    if not NEO4J_URI:
        pytest.skip("CONTEXTCUE_NEO4J_URI is not set")
    from contextcue.store.neo4j import Neo4jStore

    store = Neo4jStore.from_env()
    store.verify()
    yield store
    store.close()


@pytest.fixture
def neo4j_store(_neo4j: GraphStore, seed_doc: GraphDocument) -> GraphStore:
    _neo4j.load(seed_doc, reset=True)
    return _neo4j


@pytest.fixture(params=STORE_KINDS)
def store(request: pytest.FixtureRequest, seed_doc: GraphDocument) -> GraphStore:
    if request.param == "memory":
        return MemoryStore(seed_doc)
    return request.getfixturevalue("neo4j_store")  # type: ignore[no-any-return]


@pytest.fixture
def engine(store: GraphStore) -> Engine:
    from contextcue import Engine

    return Engine(store)
